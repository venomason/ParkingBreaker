"""Audited single-order CCPA purge without deleting ledger or reservation rows."""

import uuid

from django.db import models, transaction
from django.utils import timezone

from .models import (
    Action,
    Approval,
    ArticulationRecord,
    Artifact,
    Challenge,
    Correspondence,
    Event,
    Order,
    PilotReservation,
    PurgeAudit,
)
from .vault import read

REDACTED_TEXT = "[redacted by CCPA purge]"
ACTIVE_ACTION_STATUSES = ("ready", "running", "unknown")


class PurgeRefused(RuntimeError):
    def __init__(self, reasons):
        self.reasons = list(reasons)
        super().__init__("Purge refused: " + ", ".join(self.reasons))


def clean_reason(value):
    if not isinstance(value, str):
        raise ValueError("A non-empty non-PII reason is required.")  # noqa: TRY004
    text = value.strip()
    if not text or len(text) > 200 or any(ord(ch) < 32 or ord(ch) == 127 for ch in text):
        raise ValueError("Reason must be a single line of 1 to 200 printable characters.")
    return text


def blockers(order, data=None):
    if data is None:
        data = read(order) if order.data else {}
    reasons = []
    if order.legal_hold:
        reasons.append("legal_hold")
    if isinstance(data, dict) and data.get("legal_hold"):
        reasons.append("legal_hold_record")
    if order.alert:
        reasons.append("active_alert")
    if Action.objects.filter(order=order, status__in=ACTIVE_ACTION_STATUSES).exists():
        reasons.append("active_or_unknown_action")
    if order.payment in ("authorizing", "needs_card", "authorized", "unknown"):
        reasons.append("unresolved_payment")
    if order.mail in ("pending", "submitted"):
        reasons.append("unresolved_mailing")
    if isinstance(data, dict) and data.get("dispute"):
        reasons.append("active_dispute")
    if Correspondence.objects.filter(order=order, status__in=("ready", "running")).exists():
        reasons.append("active_correspondence")
    return reasons


def summary(order):
    return {
        "order_id": str(order.pk),
        "artifacts": Artifact.objects.filter(order=order).count(),
        "correspondence": Correspondence.objects.filter(order=order).count(),
        "challenges": Challenge.objects.filter(order=order).count(),
        "events": Event.objects.filter(order=order).count(),
        "articulation_records": ArticulationRecord.objects.filter(order=order).count(),
        "approvals_preserved": Approval.objects.filter(order=order).count(),
        "pilot_reservations_preserved": PilotReservation.objects.filter(order=order).count(),
    }


def purge_order(order, *, reason, command):
    reason = clean_reason(reason)
    with transaction.atomic():
        o = Order.objects.select_for_update().get(pk=order.pk)
        data = read(o) if o.data else {}
        reasons = blockers(o, data)
        if reasons:
            raise PurgeRefused(reasons)
        counts = summary(o)
        o.files.all().delete()
        Challenge.objects.filter(order=o).delete()
        Correspondence.objects.filter(order=o).delete()
        Event.objects.filter(order=o).update(ref=None)
        # Controlled bypass of normal append-only guard; only this purge path may redact text.
        redacted = 0
        for rec in ArticulationRecord.objects.filter(order_id=o.pk):
            counts = (rec.check_json or {}).get("problem_counts", {})
            redacted += models.QuerySet(model=ArticulationRecord).filter(pk=rec.pk).update(
                original_text=REDACTED_TEXT,
                formalized_text=REDACTED_TEXT,
                approved_text=REDACTED_TEXT,
                check_json={"redacted": True, "problem_counts": counts},
            )
        o.data = b""
        o.verified = ""
        o.identity = ""
        o.access = uuid.uuid4()
        o.step = "expired"
        o.reason = ""
        o.alert = ""
        o.due = None
        o.updated = timezone.now()
        o.save(
            update_fields=[
                "data",
                "verified",
                "identity",
                "access",
                "step",
                "reason",
                "alert",
                "due",
                "updated",
            ]
        )
        audit = PurgeAudit.objects.create(order_id=o.pk, reason=reason, command=command)
        Event.objects.create(order=o, code="ccpa_purged", ref=f"purge:{audit.id}")
        counts["redacted_articulation_records"] = redacted
        counts["audit_id"] = str(audit.id)
        return counts
