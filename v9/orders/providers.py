"""No network in demo. Test credentials and effects are kept separate."""

import os
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

import httpx
import stripe
from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import lob
from .configuration import return_address
from .policy import PROFILES, live_guard, mail_provider, service
from .vault import contents


class Unknown(Exception):
    pass


class Unavailable(Exception):
    pass


class NotSubmitted(Exception):
    """Dispatch failed before the create-letter request could be attempted."""


def require(result):
    if not result:
        raise Unknown


def key(name, prefix):
    live_guard()
    if settings.MODE == "demo":
        raise Unavailable
    value = os.environ.get("PB_" + name, "")
    if not value.startswith(prefix + "_" + settings.MODE + "_"):
        raise Unavailable
    return value


def validate_intent(o, d, intent, expected_id):
    # Stripe's SDK exposes StripeObject, which supports indexed metadata access.
    try:
        require(
            bool(expected_id)
            and intent.id == expected_id
            and intent.livemode is (settings.MODE == "live")
            and intent.capture_method == "manual"
            and intent.amount == o.cents
            and intent.currency == "usd"
            and intent.metadata["order"] == str(o.pk)
            and intent.metadata["proof"] == d.get("original", {}).get("approval", o.proof)
        )
    except (AttributeError, KeyError, TypeError) as exc:
        raise Unknown from exc


# The installed SDK's default API removed explicit payment_method_types.
# Retain the tested card-only manual-capture contract when SDK versions change.
STRIPE_VERSION = "2025-09-30.clover"


def stripe_client():
    return stripe.StripeClient(
        key("STRIPE_KEY", "sk"), stripe_version=STRIPE_VERSION, max_network_retries=0
    )


def current_intent(o, d):
    client = stripe_client()
    intent = client.v1.payment_intents.retrieve(d["pi"], {"expand": ["latest_charge"]})
    validate_intent(o, d, intent, d["pi"])
    return intent


def pay(o, d, action):
    kind = action.kind
    if settings.MODE == "demo":
        if kind in ("authorize", "verify"):
            return {
                "status": "authorized",
                "expires": timezone.now() + timedelta(days=5),
                "pi": "local-" + str(o.pk),
            }
        return {"status": {"capture": "captured", "cancel": "canceled", "refund": "refunded"}[kind]}
    client = stripe_client()
    options = {"idempotency_key": str(action.pk)}
    intents = client.v1.payment_intents
    if kind == "authorize":
        if not os.environ.get("PB_STRIPE_PUBLIC", "").startswith("pk_" + settings.MODE + "_"):
            raise Unavailable
        intent = intents.create(
            {
                "amount": o.cents,
                "currency": "usd",
                "capture_method": "manual",
                "payment_method_types": ["card"],
                "metadata": {
                    "order": str(o.pk),
                    "revision": str(o.revision),
                    "proof": o.proof,
                    "operation": str(action.pk),
                },
            },
            options=options,
        )
        validate_intent(o, d, intent, intent.id)
        require(intent.metadata["operation"] == str(action.pk))
    else:
        intent = current_intent(o, d)
    if kind == "refund":
        require(intent.status == "succeeded" and intent.amount_received == o.cents)
        charge = intent.latest_charge
        require(
            charge.payment_intent == intent.id
            and charge.amount == o.cents
            and charge.currency == "usd"
            and not charge.disputed
        )
        if charge.refunded and charge.amount_refunded == o.cents:
            return {"status": "refunded"}
        require(not charge.amount_refunded and action.created >= timezone.now() - timedelta(hours=23))
        ref = client.v1.refunds.create({"payment_intent": intent.id, "amount": o.cents}, options=options)
        require(
            ref.status == "succeeded"
            and ref.amount == o.cents
            and ref.payment_intent == intent.id
            and ref.currency == "usd"
        )
        return {"status": "refunded"}
    reference = intent.id
    if kind == "cancel" and intent.status not in ("succeeded", "canceled"):
        intent = intents.cancel(intent.id, options=options)
    if kind == "capture" and intent.status == "requires_capture":
        require(intent.amount_capturable == o.cents)
        limit = intent.latest_charge.payment_method_details.card.capture_before
        require(limit > timezone.now().timestamp() + 1800)
        intent = intents.capture(intent.id, {"amount_to_capture": o.cents}, options=options)
    validate_intent(o, d, intent, reference)
    return payment_result(o, d, intent, kind)


