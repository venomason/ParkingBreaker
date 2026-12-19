"""Explicit external TEST rehearsal. Fixed fictional inputs, private disposable database."""

import argparse
import hashlib
import json
import os
import shlex
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

import django
import httpx
import psycopg
import stripe
from django.conf import settings
from django.core.management import call_command
from django.db import connections, transaction
from django.test import override_settings
from django.utils import timezone
from psycopg import sql
from pypdf import PdfReader

from qa.fixtures import sample_receipt_png
from qa.release import ROOT, candidate_id
from qa.stripe_cli import SandboxCLI


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def test_key():
    value = os.environ.get("PB_LOB_KEY", "")
    if not value:
        p = Path.home() / "Vault/Ops/credentials/parkingbreaker-lob-test.env"
        require(
            p.is_file() and not p.is_symlink() and not p.stat().st_mode & 0o077,
            "Private Lob test key required",
        )
        value = next(
            t.split("=", 1)[1]
            for t in shlex.split(p.read_text(), comments=True)
            if t.startswith("LOB_API_KEY=")
        )
    require(value.startswith("test_"), "Only Lob test credentials are accepted")
    return value


@contextmanager
def isolated_database():
    name = "trial_" + uuid.uuid4().hex
    with psycopg.connect(
        host=str(ROOT / ".private/socket"), user="pb_local", dbname="postgres", autocommit=True
    ) as db:
        db.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            settings.DATABASES["default"]["NAME"] = name
            connections["default"].settings_dict["NAME"] = name
            call_command("migrate", interactive=False, verbosity=0)
            yield
        finally:
            connections.close_all()
            db.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


def proof(obj, tier):
    from io import BytesIO

    url = urlsplit(obj["url"])
    require(url.scheme == "https" and url.netloc == "lob-assets.com", "Unknown proof host")
    r = httpx.get(obj["url"], trust_env=False, follow_redirects=False, timeout=30)
    require(r.status_code == 200 and r.content.startswith(b"%PDF-"), "Proof unavailable")
    pdf = PdfReader(BytesIO(r.content))
    certified = tier == "P3000"
    # top_first_page: the address block is printed on the customer's first page
    # instead of inserting a Lob address page. Certified adds one carrier cover.
    require(len(pdf.pages) == (3 if certified else 2), "Proof page count mismatch")
    pages = [" ".join(p.extract_text().split()) for p in pdf.pages]
    content = pages[1:] if certified else pages
    require(
        "City of Santa Monica" in content[0]
        and "P.O. Box 515214" in content[0]
        and "90051-6514" in content[0],
        "Wrong destination",
    )
    if certified:
        require(
            "USPS CERTIFIED MAIL" in pages[0] and "PO BOX 515214" in pages[0],
            "Unexpected Certified cover",
        )
    require(
        "Request for initial review" in content[0] and "Supporting document 1" in content[-1],
        "Missing content",
    )
    require(all("TEST COPY" in s and "DO NOT MAIL" in s for s in content), "Missing test label")
    require(
        not any(
            bad in " ".join(content).casefold()
            for bad in ("neural draft", "parking breaker", "parkingbreaker", "reportlab")
        ),
        "Operator or vendor mark in mailed content",
    )
    path = ROOT / ".private" / ("lob-test-" + tier + ".pdf")
    path.write_bytes(r.content)
    path.chmod(0o600)
    return hashlib.sha256(r.content).hexdigest()


