"""Transitions run inside the caller's order lock. External actions run in worker.py."""

import hmac
import secrets
import uuid
from datetime import datetime, time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import offices, packets, statement
from .configuration import permits_new_work
from .models import Action, Approval, ArticulationRecord, Challenge, Event
from .policy import (
    AUTHORSHIP_VERSION,
    DISCLOSURE_VERSION,
    LA,
    PIN,
    PRICES,
    PROFILES,
    VERSION,
    Stop,
    assert_issuer_for_sale,
    assess,
    digest,
    norm,
    require_tier,
    service,
    timing,
)
from .vault import canonical, contents, fingerprint, read, store, write


def event(o, code, ref=None):
    return Event.objects.create(order=o, code=code, ref=ref)


def enqueue(o, kind, delay=0):
    return Action.objects.get_or_create(
        order=o,
        revision=o.revision,
        kind=kind,
        defaults={"next_check": timezone.now() + timedelta(seconds=delay)},
    )[0]


def halt(o, reason):
    o.step = "refused" if reason.refusal else "hold"
    o.reason = reason.code
    event(o, o.step + "_" + reason.code)


def reading(o, facts, office=None):
    issuer, end = assess(facts, timezone.now())
    assert_issuer_for_sale(issuer)
    address = facts.get("contest_address", "")
    if address:
        # Match printed contest instructions only. A payment box is never evidence.
        allowed = PROFILES[issuer]["mail"]["lines"]
        if norm(address) != norm(" ".join(allowed)):
            raise Stop("conflict")
    o.issuer = issuer
    o.due = datetime.combine(end, time(23, 59), LA)
    o.step = "facts"
    o.reason = ""
    o.profile = PIN
    office = office or offices.intake(issuer)
    offices.validate(issuer, office)
    write(
        o,
        {
            "office": office,
            "facts": facts,
            "reading": facts,
            "source_pages": read(o).get("source_pages", {}),
        },
    )
    event(o, "ticket_checked")


def available(facts):
    valid = []
    if settings.MODE == "live":
        issuer, _ = assess(facts, timezone.now())
        assert_issuer_for_sale(issuer)
    for tier in PRICES:
        try:
            if settings.MODE == "live":
                require_tier(issuer, tier)
            timing(facts, tier, timezone.now())
        except Stop as exc:
            if exc.code not in ("timing", "service"):
                raise
        else:
            valid.append(tier)
    return valid


def verified_key(email):
    return fingerprint("email:" + email.strip().casefold()) if email.strip() else ""


def send_code(o, email, purpose):
    target = verified_key(email)
    if not target:
        raise Stop("service")
    Challenge.objects.filter(order=o, purpose=purpose, consumed=False).update(consumed=True)
    code = f"{secrets.randbelow(1_000_000):06d}"
    c = Challenge.objects.create(
        order=o,
        purpose=purpose,
        expires=timezone.now() + timedelta(minutes=10),
        target=target,
        code=fingerprint(f"{purpose}:{o.id}:{code}"),
    )
    event(o, "code_requested")
    return c, code


def check_code(o, cid, code, purpose):
    c = (
        Challenge.objects.select_for_update()
        .filter(
            order=o, pk=cid, purpose=purpose, consumed=False, expires__gt=timezone.now(), attempts__lt=5
        )
        .first()
    )
    if not c:
        return False
    c.attempts += 1
    if not hmac.compare_digest(c.code, fingerprint(f"{purpose}:{o.id}:{code}")):
        c.save(update_fields=["attempts"])
        return False
    if c.target != verified_key(read(o)["driver"]["email"]):
        return False
    c.consumed = True
    c.save()
    o.verified = c.target
    o.access = uuid.uuid4()
    event(o, "email_verified")
    return True


def binding(o, d):
    # V9-EVIDENCE-BYTE-BINDING. Rehash every stored input, including the final PDF.
    parts = []
    for art in o.files.all():
        raw = contents(art)
        parts.append([str(art.pk), art.role, art.position, digest(raw)])
    payload = {
        "order": str(o.id),
        "rev": o.revision,
        "environment": o.environment,
        "facts": d["facts"],
        "driver": d["driver"],
        "statement": statement.binding_fields(d),
        "letter_date": d["request_date"],
        "issuer": o.issuer,
        "profile": o.profile,
        "price": o.cents,
        "currency": "usd",
        "tier": o.tier,
        "parts": parts,
        "mail_to": PROFILES[o.issuer]["mail"]["lines"],
        "office": d["office"],
        "deadline": d["timing"]["deadline"],
        "service": service(o.issuer, o.tier),
        "terms": VERSION,
        "email": o.verified,
        "replacement": o.replacement,
    }
    if "mail_provider" in d:
        payload["mail_provider"] = d["mail_provider"]
    return digest(canonical(payload))


