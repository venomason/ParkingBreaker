"""Only synthetic identities, signed fixture events and a fake email transport."""

import base64
import hmac
import json
import os
import time
import uuid
from datetime import timedelta
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from orders import correspondence as mail
from orders.models import Correspondence, Order
from orders.service import verified_key
from orders.vault import read, write

DRIVER = "sample@example.invalid"
SUPPORT = "help@example.invalid"


@override_settings(
    MODE="test",
    HOSTED=True,
    SUPPORT=SUPPORT,
    ALLOWED_HOSTS=["testserver"],
    DEFAULT_FROM_EMAIL="orders@example.invalid",
)
class Messages(TestCase):
    def setUp(self):
        self.key = os.urandom(24)
        self.enterContext(
            patch.dict(
                os.environ,
                PB_RESEND_ENABLED="yes",
                PB_TEST_RECIPIENTS=DRIVER,
                PB_RESEND_WEBHOOK="whsec_" + base64.b64encode(self.key).decode(),
            )
        )
        self.o = Order.objects.create(
            step="receipt",
            mail="accepted",
            payment="captured",
            verified=verified_key(DRIVER),
            tier="P3000",
        )
        write(self.o, {"driver": {"email": DRIVER, "statement": "PRIVATE TEXT"}})
        self.o.save()
        self.remote = str(uuid.uuid4())
        self.api = self.enterContext(patch.object(mail, "provider", return_value={"id": self.remote}))

    def callback(self, kind, *, age=0, tamper=False):
        stamp = str(int(time.time()) - age)
        raw = json.dumps({"type": kind, "data": {"email_id": self.remote, "to": [SUPPORT]}}).encode()
        mac = hmac.digest(self.key, b"fixture." + stamp.encode() + b"." + raw, "sha256")
        return self.client.post(
            "/events/resend/",
            raw + (b" " if tamper else b""),
            content_type="application/json",
            HTTP_SVIX_ID="fixture",
            HTTP_SVIX_TIMESTAMP=stamp,
            HTTP_SVIX_SIGNATURE="v1," + base64.b64encode(mac).decode(),
        ).status_code

    def test_signed_tracking_and_receipt_are_idempotent(self):
        for _ in range(2):
            mail.enqueue_scans(
                self.o,
                read(self.o),
                {"mail_id": "test", "scans": [{"id": "scan1", "name": "In Transit"}]},
            )
            mail.enqueue_status(self.o)
        self.assertEqual(Correspondence.objects.count(), 2)
        for _ in range(2):
            self.assertTrue(mail.run_one())
            post = self.api.call_args.kwargs
            self.assertEqual(post["body"]["to"], [DRIVER])
            self.assertNotIn("PRIVATE TEXT", str(post))
            self.assertNotIn(DRIVER, post["key"])
        self.assertFalse(mail.run_one())
        self.assertEqual(self.callback("email.delivered", age=700), 400)
        self.assertEqual(self.callback("email.delivered", tamper=True), 400)
        self.assertEqual(self.callback("email.delivered"), 204)
        self.assertEqual(self.callback("email.bounced"), 204)
        self.assertEqual(self.callback("email.delivered"), 204)
        self.assertEqual(Correspondence.objects.filter(status="review").count(), 2)
        stdout = StringIO()
        with self.assertRaises(SystemExit):
            call_command("queue_report", "--fail-on-alert", stdout=stdout)
        self.assertNotIn(DRIVER, stdout.getvalue())
        self.assertEqual(json.loads(stdout.getvalue())["correspondence"]["review"], 2)

    def test_suppress_stale_receipt_and_report_refund(self):
        mail.enqueue_status(self.o)
        self.o.payment = "refunded"
        self.o.save()
        mail.enqueue_status(self.o)
        self.assertTrue(mail.run_one())
        self.api.assert_not_called()
        self.assertTrue(mail.run_one())
        self.assertIn("Refund confirmed", self.api.call_args.kwargs["body"]["subject"])

    def test_new_revision_or_unverified_target_cannot_receive_an_old_notice(self):
        mail.enqueue_status(self.o)
        self.o.revision += 1
        self.o.save()
        mail.run_one()
        self.api.assert_not_called()
        self.o.verified = verified_key("another@example.invalid")
        self.o.save()
        mail.enqueue_status(self.o)
        mail.run_one()
        self.api.assert_not_called()

    def message(self, **kwargs):
        return {
            "id": self.remote,
            "to": [SUPPORT],
            "from": DRIVER,
            "subject": str(self.o.pk),
            "text": "Where is my mailing?",
            **kwargs,
        }

    def test_signed_inbound_replay_and_safe_reply(self):
        for _ in range(2):
            self.assertEqual(self.callback("email.received"), 204)
        self.assertEqual(Correspondence.objects.count(), 1)
        self.api.return_value = self.message()
        self.assertTrue(mail.run_one())
        self.api.assert_called_once_with("/emails/receiving/" + self.remote)
        self.assertTrue(mail.run_one())
        self.assertIn("Accepted for mailing", self.api.call_args.kwargs["body"]["text"])
        self.assertFalse(mail.run_one())

    def test_high_risk_unknown_and_automated_messages_escalate(self):
        for change in (
            {"text": "Refund my money immediately"},
            {"text": "What is my deadline?"},
            {"headers": {"Auto-Submitted": "auto-replied"}},
            {"from": "stranger@example.invalid"},
            {"attachments": ["x"]},
            {"reply_to": ["attacker@example.invalid"]},
            {"subject": "missing"},
        ):
            self.assertEqual(mail.inbound(self.remote, self.message(**change)), "review")
        self.assertFalse(Correspondence.objects.exists())

    def test_retry_same_key_then_stop(self):
        mail.enqueue_status(self.o)
        self.api.side_effect = TimeoutError
        for _ in range(6):
            self.assertTrue(mail.run_one())
            Correspondence.objects.update(next_check=timezone.now() - timedelta(minutes=1))
        self.assertFalse(mail.run_one())
        self.assertEqual(Correspondence.objects.get().status, "review")
        self.assertEqual(len({call.kwargs["key"] for call in self.api.call_args_list}), 1)

    def test_alert_and_return_ask_for_prompt_action(self):
        self.o.alert = "confirm_send"
        self.o.save()
        mail.enqueue_status(self.o)
        mail.run_one()
        self.assertIn("contact the issuing agency", self.api.call_args.kwargs["body"]["text"])
        self.o.mail = "returned"
        self.o.save()
        mail.enqueue_status(self.o)
        mail.run_one()
        self.assertIn("returned", self.api.call_args.kwargs["body"]["subject"])

    def test_standard_has_no_certified_notifications(self):
        self.o.tier = "P2300"
        mail.enqueue_scans(
            self.o, read(self.o), {"mail_id": "test", "scans": [{"id": "scan1", "name": "In Transit"}]}
        )
        self.assertFalse(Correspondence.objects.exists())
