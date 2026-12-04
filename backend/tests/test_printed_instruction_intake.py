"""Reviewed ticket prose through ordinary HTTP intake, stored research, restart and checkout."""

import base64
import io
import json
import sqlite3
import textwrap
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient
from PIL import Image, ImageDraw
from pydantic import ValidationError

from parkingbreaker.api import schemas as s
from parkingbreaker.api.app import create_app
from parkingbreaker.json_types import JsonValue
from parkingbreaker.research.resolution import PriorAppeal, VehicleRelationship
from parkingbreaker.research_records import answers_json, research_json
from test_case_service import ALICE, BOB, PNG_B64
from test_case_service import anyio_backend as anyio_backend
from test_saugus_and_prehold_checkout import _build_saugus_checkout, _saugus_intake
from test_saugus_and_prehold_checkout import _public_dns as _public_dns
from test_ticket_field_matrix import archived, research_for

PERIOD = "Your appeal must be received within 21 days of the ticket date."
ADDRESS = (
    "You can mail your appeal letter with a copy of your ticket - and a copy of your HP placard "
    "(if applicable) to Town of Saugus, Parking Hearings Officer, 298 Central Street, Suite 5, "
    "Saugus, MA 01906."
)

CASES = [
    ("none", "NONE", "", "offer"),
    ("current", "TRANSCRIBED", PERIOD, "offer"),
    (
        "equivalent-receipt",
        "TRANSCRIBED",
        "YOUR APPEAL HAS TO BE RECEIVED WITHIN TWENTY-ONE DAYS OF THE DATE OF THE TICKET",
        "offer",
    ),
    (
        "date-of-notice",
        "TRANSCRIBED",
        PERIOD.replace("ticket date", "notice date"),
        "printed_instructions_unverified",
    ),
    (
        "negated-receipt",
        "TRANSCRIBED",
        PERIOD.replace("must be", "must not be"),
        "printed_instructions_unverified",
    ),
    (
        "business-days",
        "TRANSCRIBED",
        PERIOD.replace("21 days", "21 business days"),
        "printed_instructions_unverified",
    ),
    (
        "changed-unit",
        "TRANSCRIBED",
        PERIOD.replace("21 days", "21 hours"),
        "printed_instructions_unverified",
    ),
    ("line-wrap", "TRANSCRIBED", PERIOD.replace("21 days", "21\ndays"), "offer"),
    ("original-address", "TRANSCRIBED", ADDRESS, "offer"),
    ("combined", "TRANSCRIBED", ADDRESS + "\n" + PERIOD, "offer"),
    (
        "changed-combined",
        "TRANSCRIBED",
        PERIOD + " " + ADDRESS.replace("Suite 5", "Suite 8"),
        "printed_instructions_unverified",
    ),
    ("earlier", "TRANSCRIBED", PERIOD.replace("21", "14"), "printed_instructions_unverified"),
    ("later", "TRANSCRIBED", PERIOD.replace("21", "30"), "printed_instructions_unverified"),
    (
        "superseding-stage",
        "TRANSCRIBED",
        "Second notice. Appeal within 21 days of this notice.",
        "printed_instructions_unverified",
    ),
    (
        "other-office",
        "TRANSCRIBED",
        ADDRESS.replace("298 Central Street", "1 Example Lane"),
        "printed_instructions_unverified",
    ),
    (
        "individual-extension",
        "TRANSCRIBED",
        PERIOD + " The issuer grants this driver seven additional days.",
        "printed_instructions_unverified",
    ),
    (
        "postmark",
        "TRANSCRIBED",
        PERIOD.replace("received", "postmarked"),
        "printed_instructions_unverified",
    ),
    ("unreadable", "UNREADABLE", "", "printed_instructions_unreadable"),
]


