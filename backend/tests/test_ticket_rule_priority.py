"""The same printed date cannot make two incompatible town rules interchangeable."""

import json
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta

import pytest

from parkingbreaker.research.findings import FindingStatus
from parkingbreaker.research.questions import FactKey
from parkingbreaker.research.resolution import RecoveryProgress, ResearchAnswers, resolve_research
from samples import source
from test_research_findings import SOURCES, confirmed, full_findings
from test_research_run import TICKET
from test_ticket_field_matrix import archived


@pytest.mark.parametrize("offset", [-1, 0, 1], ids=["before", "equal", "after"])
def test_same_case_evidence_age_boundary(
    offset: int, record_property: Callable[[str, str], None]
) -> None:
    research, _ = archived()
    earliest = min(research.started_at, *(s.retrieved_at for s in research.sources))
    now = earliest + timedelta(hours=24, microseconds=offset)
    current = research.evidence_current_at(now)
    assert current == (offset < 0)
    record_property(
        "observed", json.dumps({"age_offset_microseconds": offset, "evidence_current": current})
    )


@pytest.mark.parametrize(
    "fixed", [date(2026, 10, 21), date(2026, 10, 23)], ids=["earlier", "later"]
)
@pytest.mark.parametrize(
    "source_scope", ["fixed_only", "explicit_stage_rule", "both_current", "other_stage"]
)
@pytest.mark.parametrize("printed", ["absent", "fixed", "period"])
def test_competing_rule_priority(
    fixed: date, source_scope: str, printed: str, record_property: Callable[[str, str], None]
) -> None:
    regular = TICKET.issue_date + timedelta(days=21)
    assert regular == date(2026, 10, 22)
    quote = f"Your contest must be received by {fixed.isoformat()}."
    if source_scope == "explicit_stage_rule":
        quote = (
            f"For first-level review, your contest must be received by {fixed.isoformat()}. "
            "The 21-day period applies only to second-stage appeals."
        )
    page = source(quote, url="https://sfmta.com/fixed-contest-date")
    absolute = confirmed(
        FactKey.DEADLINE_ABSOLUTE,
        {"applicable": True, "date": fixed.isoformat()},
        quote,
        page.sha256,
    )
    findings = [f for f in full_findings() if f.key != FactKey.DEADLINE_ABSOLUTE]
    if source_scope == "fixed_only":
        findings = [
            f
            for f in findings
            if f.key not in {FactKey.DEADLINE_CLOCK_START, FactKey.DEADLINE_DAYS}
        ]
    elif source_scope == "explicit_stage_rule":
        findings = [
            replace(f, stage="second-stage appeal")
            if f.key in {FactKey.DEADLINE_CLOCK_START, FactKey.DEADLINE_DAYS}
            else f
            for f in findings
        ]
    elif source_scope == "other_stage":
        absolute = replace(absolute, stage="second-stage appeal")
    findings.append(absolute)
    pages = [*SOURCES, page]
    notice = {"absent": None, "fixed": fixed, "period": regular}[printed]
    resolved = resolve_research(
        TICKET,
        findings,
        findings,
        pages,
        RecoveryProgress(True, True),
        ResearchAnswers(printed_deadline=notice),
    )
    if source_scope == "both_current":
        # Neither official passage says another filing rule was superseded.
        assert set(resolved.official_deadline_candidates) == {regular, fixed}
        assert not resolved.filing_deadline_verified
    elif source_scope == "other_stage":
        # A foreign-stage fixed-date answer cannot establish absolute applicability.
        assert not resolved.research_complete or not resolved.filing_deadline_verified
    else:
        assert resolved.official_deadline_candidates == (fixed,)
        assert resolved.filing_deadline_verified == (notice in {None, fixed})
        assert absolute.status is FindingStatus.CONFIRMED
    record_property(
        "observed",
        json.dumps(
            {
                "official_dates": [d.isoformat() for d in resolved.official_deadline_candidates],
                "research_complete": resolved.research_complete,
                "verified_filing_date": resolved.filing_deadline_verified,
            }
        ),
    )
