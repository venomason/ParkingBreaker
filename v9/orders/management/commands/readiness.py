"""Report capabilities, never infer go-live permission from passing local tests."""

import json
import os

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from orders.configuration import check_configuration
from orders.models import Action, Correspondence, OfficeCheck, Order
from orders.monitor import reader_paused, stalled_work, worker_state
from orders.offices import available_now
from orders.policy import KIT, PIN
from qa.release import candidate_id


class Command(BaseCommand):
    help = "Evaluate deployment prerequisites without remote calls or secret values."

    def add_arguments(self, parser):
        parser.add_argument("--require-live", action="store_true")

    def handle(self, *args, **opts):
        gate = KIT["release"]
        candidate = candidate_id()
        blockers = []
        if settings.MODE != "live":
            blockers.append("NO_LIVE_ENVIRONMENT")
        if not gate["paid_intake_authorized"]:
            blockers.append("PAID_INTAKE_NOT_AUTHORIZED")
        if not gate["live_mail_authorized"]:
            blockers.append("LIVE_MAIL_NOT_AUTHORIZED")
        if gate["acceptance_evidence"] != "passed":
            blockers.append("RELEASE_EVIDENCE_INCOMPLETE")
        if not settings.HOSTED:
            blockers.append("NO_HOSTED_TLS_CONFIGURATION")
        if settings.MODE == "live" and os.environ.get("PB_OWNER_RELEASE") != candidate:
            blockers.append("MISSING_EXACT_APPROVAL")
        checks = check_configuration("live" if settings.MODE == "demo" else settings.MODE)
        # A held issuer does not disqualify a different, verified issuer.
        mail_provider = os.getenv("PB_MAIL_PROVIDER", "lob")
        if checks["missing_setting_names"]:
            blockers.append("INCOMPLETE_CONFIGURATION")
        if checks["invalid_setting_names"]:
            blockers.append("INVALID_CONFIGURATION")
        if checks["unverified_schedules"]:
            blockers.append("UNVERIFIED_SCHEDULES")
        if not all([settings.INTAKE, settings.AUTHORIZATIONS, settings.DISPATCH]):
            blockers.append("EFFECTS_CLOSED")
        selected = gate["active_for_sale"]
        if not selected:
            blockers.append("NO_ACTIVE_ISSUERS")
        for scope, codes in gate["open_findings"].items():
            if selected and scope != "all" and scope not in selected:
                continue
            for code in codes:
                blockers.append(f"{scope}.{code}")
        if Order.objects.filter(environment=settings.MODE).exclude(alert="").exists():
            blockers.append("UNRESOLVED_ALERTS")
        if Action.objects.filter(order__environment=settings.MODE, status="unknown").exists():
            blockers.append("UNKNOWN_ACTIONS")
        if os.getenv("PB_RESEND_ENABLED") != "yes" or not all(
            os.getenv(k) for k in ("PB_RESEND_KEY", "PB_RESEND_READ_KEY", "PB_RESEND_WEBHOOK")
        ):
            blockers.append("CORRESPONDENCE_DISABLED")
        if Correspondence.objects.filter(environment=settings.MODE, status="review").exists():
            blockers.append("CORRESPONDENCE_REVIEW")
        offices = {r.issuer: r for r in OfficeCheck.objects.all()}
        statuses = {
            item["id"]: available_now(item["id"], offices.get(item["id"])) for item in KIT["active"]
        }
        for issuer in selected or statuses:
            if not statuses.get(issuer):
                blockers.append(issuer + ".NO_CURRENT_OFFICE_CHECK")
        worker = worker_state()
        if worker in ("missing", "mismatch"):
            blockers.append("WORKER_" + worker.upper())
        if reader_paused():
            blockers.append("READER_BILLING_PAUSED")
        if stalled_work():
            blockers.append("STALLED_ACTIONS")
        report = {
            "worker": worker,
            "office_checks": statuses,
            "active_for_sale": selected,
            "active_services": gate["active_services"],
            "environment": settings.MODE,
            "configured_mail_provider": mail_provider
            if mail_provider in ("lob", "postalform")
            else "invalid",
            "candidate": candidate,
            "profile": PIN,
            "database": connection.vendor,
            "production_ready": not blockers,
            "blockers": blockers,
            **checks,
            "remote_checks_performed": False,
        }
        self.stdout.write(json.dumps(report, indent=2))
        if opts["require_live"] and blockers:
            raise CommandError("Production gate remains closed.")
