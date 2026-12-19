from datetime import timedelta

from django.conf import settings
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from orders.correspondence import enqueue_status
from orders.models import (
    ArticulationRecord,
    Challenge,
    Correspondence,
    Limit,
    Order,
)
from django.db import models as django_models

from orders.purge import REDACTED_TEXT
from orders.policy import KIT
from orders.service import event
from orders.status import dispatch_state

# Statement articulation evidence survives private-content cleanup.
# AiCall, ArticulationRecord and Approval rows are never deleted by sweep.
PRESERVED_ARTIFACT_ROLES = frozenset({"statement_original", "statement_formalized", "statement_check"})


class Command(BaseCommand):
    help = "Escalate pending mail and purge expired private content"

    @transaction.atomic
    def handle(self, **options):
        now = timezone.now()
        Correspondence.objects.filter(
            environment=settings.MODE,
            created__lt=now - timedelta(days=30),
            status__in=["handled", "sent", "delivered"],
            order__isnull=True,
        ).delete()
        Limit.objects.filter(expires__lt=now).delete()
        Challenge.objects.filter(expires__lt=now).delete()
        Session.objects.filter(expire_date__lt=now).delete()
        qs = (
            Order.objects.select_for_update(skip_locked=True)
            .filter(environment=settings.MODE)
            .exclude(step="expired")
        )
        for o in qs.iterator(chunk_size=100):
            if o.mail in ("submitted", "pending") and not o.alert:
                start = o.actions.filter(kind="send").order_by("-created").first()
                if (
                    start
                    and start.created
                    <= now
                    - timedelta(hours=KIT["commit_gate"]["missing_send_confirmation_escalate_hours"])
                ) or (o.due and o.due < now + timedelta(days=8)):
                    o.alert = "confirm_send"
                    o.save()
                    event(o, "alert_confirm_send")
            if not o.alert and dispatch_state(o, now) == "overdue":
                o.alert = "dispatch_overdue"
                o.save(update_fields=["alert"])
                event(o, "alert_dispatch_overdue")
            enqueue_status(o)
            if o.alert or o.actions.filter(status__in=["running", "unknown", "ready"]).exists():
                continue
            idle = o.payment == "none" and o.mail == "none" and o.updated < now - timedelta(hours=24)
            if idle or (o.closed and o.closed < now - timedelta(days=30)):
                if Correspondence.objects.filter(
                    order=o, status__in=["ready", "running", "review"]
                ).exists():
                    continue
                Correspondence.objects.filter(order=o).delete()
                o.files.exclude(role__in=PRESERVED_ARTIFACT_ROLES).delete()
                o.challenge_set.all().delete()
                o.data = b""
                o.verified = ""
                o.identity = ""
                o.step = "expired"
                o.save()
                # PII parity with purge_order: redact statement plaintext while
                # keeping non-PII hashes, mode, timestamps and problem-code counts.
                for rec in ArticulationRecord.objects.filter(order=o):
                    counts = (rec.check_json or {}).get("problem_counts", {})
                    django_models.QuerySet(model=ArticulationRecord).filter(pk=rec.pk).update(
                        original_text=REDACTED_TEXT,
                        formalized_text=REDACTED_TEXT,
                        approved_text=REDACTED_TEXT,
                        check_json={"redacted": True, "problem_counts": counts},
                    )
                event(o, "private_content_removed")
