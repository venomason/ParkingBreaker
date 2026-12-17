import json
import sys
from collections import Counter
from datetime import timedelta

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from orders.models import Action, Correspondence, Order
from orders.billing.refill import status_snapshot
from orders.monitor import alert_owner, reader_paused, stalled_work, worker_state
from orders.status import dispatch_state

STEPS = frozenset(
    (
        "upload",
        "uploaded",
        "expired",
        "reading",
        "facts",
        "details",
        "verify",
        "preview",
        "payment",
        "processing",
        "receipt",
        "refused",
        "hold",
    )
)
PAYMENTS = frozenset(
    (
        "none",
        "authorizing",
        "needs_card",
        "authorized",
        "captured",
        "canceled",
        "refunded",
        "unknown",
        "capture_pending",
    )
)
MAIL = frozenset(("none", "submitted", "accepted", "delivered", "returned", "pending"))
ALERTS = frozenset(
    (
        "dispatch_overdue",
        "capacity",
        "issuer",
        "dual",
        "unreadable",
        "stage",
        "notice",
        "conflict",
        "timing",
        "service",
        "reader",
        "source",
        "duplicate",
        "demo",
        "payment",
        "awaiting_mail",
        "confirm_send",
        "mail_reconcile",
        "missing_delivery",
        "returned",
        "return_payment",
        "payment_reconcile",
        "unexpected_capture",
        "collection_shortfall",
        "refund_pending",
        "expiry",
        "integrity",
        "send_uncertain",
        "capture_uncertain",
        "refund_uncertain",
        "cancel_uncertain",
        "authorize_uncertain",
        "lookup_authorize_uncertain",
        "lookup_send_uncertain",
        "track_uncertain",
        "verify_uncertain",
    )
)
ACTION_STATUSES = frozenset(("ready", "running", "done", "failed", "canceled", "unknown", "reconciled"))
PAST_NEXT = frozenset(("ready", "running", "unknown"))

ORDER_FIELDS = ("step", "payment", "mail", "alert", "due", "closed")
ACTION_FIELDS = ("status", "next_check")


def _bucket(code, allowlist):
    return code if code in allowlist else "other"


def _fixed_counts(counter, keys):
    ordered = sorted(keys)
    return {k: int(counter.get(k, 0)) for k in ordered}


class Command(BaseCommand):
    help = "Print aggregate queue counts as compact JSON (no record payloads)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--notify-owner",
            action="store_true",
            help="Send a minimal alert to the configured operator when attention is required.",
        )
        parser.add_argument(
            "--fail-on-alert",
            action="store_true",
            help="Exit with status 1 for open alerts, delayed dispatch or stalled correspondence.",
        )

    def handle(self, *args, **options):
        mode = settings.MODE
        now = timezone.now()
        horizon = now + timedelta(hours=24)

        step_c = Counter()
        payment_c = Counter()
        mail_c = Counter()
        alert_c = Counter()
        due_overdue = 0
        due_next_24h = 0
        unresolved_alerts = 0

        for row in Order.objects.filter(environment=mode).values(*ORDER_FIELDS).iterator():
            step_c[_bucket(row["step"], STEPS)] += 1
            payment_c[_bucket(row["payment"], PAYMENTS)] += 1
            mail_c[_bucket(row["mail"], MAIL)] += 1
            alert_val = row["alert"] or ""
            if alert_val:
                alert_c[_bucket(alert_val, ALERTS)] += 1
                if row["closed"] is None:
                    unresolved_alerts += 1
            if row["closed"] is None and row["due"] is not None:
                if row["due"] < now:
                    due_overdue += 1
                elif row["due"] <= horizon:
                    due_next_24h += 1

        action_status_c = Counter()
        past_c = Counter({k: 0 for k in sorted(PAST_NEXT)})

        for row in Action.objects.filter(order__environment=mode).values(*ACTION_FIELDS).iterator():
            status = row["status"]
            action_status_c[_bucket(status, ACTION_STATUSES)] += 1
            if row["next_check"] < now:
                b = _bucket(status, PAST_NEXT)
                if b in PAST_NEXT:
                    past_c[b] += 1

        messages = Correspondence.objects.filter(environment=mode)
        manual = messages.filter(status="review").count()
        stalled = messages.filter(
            status__in=["running", "ready"], next_check__lt=now - timedelta(minutes=5)
        ).count()
        dispatch = Counter(
            dispatch_state(o, now)
            for o in Order.objects.filter(
                environment=mode, step__in=["processing", "hold"], closed__isnull=True
            )
        )
        health = worker_state()
        paused = reader_paused()
        late = stalled_work()
        pending_unknown = action_status_c["unknown"]
        payload = {
            "billing_refill": status_snapshot().get("billing_refill", {}),
            "worker": health,
            "reader_billing_paused": paused,
            "stalled_actions": late,
            "dispatch": {key: dispatch[key] for key in ("on_time", "past_target", "overdue")},
            "correspondence": {"review": manual, "overdue": stalled},
            "action_status": _fixed_counts(action_status_c, ACTION_STATUSES | {"other"}),
            "alert": _fixed_counts(alert_c, ALERTS | {"other"}),
            "due": {"next_24h": due_next_24h, "overdue": due_overdue},
            "mail": _fixed_counts(mail_c, MAIL | {"other"}),
            "past_next_check": dict(past_c),
            "payment": _fixed_counts(payment_c, PAYMENTS | {"other"}),
            "step": _fixed_counts(step_c, STEPS | {"other"}),
        }

        self.stdout.write(json.dumps(payload, sort_keys=True, separators=(",", ":")))

        billing_alert = any(
            row.get("security_latched")
            or row.get("circuit_open")
            or row.get("queued_shortfall_cents")
            for row in payload["billing_refill"].values()
        )
        if (
            unresolved_alerts
            or pending_unknown
            or late
            or paused
            or manual
            or stalled
            or dispatch["overdue"]
            or dispatch["past_target"]
            or billing_alert
            or health in ("missing", "mismatch")
        ):
            if options["notify_owner"]:
                alert_owner()
            if options["fail_on_alert"] or options["notify_owner"]:
                sys.exit(1)
