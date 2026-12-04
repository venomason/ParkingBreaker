"""A disputed date cannot authorize a replacement or delay a verified full refund."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.address_policy import AddressFaultFinding
from parkingbreaker.api.app import create_app
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.lob_submission import LetterEvidence, LobResponse
from parkingbreaker.mail_request import envelope_sha256
from parkingbreaker.research_records import (
    answers_json,
    decode_answers,
    decode_research,
    research_json,
)
from parkingbreaker.returned_mail import UspsReturnReason
from test_case_service import ALICE, BOB
from test_case_service import anyio_backend as anyio_backend
from test_case_service import fake_resolution as fake_resolution
from test_t30_remedy import assert_full_refund, assert_one_charge, mailed_case


@pytest.mark.anyio
@pytest.mark.parametrize("deadline", ["matching", "earlier", "later"])
@pytest.mark.parametrize("fault", ["original-unknown", "verified-system-error"])
@pytest.mark.parametrize("reopen", [False, True], ids=["current", "reopened"])
async def test_returned_original_and_printed_date(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, deadline: str, fault: str, reopen: bool
) -> None:
    async with mailed_case(tmp_path, monkeypatch) as mailing:
        first = mailing.store.get(mailing.token, 1)
        if fault == "verified-system-error":
            mailing.confirm_return(
                finding=AddressFaultFinding.DESTINATION_WRONG_SOLE_CAUSE,
                reason=UspsReturnReason.NO_SUCH_NUMBER,
                evidence_ids=("verified-service-error",),
            )
        else:
            mailing.confirm_return()
        mailing.correct_destination()
        saved = mailing.store.get_research(mailing.case_id)
        assert saved is not None
        answers = decode_answers(saved.answers_json)
        research = decode_research(saved.research_json)
        dates = research.resolve(answers).official_deadline_candidates
        assert len(dates) == 1
        adopted = dates[0] + timedelta(days={"earlier": -1, "matching": 0, "later": 1}[deadline])
        mailing.store.save_research(
            mailing.case_id,
            saved.research_json,
            answers_json(replace(answers, printed_deadline=adopted)),
            mailing.clock(),
            saved.revision,
        )
        if reopen:
            mailing.restart()
        can_preview = deadline == "matching" and fault == "original-unknown"
        if can_preview:
            assert mailing.remail_approval().packet_sha256
        else:
            with pytest.raises(ServiceConflict, match="remail_not_available"):
                mailing.remail_approval()
        mailing.sweep()
        status = mailing.real.status(mailing.case_id).return_remedy
        assert status is not None
        if can_preview:
            assert status.kind == "RETURN_PENDING"
            assert status.reason_code == "REMAIL_REVIEW_AVAILABLE"
            assert "corrected packet" in status.message
            assert not status.remail
        else:
            assert not status.remail
            assert status.refund_status == "completed"
            assert_full_refund(mailing)
        assert_one_charge(mailing)
        assert len(mailing.lob.calls) == 1
        assert mailing.store.get(mailing.token, 1) == first
        assert mailing.store.get(mailing.token, 2) is None


@pytest.mark.anyio
@pytest.mark.parametrize("source", ["current-source", "aging-source"])
@pytest.mark.parametrize("when", ["before", "at", "after"])
@pytest.mark.parametrize("actor", ["owner", "other-user"])
async def test_returned_packet_review_across_source_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, source: str, when: str, actor: str
) -> None:
    """A saved preview grants neither continuing filing authority nor another user's consent."""
    async with mailed_case(tmp_path, monkeypatch) as mailing:
        first = mailing.store.get(mailing.token, 1)
        original_approval = mailing.store.get_approval_manifest(mailing.token, 1)
        assert first is not None
        assert original_approval is not None
        mailing.confirm_return()
        corrected = mailing.correct_destination()
        mailing.clock.now += timedelta(minutes=1)
        preview_at = mailing.clock()
        saved = mailing.store.get_research(mailing.case_id)
        assert saved is not None
        evidence = decode_research(saved.research_json)
        oldest = preview_at - timedelta(hours=24) + timedelta(seconds=2)
        sources = tuple(
            replace(s, retrieved_at=oldest if i == 0 and source == "aging-source" else preview_at)
            for i, s in enumerate(evidence.sources)
        )
        assert sources
        evidence = replace(evidence, started_at=preview_at, finished_at=preview_at, sources=sources)
        mailing.store.save_research(
            mailing.case_id, research_json(evidence), saved.answers_json, preview_at, saved.revision
        )
        preview = mailing.remail_approval()
        mailing.restart()
        mailing.clock.now = preview_at + timedelta(
            seconds=2, microseconds={"before": -1, "at": 0, "after": 1}[when]
        )
        expired = source == "aging-source" and when != "before"
        allowed = actor == "owner" and not expired
        path = f"/cases/{mailing.case_id}/approval"
        async with AsyncClient(
            transport=ASGITransport(app=create_app(mailing.real)), base_url="http://real.test"
        ) as client:
            response = await client.post(
                path,
                headers=ALICE if actor == "owner" else BOB,
                json=preview.model_dump(mode="json"),
            )
        assert response.status_code == (404 if actor == "other-user" else 409 if expired else 200)
        if actor == "owner" and expired:
            assert "remail_not_available" in response.text
        replacement = mailing.store.get(mailing.token, 2)
        assert (replacement is not None) is allowed
        if replacement is not None:
            assert replacement.request.recipient == corrected.address
            assert envelope_sha256(replacement.request) == preview.envelope_sha256
            assert hashlib.sha256(replacement.request.pdf).hexdigest() == preview.packet_sha256
        mailing.sweep()
        status = mailing.real.status(mailing.case_id).return_remedy
        assert status is not None
        if expired:
            assert_full_refund(mailing)
            assert "full refund is confirmed" in status.message
        elif allowed:
            assert mailing.payments.refund_calls == 0
            assert status.remail
        else:
            assert mailing.payments.refund_calls == 0
            assert status.reason_code == "REMAIL_REVIEW_AVAILABLE"
            assert "corrected packet" in status.message
        assert len(mailing.lob.calls) == (2 if allowed else 1)
        assert mailing.store.get(mailing.token, 1) == first
        assert mailing.store.get_approval_manifest(mailing.token, 1) == original_approval
        assert_one_charge(mailing)