def live_price(o, d):
    from . import lob, pilot, providers
    from .policy import live_guard

    manifest = live_guard()
    assert_issuer_for_sale(o.issuer)
    if not o.verified or d.get("mail_provider") != "lob":
        raise Stop("service")
    quote = lob.prepare(o, d, providers.destination(o.issuer))
    row = next(row for row in manifest["tiers"] if row["id"] == o.tier)
    if o.replacement:
        calculation = {"free_replacement": True}
    else:
        calculation = pilot.economics(o.cents, row["base_cents"], quote["cost"], manifest["costs"])
    return quote["cost"], calculation


def make_packet(o, d):
    from .configuration import return_address
    from .policy import mail_provider

    d["mail_provider"] = mail_provider()
    f, driver = d["facts"], d["driver"]
    try:
        return_address(driver)
    except ValueError as exc:
        raise Stop("service") from exc
    if o.profile != PIN or assess(f, timezone.now())[0] != o.issuer:
        raise Stop("conflict")
    if o.verified != verified_key(driver["email"]) or not driver["attested"]:
        raise Stop("service")
    offices.validate(o.issuer, d["office"])
    if not driver["email"] and not d.get("recovery_key"):
        raise Stop("service")
    require_tier(o.issuer, driver["tier"])
    o.tier = driver["tier"]
    o.cents = PRICES[o.tier]
    d["timing"] = timing(f, o.tier, timezone.now())
    d["request_date"] = timezone.localdate().isoformat()
    if o.issuer == "beverly_hills" and (
        not all(driver[k] for k in ("telephone", "plate", "violation"))
        or not o.files.filter(role="signature").exists()
    ):
        raise Stop("service")
    if o.issuer == "ladot" and driver["hardship"] and not o.files.filter(role="evidence").exists():
        raise Stop("service")
    raw, count = packets.render(o, d)
    o.files.filter(role="packet").delete()
    store(o, "packet", raw, "application/pdf")
    d["page_count"] = count
    o.proof = binding(o, d)
    if d["mail_provider"] == "lob":
        from . import lob, providers

        try:
            if settings.MODE == "live":
                live_price(o, d)
            else:
                lob.prepare(o, d, providers.destination(o.issuer))
        except (KeyError, TypeError, ValueError) as exc:
            raise Stop("service") from exc
    o.step = "preview"
    write(o, d)
    event(o, "proof_ready")


def approved(o, d, *, committing=False):
    from .policy import mail_provider

    if settings.MODE != "demo" and d.get("mail_provider", "postalform") != mail_provider():
        raise Stop("service")
    if (
        o.environment != settings.MODE
        or o.profile != PIN
        or o.cents != PRICES.get(o.tier)
        or not o.proof
    ):
        raise Stop("service")
    offices.validate(o.issuer, d["office"])
    if verified_key(d["driver"]["email"]) != o.verified or (
        not o.verified and not d.get("recovery_key")
    ):
        raise Stop("service")
    if settings.MODE == "live":
        assert_issuer_for_sale(o.issuer)
        require_tier(o.issuer, o.tier)
        if not o.verified:
            raise Stop("service")
    if assess(d["facts"], timezone.now(), intake=committing)[0] != o.issuer or o.proof != binding(o, d):
        raise Stop("conflict")
    state = statement.ensure(d)
    if not state.get("chosen_text") or not state.get("chosen_sha256"):
        raise Stop("service")
    approval = o.approvals.filter(
        revision=o.revision,
        terms=VERSION,
        digest=o.proof,
        disclosure_acknowledged=True,
        disclosure_version=DISCLOSURE_VERSION,
        authorship_acknowledged=True,
        authorship_version=AUTHORSHIP_VERSION,
        statement_mode=state.get("chosen_mode", ""),
        final_approved_sha256=state.get("chosen_sha256", ""),
    ).first()
    if not approval or not approval.typed_signature_hash:
        raise Stop("service")
    return timing(
        d["facts"], o.tier, timezone.now(), approved_at=None if committing else approval.created
    )


