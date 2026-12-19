"""Durable effects. Never repeat an uncertain external mutation on lease expiry."""

import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import formalize, offices, posting, providers, reader, recovery, statement
from .configuration import permits_new_work
from .models import Action, Order
from .policy import Stop, assert_issuer_for_sale, assess
from .service import approved, enqueue, event, halt, reading
from .vault import read, write


def hold(o, reason):
    if o.step == "hold" and o.alert == reason:
        return
    o.step = "hold"
    o.alert = reason
    event(o, "alert_" + reason)


def no_send(o, reason):
    o.reason = reason
    if o.payment == "authorized" and o.mail == "none":
        o.step = "processing"
        enqueue(o, "cancel")
    else:
        hold(o, reason)


def margin(o, minutes=30):
    return bool(o.expires and o.expires > timezone.now() + timedelta(minutes=minutes))


def check(o, d, a):
    if o.environment != settings.MODE or o.revision != a.revision:
        raise Stop("service")
    if a.kind == "articulate":
        state = statement.ensure(d)
        if o.step != "statement" or not state.get("original"):
            raise Stop("service")
        return
    if a.kind in ("authorize", "quote", "send"):
        approved(o, d)
        if settings.MODE == "live" and not permits_new_work():
            raise Stop("service")
        if not settings.DISPATCH:
            raise Stop("service")
        if a.kind == "authorize":
            if (
                not settings.AUTHORIZATIONS
                or o.payment != "authorizing"
                or o.replacement
                or not permits_new_work()
            ):
                raise Stop("payment")
        elif o.replacement:
            if not (
                o.payment == "captured"
                and o.mail == "returned"
                and d.get("correction_verified")
                and d.get("return_verified")
                and not d.get("dispute")
            ):
                raise Stop("service")
        elif not (o.payment == "authorized" and o.mail == "none" and margin(o, 35)):
            raise Stop("payment")
    if a.kind == "capture" and not (
        o.mail in ("accepted", "delivered")
        and o.payment == "authorized"
        and margin(o)
        and not o.replacement
    ):
        raise Stop("payment")
    if a.kind == "cancel" and not (o.mail == "none" and o.payment == "authorized" and not o.replacement):
        raise Stop("payment")
    if a.kind == "refund" and o.payment != "captured":
        raise Stop("payment")
    if a.kind == "verify" and o.payment != "needs_card":
        raise Stop("payment")


def perform(o, d, a):
    if a.kind == "articulate":
        state = statement.ensure(d)
        outcome = formalize.perform_cleanup(
            state.get("original", ""),
            order=o,
            revision=o.revision,
            attempts=int(state.get("attempts", 0) or 0),
        )
        return {
            "status": outcome.status,
            "suggestion": outcome.suggestion,
            "check": outcome.check,
        }
    if a.kind.startswith("lookup_"):
        return recovery.lookup(o, d, a)
    if a.kind.startswith("reconcile_"):
        return recovery.observe(o, d, a)
    if a.kind == "read":
        from .monitor import pause_reader, reader_paused

        if reader_paused():
            raise Stop("reader_billing")
        try:
            facts = reader.extract(o)
        except Stop as failure:
            if failure.code == "reader_billing":
                pause_reader()
            raise
        issuer, _ = assess(facts, timezone.now())
        assert_issuer_for_sale(issuer)
        return facts, offices.intake(issuer)
    if a.kind == "quote":
        return providers.quote(o, d)
    if a.kind in ("send", "track"):
        return providers.send(o, d, a)
    return providers.pay(o, d, a)


def later(a, sec):
    a.status = "ready"
    a.next_check = timezone.now() + timedelta(seconds=sec)


