"""Authenticated non-demo journey with isolated provider contracts, no external effects."""

import hashlib
import hmac
import json
import os
import re
import time
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch

from django.core import mail
from django.test import Client, TestCase, override_settings
from django.utils import timezone

from orders.models import Action, Order
from orders.vault import contents
from orders.views import DEMO

from .test_journey import attachment, commit, drain
from .test_policy import BASIC


@override_settings(
    MODE="test",
    INTAKE=True,
    DISPATCH=True,
    AUTHORIZATIONS=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class HostedJourney(TestCase):
    def notice(self, provider, obj, code=204):
        payload = json.dumps(
            {"id": "evt_" + provider, "livemode": False, "data": {"object": obj}}
        ).encode()
        ts = str(int(time.time()))
        signature = hmac.new(
            b"synthetic-webhook", ts.encode() + b"." + payload, hashlib.sha256
        ).hexdigest()
        headers = {provider + "-signature": f"t={ts},v1={signature}"}
        status = self.client.post(
            f"/events/{provider}/", data=payload, content_type="application/json", headers=headers
        ).status_code
        self.assertEqual(status, code)

    def test_contract(self):
        self.walk()

    def test_signed_recovery_before_and_after_timeout(self):
        self.walk("lost")

    def test_no_dispatch_if_quote_expires(self):
        self.walk("expired")

    def test_mismatch_after_timeout_stays_unresolved(self):
        self.walk("mismatch")

    def walk(self, scenario="normal"):
        policy = {
            "santa_monica": {
                "standard": {
                    "cutoff": "14:00",
                    "workdays": 1,
                    "closures": [],
                    "valid_until": "2099-01-01",
                    "source": "synthetic-only",
                    "transit": 3,
                    "buffer": 2,
                }
            }
        }
        config = {
            "PB_MAIL_PROVIDER": "postalform",
            "PB_TIMING": json.dumps(policy),
            "PB_DEEPSEEK_MODEL": "deepseek-mock",
            "PB_OCR_PERMITTED": "yes",
            "PB_DEEPSEEK_API_KEY": "mock",
            "PB_STRIPE_KEY": "sk_test_mock",
            "PB_STRIPE_WEBHOOK": "synthetic-webhook",
            "PB_POSTALFORM_WEBHOOK": "synthetic-webhook",
            "PB_STRIPE_PUBLIC": "pk_test_mock",
            "PB_UPLOAD_HOSTS": "example.invalid",
            "PB_MAX_POSTAGE_CENTS": "1200",
        }
        with (
            patch.dict(os.environ, config),
            patch("orders.reader.httpx.post") as ocr,
            patch("orders.providers.stripe.StripeClient") as stripe,
            patch("orders.providers.api") as api,
            patch("orders.providers.httpx.put") as upload,
        ):
            c = self.client
            url = c.post("/orders/").url
            self.assertEqual(c.post("/orders/", {"sample": "ladot"}).status_code, 404)
            facts = {
                **BASIC,
                "issued": timezone.localdate().isoformat(),
                "notice": None,
                "contest_address": "",
            }
            ocr.return_value.raise_for_status.return_value.json.return_value = {
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(facts)}}]
            }
            c.post(url + "upload/", {"revision": "1", "ticket": attachment()})
            self.assertEqual(Order.objects.get().step, "uploaded")
            self.assertFalse(ocr.called)
            c.post(url + "read/", {"revision": "1", "consent": "yes"})
            drain()
            self.assertEqual(Order.objects.get().step, "facts")
            c.post(url + "facts/", {"revision": "1", "confirm": "yes"})
            with self.captureOnCommitCallbacks(execute=True):
                c.post(url + "details/", dict(**DEMO, revision="1", attested="on"))
            self.assertEqual(len(mail.outbox), 1)
            otp = re.search(r"code is (\d{6})", mail.outbox[-1].body).group(1)
            bad = "111111" if otp != "111111" else "222222"
            c.post(url + "verify/", {"revision": 1, "code": bad})
            self.assertEqual(Order.objects.get().step, "verify")
            self.assertNotIn(otp, c.get(url).content.decode())
            c.post(url + "verify/", {"revision": 1, "code": otp})
            o = Order.objects.get()
            self.assertEqual(o.step, "statement")
            c.post(url + "statement/", {"revision": 1, "choice": "original"})
            o.refresh_from_db()
            self.assertEqual(o.step, "preview")
            self.assertFalse(stripe.called)
            self.assertFalse(api.called)
            pi = NS(
                id="pi_demo",
                client_secret="fake",
                status="requires_payment_method",
                amount=2300,
                currency="usd",
                livemode=False,
                capture_method="manual",
                metadata={"order": str(o.pk), "proof": o.proof},
                latest_charge=NS(
                    payment_method_details=NS(
                        card=NS(capture_before=(timezone.now() + timedelta(days=5)).timestamp())
                    )
                ),
            )
            intents = stripe.return_value.v1.payment_intents
            intents.create.return_value = pi
            intents.retrieve.return_value = pi
            commit(c, url, o)
            pi.metadata["operation"] = str(o.actions.get(kind="authorize").pk)
            if scenario == "lost":

                def lost_create(body, options):
                    self.assertEqual(options["idempotency_key"], body["metadata"]["operation"])
                    pi.metadata = body["metadata"]
                    pi.capture_method = "manual"
                    self.notice(
                        "stripe", {"id": pi.id, "object": "payment_intent", "metadata": pi.metadata}
                    )
                    raise TimeoutError

                intents.create.side_effect = lost_create
            drain()
            o.refresh_from_db()
            self.assertEqual(o.step, "payment")
            self.assertEqual(intents.create.call_count, 1)
            if scenario == "lost":
                self.assertEqual(o.actions.get(kind="authorize").status, "reconciled")
                self.assertEqual(intents.retrieve.call_count, 1)
            self.assertFalse(api.called)
            pi.status = "requires_capture"
            pi.amount_capturable = 2300
            Action.objects.filter(kind="verify").update(next_check=timezone.now())
            responses = [
                {"upload_url": "https://example.invalid/test", "document_id": "doc_test"},
                {},
                {
                    "quote_id": "q",
                    "price_cents": 340,
                    "currency": "usd",
                    "mailpiece_type": "letter",
                    "expires_at": (timezone.now() + timedelta(minutes=10)).isoformat(),
                },
                {
                    "id": "mail1",
                    "metadata": pi.metadata,
                    "status": "submitted",
                    "object": "letter",
                    "mode": "test",
                    "currency": "usd",
                    "price_cents": 340,
                },
                {
                    "id": "mail1",
                    "metadata": pi.metadata,
                    "status": "accepted",
                    "object": "letter",
                    "mode": "test",
                    "currency": "usd",
                    "price_cents": 340,
                },
            ]
            if scenario == "expired":
                from orders.vault import read, write
                from orders.worker import run_one

                api.side_effect = responses
                run_one()
                run_one()
                o.refresh_from_db()
                d = read(o)
                d["quote"]["expires"] = timezone.now().isoformat()
                write(o, d)
                o.save()
                intents.cancel.return_value = NS(**{**vars(pi), "status": "canceled"})
                drain()
                o.refresh_from_db()
                self.assertEqual((o.payment, o.mail), ("canceled", "none"))
                self.assertEqual(intents.cancel.call_count, 1)
                self.assertFalse(any(call.args[1] == "letters" for call in api.call_args_list))
                return
            if scenario in ("lost", "mismatch"):
                api.side_effect = responses[:3] + [TimeoutError()]
                drain()
                o.refresh_from_db()
                self.assertEqual((o.payment, o.mail), ("authorized", "pending"))
                sent = api.call_args.kwargs["json"]
                meta = sent["metadata"]
                obj = {**responses[3], "metadata": meta}
                self.notice("postalform", {**obj, "metadata": {**meta, "operation": "other"}}, 409)
                self.assertFalse(o.actions.filter(kind="lookup_send").exists())
                for _ in range(2):
                    self.notice("postalform", obj)
                self.assertEqual(o.actions.filter(kind="lookup_send").count(), 1)
                self.assertFalse(intents.capture.called)
                if scenario == "mismatch":
                    api.side_effect = None
                    api.return_value = {**obj, "price_cents": 10}
                    for _ in range(6):
                        o.actions.filter(kind="lookup_send").update(next_check=timezone.now())
                        drain()
                    o.refresh_from_db()
                    self.assertEqual((o.step, o.mail), ("hold", "pending"))
                    self.assertEqual(o.actions.get(kind="send").status, "unknown")
                    self.assertFalse(intents.capture.called)
                    self.assertFalse(intents.cancel.called)
                    self.assertEqual(
                        sum(call.args == ("POST", "letters") for call in api.call_args_list), 1
                    )
                    return
                api.side_effect = [obj, {**responses[4], "metadata": meta}]
            else:
                api.side_effect = responses
            drain()
            o.refresh_from_db()
            self.assertEqual((o.mail, o.payment), ("submitted", "authorized"))
            self.assertFalse(intents.capture.called)
            self.assertEqual(upload.call_args.kwargs["content"], contents(o.files.get(role="packet")))
            dispatches = [call for call in api.call_args_list if call.args == ("POST", "letters")]
            self.assertEqual(len(dispatches), 1)
            self.assertEqual(dispatches[0].kwargs["json"]["recipient"]["line1"], "P.O. Box 515214")
            sender = dispatches[0].kwargs["json"]["sender"]
            self.assertEqual(sender["name"], DEMO["name"])
            self.assertEqual(sender["line1"], DEMO["street"])
            self.assertEqual(sender["city"], DEMO["city"])
            self.assertEqual(sender["state"], DEMO["state"])
            self.assertEqual(sender["postal_code"], DEMO["zip"])
            if scenario == "lost":
                self.assertEqual(o.actions.get(kind="send").status, "reconciled")
                self.assertFalse(o.alert)
            Action.objects.filter(kind="track").update(next_check=timezone.now())
            intents.capture.return_value = NS(
                id=pi.id,
                amount_received=2300,
                currency="usd",
                status="succeeded",
                amount=2300,
                livemode=False,
                capture_method="manual",
                metadata=pi.metadata,
            )
            drain()
            o.refresh_from_db()
            self.assertEqual((o.mail, o.payment, o.step), ("accepted", "captured", "receipt"))
            self.assertEqual(intents.capture.call_count, 1)
            other = Client()
            with self.captureOnCommitCallbacks(execute=True):
                other.post("/recover/", {"reference": str(o.pk), "email": DEMO["email"]})
            recover = re.search(r"code is (\d{6})", mail.outbox[-1].body).group(1)
            self.assertEqual(other.post("/recover/", {"code": recover}).status_code, 302)
            self.assertEqual(other.get(url).status_code, 200)
            self.assertEqual(c.get(url).status_code, 404)
            self.assertEqual(other.post("/recover/", {"code": recover}).status_code, 200)
            self.assertEqual(ocr.call_count, 1)
