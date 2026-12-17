"""Diagnose fixed public sources without inserting or approving an office."""

import json
import re

from django.core.management.base import BaseCommand
from django.utils import timezone

from orders import sources
from orders.policy import PROFILES, digest, norm


def observe(issuer):
    profile = PROFILES[issuer]
    findings = []
    for url in profile["review_sources"]:
        row = {"url": url}
        try:
            raw = sources.download(url)
            text = sources.extract(url, raw)
            # Report possible payment boxes as well. Presence is never proof of purpose.
            boxes = sorted(set(re.findall(r"\bp\.?\s*o\.?\s*box\s+(\d+)\b", text, re.IGNORECASE)))
            row.update(
                download="ok",
                sha256=digest(raw),
                box_numbers=boxes,
                exact_address_present=norm(" ".join(profile["mail"]["lines"])) in norm(text),
                mentions_form=bool(re.search(r"\bform\b", text, re.IGNORECASE)),
            )
        except Exception:  # noqa: BLE001 - isolate failures across independent public documents
            row["download"] = "unverified"
        findings.append(row)
    return {
        "issuer": issuer,
        "checked": timezone.now().isoformat(),
        "diagnostic_only": True,
        "sources": findings,
    }


class Command(BaseCommand):
    help = (
        "Compare public document availability and address references. Never changes route eligibility."
    )

    def add_arguments(self, parser):
        parser.add_argument("issuer", choices=sorted(PROFILES))

    def handle(self, issuer, **options):
        self.stdout.write(json.dumps(observe(issuer), indent=2))
