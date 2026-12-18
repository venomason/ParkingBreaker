"""Provider contract checks. Every network boundary here uses a local test double."""

import hashlib
import hmac
import io
import json
import os
import time
from datetime import timedelta
from types import SimpleNamespace as NS
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.utils import timezone
from PIL import Image

from orders import packets, providers, service, worker
from orders.models import Action, Event, Order
from orders.ops import signature_valid
from orders.policy import Stop
from orders.vault import contents, read, store, write
from qa.matrix import KEYS, summarize

from .test_journey import attachment, commit, drain, setup_packet
from .test_policy import BASIC


class Contracts(TestCase):
    def test_bad_batches(self):
        evidence = {
            key: {"case_key": key, "candidate": "a", "config": "b", "run_id": "c"} for key in KEYS
        }
        rows = [dict(**v, outcome="pass", evidence_id=k) for k, v in evidence.items()]
        args = {"evidence": evidence, "candidate": "a", "config": "b", "run_id": "c"}
        for change in (
            {"outcome": "fail"},
            {"outcome": "skipped"},
            {"evidence_id": "missing"},
            {"case_key": "z"},
            {"run_id": "z"},
            {"outcome": []},
            {"candidate": "z"},
            {"config": "z"},
        ):
            self.assertFalse(summarize([dict(rows[0], **change)] + rows[1:], **args)["ok"])
        self.assertFalse(summarize([rows[1]] + rows[1:], **args)["ok"])

    def test_private_files(self):
        a = Order.objects.create()
        b = Order.objects.create()
        art = store(a, "ticket", b"private", "text/plain")
        self.assertEqual(contents(art), b"private")
        art.order = b
        from cryptography.exceptions import InvalidTag

        with self.assertRaises(InvalidTag):
            contents(art)
        with self.assertRaises(packets.InvalidFile):
            packets.validate_file(SimpleUploadedFile("x.jpg", b"bad", "image/jpeg"))

    def test_orientation_and_file_signatures(self):
        buffer = io.BytesIO()
        meta = Image.Exif()
        meta[274] = 6
        Image.new("RGB", (320, 160), "red").save(buffer, "JPEG", exif=meta)
        data = buffer.getvalue()
        images, mime = packets.pages(data)
        self.assertEqual((mime, images[0].size), ("image/jpeg", (160, 320)))
        for fmt in ["PNG", "HEIF"]:
            buffer = io.BytesIO()
            Image.new("RGB", (640, 320), "blue").save(buffer, fmt)
            self.assertEqual(packets.pages(buffer.getvalue())[0][0].size, (640, 320))

    @override_settings(MODE="test", INTAKE=True)
    def test_consent_and_ocr(self):
        url = self.client.post("/orders/").url
        payload = attachment()
        with (
            patch("orders.reader.httpx.post") as post,
            patch.dict(
                os.environ,
                PB_DEEPSEEK_API_KEY="fake",
                PB_DEEPSEEK_MODEL="deepseek-test",
                PB_OCR_PERMITTED="yes",
            ),
        ):
            self.client.post(url + "upload/", {"revision": 1, "ticket": payload})
            self.client.post(url + "read/", {"revision": 1})
            self.assertFalse(Action.objects.exists())
            self.client.post(url + "read/", {"revision": 1, "consent": "yes"})
            post.assert_not_called()
            result = {
                **BASIC,
                "issued": timezone.localdate().isoformat(),
                "notice": None,
                "contest_address": "",
            }
            post.return_value.raise_for_status.return_value.json.return_value = {
                "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(result)}}]
            }
            drain()
            self.assertEqual(post.call_count, 1)
            self.assertEqual(Order.objects.get().step, "facts")
            self.assertEqual(read(Order.objects.get())["facts"]["number"], "0001987")

    @override_settings(MODE="test", INTAKE=True)
    def test_reader_payment_required_pauses_new_uploads_without_customer_retry(self):
        import httpx

        from orders import monitor
        from orders.models import Limit
        from orders.views import can_retry

        urls = []
        for _ in range(2):
            url = self.client.post("/orders/").url
            urls.append(url)
            self.client.post(url + "upload/", {"revision": 1, "ticket": attachment()})
            self.client.post(url + "read/", {"revision": 1, "consent": "yes"})
        with (
            patch("orders.reader.httpx.post", return_value=httpx.Response(402)) as post,
            patch.dict(
                os.environ,
                PB_DEEPSEEK_API_KEY="fake",
                PB_DEEPSEEK_MODEL="deepseek-test",
                PB_OCR_PERMITTED="yes",
            ),
        ):
            drain()
        self.assertEqual(post.call_count, 1)
        self.assertTrue(monitor.reader_paused())
        self.assertEqual(self.client.post("/orders/").status_code, 503)
        for o in Order.objects.all():
            self.assertEqual((o.reason, o.payment, o.mail), ("reader_billing", "none", "none"))
            self.assertFalse(can_retry(o))
        self.assertContains(self.client.get(urls[0]), "Ticket reading is temporarily unavailable")
        with override_settings(MODE="live"):
            self.assertFalse(monitor.reader_paused())
        Limit.objects.filter(key="ocr-billing:test").update(expires=timezone.now())
        self.assertFalse(monitor.reader_paused())
        self.assertEqual(self.client.post("/orders/").status_code, 302)

    def test_authority_conflict(self):
        with self.assertRaises(Stop):
            service.reading(
                Order.objects.create(),
                dict(BASIC, issued=timezone.localdate().isoformat(), contest_address="Box 515213"),
            )

    def test_evidence_and_consent(self):
        url, o = setup_packet(self.client)
        self.client.post(url + "approve/", {"revision": 1, "proof": o.proof})
        self.assertEqual(Action.objects.count(), 0)
        self.client.post(
            url + "approve/",
            {
                "revision": 1,
                "proof": "other",
                "agree": "yes",
                "destination": "yes",
                "acknowledge_disclosure": "yes",
            },
        )
        self.assertEqual(Action.objects.count(), 0)

    @override_settings(MODE="test")
    def test_wrong_key(self):
        with (
            patch.dict(os.environ, PB_STRIPE_KEY="sk_live_fake"),
            self.assertRaises(providers.Unavailable),
        ):
            providers.key("STRIPE_KEY", "sk")

    def test_card_reference_and_refund(self):
        _url, o = setup_packet(self.client)
        intent = NS(
            livemode=False,
            capture_method="manual",
            id="pi",
            metadata={"order": str(o.pk), "proof": o.proof},
            status="succeeded",
            latest_charge=NS(
                disputed=False,
                amount=2300,
                currency="usd",
                refunded=True,
                amount_refunded=2300,
                payment_intent="pi",
            ),
            currency="usd",
            amount=2300,
            amount_received=2300,
        )
        a = NS(kind="refund", pk="idem", created=timezone.now())
        with (
            patch.dict(os.environ, PB_STRIPE_KEY="sk_test_fake"),
            override_settings(MODE="test"),
            patch("orders.providers.stripe.StripeClient") as cls,
        ):
            client = cls.return_value.v1
            client.payment_intents.retrieve.return_value = intent
            self.assertEqual(providers.pay(o, {"pi": "pi"}, a)["status"], "refunded")
            client.refunds.create.assert_not_called()
            intent.latest_charge.refunded = False
            intent.latest_charge.amount_refunded = 0
            client.refunds.create.return_value = NS(
                status="succeeded", amount=2300, currency="usd", payment_intent="pi"
            )
            self.assertEqual(providers.pay(o, {"pi": "pi"}, a)["status"], "refunded")
            self.assertEqual(client.refunds.create.call_count, 1)
            intent.amount = 3000
            with self.assertRaises(providers.Unknown):
                providers.pay(o, {"pi": "pi"}, a)
            self.assertEqual(client.refunds.create.call_count, 1)

    def test_postalform_quote_and_options(self):
        # PostalForm remains a supported alternate env-wide provider; LADOT no longer needs physical RR.
        _url, o = setup_packet(self.client, "ladot", "P3000")
        d = read(o)
        d["mail_provider"] = "postalform"
        q = {
            "quote_id": "quote_test",
            "price_cents": 1111,
            "currency": "usd",
            "mailpiece_type": "letter",
            "expires_at": (timezone.now() + timedelta(hours=1)).isoformat(),
        }
        upload = {"upload_url": "https://test.invalid/upload", "document_id": "doc_1"}
        with (
            override_settings(MODE="test"),
            patch.dict(
                os.environ,
                PB_MAIL_PROVIDER="postalform",
                PB_UPLOAD_HOSTS="test.invalid",
                PB_MAX_POSTAGE_CENTS="1200",
            ),
            patch("orders.providers.api") as api,
            patch("orders.providers.httpx.put") as put,
        ):
            api.side_effect = [upload, {}, q]
            result = providers.quote(o, d)
            self.assertEqual(result["cost"], 1111)
            self.assertEqual(put.call_args.kwargs["content"], contents(o.files.get(role="packet")))
            self.assertTrue(api.call_args.kwargs["json"]["certified"])
            self.assertNotIn("return_receipt_format", api.call_args.kwargs["json"])
            for bad in (
                {"price_cents": 2000},
                {"currency": "eur"},
                {"expires_at": timezone.now().isoformat()},
            ):
                api.side_effect = [upload, {}, dict(q, **bad)]
                with self.assertRaises(providers.Unavailable):
                    providers.quote(o, d)

    @override_settings(MODE="test")
    def test_callback(self):
        secret = "test-signing-key"
        o = Order.objects.create(environment="test", step="payment", payment="needs_card", proof="proof")
        write(o, {"pi": "pi1"})
        o.save()
        service.enqueue(o, "verify", 15)
        msg = {
            "id": "evt_mock",
            "livemode": False,
            "data": {
                "object": {
                    "object": "payment_intent",
                    "metadata": {"order": str(o.pk), "proof": "proof"},
                    "id": "pi1",
                    "status": "requires_capture",
                }
            },
        }
        raw = json.dumps(msg).encode()
        t = int(time.time())
        sig = hmac.new(secret.encode(), str(t).encode() + b"." + raw, hashlib.sha256).hexdigest()
        header = f"t={t},v1={sig}"
        self.assertFalse(signature_valid(raw, header, secret, t + 301))

        def post(body, signature):
            return self.client.post(
                "/events/stripe/",
                data=body,
                content_type="application/json",
                HTTP_STRIPE_SIGNATURE=signature,
            )

        with patch.dict(os.environ, PB_STRIPE_WEBHOOK=secret):
            self.assertEqual(post(raw, "bad").status_code, 400)
            self.assertEqual(post(raw + b" ", header).status_code, 400)
            for i in range(2):
                self.assertEqual(post(raw, header).status_code, 204)
            self.assertEqual(Event.objects.count(), 1)
            o.refresh_from_db()
            self.assertEqual(o.payment, "needs_card")
            self.assertFalse(o.actions.filter(kind="send").exists())

    def test_reconciliation_capture_observed(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        for _ in range(3):
            worker.run_one()
        o.refresh_from_db()
        o.payment = "unknown"
        o.step = "hold"
        o.save()
        a = o.actions.get(kind="capture")
        a.status = "unknown"
        a.save()
        service.enqueue(o, "reconcile_capture")
        with (
            patch("orders.recovery.observe", return_value={"observed": "captured"}),
            patch("orders.providers.pay") as pay,
        ):
            drain()
            pay.assert_not_called()
        o.refresh_from_db()
        self.assertEqual((o.payment, o.step), ("captured", "receipt"))
        self.assertEqual(o.actions.filter(kind="send").count(), 1)
