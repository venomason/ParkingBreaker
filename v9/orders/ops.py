import hashlib
import hmac
import json
import os
import re
import time

from cryptography.exceptions import InvalidTag
from django.conf import settings
from django.contrib.auth.decorators import user_passes_test
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import LoginView
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Value, When
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from . import recovery
from .access import throttle
from .models import Correspondence, Event, Order
from .policy import Stop
from .service import enqueue, event, prepare_replacement
from .vault import read, write


def signature_valid(raw, header, secret, now):
    if not secret or len(raw) > 1024 * 1024:
        return False
    parts = [p.strip().split("=", 1) for p in header.split(",") if "=" in p]
    dates = [v for k, v in parts if k == "t"]
    if len(dates) != 1 or not re.fullmatch("[0-9]{10}", dates[0]) or abs(now - int(dates[0])) > 300:
        return False
    expected = hmac.new(secret.encode(), dates[0].encode() + b"." + raw, hashlib.sha256).hexdigest()
    return any(k == "v1" and hmac.compare_digest(v.encode(), expected.encode()) for k, v in parts)


def find_lob_order(letter_id):
    """Resolve a Lob letter webhook that arrived without redacted metadata.

    Lob redacts PII (metadata, to/from) from signed webhook payloads by default.
    The letter id is verified against the dispatch already stored for the order.
    """
    matches = []
    for order in Order.objects.select_for_update().filter(
        environment=settings.MODE,
        mail__in=("pending", "submitted", "accepted", "delivered", "returned"),
    ):
        if not order.data:
            continue
        try:
            data = read(order)
        except (InvalidTag, ValueError, TypeError):
            continue
        if data.get("mail_id") == letter_id:
            matches.append(order)
    return matches[0] if len(matches) == 1 else None


@csrf_exempt
@require_POST
@transaction.atomic
def callback(request, provider):
    if provider == "resend" and settings.MODE != "demo":
        from .correspondence import webhook

        return webhook(request)
    if provider not in ("stripe", "postalform", "lob") or settings.MODE == "demo":
        return HttpResponse(status=404)
    raw = request.body
    header = request.headers.get(provider + "-signature", "")
    if provider == "lob":
        timestamp = request.headers.get("lob-signature-timestamp", "")
        if not re.fullmatch(r"[0-9]{10}", timestamp) or not re.fullmatch("[a-f0-9]{64}", header):
            return HttpResponse(status=400)
        header = f"t={timestamp},v1={header}"
    if not signature_valid(
        raw,
        header,
        os.environ.get("PB_" + provider.upper() + "_WEBHOOK"),
        time.time(),
    ):
        return HttpResponse(status=400)
    try:
        msg = json.loads(raw)
        obj = msg["body"] if provider == "lob" else msg["data"]["object"]
        eid = msg["id"]
        if not re.fullmatch("[a-zA-Z0-9_-]{1,80}", eid):
            raise ValueError
        if provider == "stripe":
            if msg.get("livemode") is not (settings.MODE == "live"):
                raise ValueError
            if obj.get("object") != "payment_intent":
                return HttpResponse(status=204)
        elif provider == "lob":
            if (
                msg.get("mode", settings.MODE) != settings.MODE
                or obj.get("object") != "letter"
                or not re.fullmatch(r"ltr_[A-Za-z0-9]{8,64}", obj.get("id", ""))
            ):
                raise ValueError
        elif obj.get("mode") != settings.MODE:
            raise ValueError
        metadata = obj.get("metadata") or {}
        if not isinstance(metadata, dict):
            raise TypeError
        import uuid

        if metadata.get("order"):
            oid = uuid.UUID(metadata["order"])
            o = get_object_or_404(Order.objects.select_for_update(), pk=oid, environment=settings.MODE)
        elif provider == "lob":
            # Redacted Lob callbacks carry no order metadata; resolve by stored letter id.
            o = find_lob_order(obj["id"])
            if o is None:
                return HttpResponse(status=409)
        else:
            raise KeyError
    except (ValueError, KeyError, TypeError, AttributeError):
        return HttpResponse(status=400)
    ref = f"{provider}:{settings.MODE}:{eid}"
    if Event.objects.filter(ref=ref).exists():
        return HttpResponse(status=204)
    d = read(o)
    if provider != "stripe" and provider != d.get("mail_provider", "postalform"):
        return HttpResponse(status=409)
    if not o.proof or metadata.get("proof") not in (None, "", o.proof) or o.step == "expired":
        return HttpResponse(status=409)
    known = d.get("pi" if provider == "stripe" else "mail_id")
    if not known:
        if not recovery.notice_reference(o, d, provider, obj):
            return HttpResponse(status=409)
        event(o, "provider_reference", ref)
        return HttpResponse(status=204)
    if obj.get("id") != known:
        return HttpResponse(status=409)
    event(o, "provider_notice", ref)
    # A callback may wake a read action, never grant permission to bill or send.
    kind = "verify" if provider == "stripe" else "track"
    pending = o.actions.filter(revision=o.revision, kind=kind)
    if kind == "track" and o.mail in ("delivered", "accepted"):
        pending.filter(status="done").update(status="ready")
    pending.filter(status="ready").update(next_check=timezone.now())
    if (
        kind == "verify"
        and obj.get("status") == "succeeded"
        and o.payment != "captured"
        and o.mail == "none"
    ):
        o.alert = "unexpected_capture"
        o.save()
    return HttpResponse(status=204)


