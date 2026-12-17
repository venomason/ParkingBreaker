"""Private, replay-safe email delivery. No permissions to pay, file or send a letter."""

import base64
import hashlib
import hmac
import json
import os
import re
import time
import uuid
from datetime import timedelta
from email.utils import parseaddr

import httpx
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.utils import timezone

from .models import Correspondence, Order
from .policy import digest
from .service import verified_key
from .status import customer_status
from .support_intent import classify
from .vault import canonical, read, seal, unseal

TRACKING = {
    "Mailed",
    "In Transit",
    "In Local Area",
    "Processed for Delivery",
    "Pickup Available",
    "Delivered",
    "Re-Routed",
    "Returned to Sender",
    "Issue",
}
REVIEW = {"email.bounced", "email.complained", "email.failed", "email.suppressed"}
REF = re.compile(r"\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b", re.IGNORECASE)


def queue(kind, reference, body, order=None):
    key = digest(canonical([settings.MODE, kind, reference]))
    return Correspondence.objects.get_or_create(
        key=key,
        defaults={
            "order": order,
            "kind": kind,
            "remote": str(reference) if kind == "inbound" else "",
            "revision": order.revision if order else 0,
            "payload": seal(canonical(body), key),
            "next_check": timezone.now(),
        },
    )[0]


def recipient(o, d):
    email = d.get("driver", {}).get("email", "")
    if not email or not o.verified or o.verified != verified_key(email):
        return ""
    return email


def enqueue_scans(o, d, result):
    if settings.MODE == "demo" or o.tier != "P3000" or not recipient(o, d):
        return
    for scan in result.get("scans", []):
        key = [str(o.pk), o.revision, result["mail_id"], scan["id"]]
        queue(
            "tracking",
            key,
            {
                "subject": "Certified tracking update",
                "text": f"USPS reported “{scan['name']}” for your Certified letter. This is a tracking event. It does not establish when the agency reviewed your request. Check your private order for the latest status.",
                "target": o.verified,
            },
            o,
        )


def milestone(o):
    if o.payment in ("refunded", "canceled"):
        return o.payment
    if o.mail == "returned":
        return "returned"
    if o.alert:
        return "attention"
    if o.step == "receipt" and o.payment == "captured":
        return "replacement" if o.replacement else "receipt"
    return ""


def enqueue_status(o):
    # Transactional outbox. Queue only a reason and the verified address fingerprint.
    state = milestone(o)
    if settings.MODE != "demo" and o.verified and state and o.step != "expired":
        queue("status", [str(o.pk), o.revision, state], {"state": state, "target": o.verified}, o)


def status_copy(o, d, state):
    status = customer_status(o, d)
    title, action = {
        "receipt": ("Your mailing receipt", "Open your private order for the mailing record."),
        "replacement": (
            "Replacement mailing update",
            "There is no new service fee for this replacement.",
        ),
        "canceled": ("Card hold released", "Your bank may take time to remove the temporary hold."),
        "refunded": ("Refund confirmed", "Your bank may take time to show the credit."),
        "returned": (
            "Your letter was returned",
            "Check your order now. Contact the issuing agency directly if your deadline is near.",
        ),
        "attention": (
            "Please check your request",
            "We’re checking a problem. Don’t assume your request arrived. If time is short, contact the issuing agency directly now.",
        ),
    }[state]
    return {
        "subject": title,
        "text": f"Service payment: {status['payment_label']}. Mailing: {status['mail_label']}. {action}",
    }


def signed(request, raw):
    secret = os.environ.get("PB_RESEND_WEBHOOK", "")
    sid = request.headers.get("svix-id", "")
    ts = request.headers.get("svix-timestamp", "")
    if (
        not secret.startswith("whsec_")
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", sid)
        or not re.fullmatch("[0-9]{10}", ts)
        or abs(time.time() - int(ts)) > 300
    ):
        return False
    key = base64.b64decode(secret[6:], validate=True)
    mac = hmac.digest(key, f"{sid}.{ts}.".encode() + raw, hashlib.sha256)
    value = b"v1," + base64.b64encode(mac)
    return len(key) >= 16 and any(
        hmac.compare_digest(value, s.encode()) for s in request.headers.get("svix-signature", "").split()
    )


