import os
import secrets
import uuid
from datetime import datetime

from django.conf import settings
from django.contrib import messages
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from . import formalize, packets, posting, reader, statement
from . import service as workflow
from .access import (
    allowed,
    challenge,
    cleanup_request_allowed,
    grant,
    read_allowed,
    throttle,
    upload_allowed,
)
from .configuration import intake_open
from .forms import DriverForm
from .models import Challenge, Order
from .policy import (
    BRANCHES,
    NAMES,
    PRICES,
    PROFILES,
    SERVICES,
    WHY,
    Stop,
    assess,
    issuer_for_sale,
    released_tiers,
    require_tier,
    service,
    timing,
)
from .status import customer_status
from .vault import contents, read, store, write


def available_branches():
    return {k: v for k, v in BRANCHES.items() if settings.MODE != "live" or issuer_for_sale(k)}


def home(request):
    branches = available_branches()
    products = (
        {tier for issuer in branches for tier in released_tiers(issuer)}
        if settings.MODE == "live"
        else set(PRICES)
    )
    return render(request, "home.html", {"branches": branches, "products": products})


def start(request):
    return render(request, "start.html", {"branches": available_branches()})


@require_POST
@transaction.atomic
def create(request):
    if not intake_open():
        return HttpResponse("Intake is closed.", status=503)
    if not throttle(request, "create", 45):
        return limited()
    issuer = request.POST.get("sample")
    if issuer and (settings.MODE != "demo" or issuer not in (*NAMES, "torrance")):
        raise Http404
    o = Order.objects.create(environment=settings.MODE)
    grant(request, o)
    if issuer:
        clock = 14 if request.POST.get("window") == "14" else 21
        f = reader.sample(o, issuer, clock, timezone.now())
        try:
            workflow.reading(o, f)
        except Stop as exc:
            workflow.halt(o, exc)
        o.save()
    return redirect("order", pk=o.pk)


def limited(message="Please wait before trying again."):
    return HttpResponse(message, status=429)


def choices(o, facts):
    if o.step != "details":
        return []
    try:
        eligible = workflow.available(facts)
    except Stop:
        return []
    return [
        {
            "tier": k,
            "price": c // 100,
            "label": "Standard" if k == "P2300" else "Certified",
            "method": SERVICES[service(o.issuer, k)],
        }
        for k, c in PRICES.items()
        if k in eligible and (not o.replacement or o.tier == k)
    ][::-1]


DEMO = {
    "name": "Alex Rivera",
    "street": "123 Sample Street",
    "unit": "",
    "city": "Santa Monica",
    "state": "CA",
    "zip": "90401",
    "telephone": "3105550113",
    "email": "sample@example.invalid",
    "statement": "I paid for parking before leaving the vehicle. My session was still active at the time shown on the ticket.",
    "plate": "TEST001",
    "violation": "123",
    "tier": "P2300",
}


def driver_form(o, d):
    initial = DEMO.copy() if settings.MODE == "demo" else {"state": "CA", "tier": "P2300"}
    initial.update({k: d.get("facts", {}).get(k, "") for k in ["plate", "violation"]})
    initial.update(d.get("driver", {}))
    return DriverForm(initial=initial)