def payment_result(o, d, intent, kind):
    if intent.status == "succeeded":
        require(
            intent.id == d.get("pi", intent.id)
            and intent.amount_received == o.cents
            and intent.currency == "usd"
        )
        return {"status": "captured", "pi": intent.id}
    if intent.status == "canceled":
        return {"status": "canceled"}
    if kind in ("authorize", "lookup_authorize") and intent.status == "requires_payment_method":
        require(intent.client_secret)
        return {"status": "needs_card", "pi": intent.id, "client_secret": intent.client_secret}
    if intent.status == "requires_capture" and kind in ("verify", "lookup_authorize"):
        require(intent.amount_capturable == o.cents)
        expires = datetime.fromtimestamp(
            intent.latest_charge.payment_method_details.card.capture_before, UTC
        )
        return {"status": "authorized", "expires": expires, "pi": intent.id}
    if kind == "verify" and intent.status in (
        "requires_payment_method",
        "processing",
        "requires_action",
        "requires_confirmation",
    ):
        return {"status": "awaiting"}
    raise Unknown


def destination(issuer):
    lines = PROFILES[issuer]["mail"]["lines"]
    city, end = lines[-1].split(", ")
    state, zip_code = end.split()
    return {
        "name": lines[0],
        "line1": lines[-2],
        "line2": lines[1] if len(lines) == 4 else "",
        "city": city,
        "state": state,
        "postal_code": zip_code,
        "countryCode": "US",
    }


def mail_options(o):
    method = service(o.issuer, o.tier)
    # V9-MAIL-NO-REJECTION-GROUNDS: same plain-letter treatment on the optional
    # alternate provider. Black-and-white only, no standalone commercial address
    # cover page; the customer's letter carries their own address block.
    # Lob (and PostalForm when selected as the sole env provider) use certified
    # without a physical green card.
    return {
        "mail_class": "usps_first_class",
        "color": False,
        "double_sided": False,
        "standalone_address_page": False,
        "certified": method != "standard",
    }


def api(verb, path, **kwargs):
    secret = key("POSTALFORM_KEY", "pf")
    r = httpx.request(
        verb,
        "https://projects.postalform.com/api/v1/" + path,
        headers={"Authorization": "Bearer " + secret, **kwargs.pop("headers", {})},
        timeout=20,
        **kwargs,
    )
    return r.raise_for_status().json()


def quote(o, d):
    if settings.MODE == "demo":
        return {"quote_id": "local", "cost": 0}
    try:
        require(d.get("mail_provider", "postalform") == mail_provider())
        if mail_provider() == "lob":
            return lob.quote(o, d, destination(o.issuer))
        pdf = contents(o.files.get(role="packet"))
        intent = api(
            "POST",
            "documents/upload-intent",
            json={
                "content_type": "application/pdf",
                "byte_size": len(pdf),
                "page_count": d["page_count"],
            },
        )
        url = urlsplit(intent["upload_url"])
        require(
            url.scheme == "https"
            and url.hostname in os.environ.get("PB_UPLOAD_HOSTS", "").split(",")
            and url.port in (None, 443)
        )
        httpx.put(
            intent["upload_url"], content=pdf, headers={"Content-Type": "application/pdf"}, timeout=30
        ).raise_for_status()
        doc = intent["document_id"]
        require(re.fullmatch(r"[a-zA-Z0-9_-]+", doc))
        api("POST", f"documents/{doc}/complete", json={"page_count": d["page_count"]})
        q = api("POST", "letters/quotes", json={"document_id": doc, **mail_options(o)})
        ceiling = int(os.environ.get("PB_MAX_POSTAGE_CENTS", "0"))
        require(type(q["price_cents"]) is int and 0 < q["price_cents"] <= min(ceiling, o.cents))
        require(q["currency"] == "usd" and q["mailpiece_type"] == "letter")
        require(re.fullmatch(r"[A-Za-z0-9_-]+", q["quote_id"]))
        require(parse_datetime(q["expires_at"]) > timezone.now() + timedelta(minutes=1))
        return {
            "quote_id": q["quote_id"],
            "cost": q["price_cents"],
            "document": doc,
            "expires": q["expires_at"],
            "options": mail_options(o),
            "proof": o.proof,
        }
    except Exception as exc:
        raise Unavailable from exc


