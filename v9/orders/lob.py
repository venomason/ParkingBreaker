"""Lob letters. Upload the approved bytes once and reconcile by their durable operation."""

import io
import json
import os
import re
from datetime import date, timedelta

from django.conf import settings
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from lob_python.api_client import ApiClient
from lob_python.configuration import Configuration

from .configuration import return_address
from .policy import digest, live_guard, lob_rate_key, service
from .vault import contents

VERSION = "2020-02-11"


def check(ok):
    if not ok:
        raise ValueError("Unverified Lob operation")


def credentials():
    live_guard()
    key = os.environ.get("PB_LOB_KEY", "")
    check(settings.MODE in ("test", "live") and re.fullmatch(settings.MODE + r"_[a-zA-Z0-9_-]+", key))
    return key


def api(path, *, fields=None, pdf=None, operation=None, query=None):
    config = Configuration(username=credentials(), password="")
    config.retries = 0
    headers = {"Lob-Version": VERSION}
    files = None
    if fields is not None:
        check(path == "/letters" and pdf and operation)
        document = io.BytesIO(pdf)
        document.name = "approved.pdf"
        files = {"file": [document]}
        headers.update({"Content-Type": "multipart/form-data", "Idempotency-Key": operation})
    with ApiClient(config) as client:
        response = client.call_api(
            path,
            "POST" if fields is not None else "GET",
            query_params=query or [],
            header_params=headers,
            post_params=list((fields or {}).items()),
            files=files,
            auth_settings=["basicAuth"],
            _preload_content=False,
            _request_timeout=25,
        )
        try:
            check(response.status in (200, 201))
            return json.loads(response.data)
        finally:
            response.release_conn()


def address(value):
    out = {
        "name": value["name"],
        "address_line1": value["line1"],
        "address_city": value["city"],
        "address_state": value["state"],
        "address_zip": value["postal_code"],
        "address_country": "US",
    }
    if value.get("line2"):
        out["address_line2"] = value["line2"]
    return out


def options(o):
    method = service(o.issuer, o.tier)
    # Use the explicit receipt add-on only for LADOT. Never substitute a physical card.
    check(method in ("standard", "certified"))
    # V9-MAIL-NO-REJECTION-GROUNDS: the mailed piece is the customer's own
    # submission. Print plain black-and-white, single-sided, and place the
    # address block on the first page of the customer's letter instead of
    # Lob's inserted blank address/cover page (no commercial cover, no color,
    # no separate Lob-branded address sheet). The letter renderer reserves the
    # top box so Lob's address/barcode block never covers the customer's text.
    attrs = {
        "color": False,
        "double_sided": False,
        "address_placement": "top_first_page",
        "mail_type": "usps_first_class",
        "use_type": "operational",
    }
    if method == "certified":
        attrs["extra_service"] = lob_rate_key(o.issuer, o.tier)
    return attrs


def rate(issuer, tier, proof_pages):
    if settings.MODE == "test":
        return 0
    check(settings.MODE == "live")
    rates = json.loads(os.environ["PB_LOB_RATES"])
    check(date.fromisoformat(rates["valid_until"]) >= timezone.localdate())
    cents = rates[lob_rate_key(issuer, tier)][str(proof_pages)]
    check(type(cents) is int and cents > 0)
    return cents


def prepare(o, d, recipient):
    credentials()
    opts = options(o)
    # V9-NO-OPERATOR-ADDRESS-ON-MAIL: envelope sender is this order's customer address.
    sender = address(return_address(d["driver"]))
    check(1 <= d["page_count"] <= 16)
    # top_first_page prints the address/barcode block on the customer's first
    # page rather than inserting a Lob address page. A Certified job may still
    # add one carrier cover page; account for it in the proof count.
    proof_pages = d["page_count"] + (1 if opts.get("extra_service") else 0)
    cost = rate(o.issuer, o.tier, proof_pages)
    check(cost <= min(int(os.environ["PB_MAX_POSTAGE_CENTS"]), o.cents))
    return {
        "provider": "lob",
        "mode": settings.MODE,
        "proof": o.proof,
        "proof_pages": proof_pages,
        "cost": cost,
        "to": address(recipient),
        "from": sender,
        "options": opts,
        "packet": o.files.get(role="packet").digest,
    }


def quote(o, d, recipient):
    return {**prepare(o, d, recipient), "expires": (timezone.now() + timedelta(minutes=10)).isoformat()}