@pytest.mark.anyio
@pytest.mark.parametrize("when", ["before", "at", "after"])
@pytest.mark.parametrize("printer", ["accept", "reject"])
async def test_approved_replacement_explains_a_local_stop_or_printer_refusal(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    when: str,
    printer: str,
    record_property: Callable[[str, str], None],
) -> None:
    async with mailed_case(tmp_path, monkeypatch) as mailing:
        original = mailing.store.get(mailing.token, 1)
        mailing.confirm_return()
        mailing.correct_destination()
        mailing.clock.now += timedelta(minutes=1)
        mailing.approve_remail()
        replacement = mailing.store.get(mailing.token, 2)
        assert replacement is not None
        saved = mailing.store.get_research(mailing.case_id)
        assert saved is not None
        evidence = decode_research(saved.research_json)
        first_evidence = min(evidence.started_at, *(s.retrieved_at for s in evidence.sources))
        mailing.clock.now = first_evidence + timedelta(
            hours=24, microseconds={"before": -1, "at": 0, "after": 1}[when]
        )
        mailing.lob.script = [
            LobResponse(200, "ltr_Replacement", evidence=LetterEvidence.PRODUCTION)
            if printer == "accept"
            else LobResponse(422, error="synthetic provider rejection")
        ]
        mailing.restart()
        mailing.sweep()
        customer = mailing.real.status(mailing.case_id)
        status = customer.return_remedy
        assert status is not None
        assert mailing.store.get(mailing.token, 1) == original
        assert mailing.store.get(mailing.token, 2) == replacement
        assert_one_charge(mailing)
        reached_printer = when == "before"
        assert len(mailing.lob.calls) == (2 if reached_printer else 1)
        if reached_printer:
            assert mailing.lob.calls[-1] == (replacement.key, replacement.request)
        if reached_printer and printer == "accept":
            assert status.remail
            assert "in transit" in status.message
            assert mailing.payments.refund_calls == 0
        else:
            assert_full_refund(mailing)
            assert not status.remail
            assert "full refund is confirmed" in status.message
            if reached_printer:
                assert status.reason_code == "REMAIL_NOT_SENT"
                assert "mail provider rejected" in status.message
            else:
                assert status.reason_code == "SERVICE_FAILURE"
                assert "verify" in status.message
                assert "provider rejected" not in status.message
        screen = customer.model_dump(
            mode="json",
            include={
                "state",
                "payment_state",
                "amount_cents",
                "selected_tier",
                "nonmailing_refund",
                "original_capture_basis",
                "original_mailing_evidence",
            },
        )
        screen["return_remedy"] = status.model_dump(mode="json", exclude={"proof_packet"})
        record_property("customer_screen", json.dumps(screen, sort_keys=True))
