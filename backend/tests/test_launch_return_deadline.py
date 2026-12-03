"""A disputed date cannot authorize a replacement or delay a verified full refund."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from parkingbreaker.address_policy import AddressFaultFinding
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.research_records import answers_json, decode_answers, decode_research
from parkingbreaker.returned_mail import UspsReturnReason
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
