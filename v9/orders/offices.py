"""Evidence for review offices, scoped to the reviewed issuing authority and stage."""

import re
from datetime import UTC, datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from . import sources
from .models import OfficeCheck
from .policy import LA, PIN, PROFILES, Stop, digest

# Hash the relevant instructions, not the navigation, ads or PDF metadata.
# New language needs review even when the old box still appears on the page.
SM_START = "You must request an Initial Review"
SM_END = "Request by Telephone"
SM_WEB = "4223a9d573a03d001e02547e3d28b74f3afb31d5e2e5f86e6d6433f9fa678f6b"
SM_FORM = "220d62eafa297519c5fb07af87dc376436034bf38a34a1972457dbca6e64d98c"
LASD_FORM = "9738933396dabda1fc3cfe8c75dd6243ba09e271250861d3671fee1d26325dd0"
REVIEWED = {"santa_monica": (SM_WEB, SM_FORM), "lasd": (LASD_FORM,)}


def fresh(at, now):
    if (
        not isinstance(at, datetime)
        or not isinstance(now, datetime)
        or timezone.is_naive(at)
        or timezone.is_naive(now)
    ):
        return False
    age = now.astimezone(UTC) - at.astimezone(UTC)
    return (
        timedelta(0) <= age < timedelta(hours=24)
        and now.astimezone(LA).date() == at.astimezone(LA).date()
    )


def pinned_urls(issuer):
    profile = PROFILES.get(issuer)
    urls = profile.get("review_sources") if isinstance(profile, dict) else None
    if not isinstance(urls, (list, tuple)) or not all(isinstance(url, str) for url in urls):
        return ()
    return tuple(urls)


def _fold_quote(text):
    return text.replace("’", "'")


def matches(issuer, quote):
    profile = PROFILES.get(issuer)
    if not isinstance(profile, dict) or not isinstance(quote, str):
        return False
    lines = profile.get("mail", {}).get("lines")
    if not isinstance(lines, (list, tuple)) or not all(isinstance(line, str) for line in lines):
        return False
    expected = " ".join(lines)
    return (
        quote == quote.strip()
        and "\n" not in quote
        and "\r" not in quote
        and "\t" not in quote
        and quote.isprintable()
        and _fold_quote(quote) == _fold_quote(expected)
    )


def valid_sources(issuer, documents):
    if issuer not in REVIEWED or not isinstance(documents, list):
        return False
    if len(documents) != len(REVIEWED[issuer]):
        return False
    urls = pinned_urls(issuer)
    if len(urls) != len(REVIEWED[issuer]) or len(set(urls)) != len(urls):
        return False
    for doc, url, section in zip(documents, urls, REVIEWED[issuer], strict=True):
        if not isinstance(doc, dict):
            return False
        if doc.get("url") != url or doc.get("section") != section:
            return False
        document = doc.get("document")
        if not isinstance(document, str) or not re.fullmatch(r"[0-9a-f]{64}", document):
            return False
    return True


def inspect(issuer):
    if issuer not in REVIEWED:
        raise Stop("source")
    documents = []
    quote = None
    profile = PROFILES[issuer]
    expected_urls = pinned_urls(issuer)
    if len(expected_urls) != len(REVIEWED[issuer]) or len(set(expected_urls)) != len(expected_urls):
        raise Stop("source")
    for i, (url, raw_hash, text) in enumerate(sources.source_text(issuer)):
        if i >= len(REVIEWED[issuer]) or url != expected_urls[i]:
            raise Stop("source")
        if issuer == "santa_monica" and i == 0:
            if text.count(SM_START) != 1 or text.count(SM_END) != 1:
                raise Stop("source")
            text = text[text.index(SM_START) : text.index(SM_END)].strip()
            anchor = "You can request an Initial Review by writing to the following address: "
            quote = " ".join(profile["mail"]["lines"])
            if text.count(anchor + quote + " Write a letter") != 1:
                raise Stop("source")
        elif issuer == "lasd":
            # Match only the first-level address, never the payments or hearing box.
            anchor = "Initial Administrative Review of the infraction by writing to: "
            if text.count(anchor) != 1 or " or by calling" not in text:
                raise Stop("source")
            quote = text.partition(anchor)[2].partition(" or by calling")[0]
        actual = digest(text.encode())
        if actual != REVIEWED[issuer][i]:
            raise Stop("source")
        documents.append({"url": url, "document": raw_hash, "section": actual})
    if not valid_sources(issuer, documents) or not matches(issuer, quote):
        raise Stop("source")
    return {"issuer": issuer, "pin": PIN, "quote": quote, "sources": documents}


