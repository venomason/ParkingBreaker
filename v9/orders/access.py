import ipaddress
import os
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.http import Http404
from django.utils import timezone

from .models import Challenge, Limit, Order
from .service import event, send_code
from .vault import fingerprint


def grant(request, o):
    request.session.cycle_key()
    request.session["access:" + str(o.pk)] = str(o.access)
    request.session["latest"] = str(o.pk)


def allowed(request, pk, lock=False):
    qs = Order.objects.select_for_update() if lock else Order.objects
    o = qs.filter(pk=pk, environment=settings.MODE).exclude(step="expired").first()
    if o is None or not secrets.compare_digest(
        request.session.get("access:" + str(pk), ""), str(o.access)
    ):
        raise Http404
    return o


def client_address(request):
    """Resolve the real client IP only from an explicitly trusted local TLS proxy."""
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    if os.environ.get("PB_TRUST_TLS_PROXY") == "yes" and remote in ("127.0.0.1", "::1"):
        forwarded = (request.META.get("HTTP_X_FORWARDED_FOR") or "").strip()
        if forwarded and "," not in forwarded:
            try:
                return str(ipaddress.ip_address(forwarded))
            except ValueError:
                pass
    return remote


def _limit(name, default):
    raw = os.environ.get(name, "").strip()
    try:
        value = int(raw)
    except ValueError:
        return default
    return value if 1 <= value <= 1_000_000 else default


def throttle(request, bucket, max_count=30, seconds=600, target=""):
    now = timezone.now()
    key = fingerprint(bucket + "|" + (target or client_address(request)))
    with transaction.atomic():
        lim, _ = Limit.objects.select_for_update().get_or_create(
            key=key, defaults={"expires": now + timedelta(seconds=seconds)}
        )
        if now >= lim.expires:
            lim.hits = 0
            lim.expires = now + timedelta(seconds=seconds)
        if lim.hits >= max_count:
            return False
        lim.hits += 1
        lim.save()
    return True


def throttle_session(request, bucket, max_count=30, seconds=600):
    if not request.session.session_key:
        request.session.save()
    return throttle(request, bucket, max_count, seconds, "session:" + request.session.session_key)


def upload_allowed(request):
    return throttle(request, "upload-ip", _limit("PB_UPLOAD_IP_MAX", 8), 600) and throttle_session(
        request, "upload-session", _limit("PB_UPLOAD_SESSION_MAX", 4), 600
    )


def read_allowed(request):
    return (
        throttle(request, "read-ip", _limit("PB_READ_IP_MAX", 4), 600)
        and throttle_session(request, "read-session", _limit("PB_READ_SESSION_MAX", 2), 600)
        and throttle(request, "ocr-global-hour", _limit("PB_OCR_GLOBAL_HOURLY", 60), 3600, "global")
        and throttle(request, "ocr-global-day", _limit("PB_OCR_GLOBAL_DAILY", 300), 86400, "global")
    )


def _ocr_global_key(bucket):
    return fingerprint(bucket + "|global")


def cleanup_budget_available():
    """Ticket OCR priority: optional cleanup is shed once daily usage reaches 80%.

    Optional wording cleanup shares the global DeepSeek hourly/daily buckets with
    ticket reading. Cleanup only runs while daily usage is below 80% of the daily
    cap and the hourly/daily buckets still have room, so paid ticket reads keep
    working when the budget tightens.
    """
    if settings.MODE == "demo":
        return False
    now = timezone.now()
    hourly_cap = _limit("PB_OCR_GLOBAL_HOURLY", 60)
    daily_cap = _limit("PB_OCR_GLOBAL_DAILY", 300)
    for bucket, cap, ceiling in (
        ("ocr-global-hour", hourly_cap, hourly_cap),
        ("ocr-global-day", daily_cap, max(1, int(daily_cap * 0.8))),
    ):
        row = Limit.objects.filter(key=_ocr_global_key(bucket)).first()
        hits = row.hits if row and row.expires > now else 0
        if hits >= min(cap, ceiling):
            return False
    return True


def consume_cleanup_quota():
    """Increment the shared global DeepSeek buckets for one optional cleanup call."""
    now = timezone.now()
    for bucket, cap, seconds in (
        ("ocr-global-hour", _limit("PB_OCR_GLOBAL_HOURLY", 60), 3600),
        ("ocr-global-day", _limit("PB_OCR_GLOBAL_DAILY", 300), 86400),
    ):
        key = _ocr_global_key(bucket)
        with transaction.atomic():
            lim, _ = Limit.objects.select_for_update().get_or_create(
                key=key, defaults={"expires": now + timedelta(seconds=seconds)}
            )
            if now >= lim.expires:
                lim.hits = 0
                lim.expires = now + timedelta(seconds=seconds)
            lim.hits += 1
            lim.save()


def cleanup_request_allowed(request):
    """Per-IP and per-session limits for explicit cleanup requests."""
    return throttle(request, "cleanup-ip", 6, 3600) and throttle_session(
        request, "cleanup-session", 4, 3600
    )


def challenge(request, o, email, purpose):
    if (
        settings.MODE == "test"
        and settings.HOSTED
        and email.casefold()
        not in {
            value.strip().casefold()
            for value in os.getenv("PB_TEST_RECIPIENTS", "").split(",")
            if value.strip()
        }
    ):
        return False
    if settings.MODE != "demo" and not throttle(request, "email", 6, 600, email.casefold()):
        return False
    c, code = send_code(o, email, purpose)
    if purpose == "verify":
        request.session.pop("email_failed:" + str(o.pk), None)
    request.session["verify:" + str(o.pk) if purpose == "verify" else purpose] = str(c.id)
    if settings.MODE == "demo":
        if purpose == "verify":
            request.session["sample_code:" + str(o.pk)] = code
        return True

    def deliver():
        try:
            delivered = send_mail(
                "Your Parking Breaker LA code",
                f"Order {o.pk}. Your one-time code is {code}. It expires in ten minutes. Do not share this code. If you didn't request it, ignore this message.",
                settings.DEFAULT_FROM_EMAIL,
                [email],
            )
            if delivered != 1:
                raise OSError("Message was not accepted")
        except (OSError, ValueError):
            if Challenge.objects.filter(pk=c.pk, consumed=False).update(consumed=True):
                event(o, "access_email_failed")
                if purpose == "verify":
                    request.session["email_failed:" + str(o.pk)] = True

    transaction.on_commit(deliver)
    return True