def apply_result(o, d, a, result):
    a.status = "done"
    if a.kind == "articulate":
        outcome = type("Outcome", (), result)()
        statement.apply_outcome(d, outcome)
        write(o, d)
        event(o, "statement_cleanup_" + str(result.get("status", "error"))[:24])
        return
    if a.kind.startswith("reconcile_"):
        return recovery.reconcile(o, a, result)
    kind = a.kind.removeprefix("lookup_")
    operation = str(a.pk)
    if a.kind.startswith("lookup_"):
        prior = o.actions.get(kind=kind, revision=o.revision, status="unknown")
        operation = str(prior.pk)
        prior.status = "reconciled"
        prior.save(update_fields=["status"])
        if o.alert == kind + "_uncertain":
            o.alert = ""
            o.step = "processing"
        event(o, kind + "_reconciled")
    if kind in ("authorize", "send"):
        hint = d.get("recovery_refs", {}).pop(operation, None)
        if hint and hint != result.get("pi" if kind == "authorize" else "mail_id", hint):
            raise providers.Unknown
    if a.kind == "read":
        reading(o, *result)
        return
    if a.kind == "quote":
        d["quote"] = result
        enqueue(o, "send")
    elif kind in ("send", "track"):
        status = result["status"]
        from .correspondence import enqueue_scans

        d["mail_id"] = result["mail_id"]
        enqueue_scans(o, d, result)
        if kind == "send":
            if settings.MODE == "live" and not result.get("recipient"):
                raise providers.Unknown
            d["submitted_office"] = {
                "recipient": result.get("recipient") or providers.destination(o.issuer),
                "mail_id": result["mail_id"],
                "proof": o.proof,
                "observed": timezone.now().isoformat(),
                "source": "lob" if result.get("recipient") else "simulation",
            }
        if status in (
            "queued",
            "scheduled",
            "document_preparing",
            "document_prepared",
            "submitted",
            "submission_pending",
        ):
            if o.mail in ("none", "returned", "submitted") or a.kind == "lookup_send":
                o.mail = "submitted"
                if kind == "send":
                    enqueue(o, "track", 15)
                else:
                    # Webhooks can wake this read early. Avoid minute-by-minute
                    # polling through weekends and extended postal delays.
                    later(a, 60 if a.attempts < 10 else 300 if a.attempts < 36 else 1800)
                if not o.replacement and not margin(o, 45):
                    hold(o, "awaiting_mail")
            else:
                raise providers.Unknown
        elif status in ("accepted", "in_transit", "delivered", "delivered_estimated"):
            if o.alert in ("track_uncertain", "confirm_send", "awaiting_mail", "missing_delivery"):
                o.alert = ""
                o.step = "receipt" if o.payment == "captured" else "processing"
            posting.observe(o, d, status, result.get("tracking"))
            if (kind == "send" or o.mail == "submitted") and not o.replacement:
                o.mail = "delivered" if status == "delivered" else "accepted"
                if not margin(o):
                    hold(o, "expiry")
                else:
                    enqueue(o, "capture")
            else:
                o.mail = "delivered" if status == "delivered" or o.mail == "delivered" else "accepted"
                if o.replacement:
                    o.step = "receipt"
                if status == "delivered" and o.payment == "captured" and not o.alert:
                    o.closed = timezone.now()
            if settings.MODE != "demo":
                if kind == "send":
                    enqueue(o, "track", 300)
                elif status != "delivered" and a.attempts < 400:
                    later(a, 3600)
                elif status != "delivered":
                    hold(o, "missing_delivery")
        elif status == "returned":
            o.closed = None
            o.mail = "returned"
            o.alert = "returned"
            o.step = "receipt"
            d["return_verified"] = True
            if o.payment != "captured":
                hold(o, "return_payment")
        else:
            hold(o, "mail_reconcile")
    else:
        s = result["status"]
        if s == "awaiting":
            if a.attempts < 120:
                later(a, 15)
            else:
                hold(o, "payment_reconcile")
            return
        if s == "captured" and (a.kind != "capture" or o.mail not in ("accepted", "delivered")):
            if result.get("pi"):
                d["pi"] = result["pi"]
            o.payment = "captured"
            if o.mail == "none":
                hold(o, "unexpected_capture")
                enqueue(o, "refund")
            else:
                hold(o, "payment_reconcile")
        elif s == "authorized":
            o.expires = result["expires"]
            o.payment = s
            o.step = "processing"
            d["pi"] = result["pi"]
            d.pop("client_secret", None)
            enqueue(o, "quote")
        elif s == "needs_card":
            o.payment = s
            o.step = "payment"
            d.update(pi=result["pi"], client_secret=result["client_secret"])
            enqueue(o, "verify", 15)
        elif s == "captured":
            o.payment = s
            o.step = "receipt"
            o.alert = ""
            if settings.MODE == "demo" or o.mail == "delivered":
                o.closed = timezone.now()
        elif s in ("canceled", "refunded"):
            o.payment = s
            if s == "canceled" and o.mail != "none":
                hold(o, "collection_shortfall")
                return
            o.step = "receipt"
            o.alert = ""
            o.closed = timezone.now()
            if s == "canceled":
                o.identity = ""
        else:
            raise providers.Unknown
    write(o, d)
    event(o, a.kind + "_" + str(result.get("status", "ok"))[:35])


