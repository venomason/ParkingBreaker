"""Verify detached owner approval against the running application on every new live effect."""

import json
import os
import re
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.utils import timezone

from qa.release import candidate_id

from . import policy

EVIDENCE = (
    "orders_tests_passed",
    "ops_verify_passed",
    "counsel_memo",
    "office_parsers_ready",
    "physical_mail_trial",
    "data_clearance",
    "provider_trials",
    "business_bank",
    "support_rehearsal",
    "verified_costs",
)
CONFIG = (
    "PB_TIMING",
    "PB_LOB_RATES",
    "PB_RETURN_ADDRESS",
    "PB_MAX_POSTAGE_CENTS",
    "PB_DEEPSEEK_MODEL",
    "PB_OCR_PERMITTED",
    "PB_SMTP_HOST",
    "PB_RESEND_ENABLED",
    "PB_ALERT_TO",
    "PB_HOST",
    "PB_FROM",
    "PB_SUPPORT",
    "PB_MAIL_PROVIDER",
    "PB_STRIPE_PUBLIC",
)
DOCS = settings.BASE_DIR.parent / "docs" / "v9"


def runtime_digest():
    from .vault import canonical

    return policy.digest(canonical({k: os.getenv(k, "") for k in CONFIG}))


def require(ok):
    if not ok:
        raise ValueError("Release mismatch")


def verify(record, manifest, candidate, pricing_hash, config_hash, commit, now):
    from .offices import REVIEWED
    from .pilot import LIMITS

    gate = policy.KIT["release"]
    selected = gate["active_for_sale"]
    require(record["schema"] == "parkingbreaker-v9-owner-release/1" and record["status"] == "signed")
    owner = record["owner"]
    signed = datetime.fromisoformat(owner["signed_at"])
    require(
        owner["name"].strip()
        and owner["signature_method"] == "ed25519"
        and timezone.is_aware(signed)
        and signed <= now < datetime.fromisoformat(record["expires_at"])
    )
    auth = record["authorization"]
    require(
        auth["paid_intake"] is True and auth["live_mail"] is True and auth["environments"] == ["live"]
    )
    require(
        isinstance(selected, list)
        and selected
        and selected == auth["active_for_sale"]
        and len(selected) == len(set(selected))
        and all(k in REVIEWED and policy.issuer_for_sale(k) for k in selected)
    )
    require(
        gate["paid_intake_authorized"] is True
        and gate["live_mail_authorized"] is True
        and gate["acceptance_evidence"] == "passed"
        and not gate["open_findings"].get("all")
    )
    require(
        auth["active_services"] == gate["active_services"]
        and set(gate["active_services"]) == set(selected)
    )
    require(record["limits"] == LIMITS and all(record["evidence"][k] is True for k in EVIDENCE))
    a = record["artifacts"]
    require(
        re.fullmatch("[a-f0-9]{40}", commit)
        and commit == a["git_commit"]
        and a["application_fingerprint"] == a["candidate_id"] == candidate
        and a["profile_pin"] == manifest["profile_pin"] == policy.PIN
        and a["pricing_manifest_digest"] == pricing_hash
        and a["configuration_digest"] == config_hash
        and a["terms_version"] == manifest["terms_version"] == policy.VERSION
        and re.fullmatch("[a-f0-9]{64}", a["verification_digest"])
    )
    require(
        manifest["currency"] == "USD"
        and manifest["refusal_cents"] == 0
        and len(manifest["tiers"]) == len(policy.PRICES)
    )
    require({t["id"]: t["cents"] for t in manifest["tiers"]} == policy.PRICES)
    for t in manifest["tiers"]:
        require(
            sorted(t["issuers"])
            == sorted(k for k, p in policy.PROFILES.items() if t["id"] in p["mail"]["service_by_tier"])
        )
        require(t["delivery_guarantee"] is False and t["certified_promise"] is (t["id"] == "P3000"))
    require(manifest["costs_verified"] is True)
    return manifest


def authorized():
    try:
        require(settings.HOSTED and policy.mail_provider() == "lob")
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(os.environ["PB_OWNER_PUBLIC_KEY"]))
        path = Path(os.environ["PB_OWNER_RECORD"])
        raw = path.read_bytes()
        key.verify(path.with_suffix(".json.sig").read_bytes(), raw)
        manifest = (DOCS / "PRICING-MANIFEST.json").read_bytes()
        current = candidate_id()
        require(
            current == os.environ["PB_OWNER_RELEASE"]
            and policy.digest(settings.PROFILE_PATH.read_bytes()) == policy.PIN
        )
        record = json.loads(raw)
        evidence = Path(os.environ["PB_VERIFICATION_PATH"]).read_bytes()
        require(policy.digest(evidence) == record["artifacts"]["verification_digest"])
        report = json.loads(evidence)
        require(report["candidate"] == current and report["matrix_run"])
        require(
            set(report["sha256"])
            == {
                "matrix.json",
                "tests.log",
                "tls.json",
                "hosted.log",
                "candidate.txt",
                "print.json",
                "queue.json",
                "readiness.json",
            }
            and all(re.fullmatch("[a-f0-9]{64}", h) for h in report["sha256"].values())
        )
        return verify(
            record,
            json.loads(manifest),
            current,
            policy.digest(manifest),
            runtime_digest(),
            os.environ["PB_BUILD_COMMIT"],
            timezone.now(),
        )
    except (
        InvalidSignature,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        RuntimeError,
        OSError,
        policy.Stop,
    ):
        raise ImproperlyConfigured("Live owner approval missing, expired or inconsistent") from None