def display(request, o, form=None, status=200):
    d = read(o)
    facts = d.get("facts", {})
    st = statement.ensure(d) if d.get("driver") else {}
    data = {
        "o": o,
        "issuer": NAMES.get(o.issuer),
        "facts": facts,
        "source_pages": d.get("source_pages", {}),
        "why": WHY.get(o.reason),
        "office": d.get("office"),
        "office_date": datetime.fromisoformat(d["office"]["checked"]) if d.get("office") else None,
        "recovery_key": d.get("recovery_key", ""),
        "submitted_office": d.get("submitted_office", {}).get("recipient"),
        "driver": d.get("driver", {}),
        "tiers": choices(o, facts),
        "can_retry": can_retry(o),
        "has_posting": posting.available(o, d),
        "accepted_at": d.get("accepted_at"),
        "address": PROFILES.get(o.issuer, {}).get("mail", {}).get("lines", []),
        "price": o.cents // 100,
        "form": form if form is not None else driver_form(o, d),
        "signature": o.files.filter(role="signature").exists(),
        "evidence": o.files.filter(role="evidence").defer("content"),
        "pages": range(1, d.get("page_count", 0) + 1),
        "sample_code": request.session.get("sample_code:" + str(o.pk), "")
        if settings.MODE == "demo"
        else "",
        "email_failed": request.session.get("email_failed:" + str(o.pk), False),
        "tracking": d.get("tracking", "") if o.tier in ("P3000", "P2500") else "",
        "method": SERVICES[service(o.issuer, o.tier)] if o.tier else "",
        "statement_original": st.get("original", ""),
        "statement_suggestion": st.get("suggestion", ""),
        "statement_status": st.get("status", "none"),
        "statement_choice": st.get("choice", ""),
        "statement_chosen_text": statement.final_text(d) if d.get("driver") else "",
        "cleanup_enabled": formalize.articulation_enabled(),
        "cleanup_attempts": int(st.get("attempts", 0) or 0),
        "cleanup_attempt_cap": formalize.MAX_CLEANUP_ATTEMPTS,
        "cleanup_pending": st.get("status") == "pending",
        "steps": ["Ticket", "Details", "Review", "Status"],
        "stage": {
            "details": 2,
            "verify": 2,
            "statement": 3,
            "preview": 3,
            "payment": 3,
            "receipt": 4,
            "processing": 4,
        }.get(o.step, 1),
    }
    if o.step in ("receipt", "hold", "processing") and o.proof:
        data.update(customer_status(o, d))
        if o.step == "hold":
            data["stage"] = 4
    if o.step == "payment":
        data.update(
            public_key=os.environ.get("PB_STRIPE_PUBLIC"), client_secret=d.get("client_secret", "")
        )
    if o.step == "receipt" and settings.MODE == "demo" and o.verified:
        data["recovery"] = d.get("demo_recovery")
    if o.step == "facts" and facts.get("notice") is None:
        from datetime import date, timedelta

        data["late"] = date.fromisoformat(facts["issued"]) + timedelta(days=21) < timezone.localdate()
    return render(request, "order.html", data, status=status)


@require_GET
def detail(request, pk):
    return display(request, allowed(request, pk))