def check_dispatch_payment(o, d):
    payment = current_intent(o, d)
    if o.replacement:
        charge = payment.latest_charge
        require(
            payment.status == "succeeded"
            and payment.amount_received == o.cents
            and charge.payment_intent == payment.id
            and charge.amount == o.cents
            and charge.currency == "usd"
            and not charge.disputed
            and not charge.amount_refunded
            and not charge.refunded
        )
    else:
        require(
            payment.status == "requires_capture"
            and payment.amount_capturable == o.cents
            and payment.latest_charge.payment_method_details.card.capture_before
            > timezone.now().timestamp() + 2100
        )


def dispatch_request(o, d, a):
    try:
        require(d["quote"]["proof"] == o.proof and d["quote"]["options"] == mail_options(o))
        require(parse_datetime(d["quote"]["expires"]) > timezone.now() + timedelta(seconds=30))
        require(0 < d["quote"]["cost"] <= min(int(os.environ["PB_MAX_POSTAGE_CENTS"]), o.cents))
        check_dispatch_payment(o, d)
        # V9-NO-OPERATOR-ADDRESS-ON-MAIL: envelope sender is this order's customer address.
        sender = return_address(d["driver"])
        return {
            "quote_id": d["quote"]["quote_id"],
            "sender": sender,
            "recipient": destination(o.issuer),
            "metadata": {"order": str(o.pk), "proof": o.proof, "operation": str(a.pk)},
        }
    except Exception as exc:
        raise NotSubmitted from exc


def send(o, d, a):
    if settings.MODE == "demo":
        return {
            "mail_id": "local-" + str(a.pk),
            "status": "accepted",
            "tracking": "SAMPLE-" + str(a.pk)[:8].upper() if o.tier == "P3000" else "",
        }
    if d.get("mail_provider") == "lob":
        if a.kind == "send":
            try:
                require(mail_provider() == "lob")
                fields, raw = lob.create_request(o, d, a, destination(o.issuer))
                check_dispatch_payment(o, d)
            except Exception as exc:
                raise NotSubmitted from exc
            res = lob.api("/letters", fields=fields, pdf=raw, operation=str(a.pk))
            return lob.result(o, d, res, str(a.pk))
        operation = o.actions.get(kind="send", revision=o.revision).pk
        return lob.result(o, d, lob.retrieve(d["mail_id"]), operation, d["mail_id"])
    if a.kind == "send":
        if mail_provider() != "postalform":
            raise NotSubmitted
        body = dispatch_request(o, d, a)
        # After this boundary even a transport error can mean the provider has the job.
        res = api("POST", "letters", headers={"Idempotency-Key": str(a.pk)}, json=body)
    else:
        require(re.fullmatch("[a-zA-Z0-9_-]+", d["mail_id"]))
        res = api("GET", "letters/" + d["mail_id"])
    return letter_result(o, d, res, None if a.kind == "send" else d["mail_id"])


def letter_result(o, d, res, expected_id):
    require(
        res["mode"] == settings.MODE
        and re.fullmatch("[A-Za-z0-9_-]+", res["id"])
        and res.get("document_id", d["quote"]["document"]) == d["quote"]["document"]
        and res.get("quote_id", d["quote"]["quote_id"]) == d["quote"]["quote_id"]
        and res["object"] == "letter"
        and res["currency"] == "usd"
        and res["price_cents"] == d["quote"]["cost"]
    )
    require(res["metadata"]["proof"] == o.proof and res["metadata"]["order"] == str(o.pk))
    if expected_id is not None:
        require(res["id"] == expected_id)
    require(isinstance(res["status"], str))
    return {"mail_id": res["id"], "status": res["status"], "tracking": res.get("tracking_number") or ""}
