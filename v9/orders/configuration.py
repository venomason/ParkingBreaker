"""Offline provider and timing checks. Reports include setting names only."""

import json
import os
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.utils import timezone

from .policy import (
    KIT,
    PROFILES,
    Stop,
    check_schedule,
    live_guard,
    lob_rate_key,
    released_tiers,
    service,
)

REQUIRED = (
    "DEEPSEEK_API_KEY",
    "DEEPSEEK_MODEL",
    "OCR_PERMITTED",
    "STRIPE_KEY",
    "STRIPE_PUBLIC",
    "STRIPE_WEBHOOK",
    "RETURN_ADDRESS",
    "MAX_POSTAGE_CENTS",
    "SUPPORT",
    "FROM",
    "SMTP_HOST",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "STAFF_GATE",
    "TIMING",
)


def sender_address(raw):
    sender = json.loads(raw)
    if (
        not isinstance(sender, dict)
        or not all(
            isinstance(sender.get(k), str) and sender[k].strip() and sender[k].isprintable()
            for k in ("name", "line1", "city", "state", "postal_code")
        )
        or not re.fullmatch(r"[A-Z]{2}", sender["state"])
        or not re.fullmatch(r"[0-9]{5}(?:-[0-9]{4})?", sender["postal_code"])
    ):
        raise ValueError("Invalid sender")
    return sender


def check_configuration(mode, env=None):
    if env is None:
        env = os.environ
    scope = KIT["release"]["active_for_sale"] if mode == "live" else list(PROFILES)
    if not scope:
        scope = list(PROFILES)

    def tiers(i):
        if mode == "live" and KIT["release"]["active_for_sale"]:
            return released_tiers(i)
        return PROFILES[i]["mail"]["service_by_tier"]

    selected = env.get("PB_MAIL_PROVIDER", "lob")
    lob = selected == "lob"
    provider = "LOB" if lob else "POSTALFORM"
    keys = REQUIRED + (provider + "_KEY", provider + "_WEBHOOK")
    if not lob:
        keys += ("UPLOAD_HOSTS",)
    elif mode == "live":
        keys += ("LOB_RATES",)
    if mode == "live":
        keys += ("RESEND_KEY", "RESEND_READ_KEY", "RESEND_WEBHOOK", "RESEND_ENABLED", "ALERT_TO")
    if mode == "test":
        keys += ("TEST_RECIPIENTS",)
    values = {k: env.get("PB_" + k, "") for k in keys}
    missing = [k for k in keys if not values[k].strip()]
    invalid = set()
    if mode == "live" and KIT["release"]["active_for_sale"] and any(not tiers(i) for i in scope):
        invalid.add("ACTIVE_SERVICES")
    if mode == "live" and (
        values["RESEND_ENABLED"] != "yes"
        or not values["RESEND_KEY"].startswith("re_")
        or not values["RESEND_READ_KEY"].startswith("re_")
        or values["RESEND_READ_KEY"] == values["RESEND_KEY"]
        or not values["RESEND_WEBHOOK"].startswith("whsec_")
    ):
        invalid.add("RESEND_ENABLED")
    if selected not in ("lob", "postalform"):
        invalid.add("MAIL_PROVIDER")
    if not re.fullmatch(
        ("" if lob else "pf_") + mode + "_" + r"[a-zA-Z0-9_-]+", values[provider + "_KEY"]
    ):
        invalid.add(provider + "_KEY")
    if lob and mode == "live":
        try:
            rates = json.loads(values["LOB_RATES"])
            from datetime import date

            if date.fromisoformat(rates["valid_until"]) < timezone.localdate() or any(
                type(rates[k].get(str(n))) is not int or rates[k][str(n)] <= 0
                for k in {lob_rate_key(i, t) for i in scope for t in tiers(i)}
                for n in (range(2, 18) if k == "standard" else range(3, 19))
            ):
                raise ValueError
        except (KeyError, ValueError, TypeError, AttributeError):
            invalid.add("LOB_RATES")
    for k, prefix in (("STRIPE_KEY", "sk"), ("STRIPE_PUBLIC", "pk")):
        if not re.fullmatch(prefix + "_" + mode + "_" + r"[a-zA-Z0-9_-]+", values[k]):
            invalid.add(k)
    if values["OCR_PERMITTED"] != "yes":
        invalid.add("OCR_PERMITTED")
    if not re.fullmatch("deepseek-[a-z0-9.-]+", values["DEEPSEEK_MODEL"]):
        invalid.add("DEEPSEEK_MODEL")
    if len(values["STAFF_GATE"]) < 48:
        invalid.add("STAFF_GATE")
    if values[provider + "_WEBHOOK"] == values["STRIPE_WEBHOOK"]:
        invalid.update(("STRIPE_WEBHOOK", provider + "_WEBHOOK"))
    if not re.fullmatch(r"[1-9][0-9]{0,8}", values["MAX_POSTAGE_CENTS"]):
        invalid.add("MAX_POSTAGE_CENTS")
    if not lob and any(
        not re.fullmatch(r"(?:[A-Za-z0-9][A-Za-z0-9-]*\.)+[a-zA-Z]{2,}", host)
        for host in values["UPLOAD_HOSTS"].split(",")
    ):
        invalid.add("UPLOAD_HOSTS")
    if mode == "live" and values["ALERT_TO"].casefold() in (
        values["SUPPORT"].casefold(),
        values["FROM"].casefold(),
    ):
        invalid.add("ALERT_TO")
    for k in ("FROM", "SUPPORT", "TEST_RECIPIENTS", "ALERT_TO"):
        if k in values:
            try:
                for address in values[k].split(",") if k == "TEST_RECIPIENTS" else [values[k]]:
                    validate_email(address.strip())
            except ValidationError:
                invalid.add(k)
    try:
        sender_address(values["RETURN_ADDRESS"])
    except ValueError:
        invalid.add("RETURN_ADDRESS")
    schedules = set()
    if values["TIMING"]:
        now = timezone.localtime()
        for issuer in scope:
            for tier in tiers(issuer):
                try:
                    method = service(issuer, tier)
                except Stop:
                    continue
                try:
                    check_schedule(values["TIMING"], issuer, method, now.date())
                except Stop:
                    schedules.add(f"{issuer}.{method}")
        routes = set()
        for i in scope:
            for k in tiers(i):
                try:
                    routes.add((i, service(i, k)))
                except Stop:
                    continue
        if routes and len(schedules) == len(routes):
            invalid.add("TIMING")
    return {
        "missing_setting_names": missing,
        "invalid_setting_names": sorted(invalid - set(missing)),
        "unverified_schedules": sorted(schedules),
    }


def permits_new_work():
    if settings.MODE == "live":
        from django.core.exceptions import ImproperlyConfigured

        try:
            live_guard()
        except ImproperlyConfigured:
            return False
    if not settings.HOSTED or settings.MODE == "demo":
        return True
    checks = check_configuration(settings.MODE)
    return not (
        checks["missing_setting_names"]
        or checks["invalid_setting_names"]
        or (settings.MODE == "live" and checks["unverified_schedules"])
    )


def intake_open():
    from .monitor import reader_paused, ready_for_intake

    return (
        settings.INTAKE
        and settings.AUTHORIZATIONS
        and settings.DISPATCH
        and permits_new_work()
        and ready_for_intake()
        and not reader_paused()
    )
