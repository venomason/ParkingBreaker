from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest import TestCase

from launch.support import triage


class Examples(TestCase):
    now = datetime(2026, 12, 15, 12, tzinfo=UTC)

    def run_case(self, **fields):
        order = {
            "payment": "none",
            "mail": "none",
            "step": "processing",
            "alert": "",
            "expires": self.now + timedelta(days=4),
            "due": self.now + timedelta(days=10),
        }
        args = {k: fields.pop(k) for k in ("unknown_action", "submitted_at") if k in fields}
        return triage(SimpleNamespace(**{**order, **fields}), self.now, **args)

    def test_uncertainty_wins(self):
        for case in (
            {"payment": "unknown"},
            {"mail": "pending"},
            {"unknown_action": True, "mail": "delivered"},
            {"mail": "returned", "alert": "refund_uncertain"},
        ):
            self.assertEqual(self.run_case(**case).kind, "reconcile")

    def test_timers(self):
        self.assertEqual(
            self.run_case(payment="authorized", expires=self.now + timedelta(hours=24)).kind,
            "hold_expiry",
        )
        self.assertEqual(self.run_case(alert="dispatch_overdue").priority, "urgent")
        self.assertEqual(
            self.run_case(mail="submitted", submitted_at=self.now - timedelta(minutes=119)).priority,
            "watch",
        )
        for t in (None, self.now - timedelta(hours=2)):
            self.assertEqual(self.run_case(mail="submitted", submitted_at=t).priority, "urgent")
        self.assertEqual(
            self.run_case(
                mail="submitted", submitted_at=self.now, due=self.now + timedelta(days=4)
            ).priority,
            "urgent",
        )
        self.assertEqual(self.run_case(mail="submitted", submitted_at=self.now).priority, "watch")

    def test_receipt(self):
        for case, kind in [
            ({"mail": "returned"}, "returned"),
            ({"mail": "accepted"}, "accepted"),
            ({"mail": "delivered"}, "delivery_reported"),
            ({"payment": "canceled"}, "hold_released"),
            ({"payment": "refunded"}, "refund_confirmed"),
            ({"payment": "captured"}, "payment_without_mail"),
            ({"alert": "new"}, "open_alert"),
            ({"step": "refused"}, "no_order"),
            ({"step": "details"}, "no_message"),
        ]:
            self.assertEqual(self.run_case(**case).kind, kind)