def uncertain(o, a):
    a.status = "unknown"
    if a.kind == "send":
        o.mail = "pending"
    elif a.kind in ("authorize", "capture", "refund", "cancel", "verify"):
        o.payment = "unknown"
    hold(o, a.kind + "_uncertain")
    if settings.MODE != "demo":
        recovery.classify_unknown(o, a, read(o))


def run_one():
    now = timezone.now()
    with transaction.atomic():
        a = (
            Action.objects.select_related("order")
            .select_for_update(skip_locked=True)
            .filter(
                order__environment=settings.MODE, status__in=["ready", "running"], next_check__lte=now
            )
            .exclude(
                order_id__in=Action.objects.filter(status="running", next_check__gt=now).values(
                    "order_id"
                )
            )
            .order_by("next_check", "created")
            .first()
        )
        if not a:
            return False
        o = a.order
        if a.revision != o.revision:
            a.status = "canceled"
            a.save()
            return True
        if (
            a.status == "running"
            and a.kind not in ("track", "verify")
            and not a.kind.startswith(("reconcile_", "lookup_"))
        ):
            if a.kind == "read":
                halt(o, Stop("reader"))
                a.status = "failed"
            elif a.kind == "articulate":
                d = read(o)
                statement.apply_outcome(
                    d,
                    type(
                        "Outcome",
                        (),
                        {
                            "status": "error",
                            "suggestion": "",
                            "check": {"ok": False, "problem_counts": {}, "fallback": "interrupted"},
                        },
                    )(),
                )
                write(o, d)
                a.status = "failed"
            else:
                uncertain(o, a)
            a.save()
            o.save()
            return True
        try:
            d = read(o)
            check(o, d, a)
        except Exception as exc:  # noqa: BLE001 - persist unresolved effects even on unknown adapter failures
            a.status = "failed"
            code = exc.code if isinstance(exc, Stop) else "integrity"
            if a.kind in ("quote", "send"):
                no_send(o, code)
            else:
                hold(o, code)
            a.save()
            o.save()
            return True
        token = uuid.uuid4()
        a.lease = token
        a.status = "running"
        a.next_check = now + timedelta(minutes=3)
        a.attempts += 1
        a.save()
    # The intent and lease are durable before any remote operation.
    try:
        checked = None
        started = False
        if a.kind in ("authorize", "send"):
            checked = offices.before_effect(o.issuer, d["office"], a.kind)
            check(o, d, a)  # Recheck timing and hold margin after fetching the source.
            if settings.MODE == "live" and a.kind == "send":
                from .pilot import reserve

                reserve(o, d["quote"]["cost"], {}, dispatch=True)
        started = True
        result = perform(o, d, a)
        failure = None
    except Exception as exc:  # noqa: BLE001 - persist unresolved effects even on unknown adapter failures
        failure = exc
    with transaction.atomic():
        o = Order.objects.select_for_update().get(pk=a.order_id)
        a = Action.objects.select_for_update().get(pk=a.pk)
        if a.lease != token or a.status != "running" or a.revision != o.revision:
            return True
        try:
            if failure:
                raise failure
            with transaction.atomic():
                current = read(o)
                if checked:
                    current.setdefault("checks", {})[a.kind] = checked
                    write(o, current)
                apply_result(o, current, a, result)
        except Exception as exc:  # noqa: BLE001 - persist unresolved effects even on unknown adapter failures
            o.refresh_from_db()
            if a.kind == "read":
                halt(o, exc if isinstance(exc, Stop) else Stop("reader"))
                a.status = "failed"
            elif a.kind == "articulate":
                d = read(o)
                statement.apply_outcome(
                    d,
                    type(
                        "Outcome",
                        (),
                        {
                            "status": "error",
                            "suggestion": "",
                            "check": {"ok": False, "problem_counts": {}, "fallback": "error"},
                        },
                    )(),
                )
                write(o, d)
                a.status = "failed"
            elif a.kind in ("authorize", "send") and not started:
                if a.kind == "authorize":
                    o.payment = "none"
                no_send(o, exc.code if isinstance(exc, Stop) else "source")
                a.status = "failed"
            elif a.kind == "quote" or (a.kind == "send" and isinstance(exc, providers.NotSubmitted)):
                no_send(o, "service")
                a.status = "failed"
            elif (
                a.kind in ("track", "verify") or a.kind.startswith(("reconcile_", "lookup_"))
            ) and a.attempts < 6:
                later(a, 60)
            else:
                uncertain(o, a)
        o.save()
        a.save()
        from .correspondence import enqueue_status

        enqueue_status(o)
    return True
