"""Offline launch control and staff exception drills."""

import os
import uuid
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from orders import correspondence, monitor, policy, service
from orders.models import Action, Correspondence, Order, WorkerPulse
from orders.vault import write

from .test_policy import BASIC, MOMENT

CITY = "santa_monica"
OWNER = "owner@example.invalid"
GATE = "s" * 50


@override_settings(
    MODE="test", HOSTED=True, ALLOWED_HOSTS=["testserver"], SUPPORT="support@example.invalid"
)
class OperationsChecks(TestCase):
    def setUp(self):
        self.env = self.enterContext(
            patch.dict(
                os.environ,
                PB_TEST_RECIPIENTS=OWNER,
                PB_ALERT_TO=OWNER,
                PB_STAFF_GATE=GATE,
                PB_RESEND_ENABLED="yes",
            )
        )
        self.sender = self.enterContext(patch("orders.monitor.send_mail", return_value=1))
        self.post = self.enterContext(patch("orders.correspondence.provider", side_effect=TimeoutError))
        self.headers = {"HTTP_X_PB_STAFF_GATE": GATE}

    def report(self):
        with self.assertRaises(SystemExit) as ctx:
            call_command("queue_report", "--notify-owner", stdout=StringIO())
        self.assertEqual(ctx.exception.code, 1)

    def test_reader_billing_pause_alerts_owner_and_fails_readiness(self):
        monitor.pause_reader()
        self.report()
        self.sender.assert_called_once()
        out = StringIO()
        call_command("readiness", stdout=out)
        self.assertIn("READER_BILLING_PAUSED", out.getvalue())
        self.assertFalse(Action.objects.exists())

    def test_stalled_job_notifies_once_without_case_information(self):
        o = Order.objects.create()
        Action.objects.create(
            order=o, revision=1, kind="send", next_check=timezone.now() - timedelta(minutes=6)
        )
        self.report()
        self.report()
        self.sender.assert_called_once()
        self.assertNotIn(str(o.id), str(self.sender.call_args))
        self.assertEqual(self.sender.call_args.args[-1], [OWNER])
        WorkerPulse.objects.update(last_alert=timezone.now() - timedelta(minutes=31))
        self.report()
        self.assertEqual(self.sender.call_count, 2)

    def test_reject_wrong_recipient_and_preserve_ability_to_retry_after_failure(self):
        Order.objects.create(alert="timing")
        with (
            patch.dict(os.environ, PB_ALERT_TO="other@example.invalid"),
            self.assertRaises(CommandError),
        ):
            self.report()
        self.sender.assert_not_called()
        self.sender.return_value = 0
        with self.assertRaises(CommandError):
            self.report()
        self.sender.return_value = 1
        self.report()
        self.assertEqual(self.sender.call_count, 2)

    def test_private_exception_resolution_never_sends_a_message_or_changes_order(self):
        ref = str(uuid.uuid4())
        msg = correspondence.queue("inbound", ref, {"ref": ref, "text": "PRIVATE MESSAGE"})
        msg.status = "review"
        msg.save()
        url = "/ops/messages/" + msg.key + "/"
        self.assertEqual(self.client.get("/ops/").status_code, 404)
        self.assertEqual(self.client.get("/ops/", **self.headers).status_code, 302)
        u = get_user_model().objects.create_user(username="operator", is_staff=True)
        self.client.force_login(u)
        result = self.client.get("/ops/", **self.headers)
        self.assertContains(result, ref)
        self.assertNotContains(result, "PRIVATE MESSAGE")

        def submit(data):
            return self.client.post(url, data, **self.headers).status_code

        valid = {"confirmed": "yes", "disposition": "verified_handled"}
        self.assertEqual(submit(valid), 403)
        u.is_superuser = True
        u.save()
        self.assertEqual(submit({"disposition": "verified_handled"}), 400)
        self.assertEqual(submit(valid), 302)
        self.assertEqual(submit(valid), 409)
        msg.refresh_from_db()
        self.assertEqual(msg.reviewed_by, u)
        self.assertIsNotNone(msg.reviewed_at)
        self.assertEqual(msg.status, "handled")
        self.assertFalse(Action.objects.exists())
        self.sender.assert_not_called()
        self.post.assert_not_called()

    def test_changed_body_is_never_retried_under_same_key(self):
        o = Order.objects.create(
            step="receipt", payment="captured", mail="accepted", verified=service.verified_key(OWNER)
        )
        write(o, {"driver": {"email": OWNER}})
        o.save()
        correspondence.enqueue_status(o)
        correspondence.run_one()
        self.post.assert_called_once()
        o.mail = "delivered"
        o.save()
        Correspondence.objects.update(next_check=timezone.now() - timedelta(seconds=1))
        correspondence.run_one()
        self.post.assert_called_once()
        self.assertEqual(Correspondence.objects.get().status, "review")

    def test_pending_mailing_backs_off_without_duplicate_alert_or_capture(self):
        from orders.worker import apply_result

        o = Order.objects.create(
            issuer=CITY,
            step="processing",
            mail="submitted",
            payment="authorized",
            expires=timezone.now() + timedelta(minutes=10),
        )
        write(o, {})
        action = Action.objects.create(
            order=o, kind="track", revision=o.revision, next_check=timezone.now()
        )
        for attempts, delay in [(1, 60), (12, 300), (37, 1800)]:
            action.attempts = attempts
            now = timezone.now()
            apply_result(o, {}, action, {"mail_id": "ltr_synthetic", "status": "submitted"})
            self.assertEqual(action.status, "ready")
            self.assertAlmostEqual((action.next_check - now).total_seconds(), delay, delta=2)
        self.assertEqual(o.events.filter(code="alert_awaiting_mail").count(), 1)
        self.assertFalse(o.actions.exclude(kind="track").exists())

    def test_inbound_reference_survives_an_outage(self):
        ref = str(uuid.uuid4())
        correspondence.queue("inbound", ref, {"ref": ref})
        correspondence.run_one()
        self.assertEqual(Correspondence.objects.get().remote, ref)

    @override_settings(MODE="live")
    def test_missing_old_and_wrong_workers_block_new_intake(self):
        with patch.dict(os.environ, PB_OWNER_RELEASE="a" * 64):
            self.assertFalse(monitor.ready_for_intake())
            monitor.pulse("b" * 64)
            self.assertEqual(monitor.worker_state(), "mismatch")
            monitor.pulse("a" * 64)
            self.assertTrue(monitor.ready_for_intake())
            o = Order.objects.create(alert="send_uncertain")
            self.assertFalse(monitor.ready_for_intake())
            o.alert = ""
            o.save()
            WorkerPulse.objects.update(seen=timezone.now() - timedelta(minutes=4))
            self.assertFalse(monitor.ready_for_intake())

    @override_settings(MODE="live", HOSTED=False)
    def test_released_products_and_forged_tier(self):
        with (
            patch.dict(
                policy.KIT["release"],
                active_for_sale=[CITY],
                active_services={CITY: ["P3000"]},
                open_findings={"all": []},
            ),
            patch("django.utils.timezone.now", return_value=MOMENT),
        ):
            self.assertEqual(policy.released_tiers(CITY), ("P3000",))
            with self.assertRaises(policy.Stop):
                policy.require_tier(CITY, "P2300")
            policy.require_tier(CITY, "P3000")
            home = self.client.get("/")
            self.assertNotContains(home, "$23")
            self.assertContains(home, "$30")
            with patch("orders.service.timing"):
                self.assertEqual(service.available(BASIC), ["P3000"])
            for selection in ([], ["P2300", "P2300"], ["P2500"], ["P3000", "unknown"]):
                with patch.dict(policy.KIT["release"], active_services={CITY: selection}):
                    self.assertFalse(policy.issuer_for_sale(CITY))

    def test_ladot_hold_is_on_mail_profile(self):
        self.assertFalse(policy.issuer_for_sale("ladot"))
        with override_settings(MODE="demo"):
            self.assertTrue(policy.issuer_for_sale("ladot"))