def notice_png(text: str) -> str:
    image = Image.new("RGB", (760, 290), "white")
    ImageDraw.Draw(image).multiline_text(
        (15, 15), "FICTIONAL TICKET BACK\n" + "\n".join(textwrap.wrap(text, 85)), fill="black"
    )
    encoded = io.BytesIO()
    image.save(encoded, "PNG")
    return base64.b64encode(encoded.getvalue()).decode()


type InstructionCase = tuple[str, str, str, str, bool, str, str | None, bool]


CONTEXT_CASES: list[InstructionCase] = [
    (
        "stale-match",
        "TRANSCRIBED",
        PERIOD,
        "filing_evidence_unverified",
        True,
        "grounded",
        None,
        True,
    ),
    (
        "missing-fixed-rule",
        "TRANSCRIBED",
        PERIOD,
        "filing_evidence_unverified",
        True,
        "retained_missing",
        None,
        False,
    ),
    (
        "wrong-source",
        "TRANSCRIBED",
        PERIOD,
        "filing_evidence_unverified",
        True,
        "wrong_hash",
        None,
        False,
    ),
    (
        "stale-second-stage-conflict",
        "TRANSCRIBED",
        PERIOD.replace("21", "30"),
        "printed_instructions_unverified",
        True,
        "grounded",
        "second-stage appeal",
        True,
    ),
]

BASE_CASES: list[InstructionCase] = [
    (label, state, text, decision if owner else "permission", owner, "grounded", None, False)
    for owner in (True, False)
    for label, state, text, decision in CASES
]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("label", "state", "prose", "expected", "owner", "evidence", "stage", "stale"),
    BASE_CASES + CONTEXT_CASES,
    ids=[f"{'owner' if row[4] else 'no-letter'}-{row[0]}" for row in BASE_CASES + CONTEXT_CASES],
)
async def test_reviewed_printed_instructions(
    tmp_path: Path,
    label: str,
    state: str,
    prose: str,
    expected: str,
    owner: bool,
    evidence: str,
    stage: str | None,
    stale: bool,
    record_property: Callable[[str, str], None],
) -> None:
    record, answers = archived()
    assert record.ticket.stage
    clock = [record.finished_at + timedelta(seconds=1)]
    research = research_for(evidence, stage)
    # The driver is filing for the first time in these ticket-instruction scenarios.
    answers = replace(
        answers,
        prior_appeal=PriorAppeal.NOT_FILED,
        vehicle_relationship=VehicleRelationship.REGISTERED_OWNER
        if owner
        else VehicleRelationship.DRIVER_NOT_OWNER,
    )
    svc, payments, lob = _build_saugus_checkout(tmp_path, clock_ref=clock, paid_cohort_cap=1)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://local.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": ""})).json()["workspace_id"]
            front = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            back = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={
                        "content_type": "image/png",
                        "data_base64": notice_png(prose if state != "UNREADABLE" else "###"),
                    },
                )
            ).json()["photo_ref"]
            body = _saugus_intake(front, stage=stage or record.ticket.stage)
            ticket = body["ticket"]
            assert isinstance(ticket, dict)
            ticket.update(issue_date="2026-12-02", printed_deadline=None)
            body.update(
                citation_back_photo_ref=back,
                photo_refs=[],
                printed_instructions={"state": state, "text": prose, "photo_refs": [front, back]},
            )
            got = await api.post(f"/workspaces/{ws}/intake", json=body)
            assert got.status_code == 200, got.text
            case = got.json()["case_id"]
            old = svc._store.get_research(case)
            svc._store.save_research(
                case,
                research_json(research),
                answers_json(answers),
                clock[0],
                old.revision if old else None,
            )
    finally:
        svc._store.close()
    svc, payments, lob = _build_saugus_checkout(tmp_path, clock_ref=clock, paid_cohort_cap=1)
    if stale:
        clock[0] += timedelta(hours=24)
    try:
        stored = svc._store.get_intake(case)
        assert stored is not None
        assert json.loads(stored.intake_json)["printed_instructions"]["text"] == prose
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://local.test",
            headers=ALICE,
        ) as api:
            foreign = await api.post(
                f"/cases/{case}/authorization",
                headers=BOB,
                json={"payment_method_id": "pm_fictional", "terms_accepted": True},
            )
            assert foreign.status_code == 404, foreign.text
            no_consent = await api.post(
                f"/cases/{case}/authorization",
                json={"payment_method_id": "pm_fictional", "terms_accepted": False},
            )
            assert no_consent.status_code == 422, no_consent.text
            assert no_consent.json() == {"detail": "invalid_request"}
            view = (await api.get(f"/cases/{case}/pre-hold")).json()
            if expected == "offer":
                assert view["kind"] == "offer", view
            else:
                assert view["kind"] == "stop", view
                if expected == "permission":
                    assert "giving you permission" in view["message"].lower(), view
                else:
                    assert view["reason_key"] == expected, view
                    assert (
                        "photo" in view["message"]
                        if state == "UNREADABLE"
                        else "issuer" in view["message"]
                    )
                assert view["official_url"].startswith("https://www.saugus-ma.gov/")
                status = (await api.get(f"/cases/{case}/status")).json()
                assert status["state"] == "STOPPED_NO_CHARGE", status
                assert status["stop"]["reason_key"] == view["reason_key"], status
                denied = await api.post(
                    f"/cases/{case}/authorization",
                    json={"payment_method_id": "pm_fictional", "terms_accepted": True},
                )
                assert denied.status_code == 409, denied.text
            assert not payments.authorizations
            assert not lob.calls
            with sqlite3.connect(tmp_path / "data" / "parkingbreaker.sqlite") as db:
                counts = {
                    table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in (
                        "pb_intake_authorization_attempts",
                        "pb_payment_operations",
                        "pb_mail_attempts",
                    )
                }
            assert not any(counts.values())
            record_property(
                "observed",
                json.dumps(
                    {
                        "fixture": label,
                        "owner": owner,
                        "photo_state": state,
                        "text": prose,
                        "expected": expected,
                        "source_fixture": evidence,
                        "source_age": "over 24 hours" if stale else "current",
                        "stage": stage or record.ticket.stage,
                        "decision": view["kind"],
                        "url": view.get("official_url"),
                        "quote": view.get("official_quote"),
                        "reason": view.get("reason_key"),
                        "message": view.get("message"),
                        "foreign_checkout_http": foreign.status_code,
                        "no_consent_checkout_http": no_consent.status_code,
                        "persisted": counts,
                    }
                ),
            )
    finally:
        svc._store.close()


