"""Read-only collation of per-workspace diagnostic lanes into one ordered JSONL stream."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from urllib.parse import urlparse

from parkingbreaker.journey_events import read_journey_capture, read_journey_events
from parkingbreaker.mail_attempt_store import StorageCorruption
from parkingbreaker.oplog.ai_journal import AiCall, AiJournalEntry
from parkingbreaker.research_records import decode_research
from parkingbreaker.ticket_observability import (
    TicketObservabilityAccessError,
    read_ticket_observability,
)

_EPOCH_ISO: Final[str] = "1970-01-01T00:00:00+00:00"
_LANES: Final[tuple[str, ...]] = (
    "history",
    "journey",
    "ocr",
    "ai_call",
    "ai_journal",
    "research_attempt",
    "finding",
)
_LANE_RANK: Final[dict[str, int]] = {lane: index for index, lane in enumerate(_LANES)}


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=? LIMIT 1", (name,)
    ).fetchone()
    return row is not None


def _parse_ts(value: object, *, basis: str) -> tuple[str, str]:
    if value is None or value == "":
        return _EPOCH_ISO, "unknown"
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).isoformat(), basis
    if not isinstance(value, str):
        return _EPOCH_ISO, "unknown"
    text = value.strip()
    if not text:
        return _EPOCH_ISO, "unknown"
    normalized = text.replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return _EPOCH_ISO, "unknown"
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC).isoformat(), basis


def _sort_key(row: Mapping[str, object]) -> tuple[datetime, int, int]:
    if row.get("lane") == "header":
        return datetime.min.replace(tzinfo=UTC), 0, 0
    ts_text = row.get("ts")
    if not isinstance(ts_text, str):
        ts = datetime.min.replace(tzinfo=UTC)
    else:
        iso, _ = _parse_ts(ts_text, basis="occurred_at")
        ts = datetime.fromisoformat(iso)
    lane = row.get("lane")
    rank = _LANE_RANK.get(lane, 99) if isinstance(lane, str) else 99
    seq = row.get("seq_in_lane")
    seq_int = int(seq) if isinstance(seq, int) else 0
    return ts, rank, seq_int


def _order_rows(rows: Sequence[dict[str, object]]) -> list[dict[str, object]]:
    if not rows:
        return []
    header: dict[str, object] | None = None
    body: list[dict[str, object]] = []
    for row in rows:
        if row.get("lane") == "header" and header is None:
            header = row
        else:
            body.append(row)
    ordered_body = sorted(body, key=_sort_key)
    if header is None:
        return ordered_body
    return [header, *ordered_body]


def _lane_error_code(exc: BaseException) -> str:
    return type(exc).__name__


def _record_lane_error(lane_errors: dict[str, str], key: str, exc: BaseException) -> None:
    lane_errors[key] = _lane_error_code(exc)


def _host_from_url(url: str | None) -> str | None:
    if url is None or not url.strip():
        return None
    parsed = urlparse(url.strip())
    host = parsed.hostname
    if not host:
        return None
    return host.lower()


def _fetch_content_sha256(conn: sqlite3.Connection, event_ids: Sequence[str]) -> dict[str, str]:
    if not event_ids or not _table_exists(conn, "pb_journey_events"):
        return {}
    marks = ",".join("?" * len(event_ids))
    rows = conn.execute(
        f"SELECT event_id, content_sha256 FROM pb_journey_events WHERE event_id IN ({marks})",
        tuple(event_ids),
    ).fetchall()
    result: dict[str, str] = {}
    for event_id, digest in rows:
        if isinstance(event_id, str) and isinstance(digest, str):
            result[event_id] = digest
    return result


def _collect_intake_ids(conn: sqlite3.Connection, workspace_token: str) -> list[str]:
    ordered: list[str] = []
    seen: set[str] = set()
    if _table_exists(conn, "pb_ticket_intake_reservations"):
        rows = conn.execute(
            "SELECT intake_id FROM pb_ticket_intake_reservations "
            "WHERE workspace_token=? ORDER BY rowid",
            (workspace_token,),
        ).fetchall()
        for row in rows:
            if isinstance(row[0], str) and row[0] not in seen:
                seen.add(row[0])
                ordered.append(row[0])
    if _table_exists(conn, "pb_intake_records"):
        rows = conn.execute(
            "SELECT intake_id FROM pb_intake_records WHERE workspace_token=? ORDER BY rowid",
            (workspace_token,),
        ).fetchall()
        for row in rows:
            if isinstance(row[0], str) and row[0] not in seen:
                seen.add(row[0])
                ordered.append(row[0])
    return ordered


def _collect_case_tokens(conn: sqlite3.Connection, workspace_token: str) -> list[str]:
    tokens: list[str] = []
    if _table_exists(conn, "pb_cases"):
        rows = conn.execute(
            "SELECT case_token FROM pb_cases WHERE workspace_token=? ORDER BY rowid",
            (workspace_token,),
        ).fetchall()
        tokens.extend(row[0] for row in rows if isinstance(row[0], str))
    if _table_exists(conn, "pb_intake_records"):
        rows = conn.execute(
            "SELECT case_token FROM pb_intake_records "
            "WHERE workspace_token=? AND case_token IS NOT NULL ORDER BY rowid",
            (workspace_token,),
        ).fetchall()
        tokens.extend(row[0] for row in rows if isinstance(row[0], str))
    seen: set[str] = set()
    ordered: list[str] = []
    for token in tokens:
        if token not in seen:
            seen.add(token)
            ordered.append(token)
    return ordered


def _workspace_owned(conn: sqlite3.Connection, workspace_token: str) -> bool:
    if not _table_exists(conn, "pb_intake_owners"):
        return False
    row = conn.execute(
        "SELECT 1 FROM pb_intake_owners WHERE workspace_token=? LIMIT 1",
        (workspace_token,),
    ).fetchone()
    return row is not None


def _read_ai_rows(
    conn: sqlite3.Connection,
    table: str,
    subject: str,
    subject_kind: str,
    *,
    lane: str,
    lane_errors: dict[str, str],
) -> list[dict[str, object]]:
    if not _table_exists(conn, table):
        return []
    rows = conn.execute(
        f"SELECT seq, entry_json, recorded_at FROM {table} WHERE subject_token=? ORDER BY seq",
        (subject,),
    ).fetchall()
    out: list[dict[str, object]] = []
    for seq, entry_json, recorded_at in rows:
        if not isinstance(seq, int) or not isinstance(entry_json, str):
            continue
        ts, ts_basis = _parse_ts(recorded_at, basis="recorded_at")
        error_key = f"{lane}:{subject_kind}"
        try:
            if lane == "ai_call":
                call = AiCall.from_json(entry_json)
                out.append(
                    {
                        "ts": ts,
                        "ts_basis": ts_basis,
                        "lane": lane,
                        "seq_in_lane": seq,
                        "subject_kind": subject_kind,
                        "worker": str(call.worker),
                        "model": call.model,
                        "status": str(call.status),
                        "input_tokens": call.input_tokens,
                        "output_tokens": call.output_tokens,
                        "cost_cents": call.cost_cents,
                        "response_sha256": None,
                        "capture": "not_recorded",
                    }
                )
            else:
                entry = AiJournalEntry.from_json(entry_json)
                out.append(
                    {
                        "ts": ts,
                        "ts_basis": ts_basis,
                        "lane": lane,
                        "seq_in_lane": seq,
                        "subject_kind": subject_kind,
                        "worker": str(entry.worker),
                        "note": str(entry.note),
                        "status": str(entry.status),
                        "calls": entry.calls,
                        "input_tokens": entry.input_tokens,
                        "output_tokens": entry.output_tokens,
                    }
                )
        except (ValueError, TypeError, KeyError) as exc:
            _record_lane_error(lane_errors, error_key, exc)
    return out


def _research_rows(
    conn: sqlite3.Connection,
    intake_id: str,
    *,
    lane_errors: dict[str, str],
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    if not _table_exists(conn, "pb_intake_research"):
        return [], []
    row = conn.execute(
        "SELECT research_json, updated_at FROM pb_intake_research "
        "WHERE intake_id=? ORDER BY rowid DESC LIMIT 1",
        (intake_id,),
    ).fetchone()
    if row is None or not isinstance(row[0], str):
        return [], []
    updated_at = row[1]
    ts, ts_basis = _parse_ts(updated_at, basis="research_saved")
    try:
        result = decode_research(row[0])
    except (ValueError, TypeError, KeyError) as exc:
        _record_lane_error(lane_errors, f"research:{intake_id}", exc)
        return [], []
    attempts: list[dict[str, object]] = []
    for index, attempt in enumerate(result.attempts, 1):
        attempts.append(
            {
                "ts": ts,
                "ts_basis": ts_basis,
                "lane": "research_attempt",
                "seq_in_lane": index,
                "stage": attempt.stage,
                "error": attempt.error,
                "host": _host_from_url(attempt.url),
            }
        )
    findings: list[dict[str, object]] = []
    for index, finding in enumerate(result.findings, 1):
        guard_note: str | None = None
        if finding.notes.startswith("quote guard:"):
            guard_note = finding.notes[:200]
        unknown_reason: str | None = None
        if finding.unknown_reason is not None:
            unknown_reason = finding.unknown_reason.value
        findings.append(
            {
                "ts": ts,
                "ts_basis": ts_basis,
                "lane": "finding",
                "seq_in_lane": index,
                "key": str(finding.key.value),
                "status": str(finding.status),
                "unknown_reason": unknown_reason,
                "source_sha256s": list(finding.source_sha256s),
                "guard_note": guard_note,
            }
        )
    return attempts, findings


def _history_rows(conn: sqlite3.Connection, case_token: str) -> list[dict[str, object]]:
    if not _table_exists(conn, "pb_case_history"):
        return []
    rows = conn.execute(
        "SELECT revision, machine, source, target, event_name, occurred_at FROM pb_case_history "
        "WHERE case_token=? ORDER BY revision",
        (case_token,),
    ).fetchall()
    out: list[dict[str, object]] = []
    for index, (revision, machine, source, target, event_name, occurred_at) in enumerate(rows, 1):
        ts, ts_basis = _parse_ts(occurred_at, basis="occurred_at")
        out.append(
            {
                "ts": ts,
                "ts_basis": ts_basis,
                "lane": "history",
                "seq_in_lane": index,
                "machine": machine,
                "revision": revision,
                "source": source,
                "target": target,
                "event_name": event_name,
            }
        )
    return out


def assemble_case_trace(
    conn: sqlite3.Connection, *, workspace_token: str
) -> list[dict[str, object]]:
    """Collate existing workspace-scoped diagnostic records; never mutates the database."""
    owns_tx = not conn.in_transaction
    if owns_tx:
        conn.execute("BEGIN")
    try:
        lane_errors: dict[str, str] = {}
        intake_ids = _collect_intake_ids(conn, workspace_token)
        case_tokens = _collect_case_tokens(conn, workspace_token)

        journey_id: str | None = None
        journey_rows: list[dict[str, object]] = []
        event_ids: list[str] = []
        if _table_exists(conn, "pb_journey_events"):
            try:
                after_seq = 0
                while True:
                    page = read_journey_events(
                        conn, workspace_token=workspace_token, after_seq=after_seq, limit=100
                    )
                    if journey_id is None:
                        journey_id = page.journey_id
                    if not page.events:
                        break
                    for event in page.events:
                        event_ids.append(event.event_id)
                        ts, ts_basis = _parse_ts(event.occurred_at, basis="occurred_at")
                        journey_rows.append(
                            {
                                "ts": ts,
                                "ts_basis": ts_basis,
                                "lane": "journey",
                                "seq_in_lane": event.seq,
                                "kind": str(event.kind.value),
                                "outcome": str(event.outcome.value),
                                "content_sha256": None,
                                "duration_ms": event.duration_ms,
                                "cost_status": str(event.cost_status.value),
                                "cost_cents": event.cost_cents,
                                "_event_id": event.event_id,
                            }
                        )
                    if page.next_after_seq is None:
                        break
                    after_seq = page.next_after_seq
            except (StorageCorruption, ValueError) as exc:
                _record_lane_error(lane_errors, "journey", exc)
                journey_rows = []
                event_ids = []

        sha_by_event = _fetch_content_sha256(conn, event_ids)
        for row in journey_rows:
            event_id = row.pop("_event_id", None)
            if isinstance(event_id, str):
                row["content_sha256"] = sha_by_event.get(event_id)

        ocr_rows: list[dict[str, object]] = []
        if _workspace_owned(conn, workspace_token) and _table_exists(
            conn, "pb_ticket_intake_operations"
        ):
            try:
                snapshot = read_ticket_observability(conn, workspace_token=workspace_token)
            except (StorageCorruption, TicketObservabilityAccessError, ValueError) as exc:
                _record_lane_error(lane_errors, "ocr", exc)
                snapshot = None
            if snapshot is not None:
                if journey_id is None:
                    journey_id = snapshot.journey_id
                for index, item in enumerate(snapshot.ocr_observations, 1):
                    obs = item.observation
                    if obs is None:
                        ts, ts_basis = _EPOCH_ISO, "unknown"
                        ocr_rows.append(
                            {
                                "ts": ts,
                                "ts_basis": ts_basis,
                                "lane": "ocr",
                                "seq_in_lane": index,
                                "request_id": item.request_id,
                                "operation_status": item.operation_status,
                                "coverage": item.coverage.value,
                                "routing_mode": None,
                                "primary_model": None,
                                "secondary_model": None,
                                "primary_status": None,
                                "escalation_status": None,
                                "coordinator_duration_ms": None,
                                "primary_duration_ms": None,
                                "escalation_duration_ms": None,
                                "reason_counts": {},
                            }
                        )
                        continue
                    ts, ts_basis = _parse_ts(obs.recorded_at, basis="recorded_at")
                    reason_counts = {key.value: count for key, count in obs.reason_counts.items()}
                    ocr_rows.append(
                        {
                            "ts": ts,
                            "ts_basis": ts_basis,
                            "lane": "ocr",
                            "seq_in_lane": index,
                            "request_id": item.request_id,
                            "operation_status": item.operation_status,
                            "coverage": item.coverage.value,
                            "routing_mode": str(obs.routing_mode.value),
                            "primary_model": obs.primary_model,
                            "secondary_model": obs.secondary_model,
                            "primary_status": str(obs.primary_status.value),
                            "escalation_status": str(obs.escalation_status.value),
                            "coordinator_duration_ms": obs.coordinator_duration_ms,
                            "primary_duration_ms": obs.primary_duration_ms,
                            "escalation_duration_ms": obs.escalation_duration_ms,
                            "reason_counts": reason_counts,
                        }
                    )

        subject_tokens: list[tuple[str, str]] = []
        seen_subjects: set[str] = set()
        for token in case_tokens:
            if token not in seen_subjects:
                seen_subjects.add(token)
                subject_tokens.append((token, "case"))
        for intake_id in intake_ids:
            if intake_id not in seen_subjects:
                seen_subjects.add(intake_id)
                subject_tokens.append((intake_id, "intake"))

        ai_call_rows: list[dict[str, object]] = []
        ai_journal_rows: list[dict[str, object]] = []
        for subject, kind in subject_tokens:
            ai_call_rows.extend(
                _read_ai_rows(
                    conn, "pb_ai_calls", subject, kind, lane="ai_call", lane_errors=lane_errors
                )
            )
            ai_journal_rows.extend(
                _read_ai_rows(
                    conn,
                    "pb_ai_journal",
                    subject,
                    kind,
                    lane="ai_journal",
                    lane_errors=lane_errors,
                )
            )

        research_attempt_rows: list[dict[str, object]] = []
        finding_rows: list[dict[str, object]] = []
        research_ids = list(dict.fromkeys(intake_ids + case_tokens))
        for research_id in research_ids:
            attempts, findings = _research_rows(conn, research_id, lane_errors=lane_errors)
            research_attempt_rows.extend(attempts)
            finding_rows.extend(findings)

        history_rows: list[dict[str, object]] = []
        for case_token in case_tokens:
            history_rows.extend(_history_rows(conn, case_token))

        capture_notes: dict[str, object] = {}
        capture = None
        if _table_exists(conn, "pb_journey_capture"):
            try:
                capture = read_journey_capture(conn, workspace_token=workspace_token)
            except (StorageCorruption, ValueError) as exc:
                _record_lane_error(lane_errors, "journey_capture", exc)
                capture = None
        if capture is not None:
            capture_notes = {
                "start_basis": str(capture.start_basis.value),
                "started_at_set": capture.started_at is not None,
                "build_sha256": capture.identity.build_sha256,
                "config_sha256": capture.identity.config_sha256,
            }

        body = (
            journey_rows
            + ocr_rows
            + ai_call_rows
            + ai_journal_rows
            + research_attempt_rows
            + finding_rows
            + history_rows
        )
        lane_counts = dict.fromkeys(_LANES, 0)
        for row in body:
            lane = row.get("lane")
            if isinstance(lane, str) and lane in lane_counts:
                lane_counts[lane] += 1

        header: dict[str, object] = {
            "lane": "header",
            "workspace_token": workspace_token,
            "journey_id": journey_id,
            "intake_ids": list(intake_ids),
            "case_tokens": list(case_tokens),
            "lane_counts": lane_counts,
            "capture_notes": capture_notes,
            "lane_errors": dict(lane_errors),
        }
        return _order_rows([header, *body])
    finally:
        if owns_tx and conn.in_transaction:
            conn.execute("ROLLBACK")


def to_jsonl(rows: Iterable[Mapping[str, object]]) -> str:
    lines = [
        json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        for row in rows
    ]
    return "".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Assemble a read-only workspace case trace.")
    parser.add_argument("--sqlite", required=True, help="Path to the SQLite database file")
    parser.add_argument("--workspace", required=True, help="Workspace token to collate")
    parser.add_argument("--out", help="Optional output file; defaults to stdout")
    args = parser.parse_args(list(argv) if argv is not None else None)
    conn = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    try:
        rows = assemble_case_trace(conn, workspace_token=args.workspace)
        payload = to_jsonl(rows)
        if args.out:
            Path(args.out).write_text(payload, encoding="utf-8")
        else:
            sys.stdout.write(payload)
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
