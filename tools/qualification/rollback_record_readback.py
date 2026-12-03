"""Check saved intake formats with the proposed rollback version on an offline SQLite copy."""

from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

from parkingbreaker import research_records
from parkingbreaker.api import schemas


def readback(
    db: sqlite3.Connection, query: str, decode: Callable[[str], object]
) -> dict[str, int]:
    observed = {"examined": 0, "unreadable": 0}
    for (payload,) in db.execute(query):
        observed["examined"] += 1
        try:
            decode(payload)
        except (ValueError, TypeError, KeyError, RuntimeError):
            observed["unreadable"] += 1
    return observed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--copy", required=True, type=Path)
    args = parser.parse_args()
    path = args.copy.resolve(strict=True)
    wal = Path(str(path) + "-wal")
    if wal.exists() and wal.stat().st_size:
        parser.error("Use a completed SQLite backup or a restored, checkpointed copy.")
    checks = {
        "intake": (
            "SELECT intake_json FROM pb_intake_records",
            schemas.SubmitIntake.model_validate_json,
        ),
        "form": (
            """SELECT json_extract(payload_json, '$.answers.web_intake_v1')
                  FROM pb_workspaces WHERE json_type(payload_json, '$.answers.web_intake_v1') IS NOT NULL""",
            schemas.IntakeForm.model_validate_json,
        ),
        "research": (
            "SELECT research_json FROM pb_intake_research",
            research_records.decode_research,
        ),
        "answers": (
            "SELECT answers_json FROM pb_intake_research",
            research_records.decode_answers,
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
    return 0 if reviewed else 2


if __name__ == "__main__":
    raise SystemExit(main())
