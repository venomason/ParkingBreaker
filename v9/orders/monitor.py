"""Heartbeat shared between the web process, fulfillment worker and independent monitor."""

import os
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.core.management.base import CommandError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from .models import Action, Limit, Order, WorkerPulse

MAX_SILENCE = timedelta(minutes=3)
REMIND = timedelta(minutes=30)


def pause_reader():
    # Shared across web and worker processes, with natural expiry via sweep.
    Limit.objects.update_or_create(
        key=f"ocr-billing:{settings.MODE}", defaults={"expires": timezone.now() + timedelta(minutes=30)}
    )


def reader_paused():
    return (
        settings.MODE != "demo"
        and Limit.objects.filter(key=f"ocr-billing:{settings.MODE}", expires__gt=timezone.now()).exists()
    )


def pulse(revision):
    WorkerPulse.objects.update_or_create(
        environment=settings.MODE, defaults={"candidate": revision, "seen": timezone.now()}
    )


def worker_state():
    if settings.MODE != "live":
        return "simulation"
    row = WorkerPulse.objects.filter(environment=settings.MODE).first()
    if not row or not timedelta(0) <= timezone.now() - row.seen <= MAX_SILENCE:
        return "missing"
    if not row.candidate or row.candidate != os.environ.get("PB_OWNER_RELEASE"):
        return "mismatch"
    return "healthy"


def stalled_work():
    return Action.objects.filter(
        order__environment=settings.MODE,
        status__in=["running", "ready"],
        next_check__lt=timezone.now() - timedelta(minutes=5),
    ).count()


def ready_for_intake():
    if settings.MODE != "live":
        return True
    return (
        worker_state() == "healthy"
        and not stalled_work()
        and not Order.objects.filter(environment=settings.MODE, closed__isnull=True)
        .exclude(alert="")
        .exists()
        and not Action.objects.filter(order__environment=settings.MODE, status="unknown").exists()
    )


def alert_owner():
    """Only for a separately scheduled queue_report --notify-owner. Never include case data."""
    from .correspondence import allow
    from .policy import live_guard

    to = os.getenv("PB_ALERT_TO", "")
    try:
        validate_email(to)
    except ValidationError:
        raise CommandError("Invalid alert destination") from None
    if (
        not settings.HOSTED
        or not allow(to)
        or to.casefold() in (settings.DEFAULT_FROM_EMAIL.casefold(), settings.SUPPORT.casefold())
    ):
        raise CommandError("Owner alert destination unavailable")
    live_guard()
    now = timezone.now()
    with transaction.atomic():
        row, _ = WorkerPulse.objects.select_for_update().get_or_create(
            environment=settings.MODE, defaults={"seen": now - MAX_SILENCE * 2, "candidate": ""}
        )
        if row.last_alert and now - row.last_alert < REMIND:
            return
        row.last_alert = now
        row.save(update_fields=["last_alert"])
    try:
        sent = send_mail(
            "Parking Breaker · Operations review required",
            "Check the private operations queue and worker status now. Resolve deadline risks first. Do not repeat an uncertain submission.",
            settings.DEFAULT_FROM_EMAIL,
            [to],
        )
        if sent != 1:
            raise OSError
    except Exception:  # noqa: BLE001 - suppress SMTP details, let the external monitor report the failure
        WorkerPulse.objects.filter(environment=settings.MODE, last_alert=now).update(last_alert=None)
        raise CommandError("Owner notification failed. Use the independent monitor.") from None
