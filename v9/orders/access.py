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


def throttle(request, bucket, max_count=30, seconds=600, target=""):
    now = timezone.now()
    key = fingerprint(bucket + "|" + (target or request.META.get("REMOTE_ADDR", "")))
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