class StaffForm(AuthenticationForm):
    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if not user.is_staff:
            raise ValidationError("Staff credentials required.")


class StaffLogin(LoginView):
    template_name = "login.html"
    authentication_form = StaffForm

    def post(self, request, *args, **kwargs):
        if not throttle(request, "staff-login", 8, 900):
            return HttpResponse("Please wait before trying again.", status=429)
        return super().post(request, *args, **kwargs)


staff = user_passes_test(lambda user: user.is_authenticated and user.is_active and user.is_staff)


@staff
@require_GET
def queue(request):
    orders = (
        Order.objects.filter(environment=settings.MODE)
        .exclude(step="expired")
        .defer("data")
        .select_related("operator")
        .annotate(priority=Case(When(alert="", then=Value(1)), default=Value(0)))
        .order_by("priority", "due", "created", "pk")
    )
    messages = (
        Correspondence.objects.filter(environment=settings.MODE, status="review")
        .only("kind", "created", "order_id", "remote", "attempts", "key")
        .order_by("created", "key")
    )
    return render(
        request,
        "ops.html",
        {
            "orders": Paginator(orders, 50).get_page(request.GET.get("page")),
            "reviews": Paginator(messages, 20).get_page(request.GET.get("review_page")),
        },
    )


@staff
@require_POST
@transaction.atomic
def resolve_message(request, key):
    # Acknowledge the exception only. No automatic re-send or changes to money or mail.
    if not request.user.is_superuser:
        return HttpResponse(status=403)
    action = request.POST.get("disposition")
    if action not in {"verified_handled", "spam", "duplicate"} or request.POST.get("confirmed") != "yes":
        return HttpResponse(status=400)
    item = get_object_or_404(
        Correspondence.objects.select_for_update(), environment=settings.MODE, pk=key
    )
    if item.status != "review" or (action == "spam" and item.kind != "inbound"):
        return HttpResponse(status=409)
    item.reviewed_by = request.user
    item.reviewed_at = timezone.now()
    item.disposition = action
    item.status = "handled"
    item.save(update_fields=["reviewed_by", "reviewed_at", "disposition", "status"])
    return redirect("queue")


@staff
@require_POST
@transaction.atomic
def resolve(request, pk):
    o = get_object_or_404(Order.objects.select_for_update(), pk=pk, environment=settings.MODE)
    op = request.POST.get("decision")
    if op == "claim" and o.alert and (o.operator_id is None or request.user.is_superuser):
        o.operator = request.user
        o.save(update_fields=["operator"])
        event(o, "staff_claim", ref=f"claim:{o.pk}:{request.user.pk}:{time.time_ns()}")
        return redirect("queue")
    if (
        not request.user.is_superuser
        or request.user.pk != o.operator_id
        or o.alert != "returned"
        or o.replacement
        or o.mail != "returned"
        or o.payment != "captured"
    ):
        return HttpResponse(status=409)
    d = read(o)
    if not d.get("return_verified") or d.get("dispute"):
        return HttpResponse(status=409)
    if op == "correct" and request.POST.get("corrected") == "yes":
        d["correction_verified"] = True
        write(o, d)
        try:
            prepare_replacement(o)
        except Stop:
            return HttpResponse(status=409)
    elif op == "refund" and request.POST.get("confirmed") == "yes":
        o.alert = "refund_pending"
        enqueue(o, "refund")
    else:
        return HttpResponse(status=409)
    event(o, "staff_" + op, ref=f"ops:{o.pk}:{op}:{request.user.pk}")
    o.save()
    return redirect("queue")
