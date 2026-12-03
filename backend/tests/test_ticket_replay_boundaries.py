"""Boundary and recovery cases absent from the original field evidence."""

import copy
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from httpx2 import ASGITransport, AsyncClient

import test_t21_payment_scenarios as rules
from parkingbreaker.address_policy import remedy_for_responsibility
from parkingbreaker.api.app import create_app
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.case_service import ResearchDeps
from parkingbreaker.customer_checkout import CustomerCheckout
from parkingbreaker.filing_answers import filing_answers
from parkingbreaker.lob_fakes import FakeLobClient
from parkingbreaker.lob_submission import (
    Accepted,
    LetterEvidence,
    LetterRequest,
    LobResponse,
    Uncertain,
)
from parkingbreaker.payment_state import PaymentState
from parkingbreaker.research.extractor import LlmExtractor
from parkingbreaker.research.fakes import FakeSearcher
from parkingbreaker.research.resolution import (
    NoticeFact,
    TicketNoticeFacts,
    only_missing_notice_date,
)
from parkingbreaker.research_records import answers_json, decode_answers
from parkingbreaker.transaction_store import SqliteTransactionStore
from test_case_service import ALICE, INTAKE, PM, Clock, service, stripe, submit
from test_case_service import anyio_backend as anyio_backend
from test_case_service import fake_resolution as fake_resolution
from test_submission_coordinator import NOW, prepared, step
from test_t21_trigger_scenarios import ISSUE, NOTICE, trigger_inputs
from test_t30_remedy import assert_full_refund, assert_one_charge, mailed_case


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("notice", "evidence_gap"),
    [
        (None, None),
        (ISSUE - timedelta(days=1), None),
        (ISSUE, None),
        (NOTICE, None),
        (None, "address"),
        (None, "clock-quote"),
    ],
    ids=["absent", "before-issue", "same-day", "later", "address-and-date", "unverified-clock"],
)
async def test_legacy_notice_at_checkout(
    tmp_path: Path,
    notice: date | None,
    evidence_gap: str | None,
    record_property: Callable[[str, str], None],
) -> None:
    """A legacy answer is not evidence of a notice date; preserve its original bytes."""
    clock = Clock()
    clock.now = datetime(2026, 10, 7, 12, tzinfo=UTC)
    payments, transport = stripe()
    path = tmp_path / "notice.sqlite"
    real = service(path, payments, clock)
    fetcher, model = trigger_inputs("NOTICE_DATE", "NOTICE_DATE")
    if evidence_gap == "address":
        assert isinstance(model.reply, dict)
        findings = model.reply["findings"]
        assert isinstance(findings, list)
        model.reply["findings"] = [
            row for row in findings if isinstance(row, dict) and row["key"] != "MAILING_ADDRESS"
        ]
    if evidence_gap == "clock-quote":
        fetcher, model = trigger_inputs("ISSUE_DATE", "NOTICE_DATE", bare=True)
    lob = FakeLobClient()
    deps = replace(
        real._deps,
        paid_cohort_cap=1,
        lob=lob,
        research=ResearchDeps(
            fetcher,
            LlmExtractor(model),
            FakeSearcher(lambda _: ()),
            lambda _: None,
            known_records=(
                {
                    "status": "active",
                    "online_appeal_url": rules.POLICY,
                    "mail_acceptance_policy": {"official_source_url": rules.PROCEDURE},
                },
            ),
        ),
    )
    checkout = CustomerCheckout(deps)
    try:
        body = copy.deepcopy(INTAKE)
        body["ticket"].update(
            issue_date=ISSUE.isoformat(),
            notice_date=notice.isoformat() if notice else None,
            stage="first-level review",
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(checkout)), base_url="http://local.test"
        ) as api:
            _, receipt = await submit(api, body)
            case = receipt["case_id"]
        saved = checkout._store.get_research(case)
        assert saved is not None
        actual = decode_answers(saved.answers_json)
        assert actual.notice_issue_date == notice
        legacy = answers_json(replace(actual, notice_issue_date=notice or ISSUE))
        checkout._store.save_research(case, saved.research_json, legacy, clock(), saved.revision)
        checkout._store.close()
        checkout = CustomerCheckout(replace(deps, store=SqliteTransactionStore(path)))
        async with AsyncClient(
            transport=ASGITransport(app=create_app(checkout)),
            base_url="http://local.test",
            headers=ALICE,
        ) as api:
            response = await api.get(f"/cases/{case}/pre-hold")
            assert response.status_code == 200, response.text
            view = response.json()
            if notice is None or notice < ISSUE:
                assert view["kind"] == "stop"
                if evidence_gap is not None:
                    assert "could not verify" in view["message"].lower()
                    assert "notice for its issue date" not in view["message"]
                elif notice is None:
                    assert "notice for its issue date" in view["message"]
                    current = checkout._prehold_resolution(case)
                    assert current is not None
                    research, effective_answers, _ = current
                    instructions = "Your notice gives 30 calendar days."
                    with_conflict = research.resolve(
                        effective_answers,
                        ticket_notice_facts=TicketNoticeFacts(
                            instructions,
                            confirmed=True,
                            deadline_days=NoticeFact(30, "30 calendar days"),
                        ),
                    )
                    assert with_conflict.notice_conflicts
                    assert not only_missing_notice_date(
                        with_conflict, research.ticket, research.candidates, research.sources
                    )
                else:
                    assert "before the ticket issue date" in view["message"]
                assert view["official_url"].startswith("https://")
                assert (await api.post(f"/cases/{case}/authorization", json=PM)).status_code == 409
            else:
                assert view["kind"] == "offer", view
            record_property(
                "observed",
                json.dumps(
                    {
                        "decision": view["kind"],
                        "message": view.get("message"),
                        "url": view.get("official_url"),
                        "reason": view.get("reason_key"),
                    }
                ),
            )
            old = checkout._store.get_research(case)
            original = checkout._store.get_intake(case)
            assert old is not None
            assert original is not None
            assert old.answers_json == legacy
            assert filing_answers(old, original).notice_issue_date == notice
            assert checkout._store.pending_authorization_attempt(case) is None
            assert not transport.calls
            assert not lob.calls
    finally:
        checkout._store.close()