def create_request(o, d, a, recipient):
    quote = dict(d["quote"])
    check(parse_datetime(quote.pop("expires")) > timezone.now() + timedelta(seconds=30))
    check(quote == prepare(o, d, recipient))
    pdf = contents(o.files.get(role="packet"))
    check(digest(pdf) == quote["packet"])
    fields = {
        **quote["options"],
        "to": quote["to"],
        "from": quote["from"],
        "metadata": {
            "operation": str(a.pk),
            "order": str(o.pk),
            "proof": o.proof,
            "packet": quote["packet"],
        },
    }
    return fields, pdf


def identifier(remote):
    check(isinstance(remote, str) and re.fullmatch("ltr_[a-zA-Z0-9]{8,64}", remote))
    return remote


def retrieve(remote):
    return api("/letters/" + identifier(remote))


def find(operation):
    data = api("/letters", query=[("metadata[operation]", str(operation)), ("limit", "2")])
    check(data["object"] == "list" and len(data["data"]) == 1 and not data.get("next_url"))
    obj = data["data"][0]
    check(obj["metadata"]["operation"] == str(operation))
    return identifier(obj["id"])


def match_address(expected, actual):
    def normalize(value):
        s = " ".join((value or "").upper().replace(".", "").split())
        return s.replace("P O BOX ", "PO BOX ")

    check(actual["address_country"] in ("US", "UNITED STATES"))
    for key in ("name", "address_line1", "address_line2", "address_city", "address_state"):
        check(normalize(expected.get(key)) == normalize(actual.get(key)))
    requested = expected["address_zip"]
    check(
        actual["address_zip"] == requested
        or (len(requested) == 5 and actual["address_zip"].startswith(requested + "-"))
    )


def result(o, d, res, operation, expected=None):
    quote = d["quote"]
    check(quote["mode"] == settings.MODE and quote["proof"] == o.proof and quote["provider"] == "lob")
    remote = identifier(res["id"])
    check(expected is None or expected == remote)
    check(res["object"] == "letter" and res.get("deleted", False) is False)
    check(res.get("mode", settings.MODE) == settings.MODE)
    check(
        res["metadata"]
        == {"order": str(o.pk), "operation": str(operation), "proof": o.proof, "packet": quote["packet"]}
    )
    check(quote["options"] == options(o))
    for k, v in quote["options"].items():
        check(res[k] == v and type(res[k]) is type(v))
    check(res.get("extra_service") == quote["options"].get("extra_service"))
    for who in ("to", "from"):
        match_address(quote[who], res[who])
    status = res["status"]
    # Lob's Print & Mail API still returns 200 OK and creates the letter when a
    # Lob Credits threshold refill misses and the piece lands on Funding Hold.
    # A held letter is never accepted mailing evidence and must never be captured.
    funding = res.get("lob_credits_funding_status")
    held = status in ("funding_hold", "waiting_for_funds") or (
        isinstance(funding, str) and funding not in ("", "cleared")
    )
    check(
        status in ("processed", "rendered", "created", "queued", "funding_hold", "waiting_for_funds")
        and not res.get("failure_reason")
    )
    if status == "rendered" and not held:
        check(
            res["carrier"] == "USPS"
            and isinstance(res["thumbnails"], list)
            and len(res["thumbnails"]) == quote["proof_pages"]
        )
    # A rendered test proof has no USPS scan. It must never become real posting evidence.
    outcome = "submitted"
    if status == "rendered" and settings.MODE == "test" and not held:
        outcome = "accepted"
    if status == "rendered" and settings.MODE == "live" and not held:
        events = res.get("tracking_events") or []
        names = {e["name"] for e in events if e.get("type") in ("normal", "certified")}
        if "Returned to Sender" in names:
            outcome = "returned"
        elif "Delivered" in names:
            outcome = "delivered"
        elif names & {
            "In Transit",
            "In Local Area",
            "Processed for Delivery",
            "Re-Routed",
            "Pickup Available",
        }:
            outcome = "in_transit"
    result = {"mail_id": remote, "status": outcome, "tracking": res.get("tracking_number") or ""}
    # Keep only the verified Lob response fields. Never reconstruct this proof from a later profile.
    actual = res["to"]
    result["recipient"] = {
        "name": actual["name"],
        "line1": actual["address_line1"],
        "line2": actual.get("address_line2") or "",
        "city": actual["address_city"],
        "state": actual["address_state"],
        "postal_code": actual["address_zip"],
        "countryCode": "US",
    }
    if settings.MODE == "live" and status == "rendered" and not held and o.tier == "P3000":
        from .correspondence import TRACKING

        result["scans"] = [
            {"id": e["id"], "name": e["name"]}
            for e in events
            if e.get("type") == "certified"
            and e.get("name") in TRACKING
            and re.fullmatch("[A-Za-z0-9_-]{1,100}", e.get("id", ""))
        ]
    return result
