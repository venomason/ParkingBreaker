"""Synthetic QA matrix summarizer for fixed issuer/tier/days cases."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

_ISSUERS = ("santa_monica", "lasd", "beverly_hills", "pasadena", "ladot")
_TIERS = ("P2300", "P3000")
_DAYS = (21, 14)


def _matrix_key(issuer: str, tier: str, days: int) -> str:
    return f"{issuer}:{tier}:{days}"


def _matrix_keys() -> tuple[str, ...]:
    keys: list[str] = []
    for issuer in _ISSUERS:
        for tier in _TIERS:
            for days in _DAYS:
                # DECISION-GRILL: LADOT offers P3000 certified only on Lob.
                if issuer == "ladot" and tier == "P2300":
                    continue
                keys.append(_matrix_key(issuer, tier, days))
    return tuple(keys)


KEYS: tuple[str, ...] = _matrix_keys()

_KEY_SET = frozenset(KEYS)
_OUTCOMES = frozenset({"pass", "fail", "skipped"})
_ROW_FIELDS = frozenset({"case_key", "run_id", "candidate", "config", "outcome", "evidence_id"})
_EVIDENCE_FIELDS = frozenset({"case_key", "run_id", "candidate", "config"})
_REASON_ORDER = (
    "MALFORMED",
    "MIXED",
    "DUPLICATE",
    "UNEXPECTED",
    "INCOMPLETE",
    "MISSING_PROOF",
    "FAILED",
    "SKIPPED",
)


def _empty_counts() -> dict[str, int]:
    return {"pass": 0, "fail": 0, "skipped": 0, "total": 0}


def _malformed() -> dict[str, Any]:
    return {"ok": False, "counts": _empty_counts(), "reason_codes": ["MALFORMED"]}


def _is_str(value: object) -> bool:
    return isinstance(value, str) and value != ""


def _valid_case_key(case_key: str) -> bool:
    parts = case_key.split(":")
    if len(parts) != 3:
        return False
    issuer, tier, days_s = parts
    if not issuer or tier not in _TIERS or days_s not in ("21", "14"):
        return False
    return case_key == f"{issuer}:{tier}:{days_s}"


def summarize(
    rows: Sequence[Mapping[str, Any]] | None,
    *,
    run_id: str,
    candidate: str,
    config: str,
    evidence: Mapping[str, Mapping[str, Any]] | None,
) -> dict[str, Any]:
    """Summarize matrix rows against fixed KEYS; never embed untrusted row or evidence payloads."""
    if not _is_str(run_id) or not _is_str(candidate) or not _is_str(config):
        return _malformed()

    if rows is None or not isinstance(rows, Sequence) or isinstance(rows, (str, bytes)):
        return _malformed()

    if evidence is None or not isinstance(evidence, Mapping):
        return _malformed()

    counts = _empty_counts()
    seen_keys: list[str] = []
    mixed = False
    malformed = False
    missing_proof = False

    for row in rows:
        if not isinstance(row, Mapping):
            malformed = True
            break

        if frozenset(row.keys()) != _ROW_FIELDS:
            malformed = True
            break

        case_key = row["case_key"]
        row_run = row["run_id"]
        row_cand = row["candidate"]
        row_cfg = row["config"]
        outcome = row["outcome"]
        evidence_id = row["evidence_id"]

        if (
            not _is_str(case_key)
            or not _valid_case_key(case_key)
            or not _is_str(row_run)
            or not _is_str(row_cand)
            or not _is_str(row_cfg)
            or not isinstance(outcome, str)
            or outcome not in _OUTCOMES
            or not isinstance(evidence_id, str)
        ):
            malformed = True
            break

        if row_run != run_id or row_cand != candidate or row_cfg != config:
            mixed = True

        seen_keys.append(case_key)
        counts[outcome] += 1
        counts["total"] += 1

        if outcome in ("pass", "fail"):
            if evidence_id == "":
                missing_proof = True
                continue
            proof = evidence.get(evidence_id)
            if not isinstance(proof, Mapping) or frozenset(proof.keys()) != _EVIDENCE_FIELDS:
                missing_proof = True
                continue
            if (
                proof["case_key"] != case_key
                or proof["run_id"] != run_id
                or proof["candidate"] != candidate
                or proof["config"] != config
            ):
                missing_proof = True

    if malformed:
        return _malformed()

    seen_set = set(seen_keys)
    duplicate = len(seen_keys) != len(seen_set)
    unexpected = bool(seen_set - _KEY_SET)
    incomplete = _KEY_SET - seen_set != set() or len(seen_keys) != len(KEYS)

    reason_codes: list[str] = []
    if mixed:
        reason_codes.append("MIXED")
    if duplicate:
        reason_codes.append("DUPLICATE")
    if unexpected:
        reason_codes.append("UNEXPECTED")
    if incomplete:
        reason_codes.append("INCOMPLETE")
    if missing_proof:
        reason_codes.append("MISSING_PROOF")

    if counts["fail"]:
        reason_codes.append("FAILED")
    if counts["skipped"]:
        reason_codes.append("SKIPPED")
    ordered = [code for code in _REASON_ORDER if code in reason_codes]
    ok = not ordered

    return {"ok": ok, "counts": counts, "reason_codes": ordered}