@require_GET
def document(request, pk, role, page=1):
    o = allowed(request, pk)
    if role == "posting":
        d = read(o)
        if page != 1 or not posting.available(o, d):
            raise Http404
        response = HttpResponse(posting.record(o, d), content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="mailing-record.pdf"'
        return response
    if role not in ("ticket", "back", "notice", "packet", "download", "signature", "original"):
        raise Http404
    if role in ("packet", "download") and o.step not in (
        "preview",
        "payment",
        "processing",
        "receipt",
        "hold",
    ):
        raise Http404
    item = o.files.filter(role="packet" if role == "download" else role).first()
    if item is None or not 1 <= page <= 20:
        raise Http404
    raw = contents(item)
    if role in ("download", "original"):
        response = HttpResponse(raw, content_type="application/pdf")
        response["Content-Disposition"] = 'attachment; filename="initial-review.pdf"'
        return response
    try:
        return HttpResponse(packets.preview(raw, page), content_type="image/jpeg")
    except packets.InvalidFile:
        raise Http404


def can_retry(o):
    return (
        settings.MODE != "demo"
        and o.step == "hold"
        and o.reason == "reader"
        and o.payment == o.mail == "none"
        and not o.alert
        and o.files.filter(role="ticket").exists()
        and o.actions.filter(kind="read").count() < 2
    )


def upload_ticket(request, o):
    if settings.MODE == "demo":
        raise Stop("demo")
    if "ticket" not in request.FILES:
        raise ValueError("Choose your ticket first.")
    files = [
        (role, packets.validate_file(request.FILES[role], limit=2))
        for role in ("ticket", "back", "notice")
        if role in request.FILES
    ]
    o.files.all().delete()
    write(o, {"source_pages": {role: count for role, (_, _, count) in files}})
    for i, (role, (raw, mime, _)) in enumerate(files):
        store(o, role, raw, mime, i)
    o.step = "uploaded"


def confirmed(request, o):
    d = read(o)
    f = dict(d["facts"])
    if request.POST.get("confirm") != "yes":
        raise ValueError("Confirm the ticket details to continue.")
    for key in ("number", "issued", "amount"):
        if key in request.POST:
            f[key] = request.POST[key].strip()
    if f["number"] != d["reading"]["number"] and f.get("notice"):
        raise Stop("notice")
    issuer, expiry = assess(f, timezone.now())
    if expiry > assess(d["reading"], timezone.now())[1]:
        raise Stop("conflict")
    if issuer != o.issuer:
        raise Stop("conflict")
    from datetime import datetime, time

    from .policy import LA

    o.due = datetime.combine(expiry, time(23, 59), LA)
    if not workflow.available(f):
        timing(f, "P2300", timezone.now())
        raise Stop("timing")
    d["facts"] = f
    write(o, d)
    o.step = "details"


def details(request, o):
    d = read(o)
    form = DriverForm(request.POST)
    if not form.is_valid():
        return display(request, o, form, 422)
    driver = form.cleaned_data
    if o.replacement and driver["tier"] != o.tier:
        raise ValueError("A replacement must keep the original service.")
    require_tier(o.issuer, driver["tier"])
    timing(d["facts"], driver["tier"], timezone.now())
    files = request.FILES.getlist("evidence")
    if len(files) > 4:
        raise ValueError("Choose up to four supporting files.")
    evidence = [packets.validate_file(f) for f in files]
    if sum(v[2] for v in evidence) > 12:
        raise ValueError("Please limit evidence to 12 printed pages.")
    if o.issuer == "beverly_hills":
        if not all(driver[x] for x in ("plate", "telephone", "violation")):
            raise ValueError("Include a plate, telephone and violation code for this form.")
        if "signature" in request.FILES:
            raw, mime, _ = packets.validate_file(request.FILES["signature"], limit=1, signature=True)
            o.files.filter(role="signature").delete()
            store(o, "signature", raw, mime)
        if not o.files.filter(role="signature").exists():
            raise ValueError("Include your own signature image.")
    if files or request.POST.get("remove_evidence"):
        o.files.filter(role="evidence").delete()
        for i, (raw, mime, _) in enumerate(evidence):
            store(o, "evidence", raw, mime, i)
    if o.issuer == "beverly_hills":
        signature = o.files.values_list("digest", flat=True).get(role="signature")
        if o.files.filter(role__in=("ticket", "back", "notice", "evidence"), digest=signature).exists():
            raise ValueError("Choose a separate signature image. This file is already in your packet.")
    if driver["hardship"] and o.issuer == "ladot" and not o.files.filter(role="evidence").exists():
        raise ValueError("Include supporting documentation for these circumstances.")
    if o.replacement and workflow.verified_key(driver["email"]) != o.verified:
        raise ValueError("Keep the original contact choice for a replacement.")
    d["driver"] = driver
    statement.sync_original(d, driver["statement"])
    if not driver["email"]:
        o.verified = ""
        o.challenge_set.filter(consumed=False).update(consumed=True)
        if not o.replacement:
            d["recovery_key"] = secrets.token_urlsafe(24)
    else:
        d.pop("recovery_key", None)
    write(o, d)
    if o.verified == workflow.verified_key(driver["email"]):
        o.step = "statement"
    else:
        if o.replacement:
            raise ValueError("Use the verified email for the original order to approve a replacement.")
        o.verified = ""
        o.challenge_set.filter(purpose="recover", consumed=False).update(consumed=True)
        o.step = "verify"
        if not challenge(request, o, driver["email"], "verify"):
            raise ValueError("Please wait before requesting another code.")


@require_POST
@transaction.atomic
def change(request, pk, op):
    if not throttle(request, "edit", 160):
        return limited()
    o = allowed(request, pk, True)
    if request.POST.get("revision") != str(o.revision):
        return redirect("order", pk=pk)
    try:
        with transaction.atomic():
            if op == "upload" and o.step == "upload":
                if not upload_allowed(request):
                    return limited("Too many ticket uploads. Please wait before trying again.")
                upload_ticket(request, o)
            elif op == "read" and (o.step == "uploaded" or can_retry(o)):
                if not intake_open():
                    raise ValueError(
                        "Ticket reading is paused. Contact the agency directly if time is short."
                    )
                if request.POST.get("consent") != "yes":
                    raise ValueError("Confirm you agree to ticket reading first.")
                if o.actions.filter(kind="read").count() >= 2:
                    raise ValueError(
                        "The reading limit for this order has been reached. Start a new order with a clearer photo."
                    )
                if not read_allowed(request):
                    return limited("Too many ticket reads. Please wait before trying again.")
                if o.step == "hold":
                    o.revision += 1
                o.reason = ""
                o.step = "reading"
                workflow.event(o, "reader_consent")
                workflow.enqueue(o, "read")
            elif op == "facts" and o.step == "facts":
                confirmed(request, o)
            elif op == "details" and o.step == "details":
                result = details(request, o)
                if result is not None:
                    return result
            elif op == "verify" and o.step == "verify":
                if not workflow.check_code(
                    o, request.session.get("verify:" + str(o.pk)), request.POST.get("code", ""), "verify"
                ):
                    messages.error(
                        request, "That code is incorrect or expired. Try again or request another."
                    )
                    return redirect("order", pk=pk)
                o.step = "statement"
                grant(request, o)
                request.session.pop("sample_code:" + str(o.pk), None)
                request.session.pop("verify:" + str(o.pk), None)
            elif op == "resend" and o.step == "verify":
                if not challenge(request, o, read(o)["driver"]["email"], "verify"):
                    return limited()
                messages.success(request, "We prepared a new code.")
            elif op == "cleanup" and o.step == "statement":
                if not formalize.articulation_enabled():
                    messages.info(request, "Using your original wording.")
                elif not cleanup_request_allowed(request):
                    return limited()
                else:
                    d = read(o)
                    st = statement.ensure(d)
                    ok, _reason = formalize.cleanup_precheck(int(st.get("attempts", 0) or 0))
                    if not ok:
                        messages.info(request, "Using your original wording.")
                    elif (
                        o.actions.filter(
                            revision=o.revision,
                            kind="articulate",
                            status__in=["ready", "running"],
                        )
                        .exclude(next_check__lt=timezone.now() - timedelta(minutes=3))
                        .exists()
                    ):
                        pass
                    else:
                        st["attempts"] = int(st.get("attempts", 0) or 0) + 1
                        st["status"] = "pending"
                        write(o, d)
                        workflow.enqueue(o, "articulate")
            elif op == "statement" and o.step == "statement":
                d = read(o)
                choice = "cleaned" if request.POST.get("choice") == "cleaned" else "original"
                statement.set_choice(d, choice, request.POST.get("cleaned_text", ""))
                write(o, d)
                workflow.make_packet(o, d)
            elif op == "edit" and o.step in ("details", "verify", "statement", "preview"):
                o.step = "facts" if o.step == "details" and not o.replacement else "details"
                o.revision += 1
                o.proof = ""
                o.files.filter(role="packet").delete()
                data_now = read(o)
                if isinstance(data_now.get("statement"), dict):
                    statement.clear_choice(data_now)
                    write(o, data_now)
            elif (
                op == "restart"
                and o.step in ("upload", "uploaded", "refused", "hold", "facts")
                and o.payment == "none"
                and o.mail == "none"
                and not o.alert
            ):
                o.files.all().delete()
                o.data = b""
                o.verified = ""
                o.challenge_set.all().delete()
                o.tier = ""
                o.cents = 0
                o.proof = ""
                o.due = None
                o.revision += 1
                o.step = "upload"
                o.reason = ""
                o.issuer = ""
                if settings.MODE == "demo":
                    o.step = "expired"
                    o.save()
                    return redirect("start")
            elif op == "approve" and o.step == "preview":
                if request.POST.get("destination") != "yes":
                    raise ValueError("Check the initial review address before approving this request.")
                if request.POST.get("acknowledge_disclosure") != "yes":
                    raise ValueError(
                        "Acknowledge the clerical document-preparation and mailing service notice before approving this request."
                    )
                if not o.verified and request.POST.get("saved") != "yes":
                    raise ValueError("Save the order number and private recovery key first.")
                if request.POST.get("agree") != "yes":
                    raise ValueError("Please confirm the packet, price and terms.")
                if request.POST.get("authorship_acknowledged") != "yes":
                    raise ValueError(
                        "Confirm you have reviewed the final statement shown above, that every fact "
                        "is true and complete to the best of your knowledge, and that you adopt these "
                        "exact words as your own personal statement."
                    )
                workflow.approve(
                    o,
                    request.POST.get("proof", ""),
                    "slide" if request.POST.get("method") == "slide" else "button",
                    disclosure_acknowledged=request.POST.get("acknowledge_disclosure") == "yes",
                    authorship_acknowledged=request.POST.get("authorship_acknowledged") == "yes",
                    typed_signature_name=request.POST.get("signature_name", ""),
                )
                if settings.MODE == "demo" and o.verified:
                    d = read(o)
                    d["demo_recovery"] = uuid.uuid4().hex[:16]
                    write(o, d)
            else:
                return redirect("order", pk=pk)
            o.save()
    except (ValueError, Stop) as exc:
        o.refresh_from_db()
        if (
            isinstance(exc, Stop)
            and op in ("facts", "details", "statement", "approve", "verify")
            and not o.replacement
        ):
            workflow.halt(o, exc)
            o.save()
        else:
            messages.error(request, str(exc))
            if op == "details":
                return display(request, o, DriverForm(request.POST), 422)
    return redirect("order", pk=pk)


def recover(request):
    if request.method == "POST":
        if not throttle(request, "recovery", 12):
            return limited()
        if request.POST.get("key"):
            try:
                pk = uuid.UUID(request.POST.get("reference", ""))
            except ValueError:
                pk = None
            with transaction.atomic():
                o = (
                    Order.objects.select_for_update()
                    .filter(pk=pk, environment=settings.MODE, verified="")
                    .exclude(step="expired")
                    .first()
                )
                data = read(o) if o else {}
                secret = data.get("recovery_key", "")
                if (
                    o
                    and secret
                    and secrets.compare_digest(request.POST["key"].strip().encode(), secret.encode())
                ):
                    data["recovery_key"] = secrets.token_urlsafe(24)
                    write(o, data)
                    o.access = uuid.uuid4()
                    o.save()
                    grant(request, o)
                    workflow.event(o, "key_recovered")
                    messages.success(
                        request, "Your old key has expired. Save the new private key below."
                    )
                    return redirect("order", pk=o.pk)
            messages.error(request, "Check your order number and private recovery key.")
            return render(request, "recover.html")
        if request.POST.get("code"):
            with transaction.atomic():
                cid = request.session.get("recover")
                challenge_row = Challenge.objects.filter(pk=cid).first()
                if challenge_row:
                    o = Order.objects.select_for_update().get(pk=challenge_row.order_id)
                    if (
                        o.environment == settings.MODE
                        and o.step != "expired"
                        and workflow.check_code(o, cid, request.POST["code"], "recover")
                    ):
                        grant(request, o)
                        o.save()
                        return redirect("order", pk=o.pk)
            messages.error(request, "That code is incorrect or expired.")
            return render(request, "recover.html", {"check": True})
        try:
            pk = uuid.UUID(request.POST.get("reference", ""))
        except ValueError:
            pk = None
        with transaction.atomic():
            o = (
                Order.objects.select_for_update()
                .filter(pk=pk, environment=settings.MODE)
                .exclude(verified="")
                .exclude(step="expired")
                .first()
            )
            if settings.MODE == "demo":
                secret = request.POST.get("demo_code", "")
                if (
                    o
                    and secret
                    and secrets.compare_digest(
                        secret.encode(), read(o).get("demo_recovery", "").encode()
                    )
                ):
                    d = read(o)
                    d["demo_recovery"] = uuid.uuid4().hex[:16]
                    write(o, d)
                    o.access = uuid.uuid4()
                    o.save()
                    grant(request, o)
                    return redirect("order", pk=o.pk)
                messages.error(request, "Check your sample order number and recovery code.")
            else:
                request.session.pop("recover", None)
                if o and workflow.verified_key(request.POST.get("email", "")) == o.verified:
                    challenge(request, o, read(o)["driver"]["email"], "recover")
                return render(request, "recover.html", {"check": True})
    return render(request, "recover.html")