class LostAcceptance(FakeLobClient):
    """Simulated external service persists acceptance, then drops the response."""

    def create_letter(self, request: LetterRequest, idempotency_key: str) -> LobResponse:
        super().create_letter(request, idempotency_key)
        raise TimeoutError("synthetic lost reply")


@pytest.mark.parametrize("lookup_available", [False, True], ids=["review", "reconciled"])
def test_accepted_lost_reopened_after_key_expiry(
    tmp_path: Path,
    lookup_available: bool,
    monkeypatch: pytest.MonkeyPatch,
    record_property: Callable[[str, str], None],
) -> None:
    path = tmp_path / "lost.sqlite"
    client = LostAcceptance(
        script=[
            LobResponse(201, letter_id="fictional-original", evidence=LetterEvidence.PRODUCTION)
        ]
    )
    with SqliteTransactionStore(path) as store:
        case = prepared(store)
        first = step(store, client, case)
        assert isinstance(first.outcome, Uncertain)
        assert list(client.letters.values()) == ["fictional-original"]
    with SqliteTransactionStore(path) as store:
        if not lookup_available:

            def outage(token: str) -> None:
                client.lookups.append(token)
                raise TimeoutError("fixture: incomplete lookup")

            monkeypatch.setattr(client, "find_by_metadata", outage)
        cursor = step(
            store,
            client,
            case,
            first,
            NOW + timedelta(hours=48),
            ("route", "capture") if lookup_available else (),
        )
        if lookup_available:
            assert cursor.outcome == Accepted("fictional-original")
            recovered = store.get_case(case.case_token)
            assert recovered is not None
            assert recovered.payment_state == PaymentState.CAPTURE_PENDING
        else:
            assert isinstance(cursor.outcome, Uncertain)
            assert cursor.lookup_only
            assert store.get_case(case.case_token) == case
        assert len(client.calls) == len(client.lookups) == len(client.letters) == 1
        assert store.submission_cursor(case.case_token, 1) == cursor
        record_property(
            "observed",
            json.dumps(
                {
                    "result": type(cursor.outcome).__name__,
                    "lookup_only": cursor.lookup_only,
                    "lookups": len(client.lookups),
                    "create_attempts": len(client.calls),
                    "accepted_letters": len(client.letters),
                }
            ),
        )


@pytest.mark.anyio
async def test_returned_letter_with_disputed_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record_property: Callable[[str, str], None]
) -> None:
    """Reopen the original letter with a verified alternate office but two different dates."""
    async with mailed_case(tmp_path, monkeypatch) as mailing:
        mailing.confirm_return()
        mailing.correct_destination()
        saved = mailing.store.get_research(mailing.case_id)
        assert saved is not None
        answers = decode_answers(saved.answers_json)
        mailing.store.save_research(
            mailing.case_id,
            saved.research_json,
            answers_json(
                replace(answers, printed_deadline=mailing.clock().date() + timedelta(days=80))
            ),
            mailing.clock(),
            saved.revision,
        )
        mailing.restart()
        with patch(
            "parkingbreaker.case_service.remedy_for_responsibility", wraps=remedy_for_responsibility
        ) as policy:
            with pytest.raises(ServiceConflict, match="remail_not_available"):
                mailing.remail_approval()
            choices = [
                call.kwargs
                for call in policy.call_args_list
                if call.kwargs.get("other_verified_address_exists")
            ]
            assert choices
            assert all(not choice["deadline_feasible"] for choice in choices)
        mailing.sweep()
        status = mailing.real.status(mailing.case_id).return_remedy
        assert status is not None
        assert not status.remail
        assert status.refund_status == "completed"
        assert_full_refund(mailing)
        assert_one_charge(mailing)
        assert mailing.store.get(mailing.token, 2) is None
        assert len(mailing.lob.calls) == 1
        record_property(
            "observed",
            json.dumps(
                {
                    "remail_available": status.remail,
                    "refund_status": status.refund_status,
                    "refund_cents": status.refund_cents,
                    "message": status.message,
                    "letter_creates": len(mailing.lob.calls),
                    "second_attempt": mailing.store.get(mailing.token, 2) is not None,
                }
            ),
        )