@override_settings(MODE="test")
class MailCredentialTests(TestCase):
    def test_reader_trial_stops_on_billing_refusal(self):
        import httpx

        from qa import reader_trial

        with (
            patch("qa.reader_trial.key", return_value="local"),
            patch("orders.reader.httpx.post", return_value=httpx.Response(402)) as post,
        ):
            report = reader_trial.run(True)
        post.assert_called_once()
        self.assertEqual(
            report["results"],
            [{"sample": "santa_monica", "refused": "reader_billing", "http_status": 402}],
        )

    def test_reader_harness_exercises_seven_fictional_files_only(self):
        from qa import reader_trial

        samples = []

        def post(url, **kwargs):
            from unittest.mock import Mock

            self.assertEqual(
                url,
                "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash-lite:generateContent",
            )
            self.assertFalse(kwargs["trust_env"])
            self.assertEqual(kwargs["json"]["generationConfig"]["maxOutputTokens"], 2048)
            parts = kwargs["json"]["contents"][0]["parts"]
            self.assertEqual(len(parts), 3)
            samples.append(parts[-1]["inlineData"]["data"])
            response = Mock()
            response.raise_for_status.return_value.json.return_value = {
                "candidates": [{"finishReason": "SAFETY"}]
            }
            return response

        with (
            patch("qa.reader_trial.key", return_value="local"),
            patch("orders.reader.httpx.post", side_effect=post),
        ):
            result = reader_trial.run(True)
            self.assertEqual(len(set(samples)), 7)
            self.assertEqual([r["refused"] for r in result["results"]], ["reader"] * 7)
            self.assertFalse(result["release_authority"])

    def test_separate_inbound_and_outbound_keys(self):
        route = "/emails/receiving/" + str(uuid.uuid4())
        with (
            patch.dict(
                os.environ, PB_RESEND_KEY="re_send", PB_RESEND_ENABLED="yes", PB_RESEND_READ_KEY=""
            ),
            patch("orders.correspondence.httpx.stream") as client,
        ):
            with self.assertRaises(ValueError):
                correspondence.provider(route)
            client.assert_not_called()
            os.environ["PB_RESEND_READ_KEY"] = "re_read"
            client.return_value.__enter__.return_value.iter_bytes.return_value = [b"{}"]
            correspondence.provider(route)
            self.assertEqual(client.call_args.kwargs["headers"]["Authorization"], "Bearer re_read")
            correspondence.provider("/emails", body={"text": "sample"}, key="fixed")
            self.assertEqual(client.call_args.kwargs["headers"]["Authorization"], "Bearer re_send")
            with self.assertRaises(ValueError):
                correspondence.provider("/domains")
