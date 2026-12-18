"""Offline regression cases for the two observed Lob test layouts and failure paths."""

import hashlib
import hmac
import io
import json
import os
import time
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from django.test import TestCase, override_settings
from django.utils import timezone

from orders import lob, providers, reader, recovery, service
from orders.configuration import check_configuration
from orders.models import Order
from orders.policy import PRICES, Stop
from orders.vault import contents, read, store, write
from orders.views import DEMO
from qa.fixtures import sample_receipt_png

from .test_readiness import fixtures


@override_settings(MODE="test", HOSTED=True, INTAKE=True, AUTHORIZATIONS=True, DISPATCH=True)
class LobTests(TestCase):
    def setUp(self):
        env = fixtures()
        for k in ("PB_POSTALFORM_KEY", "PB_POSTALFORM_WEBHOOK", "PB_UPLOAD_HOSTS"):
            del env[k]
        env.update(PB_MAIL_PROVIDER="lob", PB_LOB_KEY="test_fake", PB_LOB_WEBHOOK="fake-lob")
        self.enterContext(patch.dict(os.environ, env))

    def packet(self, tier="P2300"):
        order = Order.objects.create()
        facts = reader.sample(order, "santa_monica", 21, timezone.now())
        service.reading(order, facts)
        d = read(order)
        d["driver"] = {**DEMO, "tier": tier, "attested": True}
        order.verified = service.verified_key(DEMO["email"])
        store(order, "evidence", sample_receipt_png(facts["issued"], DEMO["plate"]), "image/png")
        service.make_packet(order, d)
        order.save()
        service.approve(order, order.proof, "button")
        d["quote"] = providers.quote(order, d)
        action = service.enqueue(order, "send")
        fields, raw = lob.create_request(order, d, action, providers.destination(order.issuer))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), fields["metadata"]["packet"])
        obj = {
            **fields,
            "id": "ltr_12345678",
            "carrier": "USPS",
            "status": "rendered",
            "object": "letter",
            "thumbnails": [{}] * (3 if tier == "P3000" else 2),
        }
        obj["to"]["address_line1"] = "PO BOX 515214"
        obj["to"]["address_country"] = "UNITED STATES"
        return order, d, action, obj

    def test_sender_is_the_orders_customer_address(self):
        from pypdf import PdfReader

        o, _d, _a, res = self.packet()
        expected = {
            "name": DEMO["name"],
            "address_line1": DEMO["street"],
            "address_city": DEMO["city"],
            "address_state": DEMO["state"],
            "address_zip": DEMO["zip"],
            "address_country": "US",
        }
        self.assertEqual(res["from"], expected)
        # No operator/business address, letterhead or footer address on the mailed piece.
        pdf = PdfReader(io.BytesIO(contents(o.files.get(role="packet"))))
        texts = [page.extract_text() or "" for page in pdf.pages]
        whole = "\n".join(texts)
        for forbidden in (
            "Neural Draft",
            "NeuralDraft",
            "Parking Breaker",
            "ParkingBreaker",
            "parkingbreaker.com",
            "support@parkingbreaker",
            "San Francisco",
        ):
            self.assertNotIn(forbidden.casefold(), whole.casefold())
        self.assertIn(DEMO["name"], whole)
        self.assertIn(DEMO["street"], whole)
        self.assertIn(f"{DEMO['city']}, {DEMO['state']} {DEMO['zip']}", whole)
        # Document metadata must not carry a vendor library or operator identity.
        meta = pdf.metadata or {}
        self.assertIn(str(meta.get("/Producer", "")), ("", "None"))
        self.assertIn(str(meta.get("/Creator", "")), ("", "None"))
        self.assertEqual(str(meta.get("/Author", "")), DEMO["name"])

    def test_route_and_test_credentials(self):
        self.assertFalse(any(check_configuration("test").values()))
        for k in ("live_fake", "", "sk_test_incorrect"):
            with patch.dict(os.environ, PB_LOB_KEY=k), self.assertRaises(ValueError):
                lob.credentials()
        for tier in PRICES:
            o_stub = SimpleNamespace(issuer="ladot", tier=tier)
            if tier == "P2300":
                with self.assertRaises(Stop):
                    lob.options(o_stub)
                continue
            self.assertEqual(lob.options(o_stub).get("extra_service"), "certified_return_receipt")
        o_stub = SimpleNamespace(issuer="santa_monica", tier="P2300")
        opts = lob.options(o_stub)
        self.assertIs(opts["color"], False)
        self.assertEqual(opts["address_placement"], "top_first_page")
        self.assertNotIn("insert_blank_page", opts.values())
        o = Order.objects.create()
        # Only Certified with an electronic return receipt is modeled for LADOT.
        self.assertEqual(
            service.available(reader.sample(o, "ladot", 21, timezone.now())),
            ["P3000"],
        )
        self.assertFalse(o.actions.exists())

    def test_both_proof_layouts(self):
        for tier in PRICES:
            o, d, a, res = self.packet(tier)
            self.assertEqual(o.cents, 2300 if tier == "P2300" else 3000)
            self.assertEqual(lob.result(o, d, res, a.pk)["status"], "accepted")
            self.assertEqual(
                lob.result(o, d, {**res, "status": "processed"}, a.pk)["status"], "submitted"
            )
            for changes in (
                {"mode": "live"},
                {"extra_service": "certified_return_receipt"},
                {"thumbnails": []},
                {"metadata": {**res["metadata"], "packet": "bad"}},
                {"double_sided": True},
                {"to": {**res["to"], "address_line1": "PO BOX 515213"}},
                {"failure_reason": "bad"},
            ):
                with self.assertRaises(ValueError):
                    lob.result(o, d, {**res, **changes}, a.pk)
            with self.assertRaises(ValueError):
                lob.result(o, d, res, a.pk, "ltr_other123")

    def test_render_is_not_live_mailing(self):
        o, d, a, res = self.packet()
        d["quote"]["mode"] = "live"
        with override_settings(MODE="live"):
            for name, outcome in (
                ("Mailed", "submitted"),
                ("In Transit", "in_transit"),
                ("Delivered", "delivered"),
                ("Returned to Sender", "returned"),
            ):
                res["tracking_events"] = [{"type": "normal", "name": name}]
                self.assertEqual(lob.result(o, d, res, a.pk)["status"], outcome)

    def test_certified_scan_filter_and_actual_address(self):
        o, d, a, res = self.packet("P3000")
        d["quote"]["mode"] = "live"
        res["tracking_events"] = [
            {"type": "certified", "name": "In Transit", "id": "evnt_1"},
            {"type": "certified", "name": "bogus", "id": "evnt_2"},
            {"type": "normal", "name": "In Local Area", "id": "evnt_3"},
        ]
        with override_settings(MODE="live"):
            result = lob.result(o, d, res, a.pk)
        self.assertEqual(result["scans"], [{"id": "evnt_1", "name": "In Transit"}])
        self.assertEqual(result["recipient"]["line1"], "PO BOX 515214")
        self.assertEqual(result["recipient"]["postal_code"], res["to"]["address_zip"])

    def test_no_dispatch_after_provider_or_packet_change(self):
        o, d, a, _ = self.packet()
        with patch("orders.lob.api") as request:
            changed = deepcopy(d)
            changed["quote"]["packet"] = "changed"
            with self.assertRaises(providers.NotSubmitted):
                providers.send(o, changed, a)
            with patch.dict(os.environ, PB_MAIL_PROVIDER="postalform"):
                with self.assertRaises(Stop):
                    service.approved(o, d)
                with self.assertRaises(providers.NotSubmitted):
                    providers.send(o, d, a)
            request.assert_not_called()

    def test_lost_response_queries_by_exact_operation_only(self):
        o, d, a, res = self.packet()
        a.status = "unknown"
        a.save()
        o.mail = "pending"
        attempt = SimpleNamespace(kind="lookup_send")
        with patch("orders.lob.api", side_effect=[{"object": "list", "data": [res]}, res]) as api:
            self.assertEqual(recovery.lookup(o, d, attempt)["mail_id"], res["id"])
            self.assertEqual(
                [x.args[0] for x in api.call_args_list], ["/letters", "/letters/" + res["id"]]
            )
            self.assertTrue(all("pdf" not in call.kwargs for call in api.call_args_list))
        for matches in ([], [res, res]):
            with (
                patch("orders.lob.api", return_value={"object": "list", "data": matches}),
                self.assertRaises(ValueError),
            ):
                recovery.lookup(o, d, attempt)

    def test_signed_hint_replay_and_stale_callback(self):
        o, d, a, res = self.packet()
        o.mail = "pending"
        write(o, d)
        o.save()
        a.status = "unknown"
        a.save()
        raw = json.dumps({"body": res, "id": "evt_lob", "mode": "test"}).encode()

        def notice(offset=0, tamper=False):
            stamp = str(int(time.time()) + offset)
            sig = hmac.new(b"fake-lob", stamp.encode() + b"." + raw, hashlib.sha256).hexdigest()
            return self.client.post(
                "/events/lob/",
                data=raw + (b" " if tamper else b""),
                content_type="application/json",
                HTTP_LOB_SIGNATURE=sig,
                HTTP_LOB_SIGNATURE_TIMESTAMP=stamp,
            ).status_code

        self.assertEqual(notice(-360), 400)
        self.assertEqual(notice(tamper=True), 400)
        self.assertEqual(notice(), 204)
        self.assertEqual(notice(), 204)
        self.assertEqual(o.actions.filter(kind="lookup_send").count(), 1)
        self.assertFalse(o.actions.filter(kind="capture").exists())
        self.assertEqual(o.events.filter(code="provider_reference").count(), 1)
