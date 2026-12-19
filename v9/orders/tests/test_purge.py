"""Audited single-order CCPA purge guard and isolation tests."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.utils import timezone

from orders.ai_log import save_articulation_record
from orders.models import (
    Action,
    Approval,
    ArticulationRecord,
    Challenge,
    Correspondence,
    Event,
    Order,
    PilotReservation,
    PurgeAudit,
)
from orders.policy import DISCLOSURE_VERSION
from orders.purge import REDACTED_TEXT
from orders.vault import canonical, read, seal, store, write


class PurgeOrderTests(TestCase):
    def setUp(self):
        now = timezone.now()
        self.order = Order.objects.create(
            environment="test",
            revision=1,
            step="receipt",
            payment="captured",
            mail="delivered",
            issuer="santa_monica",
            tier="P3000",
            cents=3000,
            proof="p" * 64,
            verified="email-fingerprint",
            identity="citation-identity",
            closed=now,
        )
        write(
            self.order,
            {
                "driver": {
                    "name": "Alex Rivera",
                    "email": "sample@example.invalid",
                    "street": "123 Sample Street",
                },
                "facts": {"number": "SECRET-CITATION-123"},
                "statement": "My private statement text.",
            },
        )
        self.order.save()
        for role in (
            "ticket",
            "packet",
            "statement_original",
            "statement_formalized",
            "statement_check",
        ):
            store(self.order, role, b"private-bytes-" + role.encode(), "application/octet-stream")
        Approval.objects.create(
            order=self.order,
            revision=1,
            digest=self.order.proof,
            terms="2026-12-16.1",
            disclosure_acknowledged=True,
            disclosure_version=DISCLOSURE_VERSION,
            method="button",
        )
        self.record = save_articulation_record(
            order=self.order,
            revision=1,
            original_text="My private statement text.",
            formalized_text="I parked and paid.",
            approved_text="I parked and paid.",
            check_json={"excerpt": "My private statement text."},
        )
        PilotReservation.objects.create(
            order=self.order,
            revision=1,
            proof=self.order.proof,
            cents=900,
            day=timezone.localdate(),
            replacement=False,
            economics={"fee_cents": 3000},
        )
        Correspondence.objects.create(
            key="corr-private",
            environment="test",
            order=self.order,
            revision=1,
            kind="status",
            status="sent",
            payload=seal(canonical({"target": "sample@example.invalid"}), "corr-private"),
            next_check=now,
        )
        Challenge.objects.create(
            order=self.order,
            purpose="verify",
            target="sample@example.invalid",
            code="challenge-hash",
            expires=now + timedelta(minutes=10),
        )
        self.event = Event.objects.create(
            order=self.order, code="provider_notice", ref="sample@example.invalid"
        )
        self.other = Order.objects.create(
            environment="test",
            revision=1,
            step="receipt",
            payment="captured",
            mail="delivered",
            cents=2300,
            proof="q" * 64,
            verified="other-fingerprint",
            identity="other-identity",
        )
        write(self.other, {"driver": {"email": "other@example.invalid"}})
        self.other.save()
        store(self.other, "ticket", b"other-private-bytes", "application/octet-stream")
        Approval.objects.create(
            order=self.other,
            revision=1,
            digest=self.other.proof,
            terms="2026-12-16.1",
            disclosure_acknowledged=True,
            disclosure_version=DISCLOSURE_VERSION,
            method="button",
        )
        PilotReservation.objects.create(
            order=self.other,
            revision=1,
            proof=self.other.proof,
            cents=700,
            day=timezone.localdate(),
            replacement=False,
            economics={"fee_cents": 2300},
        )
        self.other_access = self.other.access

    def run_purge(self, *extra, reason="CCPA deletion request"):
        return call_command(
            "purge_order", str(self.order.pk), "--reason", reason, *extra, stdout=StringIO()
        )

    def test_active_unknown_action_and_legal_hold_are_refused(self):
        for status in ("ready", "running", "unknown"):
            with self.subTest(status=status):
                action = Action.objects.create(
                    order=self.order,
                    revision=self.order.revision,
                    kind="send",
                    status=status,
                    next_check=timezone.now(),
                )
                with self.assertRaises(CommandError):
                    self.run_purge("--execute")
                self.assertTrue(self.order.files.exists())
                self.assertTrue(bytes(self.order.data))
                action.delete()
        Order.objects.filter(pk=self.order.pk).update(legal_hold=True)
        with self.assertRaises(CommandError):
            self.run_purge("--execute")
        with self.assertRaises(CommandError):
            self.run_purge("--dry-run")
        Order.objects.filter(pk=self.order.pk).update(legal_hold=False)
        self.assertEqual(bytes(self.order.data), bytes(Order.objects.get(pk=self.order.pk).data))

    def test_dry_run_and_confirmation_flags(self):
        with self.assertRaises(CommandError):
            self.run_purge()
        with self.assertRaises(CommandError):
            self.run_purge("--dry-run", "--execute")
        output = StringIO()
        call_command(
            "purge_order",
            str(self.order.pk),
            "--reason",
            "CCPA deletion request",
            "--dry-run",
            stdout=output,
        )
        self.assertIn("dry_run", output.getvalue())
        self.order.refresh_from_db()
        self.assertFalse(self.order.step == "expired")
        self.assertTrue(self.order.files.exists())
        self.assertFalse(PurgeAudit.objects.exists())

    def test_execute_removes_customer_data_and_preserves_ledger_and_other_orders(self):
        old_access = self.order.access
        self.run_purge("--execute")
        self.order.refresh_from_db()
        self.assertFalse(self.order.files.exists())
        self.assertEqual(bytes(self.order.data), b"")
        self.assertEqual(self.order.verified, "")
        self.assertEqual(self.order.identity, "")
        self.assertEqual(self.order.step, "expired")
        self.assertNotEqual(self.order.access, old_access)
        self.assertEqual(
            (self.order.payment, self.order.mail, self.order.cents),
            ("captured", "delivered", 3000),
        )
        self.assertFalse(Correspondence.objects.filter(order=self.order).exists())
        self.assertFalse(Challenge.objects.filter(order=self.order).exists())
        self.event.refresh_from_db()
        self.assertIsNone(self.event.ref)
        purge_event = self.order.events.get(code="ccpa_purged")
        self.assertTrue(purge_event.ref.startswith("purge:"))
        self.assertTrue(Approval.objects.filter(order=self.order).exists())
        reservation = PilotReservation.objects.get(order=self.order)
        self.assertEqual(reservation.cents, 900)
        self.record.refresh_from_db()
        self.assertEqual(self.record.original_text, REDACTED_TEXT)
        self.assertEqual(self.record.formalized_text, REDACTED_TEXT)
        self.assertEqual(self.record.approved_text, REDACTED_TEXT)
        self.assertEqual(self.record.check_json, {"redacted": True, "problem_counts": {}})
        audit = PurgeAudit.objects.get(order_id=self.order.pk)
        self.assertEqual(audit.reason, "CCPA deletion request")
        self.assertIn("purge_order", audit.command)
        self.assertNotIn("sample@example.invalid", audit.reason + audit.command)
        self.assertTrue(Order.objects.filter(pk=self.order.pk).exists())
        with self.assertRaises(ProtectedError):
            self.order.delete()
        # Unrelated order and its ledger remain untouched.
        other = Order.objects.get(pk=self.other.pk)
        self.assertEqual(other.access, self.other_access)
        self.assertTrue(other.files.exists())
        self.assertEqual(read(other)["driver"]["email"], "other@example.invalid")
        self.assertTrue(PilotReservation.objects.filter(order=other, cents=700).exists())
        self.assertFalse(PurgeAudit.objects.filter(order_id=other.pk).exists())
        # No plaintext statement/PII remains on the purged order's immutable record.
        self.assertFalse(
            ArticulationRecord.objects.filter(order=self.order)
            .filter(original_text__contains="private statement")
            .exists()
        )