def webhook(request):
    raw = request.body
    try:
        if len(raw) > 262144 or not signed(request, raw):
            raise ValueError
        obj = json.loads(raw)
        kind = obj["type"]
        data = obj["data"]
        ref = str(uuid.UUID(data["email_id"]))
        if kind == "email.received":
            if settings.SUPPORT and data["to"] == [settings.SUPPORT]:
                queue("inbound", ref, {"ref": ref})
        elif kind in REVIEW | {"email.delivered"}:
            state = "review" if kind in REVIEW else "delivered"
            rows = Correspondence.objects.filter(environment=settings.MODE, remote=ref).exclude(
                kind="inbound"
            )
            if not rows.exists():
                return HttpResponse(status=409)  # retry if provider callback outran our receipt
            if state == "delivered":
                rows = rows.filter(status="sent")
            # Replayed delivery failures cannot reopen a resolved exception.
            rows.exclude(status="handled").update(status=state)
    except (ValueError, TypeError, KeyError, AttributeError):
        return HttpResponse(status=400)
    return HttpResponse(status=204)


def provider(path, *, body=None, key=None):
    token = os.environ.get("PB_RESEND_READ_KEY" if body is None else "PB_RESEND_KEY", "")
    if body is None and not re.fullmatch(r"/emails/receiving/[0-9a-fA-F-]{36}", path):
        raise ValueError
    if body is not None and path != "/emails":
        raise ValueError
    if settings.MODE == "demo" or os.getenv("PB_RESEND_ENABLED") != "yes" or not token:
        raise ValueError
    headers = {"Authorization": "Bearer " + token}
    if body is not None:
        headers["Idempotency-Key"] = key
    with httpx.stream(
        "POST" if body is not None else "GET",
        "https://api.resend.com" + path,
        headers=headers,
        json=body,
        timeout=8,
        trust_env=False,
    ) as reply:
        reply.raise_for_status()
        b = bytearray()
        for chunk in reply.iter_bytes(65536):
            b.extend(chunk)
            if len(b) > 262144:
                raise ValueError
    return json.loads(b)


def allow(email):
    if settings.MODE == "live":
        return True
    return settings.MODE == "test" and email.casefold() in {
        x.strip().casefold() for x in os.getenv("PB_TEST_RECIPIENTS", "").split(",") if x.strip()
    }


def inbound(ref, msg):
    # Resend authenticates the webhook, not a customer's identity. Never reply to a supplied Reply-To.
    if msg.get("id") != ref or msg.get("to") != [settings.SUPPORT]:
        return "review"
    sender = parseaddr(msg["from"])[1]
    headers = {k.lower(): str(v).lower() for k, v in msg.get("headers", {}).items()}
    if (
        not sender
        or not allow(sender)
        or sender.casefold() in {settings.SUPPORT.casefold(), settings.DEFAULT_FROM_EMAIL.casefold()}
        or msg.get("cc")
        or msg.get("bcc")
        or msg.get("attachments")
        or msg.get("reply_to") not in (None, [], [sender])
        or headers.get("auto-submitted", "no") != "no"
        or "list-id" in headers
        or "precedence" in headers
    ):
        return "review"
    ids = REF.findall(msg.get("subject", ""))
    if len(ids) != 1:
        return "review"
    with transaction.atomic():
        o = (
            Order.objects.select_for_update()
            .filter(pk=ids[0], environment=settings.MODE, verified=verified_key(sender), step="receipt")
            .first()
        )
        if not o or o.alert:
            return "review"
        d = read(o)
        if (
            not recipient(o, d)
            or Correspondence.objects.filter(
                order=o, kind="support", created__gt=timezone.now() - timedelta(hours=1)
            ).count()
            >= 3
        ):
            return "review"
        intent = classify(REF.sub("", msg["subject"]) + " " + (msg.get("text") or ""))
        status = customer_status(o, d)
        answers = {
            "tracking": "Latest mailing status: "
            + status["mail_label"]
            + ". Postal updates can arrive late. The agency decides your request.",
            "billing": "Current service payment: "
            + status["payment_label"]
            + ". A temporary hold can appear separately on your statement.",
            "access": "Use Find my order with this address and your order number. Enter the one-time code only on that page.",
        }
        if intent not in answers:
            return "review"
        queue(
            "support",
            ref,
            {
                "subject": "Your Parking Breaker request",
                "text": answers[intent],
                "target": o.verified,
                "snapshot": [o.payment, o.mail, d.get("posting", {}).get("status")],
            },
            o,
        )
    return "handled"


