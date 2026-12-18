"""Offline reader budget and gateway error-mapping checks with a local HTTP double."""

import json
import os
from unittest.mock import patch

import httpx
from django.test import TestCase, override_settings
from PIL import Image

from orders import llm, reader
from orders.models import Order
from orders.policy import Stop
from orders.vault import store
from qa.fixtures import ticket_png

from .test_policy import BASIC

REQUEST = httpx.Request("POST", llm.DEEPSEEK_CHAT_URL)


def facts():
    return {
        **BASIC,
        "notice": None,
        "state": "CA",
        "sheriff_processes": False,
        "printed_deadline": "",
        "contest_address": "",
        "plate": "TEST001",
        "violation": "123",
    }


def provider_response(body, status=200):
    return httpx.Response(status, json=body, request=REQUEST)


def chat_response(facts_payload=None, *, finish_reason="stop", content=None, usage=None):
    if content is None:
        content = json.dumps(facts_payload if facts_payload is not None else facts())
    body = {
        "choices": [
            {
                "finish_reason": finish_reason,
                "message": {"role": "assistant", "content": content},
            }
        ]
    }
    if usage is not None:
        body["usage"] = usage
    return provider_response(body)


@override_settings(MODE="test")
class ReaderBudgetTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create()
        store(
            self.order,
            "ticket",
            ticket_png("santa_monica", "2026-06-01", BASIC["number"], "$64.00"),
            "image/png",
        )
        self.enterContext(
            patch.dict(
                os.environ,
                PB_DEEPSEEK_MODEL="deepseek-test",
                PB_DEEPSEEK_API_KEY="fake",
                PB_OCR_PERMITTED="yes",
            )
        )

    def test_cap_rejects_before_provider_call(self):
        with (
            patch("orders.reader.httpx.post") as post,
            patch.object(reader, "MAX_INPUT_TOKENS", 100),
            self.assertRaises(Stop) as exc,
        ):
            reader.extract(self.order)
        self.assertEqual(exc.exception.code, "reader")
        post.assert_not_called()

    def test_oversized_image_rejects_before_provider_call(self):
        with (
            patch("orders.reader.httpx.post") as post,
            patch.object(reader, "_image_tokens", return_value=reader.MAX_INPUT_TOKENS),
            self.assertRaises(Stop) as exc,
        ):
            reader.extract(self.order)
        self.assertEqual(exc.exception.code, "reader")
        post.assert_not_called()

    def test_within_budget_posts_exact_payload_once_and_ignores_usage(self):
        usage = {
            "prompt_tokens": 1000,
            "completion_tokens": 100,
            "total_tokens": 1100,
            "prompt_tokens_details": {"cached_tokens": 200},
            "completion_tokens_details": {"reasoning_tokens": 10},
        }
        with patch("orders.reader.httpx.post", return_value=chat_response(usage=usage)) as post:
            result = reader.extract(self.order)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(result["number"], BASIC["number"])
        call = post.call_args
        self.assertEqual(call.args[0], "https://api.deepseek.com/chat/completions")
        self.assertEqual(call.kwargs["headers"]["Authorization"], "Bearer fake")
        self.assertEqual(call.kwargs["timeout"], 60)
        self.assertFalse(call.kwargs["trust_env"])
        payload = call.kwargs["json"]
        self.assertEqual(
            set(payload),
            {
                "model",
                "messages",
                "response_format",
                "thinking",
                "temperature",
                "max_tokens",
                "stream",
            },
        )
        self.assertEqual(payload["model"], "deepseek-test")
        self.assertEqual(payload["max_tokens"], 2048)
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertIs(payload["stream"], False)
        parts = payload["messages"][0]["content"]
        self.assertEqual(sum(part["type"] == "image_url" for part in parts), 1)
        self.assertEqual(parts[1], {"type": "text", "text": "ticket page 1"})
        self.assertLessEqual(
            reader._text_tokens(reader.PROMPT)
            + reader._text_tokens("ticket page 1")
            + reader._image_tokens(Image.new("RGB", (1200, 1600))),
            reader.MAX_INPUT_TOKENS,
        )

    def test_provider_errors_map_to_reader_stops_without_retry(self):
        for status in (401, 403, 429, 500, 503):
            with (
                self.subTest(status=status),
                patch(
                    "orders.reader.httpx.post",
                    return_value=provider_response({"error": "provider detail"}, status=status),
                ) as post,
            ):
                with self.assertRaises(Stop) as exc:
                    reader.extract(self.order)
                self.assertEqual(exc.exception.code, "reader")
                self.assertEqual(post.call_count, 1)

    def test_billing_errors_map_to_reader_billing_without_retry(self):
        for status, body in (
            (402, {"error": "payment required"}),
            (403, {"error": "quota exhausted"}),
            (429, {"error": "billing credit exhausted"}),
        ):
            with (
                self.subTest(status=status),
                patch(
                    "orders.reader.httpx.post",
                    return_value=provider_response(body, status=status),
                ) as post,
            ):
                with self.assertRaises(Stop) as exc:
                    reader.extract(self.order)
                self.assertEqual(exc.exception.code, "reader_billing")
                self.assertEqual(post.call_count, 1)

    def test_malformed_and_non_stop_responses_map_to_reader_stop(self):
        responses = [
            chat_response(finish_reason="length"),
            chat_response(content="{malformed"),
            chat_response(content="[]"),
            provider_response({"choices": []}),
        ]
        for response in responses:
            with (
                self.subTest(response=response),
                patch("orders.reader.httpx.post", return_value=response) as post,
            ):
                with self.assertRaises(Stop) as exc:
                    reader.extract(self.order)
                self.assertEqual(exc.exception.code, "reader")
                self.assertEqual(post.call_count, 1)
