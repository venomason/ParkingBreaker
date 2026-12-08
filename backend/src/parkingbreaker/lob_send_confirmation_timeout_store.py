"""Outbox for 72-hour Lob send-confirmation delay notices (Task 12e)."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from parkingbreaker.identity_store import _stamp, _utc
from parkingbreaker.mail_attempt_store import StorageCorruption, rollback_preserving_error

TIMEOUT = timedelta(hours=72)
COMPONENT = "lob_send_confirmation_timeout"

_DDL = (
    """CREATE TABLE pb_lob_send_confirmation_timeout_emails (
        case_token TEXT NOT NULL,
        letter_id TEXT NOT NULL,
        email TEXT NOT NULL,
        requested_at TEXT NOT NULL,
        first_try_at TEXT,
        tries INTEGER NOT NULL CHECK (tries BETWEEN 0 AND 8),
        in_flight INTEGER NOT NULL CHECK (in_flight IN (0, 1)),
        next_at TEXT NOT NULL,
        outcome TEXT CHECK (outcome IN ('accepted', 'rejected', 'exhausted', 'no_contact')),
        completed_at TEXT,
        PRIMARY KEY (case_token, letter_id),
        CHECK ((outcome IS NULL) = (completed_at IS NULL))
    )""",
)


@dataclass(frozen=True, repr=False)
class LobSendConfirmationTimeoutEmail:
    case_token: str
    letter_id: str
    email: str
    requested_at: datetime
    first_try_at: datetime | None
    tries: int
    in_flight: bool

    def __repr__(self) -> str:
        return "LobSendConfirmationTimeoutEmail(<redacted>)"


class _Connected:
    _submission_locked: bool

    def _require_open(self) -> sqlite3.Connection: ...


def initialize_lob_send_confirmation_timeout(database: sqlite3.Connection) -> None:
    database.execute("BEGIN IMMEDIATE")
    try:
        version = database.execute(
            "SELECT version FROM pb_store_versions WHERE component=?", (COMPONENT,)
        ).fetchone()
        tables = {
            row[0]: " ".join(row[1].upper().split())
            for row in database.execute(
                "SELECT name, sql FROM sqlite_master WHERE type='table' "
                "AND name='pb_lob_send_confirmation_timeout_emails'"
            )
        }
        expected = {
            "pb_lob_send_confirmation_timeout_emails": " ".join(_DDL[0].upper().split())
        }
        if version is None:
            if tables:
                raise StorageCorruption("unversioned lob send confirmation timeout schema")
            for ddl in _DDL:
                database.execute(ddl)
            database.execute(
                "INSERT INTO pb_store_versions VALUES (?, 1)", (COMPONENT,)
            )
        elif version != (1,) or tables != expected:
            raise StorageCorruption("malformed lob send confirmation timeout schema")
        database.execute("COMMIT")
    except Exception:
        if database.in_transaction:
            rollback_preserving_error(database)
        raise


def _contact(database: sqlite3.Connection, case_token: str) -> str | None:
    row = database.execute(
        "SELECT a.email, r.intake_json FROM pb_intake_records r "
        "JOIN pb_intake_owners o ON o.workspace_token=r.workspace_token "
        "LEFT JOIN pb_identity_accounts a ON a.customer_id=o.owner "
        "WHERE r.case_token=?",
        (case_token,),
    ).fetchone()
    if row is None:
        return None
    if isinstance(row[0], str) and row[0].strip():
        return row[0]
    try:
        email = json.loads(row[1])["contact"]["email"]
    except (ValueError, TypeError, KeyError):
        return None
    return email if isinstance(email, str) and email.strip() else None


def _letter_id_from_outcome(outcome_json: str) -> str | None:
    try:
        data = json.loads(outcome_json)
    except (TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    if data.get("kind") == "uncertain":
        value = data.get("letter_id")
        if isinstance(value, str) and value:
            return value
    for key in ("letter_id", "lob_letter_id"):
        value = data.get(key)
        if isinstance(value, str) and value:
            return value
    nested = data.get("accepted")
    if isinstance(nested, dict):
        value = nested.get("letter_id")
        if isinstance(value, str) and value:
            return value
    return None


def _has_submit_confirmed(database: sqlite3.Connection, case_token: str) -> bool:
    row = database.execute(
        "SELECT 1 FROM pb_case_history WHERE case_token=? AND machine='letter' "
        "AND event_name='SubmitConfirmed' LIMIT 1",
        (case_token,),
    ).fetchone()
    return row is not None


def _pending_submit_requests(
    database: sqlite3.Connection, now: datetime
) -> list[tuple[str, str, datetime]]:
    """SUBMITTING cases with no SubmitConfirmed whose submission started before the deadline."""
    deadline = now - TIMEOUT
    rows = database.execute(
        "SELECT c.case_token, s.outcome_json, s.first_sent_at FROM pb_submission_cursors s "
        "JOIN pb_cases c ON c.case_token=s.case_token AND c.attempt=s.attempt "
        "WHERE c.letter_state='SUBMITTING'"
    ).fetchall()
    pending: list[tuple[str, str, datetime]] = []
    for case_token, outcome_json, created_at in rows:
        if _has_submit_confirmed(database, case_token):
            continue
        started = _utc(datetime.fromisoformat(created_at))
        if started > deadline:
            continue
        letter_id = _letter_id_from_outcome(outcome_json or "{}") or f"pending:{case_token}"
        pending.append((case_token, letter_id, started))
    return pending


class LobSendConfirmationTimeoutStoreMixin:
    def queue_lob_send_confirmation_timeout_emails(
        self: _Connected, now: datetime
    ) -> int:
        if not self._submission_locked:
            raise ValueError("lob send confirmation timeout ownership required")
        now = _utc(now)
        database = self._require_open()
        database.execute("BEGIN IMMEDIATE")
        try:
            queued = 0
            for case_token, letter_id, requested_at in _pending_submit_requests(
                database, now
            ):
                email = _contact(database, case_token)
                immediate = None if email else "no_contact"
                cursor = database.execute(
                    "INSERT INTO pb_lob_send_confirmation_timeout_emails VALUES "
                    "(?, ?, ?, ?, NULL, 0, 0, ?, ?, ?) ON CONFLICT DO NOTHING",
                    (
                        case_token,
                        letter_id,
                        email or "",
                        _stamp(requested_at),
                        _stamp(now),
                        immediate,
                        _stamp(now) if immediate else None,
                    ),
                )
                queued += cursor.rowcount
            database.execute("COMMIT")
            return queued
        except Exception:
            if database.in_transaction:
                rollback_preserving_error(database)
            raise

    def due_lob_send_confirmation_timeout_emails(
        self: _Connected, now: datetime, *, limit: int = 10
    ) -> tuple[LobSendConfirmationTimeoutEmail, ...]:
        if type(limit) is not int or not 1 <= limit <= 100:
            raise ValueError("invalid lob send confirmation timeout batch size")
        rows = (
            self._require_open()
            .execute(
                "SELECT case_token, letter_id, email, requested_at, first_try_at, tries, "
                "in_flight FROM pb_lob_send_confirmation_timeout_emails "
                "WHERE completed_at IS NULL AND outcome IS NULL AND next_at<=? "
                "ORDER BY next_at, case_token LIMIT ?",
                (_stamp(_utc(now)), limit),
            )
            .fetchall()
        )
        result: list[LobSendConfirmationTimeoutEmail] = []
        for row in rows:
            result.append(
                LobSendConfirmationTimeoutEmail(
                    row[0],
                    row[1],
                    row[2],
                    _utc(datetime.fromisoformat(row[3])),
                    None if row[4] is None else _utc(datetime.fromisoformat(row[4])),
                    row[5],
                    bool(row[6]),
                )
            )
        return tuple(result)

    def prepare_lob_send_confirmation_timeout_email(
        self: _Connected, item: LobSendConfirmationTimeoutEmail, *, now: datetime
    ) -> LobSendConfirmationTimeoutEmail | None:
        if not self._submission_locked:
            raise ValueError("lob send confirmation timeout ownership required")
        now = _utc(now)
        database = self._require_open()
        database.execute("BEGIN IMMEDIATE")
        try:
            row = database.execute(
                "SELECT tries, in_flight, completed_at, outcome FROM "
                "pb_lob_send_confirmation_timeout_emails WHERE case_token=? AND letter_id=?",
                (item.case_token, item.letter_id),
            ).fetchone()
            if row is None or row[2] is not None or row[3] is not None or row[1]:
                database.execute("COMMIT")
                return None
            tries = row[0] + 1
            first = item.first_try_at or now
            database.execute(
                "UPDATE pb_lob_send_confirmation_timeout_emails SET tries=?, in_flight=1, "
                "first_try_at=? WHERE case_token=? AND letter_id=?",
                (tries, _stamp(first), item.case_token, item.letter_id),
            )
            database.execute("COMMIT")
            return LobSendConfirmationTimeoutEmail(
                item.case_token,
                item.letter_id,
                item.email,
                item.requested_at,
                first,
                tries,
                True,
            )
        except Exception:
            if database.in_transaction:
                rollback_preserving_error(database)
            raise

    def finish_lob_send_confirmation_timeout_email(
        self: _Connected,
        item: LobSendConfirmationTimeoutEmail,
        outcome: str,
        *,
        now: datetime,
    ) -> None:
        if not self._submission_locked:
            raise ValueError("lob send confirmation timeout ownership required")
        now = _utc(now)
        database = self._require_open()
        database.execute("BEGIN IMMEDIATE")
        try:
            database.execute(
                "UPDATE pb_lob_send_confirmation_timeout_emails SET in_flight=0, outcome=?, "
                "completed_at=? WHERE case_token=? AND letter_id=? AND in_flight=1",
                (outcome, _stamp(now), item.case_token, item.letter_id),
            )
            database.execute("COMMIT")
        except Exception:
            if database.in_transaction:
                rollback_preserving_error(database)
            raise