def check(issuer, *, force=False):
    # Called outside customer transactions. Serialize only checks of this public office.
    if issuer not in REVIEWED:
        raise Stop("source")
    with transaction.atomic():
        row, _ = OfficeCheck.objects.select_for_update().get_or_create(issuer=issuer)
        now = timezone.now()
        if row.retry_after and now < row.retry_after and not force:
            raise Stop("source")
        if not force and available_now(issuer, row):
            return row.evidence
        try:
            data = inspect(issuer)
            if not fresh(now, timezone.now()):
                raise Stop("source")
            evidence = {**data, "checked": now.isoformat(), "kind": "official"}
            validate(issuer, evidence, official=True)
            row.evidence = evidence
            row.checked = now
            row.retry_after = None
        except Exception:  # noqa: BLE001 - source errors always invalidate the cached destination
            # An observed conflict must invalidate even a previously fresh cache.
            row.evidence = {}
            row.checked = None
            row.retry_after = now + timedelta(minutes=15)
        row.save()
    if not row.evidence:
        raise Stop("source")
    return row.evidence


def intake(issuer):
    if settings.MODE == "live":
        return check(issuer)
    return {
        "issuer": issuer,
        "pin": PIN,
        "kind": "sample",
        "checked": timezone.now().isoformat(),
        "quote": " ".join(PROFILES[issuer]["mail"]["lines"]),
        "sources": [],
    }


def validate(issuer, proof, *, official=False):
    if (
        not isinstance(proof, dict)
        or proof.get("issuer") != issuer
        or proof.get("pin") != PIN
        or not matches(issuer, proof.get("quote"))
    ):
        raise Stop("source")
    if settings.MODE != "live" and not official:
        if proof.get("kind") != "sample":
            raise Stop("source")
        return
    if issuer not in REVIEWED:
        raise Stop("source")
    try:
        kind = proof["kind"]
        documents = proof["sources"]
        recorded = datetime.fromisoformat(proof["checked"])
    except (KeyError, TypeError, ValueError) as exc:
        raise Stop("source") from exc
    now = timezone.now()
    if (
        kind != "official"
        or timezone.is_naive(recorded)
        or recorded > now
        or not fresh(recorded, now)
        or not valid_sources(issuer, documents)
    ):
        raise Stop("source")


def available_now(issuer, row):
    if not row or row.issuer != issuer or not fresh(row.checked, timezone.now()):
        return False
    try:
        validate(issuer, row.evidence, official=True)
        return datetime.fromisoformat(row.evidence["checked"]) == row.checked
    except Stop:
        return False


def confirm_current(issuer, original):
    validate(issuer, original, official=True)
    row = OfficeCheck.objects.filter(issuer=issuer).first()
    if (
        not available_now(issuer, row)
        or row.evidence["quote"] != original["quote"]
        or row.evidence["sources"] != original["sources"]
    ):
        raise Stop("source")


def before_effect(issuer, original, kind):
    validate(issuer, original)
    if settings.MODE != "live":
        return original
    # Fetch afresh just before each irreversible create, even on the same day.
    current = check(issuer, force=kind == "send")
    validate(issuer, current)
    if (
        current["quote"] != original["quote"]
        or current["sources"] != original["sources"]
        or not fresh(datetime.fromisoformat(current["checked"]), timezone.now())
    ):
        raise Stop("source")
    return current
