"""Decisions have no network calls. Every admission starts with printed evidence."""

import hashlib
import json
import os
import re
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from .business_calendar import business_days_remaining, is_business_day

LA = ZoneInfo("America/Los_Angeles")
VERSION = "2026-12-16.1"
DISCLOSURE_VERSION = "2026-12-18.1"
AUTHORSHIP_VERSION = "2026-12-19.1"
# V9-SCOPE: LA metro five issuers in profile; do not shrink to SM-only without owner profile change.
# V9-DO-NOT: reintroduce physical PS 3811 / PostalForm-only LADOT routing — Lob certified for all five.
PIN = "3d430c4dd479b5c8fb8e87958c152e01b3b805c2b1da166c9939030af87d7b8f"

# V9-POLICY-FLOOR · DECISION-GRILL — material gates tighten-only without owner approval.
INTAKE_MIN_BUSINESS_DAYS = 12
DISPATCH_CUTOFF = time(13, 0)
OPERATING_CLOSE = time(17, 0)
DISPATCH_TARGET_HOURS = 4
PILOT_MAX_CONCURRENT = 2
PILOT_MAX_LOB_CENTS = 10_000
PILOT_MAX_ORDER_POSTAGE_CENTS = 1_500
CONTRIBUTION_MARGIN_HARD_FLOOR = 0.30
CONTRIBUTION_MARGIN_TARGET = 0.40
PRICE_BAND_PCT = 0.10


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def validate(raw):
    if digest(raw) != PIN:
        raise ImproperlyConfigured("Unreviewed issuer configuration")
    return json.loads(raw)


KIT = validate(settings.PROFILE_PATH.read_bytes())
if KIT["clock"]["min_intake_business_days"] != INTAKE_MIN_BUSINESS_DAYS:
    raise ImproperlyConfigured("Intake clock disagrees with the profile")
PROFILES = {r["id"]: r for r in KIT["active"]}
PRICES = {r["id"]: r["cents"] for r in KIT["pricing"]["tiers"]}
NAMES = {
    "santa_monica": "City of Santa Monica",
    "lasd": "Los Angeles County Sheriff’s Department",
    "pasadena": "City of Pasadena",
    "beverly_hills": "City of Beverly Hills",
    "ladot": "City of Los Angeles",
}
BRANCHES = {
    "santa_monica": "Santa Monica",
    "ladot": "Los Angeles",
    "beverly_hills": "Beverly Hills",
    "pasadena": "Pasadena",
    "lasd": "LA County Sheriff",
}
SERVICES = {
    # Retired label kept so historical receipts that stored this method still render.
    "certified_physical_3811": "Certified Mail with physical return receipt",
    "certified": "Certified Mail",
    "standard": "First-Class Mail",
}
WHY = {
    "source": "We couldn’t verify the review office. No new mailing was placed. Contact the issuer directly if time is short.",
    "issuer": "This issuing agency is outside our service area.",
    "dual": "Two government agencies are named. We can’t choose between them.",
    "unreadable": "We need a clear photo of the printed agency, citation number, issue date and amount due.",
    "stage": "We only handle unpaid parking tickets at the initial review stage.",
    "notice": "We couldn’t confirm a matching first notice and its mailing date.",
    "conflict": "The printed review instructions need verification.",
    "timing": "We can’t be confident your request will arrive in time. Contact the issuing agency promptly.",
    "dead_ticket": "Not enough time remains before your contest deadline for us to accept this order. Contact the issuing agency directly.",
    "not_for_sale": "This agency is not yet available for paid orders. You may still use a sample in preview mode.",
    "service": "We couldn’t verify this service. No order was placed.",
    "capacity": "Our pilot has reached its limit. No payment was taken. Please contact your agency directly.",
    "reader_billing": "Ticket reading is temporarily unavailable. You don’t need to retake the photo.",
    "reader": "We couldn’t read the ticket right now. Try again or check the agency instructions.",
    "duplicate": "An order may already exist. Check your email or recover your order before continuing.",
    "demo": "This preview reads sample tickets only. Please use a sample rather than personal information.",
    "payment": "We couldn’t confirm payment. Check order status before trying again.",
}


class Stop(Exception):
    def __init__(self, code):
        self.code = code
        self.refusal = code in ("issuer", "dual", "unreadable", "stage", "dead_ticket", "not_for_sale")
        super().__init__(WHY[code])


def norm(text):
    return re.sub(r"[^a-z0-9]+", " ", text.lower().replace("'", "").replace("’", "")).strip()


ALIASES = {norm(name): k for k, r in PROFILES.items() for name in [*r["names_hint"], NAMES[k]]}
ALIASES.update(
    {
        "city of santa monica parking services": "santa_monica",
        "city of beverly hills parking violations": "beverly_hills",
        "city of pasadena transportation department": "pasadena",
        "los angeles department of transportation ladot": "ladot",
        "los angeles county sheriff parking enforcement": "lasd",
    }
)
VENDORS = {norm(n) for n in KIT["intake"]["vendor_names"]}


