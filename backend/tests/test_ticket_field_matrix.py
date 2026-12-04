"""Local replay of a fictional hosted ticket; only normalized research was retained."""

import gzip
import hashlib
import json
import sqlite3
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import NotRequired, TypedDict

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.api.app import create_app
from parkingbreaker.json_types import JsonValue
from parkingbreaker.research.extractor import build_prompt, parse_findings
from parkingbreaker.research.questions import FactKey
from parkingbreaker.research.resolution import PriorAppeal, ResearchAnswers, VehicleRelationship
from parkingbreaker.research.run import ResearchResult
from parkingbreaker.research_records import (
    answers_json,
    decode_answers,
    decode_research,
    research_json,
)
from test_case_service import ALICE, PNG_B64
from test_case_service import anyio_backend as anyio_backend
from test_saugus_and_prehold_checkout import _build_saugus_checkout, _saugus_intake
from test_saugus_and_prehold_checkout import _public_dns as _public_dns


class Fixture(TypedDict):
    evidence: str
    printed: str
    relation: str
    stage: NotRequired[str]
    stale: NotRequired[bool]


class Expected(TypedDict):
    decision: str
    message: str
    holds: int
    letters: int


class Scenario(TypedDict):
    id: str
    fixture: Fixture
    expected: Expected


ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/verification/ticket-scenarios"
CASES: list[Scenario] = json.loads((EVIDENCE / "matrix.json").read_text())["cases"]
ARCHIVE = Path(__file__).parent / "fixtures/saugus-owner-20261202.json.gz"
PRINTED = {
    "absent": None,
    "matching": date(2026, 12, 23),
    "earlier": date(2026, 12, 22),
    "later": date(2026, 12, 24),
}


@lru_cache
def archived() -> tuple[ResearchResult, ResearchAnswers]:
    snapshot = ARCHIVE.read_bytes()
    origin = json.loads((EVIDENCE / "saugus-origin.json").read_text())
    assert hashlib.sha256(snapshot).hexdigest() == origin["portable_replay_sha256"]
    data = json.loads(gzip.decompress(snapshot))
    return decode_research(json.dumps(data["research"])), decode_answers(
        json.dumps(data["answers"])
    )


@lru_cache
def research_for(evidence: str, stage: str | None) -> ResearchResult:
    research, _ = archived()
    if evidence != "retained_missing":
        prompt = build_prompt(research.questions, research.sources)
        _, refs = prompt.user.split("Deadline references copied from the pages above:\n")
        (ref,) = [json.loads(line) for line in refs.splitlines()]
        days = next(f for f in research.findings if f.key == FactKey.DEADLINE_DAYS)
        assert ref["explicit_day_period"]
        assert ref["verbatim_quote"] == days.verbatim_quote
        claim: dict[str, JsonValue] = {
            "key": "DEADLINE_ABSOLUTE",
            "status": "CONFIRMED",
            "value": {"applicable": False, "date": None},
            "source_sha256s": ["f" * 64 if evidence == "wrong_hash" else ref["source_sha256"]],
            "jurisdiction": days.jurisdiction,
            "stage": "second-stage appeal" if evidence == "other_stage" else ref["source_stage"],
            "verbatim_quote": ref["verbatim_quote"],
            "scope_quote": ref["scope_quote"],
        }
        (finding,) = parse_findings({"findings": [claim]})
        research = replace(
            research,
            findings=tuple(finding if f.key == finding.key else f for f in research.findings),
        )
    if stage:
        research = replace(research, ticket=replace(research.ticket, stage=stage))
    return research.reassess()


@pytest.mark.anyio
@pytest.mark.parametrize("row", CASES, ids=[row["id"] for row in CASES])
async def test_saugus_checkout(
    tmp_path: Path, row: Scenario, record_property: Callable[[str, str], None]
) -> None:
    given, expected = row["fixture"], row["expected"]
    record, answers = archived()
    research = research_for(given["evidence"], given.get("stage"))
    printed = PRINTED[given["printed"]]
    # The driver is filing for the first time in these ticket-field scenarios.
    answers = replace(
        answers,
        prior_appeal=PriorAppeal.NOT_FILED,
        printed_deadline=printed,
        vehicle_relationship=VehicleRelationship.REGISTERED_OWNER
        if given["relation"] == "owner"
        else VehicleRelationship.DRIVER_NOT_OWNER,
    )
    clock = [record.finished_at + timedelta(seconds=1)]
    svc, payments, lob = _build_saugus_checkout(tmp_path, clock_ref=clock, paid_cohort_cap=1)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://local.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": ""})).json()["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            assert record.ticket.stage is not None
            body = _saugus_intake(photo, stage=given.get("stage", record.ticket.stage))
            ticket = body["ticket"]
            assert isinstance(ticket, dict)
            ticket.update(
                issue_date="2026-12-02", printed_deadline=printed.isoformat() if printed else None
            )
            response = await api.post(f"/workspaces/{ws}/intake", json=body)
            assert response.status_code == 200, response.text
            case = response.json()["case_id"]
            previous = svc._store.get_research(case)
            saved = svc._store.save_research(
                case,
                research_json(research),
                answers_json(answers),
                clock[0],
                None if previous is None else previous.revision,
            )
        assert not payments.authorizations
        assert not lob.calls
        svc._store.close()
        if given.get("stale"):
            clock[0] += timedelta(hours=24)
        svc, payments, lob = _build_saugus_checkout(tmp_path, clock_ref=clock, paid_cohort_cap=1)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://local.test",
            headers=ALICE,
        ) as api:
            response = await api.get(f"/cases/{case}/pre-hold")
            assert response.status_code == 200, response.text
            view = response.json()
            if expected["decision"] == "proceed":
                assert view["kind"] == "offer", view
            else:
                assert view["kind"] == "stop", view
                assert (
                    expected["message"]
                    in (view["message"] + " " + (view.get("official_quote") or "")).lower()
                ), view
                assert view["official_url"].startswith("https://www.saugus-ma.gov/")
                status = (await api.get(f"/cases/{case}/status")).json()
                assert status["state"] == "STOPPED_NO_CHARGE"
                assert status["stop"]["reason_key"] == view["reason_key"]
                denied = await api.post(
                    f"/cases/{case}/authorization",
                    json={"payment_method_id": "pm_fictional", "terms_accepted": True},
                )
                assert denied.status_code == 409
            replay = svc._store.get_research(case)
            assert replay == saved
            assert svc._store.pending_authorization_attempt(case) is None
            assert len(payments.authorizations) == expected["holds"]
            assert len(lob.calls) == expected["letters"]
            with sqlite3.connect(tmp_path / "data" / "parkingbreaker.sqlite") as db:
                counts = {
                    table: db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                    for table in (
                        "pb_intake_authorization_attempts",
                        "pb_payment_operations",
                        "pb_mail_attempts",
                    )
                }
            assert all(count == 0 for count in counts.values()), counts
            record_property(
                "observed",
                json.dumps(
                    {
                        "decision": view["kind"],
                        "message": view.get("message"),
                        "quote": view.get("official_quote"),
                        "reason": view.get("reason_key"),
                        "url": view.get("official_url"),
                        "persisted": counts,
                    }
                ),
            )
    finally:
        svc._store.close()
