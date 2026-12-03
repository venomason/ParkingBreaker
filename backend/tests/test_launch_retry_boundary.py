"""No second mailing when the filing cutoff and the provider retry cutoff intersect."""

from datetime import timedelta
from pathlib import Path

import pytest

from parkingbreaker.case_state import CaseState
from parkingbreaker.lob_submission import (
    DEFAULT_RETRY_POLICY,
    VERIFIED_IDEMPOTENCY_WINDOW,
    Accepted,
    LetterEvidence,
    MetadataLookup,
    Uncertain,
)
from test_beta_admission import NOW
from test_beta_dispatch_timing import (
    ORIGINAL,
    TOKEN,
    Beta,
    Deadline,
    LostAnswer,
    assert_no_money_or_second_attempt,
)


@pytest.mark.parametrize("offset", [-1, 0, 1], ids=["before", "at", "after"])
@pytest.mark.parametrize("feasible", [True, False], ids=["can-file", "past-filing-cutoff"])
@pytest.mark.parametrize("found", [True, False], ids=["original-found", "lookup-incomplete"])
@pytest.mark.parametrize("reopen", [False, True], ids=["same-process", "reopened"])
def test_filing_clock_and_original_attempt_cutoff(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    offset: int,
    feasible: bool,
    found: bool,
    reopen: bool,
) -> None:
    beta = Beta(tmp_path / "orders.sqlite")
    try:
        original = LostAnswer(evidence=LetterEvidence.PRODUCTION)
        beta.lob = original
        beta.dispatch(NOW + timedelta(minutes=1))
        first = beta.cursor
        assert isinstance(first.outcome, Uncertain)
        assert original.letters == {TOKEN: ORIGINAL}
        frozen = original.calls[0]
        if reopen:
            beta.restart()
        beta.deadline = Deadline(feasible)
        if not found:

            def unavailable(token: str) -> MetadataLookup:
                original.lookups.append(token)
                return MetadataLookup(authoritative=False)

            monkeypatch.setattr(original, "find_by_metadata", unavailable)
        cutoff = (
            first.first_sent_at + VERIFIED_IDEMPOTENCY_WINDOW - DEFAULT_RETRY_POLICY.lookup_margin
        )
        beta.dispatch(cutoff + timedelta(seconds=offset))
        expected_replay = offset < 0 and feasible
        expected_settled = expected_replay or (offset >= 0 and found)
        assert original.calls == [frozen] * (1 + int(expected_replay))
        assert original.lookups == ([TOKEN] if offset >= 0 else [])
        assert original.letters == {TOKEN: ORIGINAL}
        if expected_settled:
            assert isinstance(beta.cursor.outcome, Accepted)
            assert beta.cursor.outcome.letter_id == ORIGINAL
            assert beta.case.letter_state is CaseState.IN_TRANSIT
        else:
            assert isinstance(beta.cursor.outcome, Uncertain)
            assert beta.case.letter_state is CaseState.SUBMITTING
        assert_no_money_or_second_attempt(beta)
    finally:
        beta.store.close()