def identify(f):
    # V9-ISSUER-PRINTED-NAME-ONLY, V9-DUAL-GOV-STOP
    names = f.get("agencies")
    if not isinstance(names, list) or not all(isinstance(n, str) and n.strip() for n in names):
        raise Stop("unreadable")
    labels = [norm(n) for n in names if norm(n) not in VENDORS]
    ids = {ALIASES.get(n, n) for n in labels}
    if len(ids) > 1:
        raise Stop("dual")
    if not ids:
        raise Stop("unreadable")
    issuer = ALIASES.get(labels[0])
    if not issuer:
        raise Stop("issuer")
    if f.get("document") != "parking_ticket" or f.get("stage") != "initial":
        raise Stop("stage")
    if f.get("conflict") is not False:
        raise Stop("conflict")
    if issuer == "lasd" and f.get("sheriff_processes") is not True:
        raise Stop("conflict")
    if (issuer == "pasadena" or f.get("state")) and f.get("state") != "CA":
        raise Stop("conflict")
    return issuer


def parse_day(s, code="unreadable"):
    try:
        if not isinstance(s, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", s):
            raise ValueError
        return date.fromisoformat(s)
    except ValueError:
        raise Stop(code)


def assess(f, now, *, intake=True):
    if now.tzinfo is None:
        raise Stop("timing")
    issuer = identify(f)
    if not re.fullmatch(r"[a-zA-Z0-9-]{2,30}", str(f.get("number") or "")) or not isinstance(
        f.get("number"), str
    ):
        raise Stop("unreadable")
    amount = f.get("amount")
    if (
        not isinstance(amount, str)
        or not re.fullmatch(r"[0-9]{1,6}\.[0-9]{2}", amount)
        or Decimal(amount) <= 0
    ):
        raise Stop("unreadable")
    issued = parse_day(f.get("issued"))
    today = now.astimezone(LA).date()
    if issued > today:
        raise Stop("conflict")
    rule = PROFILES[issuer]["deadline"]
    if settings.MODE == "live" and not rule["sources_verified"]:
        raise Stop("source")
    # Only the documented base windows are supported. Never depend on an
    # extension for weekends, copy requests, disputed dates or late service.
    end = issued + timedelta(days=rule["issue_days"])
    notice = f.get("notice")
    if notice is not None:
        if (
            not isinstance(notice, dict)
            or notice.get("number") != f["number"]
            or notice.get("first") is not True
            or ALIASES.get(norm(str(notice.get("agency")))) != issuer
        ):
            raise Stop("notice")
        mailed = parse_day(notice.get("mailed"), "notice")
        if not issued <= mailed <= today:
            raise Stop("notice")
        end = max(end, mailed + timedelta(days=rule["first_notice_days"]))
    if f.get("printed_deadline") and parse_day(f["printed_deadline"], "conflict") != end:
        raise Stop("conflict")
    if settings.MODE == "live":
        if today.year not in (2026, 2027) or end.year > 2027:
            raise Stop("timing")
        if intake and business_days_remaining(today, end) < INTAKE_MIN_BUSINESS_DAYS:
            raise Stop("dead_ticket")
    return issuer, end


def released_tiers(issuer):
    """Return only a complete, valid per-office release selection."""
    choices = KIT["release"].get("active_services", {}).get(issuer, [])
    if (
        not isinstance(choices, list)
        or issuer not in KIT["release"]["active_for_sale"]
        or issuer not in PROFILES
    ):
        return ()
    if not all(
        isinstance(t, str) and t in PRICES and t in PROFILES[issuer]["mail"]["service_by_tier"]
        for t in choices
    ):
        return ()
    return tuple(choices) if len(set(choices)) == len(choices) else ()


def require_tier(issuer, tier):
    if settings.MODE == "live" and (not issuer_for_sale(issuer) or tier not in released_tiers(issuer)):
        raise Stop("service")


def issuer_for_sale(issuer):
    """Paid intake when live requires explicit activation (DECISION-GRILL 2.7). Demo/test skip."""
    if settings.MODE in ("demo", "test"):
        profile = PROFILES.get(issuer) or {}
        if profile.get("sale_hold") or profile.get("mail", {}).get("sale_hold"):
            return settings.MODE == "demo"
        return True
    allowed = KIT["release"].get("active_for_sale") or []
    return (
        issuer in allowed
        and issuer in PROFILES
        and not PROFILES[issuer].get("sale_hold")
        and not PROFILES[issuer]["mail"].get("sale_hold")
        and bool(released_tiers(issuer))
        and not KIT["release"]["open_findings"].get(issuer)
        and PROFILES[issuer]["deadline"]["sources_verified"]
    )


def assert_issuer_for_sale(issuer):
    if not issuer_for_sale(issuer):
        raise Stop("not_for_sale")


def service(issuer, tier):
    # Render old receipts without admitting retired tiers for new approvals.
    tier = {"P1500": "P2300", "P2500": "P3000"}.get(tier, tier)
    method = PROFILES[issuer]["mail"]["service_by_tier"].get(tier)
    if not method:
        raise Stop("service")
    return method


def mail_provider():
    if settings.MODE == "demo":
        return "demo"
    selected = os.environ.get("PB_MAIL_PROVIDER", "lob")
    if selected not in ("lob", "postalform"):
        raise Stop("service")
    return selected


def check_schedule(raw, issuer, method, today):
    try:
        spec = json.loads(raw)[issuer][method]
        if (
            not isinstance(spec["source"], str)
            or not spec["source"].strip()
            or parse_day(spec["valid_until"], "service") < today
        ):
            raise Stop("service")
    except (KeyError, ValueError, TypeError):
        raise Stop("service")
    return schedule_values(spec)


def schedule_values(spec):
    try:
        cutoff = time.fromisoformat(spec["cutoff"])
        if cutoff.tzinfo or not isinstance(spec["closures"], list):
            raise Stop("service")
        closures = {parse_day(d, "service") for d in spec["closures"]}
        processing, transit, buffer = [spec[k] for k in ("workdays", "transit", "buffer")]
        if (
            not all(type(n) is int and 0 <= n <= 90 for n in [processing, transit, buffer])
            or min(transit, buffer) < 1
        ):
            raise Stop("service")
        return cutoff, closures, processing, transit, buffer
    except (KeyError, ValueError, TypeError):
        raise Stop("service")


def dispatch_window(approved_at, closures=()):
    """Business-hour target and latest allowed handoff, both in Los Angeles."""
    local = approved_at.astimezone(LA)
    day = local.date()

    def next_open(day):
        for _ in range(32):
            day += timedelta(days=1)
            if is_business_day(day, closures):
                return day
        raise Stop("timing")

    due = datetime.combine(next_open(day), OPERATING_CLOSE, LA)
    if is_business_day(day, closures) and local.time() < DISPATCH_CUTOFF:
        start = max(local, datetime.combine(day, time(9), LA))
        return start + timedelta(hours=DISPATCH_TARGET_HOURS), due
    return due, due


def timing(f, tier, now, *, approved_at=None):
    """No production defaults. Demo estimates exercise the clock only."""
    issuer, end = assess(f, now, intake=approved_at is None)
    method = service(issuer, tier)
    if mail_provider() == "lob" and method not in ("standard", "certified"):
        raise Stop("service")
    local = now.astimezone(LA)
    if settings.MODE == "demo":
        params = schedule_values(
            {"cutoff": "14:00", "closures": [], "workdays": 1, "transit": 5, "buffer": 2}
        )
    else:
        params = check_schedule(os.getenv("PB_TIMING", ""), issuer, method, local.date())
    cutoff, closures, processing, transit, buffer = params

    if settings.MODE == "live":
        if (
            approved_at is None
            and business_days_remaining(local.date(), end, closures) < INTAKE_MIN_BUSINESS_DAYS
        ):
            raise Stop("dead_ticket")
        target, latest = dispatch_window(approved_at or now, closures)
        if now > latest:
            raise Stop("timing")
        # Before authorization budget the entire dispatch window, even when
        # a printer cutoff is earlier than our own operating close.
        local = latest

    def closed(day):
        return (
            not is_business_day(day, closures)
            if settings.MODE == "live"
            else day.weekday() >= 5 or day in closures
        )

    day = local.date() + timedelta(days=int(local.time() >= cutoff))
    while closed(day) or processing:
        if not closed(day):
            processing -= 1
        day += timedelta(days=1)
        if day > end:
            raise Stop("timing")
    # Charge the full transit estimate and safety margin after printer handoff.
    if settings.MODE == "live":
        fits = business_days_remaining(day, end, closures) >= transit + buffer
    else:
        fits = day + timedelta(days=transit + buffer) <= end
    if not fits:
        raise Stop("timing")
    result = {"deadline": end.isoformat(), "projected_send": day.isoformat(), "method": method}
    if settings.MODE == "live":
        if (
            parse_day(json.loads(os.environ["PB_TIMING"])[issuer][method]["valid_until"], "service")
            < day
        ):
            raise Stop("service")
        result.update(dispatch_target=target.isoformat(), dispatch_due=latest.isoformat())
    return result


def lob_rate_key(issuer, tier):
    method = service(issuer, tier)
    if method == "certified":
        return PROFILES[issuer]["mail"].get("extra_service", method)
    return method


def live_guard():
    # V9-LIVE-DOUBLE-GATE. A date or profile edit alone can never open production.
    if settings.MODE == "live":
        from .release import authorized

        return authorized()
    return None
