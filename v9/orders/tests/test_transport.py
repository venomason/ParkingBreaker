"""Real pinned SDK and HTTP serializers with in-process transports, no provider access."""

import json
import os
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import httpx
import stripe
from django.test import TestCase, override_settings
from django.utils import timezone

from orders import providers, reader, recovery
from orders.models import Order
from orders.vault import store
from qa.fixtures import ticket_png

from .test_policy import BASIC


class SyntheticTransport(stripe.HTTPClient):
    name = "offline"

    def __init__(self):
        super().__init__()
        self.requests = []
        self.data = {
            "object": "payment_intent",
            "id": "pi_local",
            "amount": 2300,
            "currency": "usd",
            "livemode": False,
            "capture_method": "manual",
            "metadata": {"order": "sample", "proof": "packet", "operation": "authorize"},
            "status": "requires_payment_method",
            "client_secret": "synthetic",
            "latest_charge": {
                "object": "charge",
                "id": "ch_test",
                "payment_intent": "pi_local",
                "amount": 2300,
                "currency": "usd",
                "refunded": False,
                "amount_refunded": 0,
                "disputed": False,
                "payment_method_details": {
                    "card": {"capture_before": int(timezone.now().timestamp()) + 36000}
                },
            },
        }

    def request(self, method, url, headers, post_data=None, **kwargs):
        path = urlsplit(url).path
        self.requests.append((method, path, headers.get("Idempotency-Key"), parse_qs(post_data or "")))
        response = self.data
        if path == "/v1/payment_intents/pi_local/capture":
            self.data.update(status="succeeded", amount_received=2300)
        if path == "/v1/payment_intents/pi_local/cancel":
            self.data.update(status="canceled")
        if path == "/v1/refunds":
            response = {
                "id": "re_local",
                "object": "refund",
                "status": "succeeded",
                "amount": 2300,
                "currency": "usd",
                "payment_intent": "pi_local",
            }
        return json.dumps(response), 200, {}


@override_settings(MODE="test")
class RealSerializers(TestCase):
    def setUp(self):
        self.transport = SyntheticTransport()
        self.o = SimpleNamespace(pk="sample", cents=2300, proof="packet", revision=1)
        self.data = {"pi": "pi_local"}
        self.enterContext(
            patch.dict(os.environ, PB_STRIPE_KEY="sk_test_dummy", PB_STRIPE_PUBLIC="pk_test_dummy")
        )
        client = stripe.StripeClient("sk_test_dummy", http_client=self.transport, max_network_retries=0)
        self.enterContext(patch("orders.providers.stripe.StripeClient", return_value=client))

    def pay(self, operation):
        return providers.pay(
            self.o,
            self.data if operation != "authorize" else {},
            SimpleNamespace(kind=operation, pk=operation, created=timezone.now()),
        )

    def test_card_flow_with_real_sdk_objects(self):
        self.assertEqual(self.pay("authorize")["status"], "needs_card")
        self.transport.data.update(status="requires_capture", amount_capturable=2300)
        self.assertEqual(self.pay("verify")["status"], "authorized")
        self.assertEqual(self.pay("capture")["status"], "captured")
        self.assertEqual(recovery.observe(self.o, self.data, None), {"observed": "captured"})
        self.assertEqual(self.pay("refund")["status"], "refunded")
        created, captured, refunded = [r for r in self.transport.requests if r[0] == "post"]
        self.assertEqual([created[2], captured[2], refunded[2]], ["authorize", "capture", "refund"])
        self.assertEqual(created[3]["capture_method"], ["manual"])
        self.assertEqual(created[3]["metadata[proof]"], ["packet"])
        self.assertEqual(created[3]["metadata[operation]"], ["authorize"])
        self.assertEqual(captured[3]["amount_to_capture"], ["2300"])
        self.assertEqual(refunded[3]["payment_intent"], ["pi_local"])

    def test_existing_hold_cancel(self):
        self.transport.data.update(status="requires_capture", amount_capturable=2300)
        self.assertEqual(self.pay("cancel")["status"], "canceled")
        self.assertEqual(self.transport.requests[-1][2], "cancel")

    def test_unmatched_or_automatic_intents_stay_unresolved(self):
        original = self.transport.data
        for change in (
            {"metadata": {}},
            {"capture_method": "automatic"},
            {"livemode": True},
            {"id": "pi_foreign"},
        ):
            self.transport.data = {**original, **change}
            with self.assertRaises(providers.Unknown):
                self.pay("capture")
        self.assertTrue(all(row[0] == "get" for row in self.transport.requests))

    def test_ocr_and_letter_http_requests(self):
        today = timezone.localdate().isoformat()
        o = Order.objects.create()
        png = ticket_png("santa_monica", today, BASIC["number"], "$64.00")
        store(o, "ticket", png, "image/png")
        store(o, "evidence", png, "image/png")
        facts = {**BASIC, "issued": today, "notice": None, "contest_address": ""}
        calls = []

        def endpoint(req):
            calls.append(req.url.host)
            if req.url.host == "api.deepseek.com":
                self.assertEqual(req.headers["Authorization"], "Bearer placeholder")
                body = json.loads(req.content)
                self.assertEqual(body["model"], "deepseek-sample")
                parts = body["messages"][0]["content"]
                self.assertEqual(sum(part["type"] == "image_url" for part in parts), 1)
                self.assertEqual(parts[1], {"type": "text", "text": "ticket page 1"})
                return httpx.Response(
                    200,
                    json={
                        "choices": [
                            {"finish_reason": "stop", "message": {"content": json.dumps(facts)}}
                        ]
                    },
                )
            self.assertEqual(req.url.host, "projects.postalform.com")
            self.assertEqual(req.url.path, "/api/v1/letters")
            self.assertEqual(req.headers["Idempotency-Key"], "single")
            self.assertEqual(req.headers["Authorization"], "Bearer pf_test_dummy")
            self.assertEqual(json.loads(req.content), {"quote_id": "q"})
            return httpx.Response(200, json={"id": "synthetic"})

        def post(url, *, trust_env, **kwargs):
            self.assertFalse(trust_env)
            return http.post(url, **kwargs)

        with (
            httpx.Client(transport=httpx.MockTransport(endpoint), trust_env=False) as http,
            patch("orders.reader.httpx.post", side_effect=post),
            patch("orders.providers.httpx.request", side_effect=http.request),
            patch.dict(
                os.environ,
                PB_DEEPSEEK_MODEL="deepseek-sample",
                PB_DEEPSEEK_API_KEY="placeholder",
                PB_OCR_PERMITTED="yes",
                PB_POSTALFORM_KEY="pf_test_dummy",
            ),
        ):
            self.assertEqual(reader.extract(o), facts)
            response = providers.api(
                "POST", "letters", headers={"Idempotency-Key": "single"}, json={"quote_id": "q"}
            )
            self.assertEqual(response, {"id": "synthetic"})
        self.assertEqual(len(calls), 2)
