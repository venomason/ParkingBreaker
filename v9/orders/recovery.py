"""Reconcile from durable provider facts, never from a lost client response."""

import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from . import lob, providers
from .service import enqueue, event
from .vault import write


def notice_reference(o, d, provider, obj):
    """Retain a signed pointer for a lost create response. It grants no authority."""
    payment = provider == "stripe"
    source = "authorize" if payment else "send"
    remote_id = obj.get("id")
    if (
        not isinstance(remote_id, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", remote_id)
        or obj.get("object") != ("payment_intent" if payment else "letter")
        or not o.proof
        or not o.approvals.filter(revision=o.revision, digest=o.proof).exists()
    ):
        return False
    action = o.actions.filter(
        kind=source, revision=o.revision, status__in=["running", "unknown"]
    ).first()
    if not action or (obj.get("metadata") or {}).get("operation") != str(action.pk):
        return False
    hints = d.setdefault("recovery_refs", {})
    key = str(action.pk)
    if hints.get(key, remote_id) != remote_id:
        return False
    hints[key] = remote_id
    write(o, d)
    o.save(update_fields=["data"])
    if action.status == "unknown":
        enqueue(o, "lookup_" + source)
    return True


def lookup(o, d, a):
    """Only retrieve the original object. Never replay either create operation."""
    source = a.kind.removeprefix("lookup_")
    providers.require(settings.MODE != "demo" and source in ("authorize", "send"))
    failed = o.actions.get(kind=source, revision=o.revision, status="unknown")
    operation = str(failed.pk)
    if source == "send" and d.get("mail_provider") == "lob":
        providers.require(o.mail == "pending" and not d.get("mail_id"))
        remote = d.get("recovery_refs", {}).get(operation) or lob.find(operation)
        return lob.result(o, d, lob.retrieve(remote), operation, remote)
    remote_id = d["recovery_refs"][operation]
    providers.require(re.fullmatch(r"[A-Za-z0-9_-]{1,100}", remote_id))
    if source == "authorize":
        providers.require(
            o.payment == "unknown" and not d.get("pi") and o.mail == "none" and not o.replacement
        )
        intent = providers.current_intent(o, {**d, "pi": remote_id})
        providers.require(
            intent.metadata["operation"] == operation and intent.capture_method == "manual"
        )
        return providers.payment_result(o, d, intent, a.kind)
    providers.require(o.mail == "pending" and not d.get("mail_id"))
    res = providers.api("GET", "letters/" + remote_id)
    providers.require(res["metadata"].get("operation") == operation)
    return providers.letter_result(o, d, res, remote_id)


def classify_unknown(o, a, d):
    # Only known references can be read. Never repeat an uncertain mutation.
    if a.kind == "send" and d.get("mail_provider") == "lob":
        enqueue(o, "lookup_send", 5)
    elif a.kind in ("authorize", "send") and str(a.pk) in d.get("recovery_refs", {}):
        enqueue(o, "lookup_" + a.kind)
    if a.kind in ("capture", "cancel", "refund", "verify") and d.get("pi"):
        enqueue(o, "reconcile_" + a.kind, 30)
    if a.kind == "track" and d.get("mail_id") and a.attempts < 8:
        a.status = "ready"
        a.next_check = timezone.now() + timedelta(minutes=15)


def observe(o, d, action):
    if settings.MODE == "demo":
        raise providers.Unknown
    intent = providers.current_intent(o, d)
    if intent.status == "succeeded" and intent.amount_received == o.cents:
        charge = intent.latest_charge
        providers.require(
            charge.payment_intent == d["pi"]
            and charge.amount == o.cents
            and charge.currency == "usd"
            and not charge.disputed
        )
        if charge.amount_refunded == o.cents and charge.refunded:
            return {"observed": "refunded"}
        if charge.amount_refunded:
            raise providers.Unknown
        return {"observed": "captured"}
    if intent.status == "canceled":
        return {"observed": "canceled"}
    if intent.status == "requires_capture" and intent.amount_capturable == o.cents:
        return {"observed": "authorized"}
    raise providers.Unknown


def reconcile(o, a, result):
    status = result["observed"]
    source = a.kind.removeprefix("reconcile_")
    accepted = o.mail in ("accepted", "delivered", "returned")
    a.status = "done"
    if status == "captured" and source == "refund":
        # A refund can still be pending. An existing charge is no basis to refund twice.
        raise providers.Unknown
    if status == "authorized":
        # Never release an authorization with possible dispatch or resubmit an unknown capture.
        raise providers.Unknown
    o.actions.filter(kind=source, status="unknown", revision=o.revision).update(status="reconciled")
    o.payment = status
    o.alert = ""
    o.step = "receipt"
    if status == "captured" and o.mail == "none":
        o.alert = "unexpected_capture"
        o.step = "hold"
        enqueue(o, "refund")
    elif status == "captured" and not accepted:
        o.alert = "payment_reconcile"
        o.step = "hold"
    elif status == "canceled" and accepted:
        o.alert = "collection_shortfall"
        o.step = "hold"
    elif status == "canceled" and o.mail == "none":
        o.identity = ""
        o.closed = timezone.now()
    elif status == "refunded" or o.mail == "delivered":
        o.closed = timezone.now()
    if o.mail == "returned" and status == "captured":
        o.alert = "returned"
    event(o, "confirmed_" + status)
