from __future__ import annotations

from dataclasses import replace

from parkingbreaker.bench.engineering_disposition import (
    EngineeringBucket,
    classify_engineering_disposition,
    summarize_buckets,
)
from parkingbreaker.bench.score import score_run
from parkingbreaker.case_state import HardStop, StopFamily
from test_bench_score import key, run, stopped


def test_verified_serviceable_when_key_and_run_agree() -> None:
    row = key()
    scored = score_run(run(), row)
    assert scored.verdict == "correct"
    disposition = classify_engineering_disposition(row, scored)
    assert disposition.bucket is EngineeringBucket.VERIFIED_SERVICEABLE


def test_pipeline_defect_on_wrong_serviceable() -> None:
    row = replace(
        key(),
        expected=replace(
            key().expected,
            outcome_family=StopFamily.PROCESS_INCOMPATIBLE,
            hard_stop=HardStop.S3,
        ),
    )
    scored = score_run(run(), row)
    assert scored.verdict == "wrong SERVICEABLE"
    disposition = classify_engineering_disposition(row, scored)
    assert disposition.bucket is EngineeringBucket.PIPELINE_DEFECT


def test_intentional_unserviceable_on_matching_process_incompatible() -> None:
    row = replace(
        key(),
        expected=replace(
            key().expected,
            outcome_family=StopFamily.PROCESS_INCOMPATIBLE,
            hard_stop=HardStop.S3,
        ),
        status="certain",
    )
    pi = replace(
        stopped(run(), StopFamily.PROCESS_INCOMPATIBLE.value, HardStop.S3.value),
        issuer_outcome={
            **stopped(run()).issuer_outcome,
            "evidence": {
                "quotes": [
                    {"verbatim_quote": "A mandatory form is required.", "source_sha256": "a" * 64}
                ]
            },
        },
    )
    scored = score_run(pi, row)
    assert scored.verdict == "correct"
    disposition = classify_engineering_disposition(row, scored)
    assert disposition.bucket is EngineeringBucket.INTENTIONAL_UNSERVICEABLE


def test_excluded_when_answer_key_uncertain() -> None:
    row = replace(key(), uncertain_fields=(), status="excluded")
    scored = score_run(replace(run(), findings=(), resolution=None), row)
    assert scored.verdict == "excluded"
    disposition = classify_engineering_disposition(row, scored)
    assert disposition.bucket is EngineeringBucket.EXCLUDED


def test_not_yet_verified_is_evidence_debt_not_exclusion() -> None:
    row = replace(
        key(),
        expected=replace(
            key().expected, outcome_family=StopFamily.NOT_YET_VERIFIED, hard_stop=HardStop.S2
        ),
        status="certain",
    )
    scored = score_run(stopped(run()), row)
    assert scored.verdict == "correct"
    disposition = classify_engineering_disposition(row, scored)
    assert disposition.bucket is EngineeringBucket.EVIDENCE_DEBT


def test_conservative_stop_on_serviceable_key_is_pipeline_defect() -> None:
    scored = score_run(stopped(run()), key())
    assert scored.verdict == "safe-wrong-family"
    disposition = classify_engineering_disposition(key(), scored)
    assert disposition.bucket is EngineeringBucket.PIPELINE_DEFECT


def test_summarize_buckets_counts() -> None:
    row = key()
    scored = score_run(run(), row)
    disposition = classify_engineering_disposition(row, scored)
    counts = summarize_buckets(((row, scored, disposition),))
    assert counts.get(EngineeringBucket.VERIFIED_SERVICEABLE.value) == 1