def approve(
    o,
    proof,
    method,
    *,
    disclosure_acknowledged=False,
    authorship_acknowledged=False,
    typed_signature_name="",
):
    if not (
        settings.INTAKE
        and settings.DISPATCH
        and (settings.AUTHORIZATIONS or o.replacement)
        and permits_new_work()
    ):
        raise Stop("service")
    if not disclosure_acknowledged:
        raise ValueError(
            "I acknowledge Parking Breaker LA is a clerical document-preparation and mailing service, "
            "not a law firm, and provides no legal advice or outcome guarantee."
        )
    if not authorship_acknowledged:
        raise ValueError(
            "Confirm you have reviewed the final statement shown above, that every fact is true and "
            "complete to the best of your knowledge, and that you adopt these exact words as your own "
            "personal statement."
        )
    if o.step != "preview" or not proof or not secrets.compare_digest(o.proof, proof):
        raise Stop("conflict")
    d = read(o)
    if o.replacement and not (
        o.payment == "captured"
        and o.mail == "returned"
        and d.get("return_verified")
        and d.get("correction_verified")
        and not d.get("dispute")
    ):
        raise Stop("service")
    state = statement.ensure(d)
    if not state.get("chosen_text"):
        # verbatim is always the default when no cleaned wording was chosen.
        state = statement.set_choice(d, "original")
    typed = " ".join(str(typed_signature_name or "").split())
    driver_name = " ".join(str((d.get("driver") or {}).get("name", "")).split())
    if not typed or typed.casefold() != driver_name.casefold():
        raise ValueError(
            "Type your full name exactly as it appears on the letter to adopt this statement "
            "as your electronic signature."
        )
    chosen = state.get("chosen_text", "")
    mode = state.get("chosen_mode", "")
    if not chosen or mode not in ("verbatim", "cleaned_adopted", "cleaned_edited"):
        raise Stop("service")
    if mode == "verbatim":
        if chosen != state.get("original"):
            raise Stop("conflict")
    else:
        if state.get("status") != "ok" or not state.get("suggestion"):
            raise Stop("conflict")
        if mode == "cleaned_adopted" and chosen != state.get("suggestion"):
            raise Stop("conflict")
    typed_hash = fingerprint("statement-signature:" + str(o.pk) + ":" + norm(typed))
    with transaction.atomic():
        Approval.objects.create(
            order=o,
            revision=o.revision,
            digest=proof,
            terms=VERSION,
            disclosure_acknowledged=True,
            disclosure_version=DISCLOSURE_VERSION,
            authorship_acknowledged=True,
            authorship_version=AUTHORSHIP_VERSION,
            statement_mode=mode,
            original_sha256=state.get("original_sha256", ""),
            suggested_sha256=state.get("suggestion_sha256", ""),
            final_approved_sha256=state.get("chosen_sha256", ""),
            typed_signature_hash=typed_hash,
            method=method,
        )
        from .ai_log import save_articulation_record

        save_articulation_record(
            order=o,
            revision=o.revision,
            original_text=state.get("original", ""),
            formalized_text=state.get("suggestion", ""),
            approved_text=chosen,
            check_json=statement.check_summary(d),
            mode=mode,
        )
        schedule = approved(o, d, committing=True)
        if settings.MODE == "live":
            # The background refresh must agree before reserving money. Never
            # perform a public HTTP fetch under the customer's approval lock.
            from .monitor import ready_for_intake

            if not ready_for_intake():
                raise Stop("service")
            offices.confirm_current(o.issuer, d["office"])
            from .pilot import reserve

            cost, calculation = live_price(o, d)
            reserve(o, cost, calculation)
            d["dispatch_window"] = schedule
            write(o, d)
        identity = fingerprint(o.issuer + ":" + d["facts"]["number"].upper())
        try:
            with transaction.atomic():
                o.identity = identity
                o.step = "processing"
                o.save()
        except IntegrityError as exc:
            raise Stop("duplicate") from exc
        event(o, "replacement_approved" if o.replacement else "approved")
        if o.replacement:
            enqueue(o, "quote")
        else:
            o.payment = "authorizing"
            enqueue(o, "authorize")
        o.save()


def prepare_replacement(o):
    if o.step != "receipt" or o.mail != "returned" or o.replacement or o.payment != "captured":
        raise Stop("service")
    d = read(o)
    if d.get("dispute") or not d.get("return_verified") or not d.get("correction_verified"):
        raise Stop("service")
    timing(d["facts"], o.tier, timezone.now())
    store(o, "original", contents(o.files.get(role="packet")), "application/pdf")
    d["original"] = {
        "approval": o.proof,
        "office": d["office"],
        "submitted_office": d.pop("submitted_office", None),
        "checks": d.pop("checks", {}),
        "address": d["driver"],
        "service": o.tier,
        "provider": d.pop("mail_id", None),
        "tracking": d.pop("tracking", ""),
        "posting": d.pop("posting", None),
        "accepted_at": d.pop("accepted_at", None),
    }
    if settings.MODE == "live":
        from .models import OfficeCheck

        row = OfficeCheck.objects.filter(issuer=o.issuer).first()
        if not row or not offices.fresh(row.checked, timezone.now()):
            raise Stop("source")
        offices.validate(o.issuer, row.evidence)
        d["office"] = row.evidence
    o.closed = None
    o.replacement = True
    o.revision += 1
    o.proof = ""
    o.alert = ""
    o.step = "details"
    write(o, d)
    event(o, "replacement_opened")
    o.save()
