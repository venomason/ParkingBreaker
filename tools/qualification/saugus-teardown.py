"""Read redacted Saugus qualification evidence from a stopped sandbox's bound data."""

import argparse
from collections import deque
import hashlib
import json
import math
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
ISSUER_PROVIDER_WARNING = re.compile(
    r"issuer_provider_failure case_sha256=[a-f0-9]{64} "
    r"operation=(?:issuer_assessment|link_assessment) "
    r"(?:unknown|connection_error|http_error|unusable_response); "
    r"http=(?:None|[1-5]\d{2}); retryable=(?:True|False)$"
)
SAFE_METHODS = frozenset(
    {"GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD", "OTHER"}
)
MAX_ACCESS_LOGS = 512
MAX_WARNINGS = 128
# Distinct exit status for "the evidence is not in the state this run requires".
# Anything non-zero keeps callers that use check=True honest; a dedicated code
# lets a harness tell an unexpected-state refusal apart from an argparse usage
# error (2) or an unhandled interpreter failure (1).
EXIT_UNEXPECTED_STATE = 3
ACCESS_LOGGER = "parkingbreaker.api.access:"
DOCKER_TIMESTAMP = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z ")
SAFE_LITERAL_ROUTES = frozenset({"/favicon.ico"})
SAFE_ROUTE = re.compile(r"(?:/[A-Za-z0-9_{}-]+(?:/[A-Za-z0-9_{}-]+)*|/|<unmatched>)\Z")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def parse_logs(lines):
    warnings = deque(maxlen=MAX_WARNINGS)
    access_logs = deque(maxlen=MAX_ACCESS_LOGS)
    invalid = overflow = warnings_overflow = 0
    for raw in lines:
        line = raw.rstrip()
        for pattern in (GEMINI_WARNING, ISSUER_WARNING, ISSUER_PROVIDER_WARNING):
            match = pattern.search(line)
            if match:
                if len(warnings) == MAX_WARNINGS:
                    warnings_overflow += 1
                warnings.append(match[0])
        payload = DOCKER_TIMESTAMP.sub("", line, count=1)
        logger_prefix = "INFO:" + ACCESS_LOGGER
        if payload.startswith(logger_prefix):
            payload = payload.removeprefix(logger_prefix)
        elif not payload.startswith("{"):
            continue
        try:
            entry = json.loads(payload)
        except ValueError:
            invalid += 1
            continue
        if (
            isinstance(entry, dict)
            and set(entry) == {"method", "route", "status", "duration_ms"}
            and isinstance(entry["method"], str)
            and entry["method"] in SAFE_METHODS
            and isinstance(entry["route"], str)
            and len(entry["route"]) <= 180
            and (entry["route"] in SAFE_LITERAL_ROUTES or SAFE_ROUTE.fullmatch(entry["route"]))
            and type(entry["status"]) is int
            and 100 <= entry["status"] <= 599
            and type(entry["duration_ms"]) in (int, float)
            and 0 <= entry["duration_ms"] <= sys.float_info.max
            and math.isfinite(entry["duration_ms"])
        ):
            if len(access_logs) == MAX_ACCESS_LOGS:
                overflow += 1
            access_logs.append(entry)
        else:
            invalid += 1
    return list(warnings), list(access_logs), {
        "invalid": invalid, "overflow": overflow, "warnings_overflow": warnings_overflow,
    }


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
    warnings, access_logs, dropped = parse_logs(sys.stdin)
    result = {
        "candidate": args.candidate,
        "observed_utc": datetime.now(UTC).isoformat(),
        "warnings": warnings,
        "access_logs": access_logs,
        "dropped_log_counts": dropped,
    }
    if not args.database.exists():
        if args.api_never_created:
            result["database_state"] = "api_never_created"
        else:
            # An absent database is only an expected outcome when the caller
            # asserts the API never created one. Without that assertion the
            # evidence is incomplete, so refuse rather than emit a snapshot
            # that would read as a successful read of data that is not there.
            print(
                f"saugus-teardown: database not found: {args.database}; pass "
                "--api-never-created only when the API never created one",
                file=sys.stderr,
            )
            sys.exit(EXIT_UNEXPECTED_STATE)
    else:
        try:
            rows = snapshot(args.database)
        except (sqlite3.Error, ValueError, OSError) as exc:
            # Report unreadable or corrupt evidence as a controlled refusal.
            # An unhandled exception here used to reach the interpreter's
            # excepthook, which on Ubuntu writes an apport crash report for
            # every affected qualification run.
            print(
                f"saugus-teardown: cannot read database {args.database}: {exc}",
                file=sys.stderr,
            )
            sys.exit(EXIT_UNEXPECTED_STATE)
        result["database_state"] = "read_only_quick_check_passed"
        result["rows"] = rows
    print(json.dumps(result))


if __name__ == "__main__":
    main()