def process(job):
    data = json.loads(unseal(job.payload, job.key))
    if job.kind == "inbound":
        ref = data["ref"]
        return inbound(ref, provider("/emails/receiving/" + ref)), ref
    o = Order.objects.get(pk=job.order_id, environment=settings.MODE)
    if (
        o.step == "expired"
        or job.revision != o.revision
        or data["target"] != o.verified
        or job.kind not in {"support", "tracking", "status"}
        or not settings.SUPPORT
        or not settings.HOSTED
    ):
        return "review", ""
    d = read(o)
    if job.kind == "status":
        if milestone(o) != data["state"]:
            return ("review" if job.body_digest else "handled"), ""
        data = status_copy(o, d, data["state"])
    if job.kind == "support" and (
        o.step != "receipt"
        or o.alert
        or data["snapshot"] != [o.payment, o.mail, d.get("posting", {}).get("status")]
    ):
        return "review", ""
    email = recipient(o, d)
    if not email or not allow(email):
        return "review", ""
    body = {
        "from": settings.DEFAULT_FROM_EMAIL,
        "to": [email],
        "reply_to": settings.SUPPORT,
        "subject": data["subject"] + " · " + str(o.pk),
        "text": data["text"]
        + "\n\nOrder "
        + str(o.pk)
        + "\nhttps://"
        + settings.ALLOWED_HOSTS[0]
        + "/recover/\nNever send us your private key or access code.",
    }
    # The provider key can be retried only with the same message. Store a
    # digest before the HTTP call. Changed status or recipient needs review.
    body_hash = digest(canonical(body))
    bound = Correspondence.objects.filter(
        pk=job.pk,
        environment=settings.MODE,
        status="running",
        attempts=job.attempts,
        body_digest__in=["", body_hash],
    ).update(body_digest=body_hash)
    if bound != 1:
        return "review", ""
    result = provider("/emails", body=body, key=job.key)
    return "sent", str(uuid.UUID(result["id"]))


def run_one():
    if settings.MODE == "demo" or not settings.HOSTED or os.getenv("PB_RESEND_ENABLED") != "yes":
        return False
    now = timezone.now()
    with transaction.atomic():
        job = (
            Correspondence.objects.select_for_update(skip_locked=True)
            .filter(environment=settings.MODE, status__in=["ready", "running"], next_check__lte=now)
            .order_by("next_check")
            .first()
        )
        if not job:
            return False
        if job.attempts >= 6 or now - job.created >= timedelta(hours=23):
            job.status = "review"
            job.save()
            return True
        job.attempts += 1
        job.next_check = now + timedelta(minutes=3)
        job.status = "running"
        job.save()
    try:
        state, remote = process(job)
    except Exception:  # noqa: BLE001 - a provider failure must not lose the queued message
        state, remote = ("ready" if job.attempts < 6 else "review"), job.remote
    Correspondence.objects.filter(pk=job.pk, status="running", attempts=job.attempts).update(
        status=state, remote=remote, next_check=timezone.now() + timedelta(seconds=30 * 2**job.attempts)
    )
    return True
