"""Check saved intake formats with the proposed rollback version on an offline SQLite copy."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sqlite3
import tempfile
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from parkingbreaker import research_records
from parkingbreaker.api import schemas
from parkingbreaker.transaction_store import SqliteTransactionStore


def preserves(original: object, encoded: object) -> bool:
    """Serializers may populate defaults, but cannot omit or reinterpret a saved field."""
    if isinstance(original, dict) and isinstance(encoded, dict):
        return all(
            k in encoded and preserves(v, encoded[k]) for k, v in original.items()
        )
    if isinstance(original, list) and isinstance(encoded, list):
        return len(original) == len(encoded) and all(
            preserves(a, b) for a, b in zip(original, encoded, strict=True)
        )
    return type(original) is type(encoded) and original == encoded


def readback(
    db: sqlite3.Connection, query: str, roundtrip: Callable[[str], str]
) -> dict[str, int]:
    observed = {"examined": 0, "unreadable": 0}
    for (payload,) in db.execute(query):
        observed["examined"] += 1
        try:
            if not preserves(json.loads(payload), json.loads(roundtrip(payload))):
                observed["unreadable"] += 1
        except (ValueError, TypeError, KeyError, RuntimeError):
            observed["unreadable"] += 1
    return observed


def check_records(path: Path, *, representative_required: bool) -> int:
    checks = {
        "intake": (
            "SELECT intake_json FROM pb_intake_records",
            lambda raw: schemas.SubmitIntake.model_validate_json(raw).model_dump_json(),
        ),
        "form": (
            """SELECT json_extract(payload_json, '$.answers.web_intake_v1')
                  FROM pb_workspaces WHERE json_type(payload_json, '$.answers.web_intake_v1') IS NOT NULL""",
            lambda raw: schemas.IntakeForm.model_validate_json(raw).model_dump_json(),
        ),
        "research": (
            "SELECT research_json FROM pb_intake_research",
            lambda raw: research_records.research_json(
                research_records.decode_research(raw)
            ),
        ),
        "answers": (
            "SELECT answers_json FROM pb_intake_research",
            lambda raw: research_records.answers_json(
                research_records.decode_answers(raw)
            ),
        ),
    }
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    ) as db:
        reviewed = db.execute("""
            SELECT count(*) FROM pb_intake_records r
            JOIN pb_workspaces w ON w.workspace_token = r.workspace_token
            JOIN pb_intake_research s ON s.intake_id = r.intake_id
            WHERE json_extract(r.intake_json, '$.printed_instructions.state') IN ('TRANSCRIBED', 'UNREADABLE')
              AND json_type(json_extract(w.payload_json, '$.answers.web_intake_v1'),
                            '$.printed_instruction_draft') = 'object'
              AND json_type(s.answers_json, '$.payload.printed_instruction_check') = 'text'
        """).fetchone()[0]
        integrity = db.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        results = {
            key: readback(db, sql, decode) for key, (sql, decode) in checks.items()
        }
    passed = integrity and all(row["unreadable"] == 0 for row in results.values())
    print(
        json.dumps(
            {
                "integrity_ok": integrity,
                "formats_readable": passed,
                "reviewed_orders_examined": reviewed,
                "records": results,
                "reader_modules_sha256": {
                    Path(m.__file__).name: hashlib.sha256(
                        Path(m.__file__).read_bytes()
                    ).hexdigest()
                    for m in (schemas, research_records)
                },
            },
            indent=2,
        )
    )
    if not passed:
        return 1
    return 0 if reviewed or not representative_required else 2


def logical_digest(path: Path) -> bytes:
    digest = hashlib.sha256()
    with closing(sqlite3.connect(path)) as db:
        for statement in db.iterdump():
            digest.update(statement.encode())
            digest.update(b"\x00")
    return digest.digest()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--copy", type=Path, help="Require a representative reviewed-order fixture."
    )
    source.add_argument(
        "--snapshot-of", type=Path, help="Inspect every order in a fresh SQLite backup."
    )
    parser.add_argument(
        "--fenced", action="store_true",
        help="All writers have stopped. Copy main and any remaining WAL together before opening.",
    )
    args = parser.parse_args()
    if args.fenced and args.copy:
        parser.error("--fenced requires --snapshot-of")
    if args.copy is not None:
        path = args.copy.resolve(strict=True)
        wal = Path(str(path) + "-wal")
        if wal.exists() and wal.stat().st_size:
            parser.error(
                "Use a completed SQLite backup or a restored, checkpointed copy."
            )
        return check_records(path, representative_required=True)

    authority = args.snapshot_of.resolve(strict=True)
    with tempfile.TemporaryDirectory() as directory:
        working = Path(directory) / "compat.sqlite"
        if args.fenced:
            # A clean WAL database on a read-only mount may have no shared-memory file.
            # Rebuild that transient index on scratch, including any final committed WAL.
            local = Path(directory) / "fenced.sqlite"
            shutil.copyfile(authority, local)
            for suffix in ("-wal", "-journal"):
                sidecar = Path(str(authority) + suffix)
                if sidecar.is_file():
                    shutil.copyfile(sidecar, Path(str(local) + suffix))
            original_connection = sqlite3.connect(local)
        else:
            original_connection = sqlite3.connect(authority.as_uri() + "?mode=ro", uri=True)
        with closing(original_connection) as original:
            with closing(sqlite3.connect(working)) as backup:
                original.backup(backup)
        before = logical_digest(working)
        with SqliteTransactionStore(working):
            pass
        if logical_digest(working) != before:
            raise SystemExit(
                "Rollback image changes the copied database. Keep the outgoing release."
            )
        return check_records(working, representative_required=False)


if __name__ == "__main__":
    raise SystemExit(main())
