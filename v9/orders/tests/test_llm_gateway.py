"""Offline proofs for the small v9 LLM gateway. No provider requests are made."""

import json

import httpx
from django.test import SimpleTestCase
from PIL import Image

from orders import llm

REQUEST = httpx.Request("POST", llm.DEEPSEEK_CHAT_URL)


def response(payload, status=200):
    return httpx.Response(status, json=payload, request=REQUEST)


def chat_body(content, finish_reason="stop", usage=None, **extra):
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
    body.update(extra)
    return body


def usage_body(prompt=1000, completion=100, *, cached=0, reasoning=0, total=None):
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": prompt + completion if total is None else total,
        "prompt_tokens_details": {"cached_tokens": cached},
        "completion_tokens_details": {"reasoning_tokens": reasoning},
    }


class Transport:
    def __init__(self, result=None, error=None):
        self.result = result
        self.error = error
        self.calls = []

    def __call__(self, url, *, headers, json, timeout, trust_env):
        self.calls.append(
            {
                "url": url,
                "headers": headers,
                "json": json,
                "timeout": timeout,
                "trust_env": trust_env,
            }
        )
        if len(self.calls) > 1:
            raise AssertionError("transport attempted more than one request")
        if self.error is not None:
            raise self.error
        return self.result


class GatewayTests(SimpleTestCase):
    def make_client(self, body=None, *, status=200, error=None, result=None):
        transport = Transport(
            result=result
            if result is not None
            else response(body if body is not None else chat_body('{"ok": true}'), status),
            error=error,
        )
        return llm.DeepSeekClient("test-key", transport=transport), transport

    def test_payload_is_exact_single_attempt_wire_contract(self):
        client, transport = self.make_client(chat_body('{"ok": true}', usage=usage_body(1000, 100)))
        parts = [{"type": "text", "text": "read this"}]
        parsed, usage = client.complete_json(parts, model="deepseek-test")
        self.assertEqual(parsed, {"ok": True})
        self.assertEqual(usage.input_tokens, 1000)
        self.assertEqual(usage.output_tokens, 100)
        self.assertEqual(client.max_retries, 0)
        self.assertEqual(len(transport.calls), 1)
        call = transport.calls[0]
        self.assertEqual(call["url"], "https://api.deepseek.com/chat/completions")
        self.assertEqual(
            call["headers"],
            {"Authorization": "Bearer test-key", "Content-Type": "application/json"},
        )
        self.assertEqual(call["timeout"], 60)
        self.assertFalse(call["trust_env"])
        self.assertEqual(
            call["json"],
            {
                "model": "deepseek-test",
                "messages": [{"role": "user", "content": parts}],
                "response_format": {"type": "json_object"},
                "thinking": {"type": "disabled"},
                "temperature": 0,
                "max_tokens": 2048,
                "stream": False,
            },
        )

    def test_no_retry_on_retryable_provider_status(self):
        client, transport = self.make_client({"error": "temporary"}, status=503)
        with self.assertRaises(llm.LlmProviderError):
            client.complete_json([{"type": "text", "text": "x"}])
        self.assertEqual(len(transport.calls), 1)

    def test_text_budget_is_conservative_and_utf8_based(self):
        for text in ("", "abc", "🙂" * 25, "x" * 4001):
            estimate = llm.estimate_text_tokens(text)
            raw_bytes = len(text.encode("utf-8"))
            self.assertEqual(estimate, (raw_bytes + 1) // 2 + llm.TEXT_FRAMING_TOKENS)
            self.assertGreater(estimate, (len(text) + 3) // 4)
        with self.assertRaises(TypeError):
            llm.estimate_text_tokens(b"bytes")

    def test_image_budget_bounds_and_compatibility_with_cap(self):
        standard = Image.new("RGB", (1200, 1600))
        self.assertEqual(llm.estimate_image_tokens(standard), 1024)
        self.assertEqual(llm.estimate_image_tokens(Image.new("RGB", (1, 1))), 1)
        large = Image.new("RGB", (2600, 2600))
        self.assertGreater(llm.estimate_image_tokens(large), llm.estimate_image_tokens(standard))
        self.assertLess(
            llm.estimate_text_tokens("prompt")
            + llm.estimate_text_tokens("ticket page 1")
            + llm.estimate_image_tokens(standard),
            llm.MAX_INPUT_TOKENS,
        )
        with self.assertRaises(ValueError):
            llm.estimate_image_tokens(Image.new("RGB", (0, 10)))
        with self.assertRaises(ValueError):
            llm.estimate_image_tokens(object())

    def test_input_budget_rejects_before_any_call(self):
        llm.ensure_input_budget(llm.MAX_INPUT_TOKENS)
        with self.assertRaises(llm.LlmBudgetExceeded):
            llm.ensure_input_budget(llm.MAX_INPUT_TOKENS + 1)
        with self.assertRaises(ValueError):
            llm.ensure_input_budget(-1)

    def test_usage_cost_includes_cached_and_reasoning_at_flash_rates(self):
        usage = llm.parse_usage(usage_body(1_000_000, 500_000, cached=400_000, reasoning=100_000))
        self.assertEqual(usage.input_tokens, 1_000_000)
        self.assertEqual(usage.output_tokens, 500_000)
        self.assertEqual(usage.cached_input_tokens, 400_000)
        self.assertEqual(usage.reasoning_tokens, 100_000)
        # 600k ordinary * 30c/Mtok + 400k cached * 0.6c/Mtok + 500k output * 120c/Mtok
        # = 18 + 0.24 + 60 = 78.24 cents, rounded up to 79.
        self.assertEqual(usage.cost_cents, 79)
        self.assertEqual(
            usage.cost_cents,
            llm.usage_cost_cents(llm.DEEPSEEK_FLASH_PRICING, 600_000, 400_000, 500_000),
        )

    def test_usage_accepts_deepseek_cache_hit_fields(self):
        usage = llm.parse_usage(
            {
                "prompt_tokens": 1000,
                "completion_tokens": 100,
                "total_tokens": 1100,
                "prompt_cache_hit_tokens": 200,
                "prompt_cache_miss_tokens": 800,
            }
        )
        self.assertEqual(usage.cached_input_tokens, 200)
        self.assertEqual(
            usage.cost_cents,
            llm.usage_cost_cents(llm.DEEPSEEK_FLASH_PRICING, 800, 200, 100),
        )

    def test_missing_usage_is_zero_and_invalid_usage_is_rejected(self):
        self.assertEqual(llm.parse_usage(None), llm.Usage())
        base = usage_body(1000, 100, cached=100, reasoning=10)
        bad = [
            {**base, "prompt_tokens": -1},
            {**base, "prompt_tokens": True},
            {**base, "completion_tokens": 1.5},
            {**base, "total_tokens": 999},
            {**base, "prompt_tokens_details": {"cached_tokens": 1001}},
            {**base, "completion_tokens_details": {"reasoning_tokens": 101}},
            {**base, "prompt_tokens_details": "bad"},
            {"prompt_tokens": 1000},
        ]
        for raw in bad:
            with self.subTest(raw=raw), self.assertRaises(llm.LlmProviderError) as exc:
                llm.parse_usage(raw)
            self.assertEqual(exc.exception.kind, llm.LlmFailureKind.INVALID_USAGE)
            self.assertFalse(exc.exception.retryable)

    def test_usage_details_reasoning_is_included_in_output_billing(self):
        without_reasoning = llm.parse_usage(usage_body(1000, 100, reasoning=0))
        with_reasoning = llm.parse_usage(usage_body(1000, 100, reasoning=40))
        self.assertEqual(with_reasoning.output_tokens, 100)
        self.assertEqual(with_reasoning.reasoning_tokens, 40)
        self.assertEqual(with_reasoning.cost_cents, without_reasoning.cost_cents)

    def test_error_taxonomy_mapping_401_403_429_5xx(self):
        cases = [
            (401, llm.LlmFailureKind.AUTHENTICATION, False),
            (403, llm.LlmFailureKind.FORBIDDEN, False),
            (429, llm.LlmFailureKind.RATE_LIMIT, True),
            (500, llm.LlmFailureKind.SERVER, True),
            (503, llm.LlmFailureKind.SERVER, True),
        ]
        for status, kind, retryable in cases:
            with self.subTest(status=status):
                client, transport = self.make_client(
                    {"error": {"message": "secret provider body"}}, status=status
                )
                with self.assertRaises(llm.LlmProviderError) as exc:
                    client.complete_json([{"type": "text", "text": "x"}])
                error = exc.exception
                self.assertEqual(error.kind, kind)
                self.assertEqual(error.http_status, status)
                self.assertEqual(error.status_code, status)
                self.assertIs(error.retryable, retryable)
                self.assertNotIn("secret provider body", str(error))
                self.assertNotIn("secret provider body", error.diagnostic)
                self.assertEqual(len(transport.calls), 1)

    def test_billing_refusals_map_to_billing_kind(self):
        for status, body in (
            (402, {"error": "payment required"}),
            (403, {"error": "quota exhausted"}),
            (429, {"error": "billing credit exhausted"}),
        ):
            with self.subTest(status=status):
                client, transport = self.make_client(body, status=status)
                with self.assertRaises(llm.LlmProviderError) as exc:
                    client.complete_json([{"type": "text", "text": "x"}])
                self.assertEqual(exc.exception.kind, llm.LlmFailureKind.BILLING)
                self.assertEqual(exc.exception.http_status, status)
                self.assertFalse(exc.exception.retryable)
                self.assertEqual(len(transport.calls), 1)

    def test_connection_error_is_sanitized_and_retryable(self):
        client, transport = self.make_client(error=httpx.ConnectError("private network detail"))
        with self.assertRaises(llm.LlmProviderError) as exc:
            client.complete_json([{"type": "text", "text": "x"}])
        self.assertEqual(exc.exception.kind, llm.LlmFailureKind.CONNECTION)
        self.assertTrue(exc.exception.retryable)
        self.assertNotIn("private network detail", str(exc.exception))
        self.assertEqual(len(transport.calls), 1)

    def test_malformed_and_non_stop_responses_are_refused_with_usage(self):
        cases = [
            (chat_body('{"ok": true}', finish_reason="length"), "non_stop_finish_reason"),
            (chat_body('{"ok": true}', finish_reason=None), "non_stop_finish_reason"),
            (chat_body("{not json"), "malformed_json"),
            (chat_body('{"value": NaN}'), "malformed_json"),
            (chat_body("[1, 2]"), "json_not_object"),
            (chat_body(""), "empty_content"),
            (chat_body('{"ok": true}', choices=[]), "invalid_choices"),
        ]
        for body, reason in cases:
            with self.subTest(reason=reason):
                body = {**body, "usage": usage_body(1000, 100)}
                client, transport = self.make_client(body)
                with self.assertRaises(llm.LlmUnusableResponse) as exc:
                    client.complete_json([{"type": "text", "text": "x"}])
                error = exc.exception
                self.assertIsInstance(error, llm.LlmProviderError)
                self.assertEqual(error.kind, llm.LlmFailureKind.UNUSABLE_RESPONSE)
                self.assertEqual(error.reason, reason)
                self.assertEqual(error.usage.input_tokens, 1000)
                self.assertEqual(error.usage.output_tokens, 100)
                self.assertGreater(error.usage.cost_cents, 0)
                self.assertFalse(error.retryable)
                self.assertEqual(len(transport.calls), 1)

    def test_refusal_and_tool_call_messages_are_refused(self):
        for message_change, reason in (
            ({"refusal": "cannot comply"}, "refusal"),
            ({"tool_calls": [{"id": "call"}]}, "unexpected_tool_calls"),
            ({"role": "system"}, "invalid_message_role"),
        ):
            body = chat_body('{"ok": true}')
            body["choices"][0]["message"].update(message_change)
            client, _ = self.make_client(body)
            with self.subTest(reason=reason), self.assertRaises(llm.LlmUnusableResponse) as exc:
                client.complete_json([{"type": "text", "text": "x"}])
            self.assertEqual(exc.exception.reason, reason)

    def test_non_json_provider_body_is_unusable(self):
        result = httpx.Response(200, content=b"not json", request=REQUEST)
        client, _ = self.make_client(result=result)
        with self.assertRaises(llm.LlmUnusableResponse) as exc:
            client.complete_json([{"type": "text", "text": "x"}])
        self.assertEqual(exc.exception.reason, "invalid_response_json")

    def test_provider_role_separation_rule(self):
        class OtherFamily:
            provider_family = "other"

        class SameFamily:
            provider_family = "deepseek"

        client, _ = self.make_client()
        self.assertEqual(client.provider_family, "deepseek")
        self.assertTrue(llm.families_are_distinct(client, OtherFamily()))
        self.assertFalse(llm.families_are_distinct(client, SameFamily()))
        llm.require_distinct_provider_families(client, OtherFamily())
        # Separate instances of the same model family are allowed: no shared context,
        # roles are split (formalizer vs independent checker). A deterministic checker
        # without provider_family is also allowed.
        llm.require_distinct_provider_families(client, SameFamily())
        llm.require_distinct_provider_families(client, llm.DeepSeekClient("other-key"))
        llm.require_distinct_provider_families(client, lambda original, output: [])
        with self.assertRaises(llm.ProviderFamilyError):
            llm.require_distinct_provider_families(client, client)
        with self.assertRaises(llm.ProviderFamilyError):
            llm.require_distinct_provider_families(client, "")
        with self.assertRaises(llm.ProviderFamilyError):
            llm.provider_family_of(object())

    def test_parse_chat_response_rejects_non_object_and_non_list_choices(self):
        for body, reason in (
            (["not", "object"], "response_not_object"),
            ({"choices": {"finish_reason": "stop"}}, "invalid_choices"),
        ):
            with self.subTest(reason=reason), self.assertRaises(llm.LlmUnusableResponse) as exc:
                llm.parse_chat_response(response(body))
            self.assertEqual(exc.exception.reason, reason)

    def test_response_json_fenced_content_is_not_repaired(self):
        fenced = "```json\n" + json.dumps({"ok": True}) + "\n```"
        client, _ = self.make_client(chat_body(fenced))
        with self.assertRaises(llm.LlmUnusableResponse) as exc:
            client.complete_json([{"type": "text", "text": "x"}])
        self.assertEqual(exc.exception.reason, "malformed_json")