@pytest.mark.parametrize(
    "mutation",
    [
        "different-photos",
        "reordered",
        "other-confirmation",
        "missing-text",
        "unexpected-text",
        "over-limit",
    ],
)
def test_inconsistent_review_is_rejected(mutation: str) -> None:
    f, b = "photo_" + "a" * 64, "photo_" + "b" * 64
    body = _saugus_intake(f)
    review: dict[str, JsonValue] = {
        "state": "TRANSCRIBED",
        "text": PERIOD,
        "photo_refs": [f, b],
        "confirmation_id": "first",
    }
    body.update(
        citation_back_photo_ref=b,
        photo_refs=[],
        ticket_confirmation_command_id="first",
        printed_instructions=review,
    )
    assert s.SubmitIntake.model_validate(body).printed_instructions is not None
    if mutation == "different-photos":
        review["photo_refs"] = [f]
    elif mutation == "reordered":
        review["photo_refs"] = [b, f]
    elif mutation == "other-confirmation":
        review["confirmation_id"] = "second"
    elif mutation == "missing-text":
        review["text"] = "   "
    elif mutation == "unexpected-text":
        review["state"] = "NONE"
    else:
        review["text"] = "a" * 4001
    with pytest.raises(ValidationError):
        s.SubmitIntake.model_validate(body)