def exercise(client, tier, transport):
    from orders import lob, reader, recovery, service, worker
    from orders.models import Action, Order
    from orders.policy import PRICES
    from orders.vault import read, store
    from orders.views import DEMO

    start = len(transport.calls)
    o = Order.objects.create()
    require(o.environment == "test", "Non-test order")
    facts = reader.sample(o, "santa_monica", 21, timezone.now())
    service.reading(o, facts)
    data = read(o)
    data["driver"] = {**DEMO, "tier": tier, "attested": True}
    o.verified = service.verified_key(DEMO["email"])
    store(o, "evidence", sample_receipt_png(facts["issued"], DEMO["plate"]), "image/png")
    service.make_packet(o, data)
    o.save()
    with transaction.atomic():
        service.approve(
            o,
            o.proof,
            "button",
            disclosure_acknowledged=True,
            authorship_acknowledged=True,
            typed_signature_name=DEMO["name"],
        )
    require(o.cents == PRICES[tier], "Price mismatch")

    def run(kind):
        step = Action.objects.get(order=o, kind=kind)
        step.next_check = timezone.now()
        step.save(update_fields=["next_check"])
        require(worker.run_one(), "No work")
        o.refresh_from_db()
        step.refresh_from_db()
        print(tier, kind, step.status, o.payment, o.mail, o.alert, flush=True)
        require(step.status in ("done", "ready") and not o.alert, "Unresolved operation")

    run("authorize")
    d = read(o)
    require(o.payment == "needs_card", "Intent missing")
    intent = client.v1.payment_intents.confirm(
        d["pi"], {"payment_method": "pm_card_visa"}, options={"idempotency_key": str(uuid.uuid4())}
    )
    require(
        intent.livemode is False
        and intent.status == "requires_capture"
        and intent.amount_capturable == o.cents,
        "Manual hold failed",
    )
    run("verify")
    require(o.payment == "authorized" and o.mail == "none", "Hold not verified")
    run("quote")
    run("send")
    for _ in range(30):
        if o.mail != "submitted":
            break
        time.sleep(3)
        run("track")
    require(o.mail == "accepted" and o.payment == "authorized", "Lob rendering not confirmed")
    d = read(o)
    op = o.actions.get(kind="send").pk
    require(lob.find(op) == d["mail_id"], "Unmatched operation")
    obj = lob.retrieve(d["mail_id"])
    require(lob.result(o, d, obj, op, d["mail_id"])["status"] == "accepted", "Readback mismatch")
    file_hash = proof(obj, tier)
    run("capture")
    require(o.payment == "captured" and o.step == "receipt", "Missing test capture")
    require(recovery.observe(o, d, None) == {"observed": "captured"}, "Failed capture readback")
    service.enqueue(o, "refund")
    run("refund")
    require(
        o.payment == "refunded" and recovery.observe(o, d, None) == {"observed": "refunded"},
        "Failed test refund",
    )
    require(o.actions.filter(kind="send").count() == 1 and o.approvals.count() == 1, "Duplicate effect")
    posts = [p for verb, p in transport.calls[start:] if verb == "post"]
    require(posts == ["payment_intents", "confirm", "capture", "refunds"], "Unexpected test requests")
    return {
        "price_cents": o.cents,
        "tier": tier,
        "manual_hold": True,
        "stripe_mode": "test",
        "lob_mode": "test",
        "lob_rendered": True,
        "service": obj.get("extra_service") or "first_class",
        "proof_pages": len(obj["thumbnails"]),
        "lob_proof_sha256": file_hash,
        "approved_pdf_sha256": d["quote"]["packet"],
        "matching_operation": True,
        "capture_confirmed": True,
        "full_refund_confirmed": True,
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-providers", action="store_true", required=True)
    parser.add_argument("--tier", choices=("P2300", "P3000"), required=True)
    args = parser.parse_args()
    os.umask(0o077)
    require(os.getenv("PB_MODE", "demo") == "demo" and not os.getenv("PB_HOSTED"), "Run locally")
    require(not (Path.home() / "Vault/Ops/STOP").exists(), "Operator pause")
    os.environ["DJANGO_SETTINGS_MODULE"] = "pb.settings"
    django.setup()
    from orders import providers
    from orders.policy import PRICES

    transport = SandboxCLI()
    transport.connect()
    client = stripe.StripeClient(
        "sk_test_cli_transport",
        stripe_version=providers.STRIPE_VERSION,
        http_client=transport,
        max_network_retries=0,
    )
    schedule = {
        "valid_until": (timezone.localdate() + timedelta(days=1)).isoformat(),
        "workdays": 1,
        "transit": 3,
        "buffer": 2,
        "cutoff": "14:30",
        "source": "synthetic",
        "closures": [],
    }
    env = {
        "PB_MAIL_PROVIDER": "lob",
        "PB_LOB_KEY": test_key(),
        "PB_STRIPE_PUBLIC": "pk_test_cli_no_browser",
        "PB_MAX_POSTAGE_CENTS": "1000",
        "PB_TIMING": json.dumps({"santa_monica": dict.fromkeys(("standard", "certified"), schedule)}),
    }
    candidate = candidate_id()
    with (
        isolated_database(),
        override_settings(MODE="test", INTAKE=True, AUTHORIZATIONS=True, DISPATCH=True),
        patch.dict(os.environ, env),
        patch.object(providers, "stripe_client", lambda: client),
    ):
        result = exercise(client, args.tier, transport)
    require(candidate_id() == candidate, "Candidate changed during run")
    result.update(
        {
            "candidate": candidate,
            "verified_utc": datetime.now(UTC).isoformat(),
            "result": "passed",
            "issuer": "santa_monica",
            "scope": "External Stripe CLI sandbox and Lob test SDK, synthetic evidence and session, no camera, OCR, SMTP, hosted checkout, physical mail or USPS tracking.",
        }
    )
    out = ROOT / "output/evidence"
    out.mkdir(exist_ok=True, parents=True)
    (out / f"provider-{args.tier}.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Verified and refunded a test payment of", PRICES[args.tier], "cents with a Lob test proof.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - keep provider payloads and keys out of terminal logs
        import traceback

        print("Trial stopped:", type(exc).__name__, file=sys.stderr)
        print(
            [(Path(f.filename).name, f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)][
                -6:
            ],
            file=sys.stderr,
        )
        sys.exit(1)
