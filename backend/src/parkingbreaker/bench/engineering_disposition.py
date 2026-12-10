"""Classify bench scores for engineering vs intentional non-coverage.

The jurisdiction harness uses this layer so nationwide expansion does not treat every
refusal as a bug, and every false offer as acceptable variance.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

from parkingbreaker.bench.cases import KeyRow
from parkingbreaker.bench.score import RunScore
from parkingbreaker.case_state import StopFamily

type RegisterDisposition = Literal[
    "verified_serviceable",
    "documented_exclusion",
    "evidence_debt",
    "pipeline_defect",
    "excluded_from_score",
]


class EngineeringBucket(StrEnum):
    """What the product team should do with this jurisdiction run."""

    VERIFIED_SERVICEABLE = "verified_serviceable"
    INTENTIONAL_UNSERVICEABLE = "intentional_unserviceable"
    EVIDENCE_DEBT = "evidence_debt"
    PIPELINE_DEFECT = "pipeline_defect"
    EXCLUDED = "excluded"


@dataclass(frozen=True)
class Disposition:
    bucket: EngineeringBucket
    register_disposition: RegisterDisposition
    action: str
    signals: tuple[str, ...]


def classify_engineering_disposition(row: KeyRow, score: RunScore) -> Disposition:
    """Map one scored bench run to an engineering bucket and next action."""
    signals: list[str] = [f"verdict:{score.verdict}"]

    if score.verdict == "excluded":
        signals.append("answer_key_uncertain_or_unsigned")
        return Disposition(
            EngineeringBucket.EXCLUDED,
            "excluded_from_score",
            "Adjudicate or owner-sign the answer key before treating this place as scored.",
            tuple(signals),
        )

    expected = row.expected.outcome_family
    if score.verdict in {"wrong SERVICEABLE", "wrong PI"}:
        signals.append(f"expected:{expected}")
        signals.append(f"actual:{score.outcome_family}")
        if score.stopping_veto_codes:
            signals.extend(f"veto:{code}" for code in score.stopping_veto_codes)
        if score.research_reasons:
            signals.extend(f"reason:{reason}" for reason in score.research_reasons)
        detail = (
            "Fix pipeline: false mail-in path or wrong refusal family."
            if score.verdict == "wrong SERVICEABLE"
            else "Fix pipeline: refused a route the key treats as serviceable."
        )
        return Disposition(
            EngineeringBucket.PIPELINE_DEFECT,
            "pipeline_defect",
            detail,
            tuple(signals),
        )

    if score.verdict == "untraceable":
        signals.append(f"outcome:{score.outcome_family}")
        return Disposition(
            EngineeringBucket.PIPELINE_DEFECT,
            "pipeline_defect",
            "Fix pipeline: refusal is not reproducible (missing PI quote, family, or hard stop).",
            tuple(signals),
        )

    if score.verdict == "correct" and score.outcome_family == "SERVICEABLE":
        return Disposition(
            EngineeringBucket.VERIFIED_SERVICEABLE,
            "verified_serviceable",
            "Promote to register as bench-qualified serviceable when owner-signed.",
            tuple(signals),
        )

    official_exclusion = {
        StopFamily.PROCESS_INCOMPATIBLE.value,
        StopFamily.BUSINESS_EXCLUSION.value,
    }
    signals.append(f"expected:{expected}")
    if score.hard_stop:
        signals.append(f"hard_stop:{score.hard_stop}")

    if score.verdict == "correct" and expected in official_exclusion:
        return Disposition(
            EngineeringBucket.INTENTIONAL_UNSERVICEABLE,
            "documented_exclusion",
            "Record official exclusion; do not spend pipeline cycles unless sources change.",
            tuple(signals),
        )

    if score.verdict == "correct" and expected == "NOT_YET_VERIFIED":
        return Disposition(
            EngineeringBucket.EVIDENCE_DEBT,
            "evidence_debt",
            "Adjudicate official sources; a verified stop is not a served city.",
            tuple(signals),
        )

    if score.verdict == "safe-wrong-family" and expected == "SERVICEABLE":
        return Disposition(
            EngineeringBucket.PIPELINE_DEFECT,
            "pipeline_defect",
            "Fix pipeline: conservative stop on a city the key treats as mail-in serviceable.",
            tuple(signals),
        )

    if score.verdict == "safe-wrong-family" and expected in official_exclusion:
        return Disposition(
            EngineeringBucket.INTENTIONAL_UNSERVICEABLE,
            "documented_exclusion",
            "Safe stop on an excluded route; keep the official artifact, skip parser sprints.",
            tuple(signals),
        )

    if row.status != "certain" or expected == "NOT_YET_VERIFIED":
        signals.append(f"key_status:{row.status}")
        return Disposition(
            EngineeringBucket.EVIDENCE_DEBT,
            "evidence_debt",
            "Collect or adjudicate official sources; key is not production-ready.",
            tuple(signals),
        )

    return Disposition(
        EngineeringBucket.EVIDENCE_DEBT,
        "evidence_debt",
        "Review remaining mismatch against key safe_set and uncertain_fields.",
        tuple(signals),
    )


def summarize_buckets(
    items: tuple[tuple[KeyRow, RunScore, Disposition], ...],
) -> dict[str, int]:
    counts: dict[str, int] = {}
    for _, _, disposition in items:
        key = disposition.bucket.value
        counts[key] = counts.get(key, 0) + 1
    return counts
