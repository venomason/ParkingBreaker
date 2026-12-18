import os
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from orders import posting, providers, worker
from orders.models import Action, Order
from orders.policy import Stop
from orders.vault import read

from .test_journey import attachment, commit, drain, setup_packet


class Boundaries(TestCase):
    @override_settings(MODE="test", INTAKE=True)
    def test_limit_reader_retries_and_preserve_input(self):
        url = self.client.post("/orders/").url
        self.client.post(url + "upload/", {"ticket": attachment(), "revision": "1"})
        o = Order.objects.get()
        frozen = o.files.get().pk
        with patch("orders.reader.extract", side_effect=Stop("reader")) as extract:
            self.client.post(url + "read/", {"revision": 1, "consent": "yes"})
            drain()
            self.assertContains(self.client.get(url), "Retry with my saved ticket")
            self.client.post(url + "read/", {"revision": 1})
            drain()
            self.assertEqual(extract.call_count, 1)
            for rev in (1, 1, 2):
                self.client.post(url + "read/", {"revision": rev, "consent": "yes"})
                drain()
            self.assertEqual(extract.call_count, 2)
            self.assertEqual(o.files.get().pk, frozen)
            self.assertNotContains(self.client.get(url), "Retry with my saved ticket")
            self.assertEqual(o.events.filter(code="reader_consent").count(), 2)
            self.assertFalse(o.actions.exclude(kind="read").exists())

    def test_provider_acceptance_is_not_a_postmark(self):
        url, o = setup_packet(self.client, tier="P3000")
        commit(self.client, url, o)
        drain()
        o.refresh_from_db()
        data = read(o)
        data.pop("posting")
        with override_settings(MODE="test"):
            for state in ("accepted", "delivered_estimated"):
                posting.observe(o, data, state, "US123456")
                self.assertFalse(posting.available(o, data))
            posting.observe(o, data, "in_transit", "US123456")
            self.assertTrue(posting.available(o, data))
            o.proof = "new revision"
            self.assertFalse(posting.available(o, data))

    def test_incident_halts_new_orders_preserves_pending_capture(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        for _ in range(3):
            worker.run_one()
        with override_settings(INTAKE=False, AUTHORIZATIONS=False, DISPATCH=False):
            self.assertEqual(self.client.post("/orders/").status_code, 503)
            drain()
            o.refresh_from_db()
            self.assertEqual(o.payment, "captured")
            self.assertEqual(self.client.get(url).status_code, 200)

    def test_cut_dispatch_with_hold_queues_release(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        worker.run_one()
        with override_settings(DISPATCH=False), patch.object(providers, "send") as send:
            drain()
            self.assertFalse(send.called)
            o.refresh_from_db()
            self.assertEqual((o.payment, o.mail), ("canceled", "none"))

    def test_lost_postal_confirmation_escalates_without_resend(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        with patch.object(
            providers, "send", return_value={"status": "submitted", "mail_id": "m1"}
        ) as send:
            drain()
            Action.objects.filter(kind="send").update(created=timezone.now() - timedelta(hours=73))
            call_command("sweep")
            call_command("sweep")
            o.refresh_from_db()
            self.assertEqual(o.alert, "confirm_send")
            self.assertEqual(o.events.filter(code="alert_confirm_send").count(), 1)
            self.assertEqual(send.call_count, 1)
            self.assertFalse(o.actions.filter(kind__in=["capture", "cancel", "refund"]).exists())

    def test_staff_gateway_and_throttle(self):
        with patch.dict(os.environ, PB_STAFF_GATE="a" * 64), override_settings(HOSTED=True):
            self.assertEqual(self.client.get("/ops/").status_code, 404)
            self.assertEqual(
                self.client.get("/ops/login/", HTTP_X_PB_STAFF_GATE="b" * 64).status_code, 404
            )
            self.assertEqual(
                self.client.get("/ops/login/", HTTP_X_PB_STAFF_GATE="a" * 64).status_code, 200
            )
        u = get_user_model().objects.create_user(username="read_only", password="sample")
        self.client.post("/ops/login/", {"username": u.username, "password": "sample"})
        self.assertRedirects(self.client.get("/ops/"), "/ops/login/?next=/ops/")
        for _ in range(7):
            self.client.post("/ops/login/", {})
        self.assertEqual(self.client.post("/ops/login/", {}).status_code, 429)

    def test_only_assigned_admin_can_resolve_and_returns_cannot_double_refund(self):
        from orders.vault import write

        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        drain()
        o.refresh_from_db()
        o.alert = o.mail = "returned"
        o.closed = None
        write(o, {**read(o), "return_verified": True})
        o.save()
        admin = get_user_model().objects.create_superuser(username="manager")
        other = get_user_model().objects.create_user(username="second", is_staff=True)
        target = f"/ops/{o.pk}/"
        claim = {"decision": "claim"}
        decision = {"decision": "refund", "confirmed": "yes"}
        self.client.force_login(admin)
        self.assertEqual(self.client.post(target, decision).status_code, 409)
        self.assertEqual(self.client.post(target, claim).status_code, 302)
        self.assertContains(self.client.get("/ops/"), "Assigned to manager")
        self.client.force_login(other)
        self.assertEqual(self.client.post(target, claim).status_code, 409)
        self.assertEqual(self.client.post(target, decision).status_code, 409)
        self.client.force_login(admin)
        self.assertEqual(self.client.post(target, decision).status_code, 302)
        self.assertEqual(self.client.post(target, decision).status_code, 409)
        drain()
        o.refresh_from_db()
        self.assertEqual(o.payment, "refunded")
        self.assertEqual(o.actions.filter(kind="refund").count(), 1)

    def test_misplaced_source_evidence_cannot_pass(self):
        from orders.reader import validate_sources

        from .test_policy import BASIC

        for bad in (
            ["notice", 1, "64.00"],
            ["back", 2, "64.00"],
            ["ticket", True, "abc"],
            ["ticket", 1, ""],
        ):
            with self.assertRaises(Stop):
                validate_sources(
                    {**BASIC, "notice": None, "sources": {**BASIC["sources"], "amount": bad}},
                    {"ticket": 1, "back": 1, "notice": 1},
                )

    def test_reader_normalizes_single_nested_source_triple_and_rejects_multiples(self):
        from orders.reader import validate_sources

        from .test_policy import BASIC

        facts = {
            **BASIC,
            "notice": None,
            "sources": {k: [v] for k, v in BASIC["sources"].items()},
        }
        validate_sources(facts, {"ticket": 1, "back": 1, "notice": 1})
        self.assertEqual(facts["sources"]["number"], BASIC["sources"]["number"])
        bad = {
            **BASIC,
            "notice": None,
            "sources": {k: [v, v] for k, v in BASIC["sources"].items()},
        }
        with self.assertRaises(Stop):
            validate_sources(bad, {"ticket": 1, "back": 1, "notice": 1})

    def test_lease_blocks_other_work_on_same_order(self):
        from orders.service import enqueue

        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        Action.objects.filter(kind="authorize").update(
            status="running", next_check=timezone.now() + timedelta(seconds=60)
        )
        enqueue(o, "verify")
        self.assertFalse(worker.run_one())
        self.assertEqual(o.actions.get(kind="verify").status, "ready")

    def test_known_capture_without_mail_gets_one_compensation(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        with patch.object(providers, "pay", return_value={"status": "captured", "pi": "test1"}):
            worker.run_one()
        drain()
        o.refresh_from_db()
        self.assertEqual((o.payment, o.mail), ("refunded", "none"))
        self.assertEqual(o.actions.filter(kind="refund").count(), 1)
        self.assertFalse(o.actions.filter(kind="send").exists())

    def test_delayed_queue_rechecks_deadline(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        worker.run_one()
        worker.run_one()
        with (
            patch("orders.service.timezone.now", return_value=o.due),
            patch.object(providers, "send") as send,
        ):
            drain()
            send.assert_not_called()
        o.refresh_from_db()
        self.assertEqual((o.payment, o.mail), ("canceled", "none"))

    def test_late_correction_cannot_extend_window(self):
        url = self.client.post("/orders/", {"sample": "santa_monica"}).url
        self.client.post(
            url + "facts/",
            {"revision": "1", "confirm": "yes", "issued": timezone.localdate().isoformat()},
        )
        self.assertEqual(Order.objects.get().step, "hold")
        self.assertFalse(Action.objects.exists())
