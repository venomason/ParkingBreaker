"""Read-only v9 triage rehearsal. Returns templates and escalation reasons, never executes effects."""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta


@dataclass(frozen=True)
class Decision:
    kind: str
    priority: str
    guidance: str


def triage(order, now, *, unknown_action=False, submitted_at=None):
    pay, mail = order.payment, order.mail
    urgent = "Check the agency’s instructions promptly if time is short. Do not submit a duplicate."
    if unknown_action or pay == "unknown" or mail == "pending" or order.alert.endswith("_uncertain"):
        return Decision("reconcile", "urgent", "The status is unconfirmed. " + urgent)
    if order.alert in {
        "dispatch_overdue",
        "integrity",
        "unexpected_capture",
        "payment_reconcile",
        "collection_shortfall",
        "refund_pending",
        "return_payment",
        "mail_reconcile",
    }:
        return Decision(
            "review_account", "urgent", "The order needs a payment or mailing check. " + urgent
        )
    if mail == "returned":
        return Decision(
            "returned",
            "urgent",
            "A return was reported. Check the delivery address in your private order. A replacement needs a fresh approval. "
            + urgent,
        )
    if pay == "authorized" and (not order.expires or order.expires <= now + timedelta(hours=24)):
        return Decision("hold_expiry", "urgent", "Your temporary hold needs a status check. " + urgent)
    if mail == "submitted":
        if (
            order.alert
            or not submitted_at
            or submitted_at <= now - timedelta(hours=2)
            or not order.due
            or order.due < now + timedelta(days=8)
        ):
            return Decision(
                "missing_confirmation",
                "urgent",
                "The mailing service has not confirmed acceptance. " + urgent,
            )
        return Decision(
            "awaiting_acceptance",
            "watch",
            "Submitted to the mail provider. Acceptance is still pending. Do not place another order.",
        )
    if order.alert:
        return Decision(
            "open_alert", "urgent", "The order needs a check before we can confirm its status. " + urgent
        )
    if pay == "captured" and mail == "none":
        return Decision("payment_without_mail", "urgent", "The charge needs a mailing check. " + urgent)
    if pay == "refunded":
        return Decision(
            "refund_confirmed",
            "routine",
            "Your service fee was refunded. Your bank may take time to display it. Review any outstanding agency deadlines.",
        )
    if pay == "canceled" and mail == "none":
        return Decision(
            "hold_released",
            "routine",
            "Your card hold was released. Nothing was mailed. Your bank may take time to remove the hold.",
        )
    if mail == "delivered":
        return Decision(
            "delivery_reported",
            "routine",
            "The carrier reported delivery. The agency decides your request. Keep the approved copy.",
        )
    if mail == "accepted":
        return Decision(
            "accepted",
            "routine",
            "Your mailing was accepted. This does not confirm the agency reviewed it. Check your private order for updates.",
        )
    if order.step in {"refused", "hold"} and pay == "none" and mail == "none":
        return Decision(
            "no_order",
            "routine",
            "No charge or mailing was made. Check the instructions on your ticket or contact the agency promptly.",
        )
    if pay == "authorized":
        return Decision(
            "temporary_hold",
            "watch",
            "The card authorization is a temporary hold. The mailing has not been confirmed. Do not start another order.",
        )
    return Decision("no_message", "silent", "")


def report():
    import json
    import os
    import sys
    from pathlib import Path

    if (
        os.environ.get("PB_MODE", "demo") != "demo"
        or os.environ.get("PB_HOSTED")
        or (Path.home() / "Vault/Ops/STOP").exists()
    ):
        raise SystemExit("Local demo only")
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    os.environ["DJANGO_SETTINGS_MODULE"] = "pb.settings"
    import django

    django.setup()
    from django.conf import settings
    from django.db.models import Exists, OuterRef, Subquery
    from django.utils import timezone

    from orders.models import Action, Order

    assert settings.MODE == "demo"
    events = Action.objects.filter(order=OuterRef("pk"))
    rows = (
        Order.objects.filter(environment="demo")
        .exclude(step="expired")
        .only("payment", "mail", "alert", "due", "step", "expires")
        .annotate(
            unresolved=Exists(events.filter(status="unknown")),
            sent_at=Subquery(events.filter(kind="send").order_by("-created").values("created")[:1]),
        )
    )
    now = timezone.now()
    counts = Counter()
    for row in rows.iterator():
        advice = triage(row, now, unknown_action=row.unresolved, submitted_at=row.sent_at)
        counts[advice.priority + "." + advice.kind] += 1
    print(
        json.dumps(
            {
                "scope": "local synthetic records only",
                "reviewed": sum(counts.values()),
                "categories": dict(counts),
                "messages_sent": 0,
                "effects": 0,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    report()
