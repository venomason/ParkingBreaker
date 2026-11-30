"""Read redacted Saugus qualification evidence from a stopped sandbox's bound data."""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

USAGE_KEYS = ("input_tokens", "output_tokens", "cost_cents")
JSON_REASONS = (
    "invalid_choices|output_limit|unfinished|invalid_message|tool_call|refusal|"
    "unusable_content|empty_or_invalid_json"
)
EXTRACTION_ERROR = re.compile(
    rf"unusable_response:(?:{JSON_REASONS}); input_tokens=\d+; output_tokens=\d+; "
    r"cost_cents=\d+; pages=\d+|[a-z_]+; http=(?:None|\d{3}); retryable=(?:True|False)"
    r"|budget exhausted"
)
GEMINI_WARNING = re.compile(
    rf"Gemini JSON unavailable: reason=({JSON_REASONS}) input_tokens=(\d+) output_tokens=(\d+)$"
)
ISSUER_WARNING = re.compile(
    r"issuer_(?:name|stage)_mismatch case_sha256=[a-f0-9]{64} "
    r"(?:reason=AI (?:issuer name shares no distinctive token with the candidate organization"
    r"|(?:issuer|deciding body) name is not established by its own cited quote)"
    r"\. source_sha256s=[a-f0-9]{64}(?:,[a-f0-9]{64}){0,2}"
    r"|source_sha256=[a-f0-9]{64} quote_sha256=[a-f0-9]{64})$"
)
SAFE_METHODS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "OTHER"}
)
SAFE_ROUTE = re.compile(r"(?:/[A-Za-z0-9_{}-]+(?:/[A-Za-z0-9_{}-]+)*|/|<unmatched>)\Z")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def parse_logs(lines):
    warnings, access_logs = [], []
    for raw in lines:
        line = raw.rstrip()
        for pattern in (GEMINI_WARNING, ISSUER_WARNING):
            match = pattern.search(line)
            if match:
                warnings.append(match[0])
        start = line.find("{")
        if start < 0 or not line.endswith("}"):
            continue
        try:
            entry = json.loads(line[start:])
        except ValueError:
            continue
        if (
            isinstance(entry, dict)
            and set(entry) == {"method", "route", "status", "duration_ms"}
            and entry["method"] in SAFE_METHODS
            and isinstance(entry["route"], str)
            and SAFE_ROUTE.fullmatch(entry["route"]) is not None
            and type(entry["status"]) is int
            and 100 <= entry["status"] <= 599
            and type(entry["duration_ms"]) in (int, float)
            and entry["duration_ms"] >= 0
        ):
            access_logs.append(entry)
    return warnings, access_logs


def snapshot(db_path):
    with sqlite3.connect(db_path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Sandbox SQLite integrity check failed")
        intakes, research, calls, spend = [], [], [], []
        for case_id, prehold, agency in db.execute(
            "SELECT intake_id, prehold_json, agency_json FROM pb_intake_records"
        ):
            decision = json.loads(prehold)
            item = {"case_sha256": digest(case_id), "kind": decision["kind"]}
            reason = decision.get("reason_key")
            if reason and re.fullmatch(r"[a-z0-9_.]{1,120}", reason):
                item["reason_key"] = reason
            if item.get("reason_key", "").endswith(".s7.name_mismatch") and agency:
                item["issuer_name_mismatch"] = json.loads(agency)[
                    "issuer_name_mismatch"
                ]
            intakes.append(item)
        for case_id, record in db.execute(
            "SELECT intake_id, research_json FROM pb_intake_research"
        ):
            envelope = json.loads(record)
            if envelope["kind"] != "research":
                raise ValueError("Unexpected sandbox research record kind")
            parsed = envelope["payload"]
            failures = [
                detail
                if isinstance(detail, str) and EXTRACTION_ERROR.fullmatch(detail)
                else "detail_unavailable"
                for attempt in parsed["attempts"]
                if attempt["stage"] == "required_extraction_failed"
                for detail in [attempt["error"]]
            ]
            research.append(
                {
                    "case_sha256": digest(case_id),
                    "record_sha256": digest(record),
                    "required_extraction_failures": failures,
                    "estimated_usage": {key: parsed["cost"][key] for key in USAGE_KEYS},
                }
            )
        for subject, seq, raw, at in db.execute(
            "SELECT subject_token, seq, entry_json, recorded_at FROM pb_ai_calls"
        ):
            entry = json.loads(raw)
            calls.append(
                {
                    "subject_sha256": digest(subject),
                    "seq": seq,
                    "recorded_at": at,
                    **{key: entry[key] for key in ("worker", "status", *USAGE_KEYS)},
                }
            )
        for subject, seq, worker, reserved, settled, at in db.execute(
            "SELECT subject_token, seq, worker, reserved_cents, settled_cents, reserved_at "
            "FROM pb_ai_spend"
        ):
            spend.append(
                {
                    "subject_sha256": digest(subject),
                    "seq": seq,
                    "worker": worker,
                    "reserved_cents": reserved,
                    "settled_cents": settled,
                    "reserved_at": at,
                }
            )
        return {
            "pb_intake_records": intakes,
            "pb_intake_research": research,
            "pb_ai_calls": calls,
            "pb_ai_spend": spend,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate")
    parser.add_argument("database", type=Path)
    parser.add_argument("--api-never-created", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{40}", args.candidate):
        parser.error("Expected a full candidate revision")
    warnings, access_logs = parse_logs(sys.stdin)
    result = {
        "candidate": args.candidate,
        "observed_utc": datetime.now(UTC).isoformat(),
        "warnings": warnings,
        "access_logs": access_logs,
    }
    if args.api_never_created and not args.database.exists():
        result["database_state"] = "api_never_created"
    else:
        result["database_state"] = "read_only_quick_check_passed"
        result["rows"] = snapshot(args.database)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
