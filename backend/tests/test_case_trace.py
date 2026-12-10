"""Read-only workspace trace collation tests."""

from __future__ import annotations

import hashlib
import shutil
import sqlite3
from collections.abc import Mapping
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Final

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.api.app import create_app
from parkingbreaker.case_service import ResearchDeps
from parkingbreaker.case_trace import (
    _order_rows,
    assemble_case_trace,
    main,
    to_jsonl,
)
from parkingbreaker.llm_config import build_llm_client
from parkingbreaker.llm_gateway import CallLoggingLlmClient
from parkingbreaker.oplog.ai_journal import AiCall, AiCallStatus, AiWorker
from parkingbreaker.research.extractor import LlmExtractor
from parkingbreaker.research.findings import FindingStatus
from parkingbreaker.transaction_store import SqliteTransactionStore
from test_case_service import ALICE, PNG_B64
from test_journey_timeline import all_rows
from test_saugus_and_prehold_checkout import NOW, _build_saugus_checkout, _saugus_intake

_FORBIDDEN_HISTORY_TARGETS: Final[frozenset[str]] = frozenset(
    {
        "AUTHORIZED",
        "CAPTURE_PENDING",
        "CAPTURE_RETRYING",
        "CAPTURED",
        "SUBMITTING",
        "IN_TRANSIT",
        "DELIVERED",
        "FROZEN",
    }
)

_TRACE_LANES: Final[tuple[str, ...]] = (
    "journey",
    "ocr",
    "ai_call",
    "ai_journal",
    "research_attempt",
    "finding",
    "history",
)

pytestmark = pytest.mark.anyio


async def _seed_truncated_saugus_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[str, Path]:
    svc, _payments, _lob = _build_saugus_checkout(tmp_path, directory_only=True)
    research = svc._deps.research
    assert research is not None
    calls = 0

    class TruncatedTransport:
        def create(self, payload: Mapping[str, object]) -> object:
            nonlocal calls
            calls += 1
            return SimpleNamespace(
                choices=[SimpleNamespace(finish_reason="length")],
                usage=SimpleNamespace(
                    prompt_tokens=18868, completion_tokens=8188, total_tokens=27056
                ),
            )

    monkeypatch.setattr(
        "parkingbreaker.llm_gemini._SdkChatTransport", lambda _key: TruncatedTransport()
    )
    gemini = build_llm_client(
        "gemini-3.5-flash-lite", {"GEMINI_API_KEY": "fixture"}, worker=AiWorker.RESEARCH
    )

    def scoped_research(case_id: str) -> ResearchDeps:
        gateway = CallLoggingLlmClient(
            gemini,
            case_id,
            AiWorker.RESEARCH,
            "gemini-3.5-flash-lite",
            svc._store.try_append_ai_call,
            lambda: NOW,
            spend=svc._store,
            cap_cents=50,
        )
        return replace(research, extractor=LlmExtractor(gateway), budget_cents=50)

    svc._deps = replace(svc._deps, research_for_subject=scoped_research)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://saugus.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": ""})).json()["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            form = await api.put(
                f"/workspaces/{ws}/intake-form",
                json={"expected_revision": 1, "form": {"ticket_photo_ref": photo, "step": 2}},
            )
            assert form.status_code == 200
            ticket = _saugus_intake(photo)
            response = await api.post(f"/workspaces/{ws}/intake", json=ticket)
            assert response.status_code == 200, response.text
            assert calls == 1
    finally:
        svc._store.close()
    return ws, tmp_path / "data/parkingbreaker.sqlite"


def _db_checksum(store: SqliteTransactionStore) -> str:
    rows = all_rows(store)
    digest = hashlib.sha256()
    for table in sorted(rows):
        digest.update(table.encode())
        for row in rows[table]:
            digest.update(repr(row).encode())
    return digest.hexdigest()


def test_unknown_workspace_returns_header_only(tmp_path: Path) -> None:
    path = tmp_path / "empty.sqlite"
    with SqliteTransactionStore(path) as store:
        conn = store._require_open()
        rows = assemble_case_trace(conn, workspace_token="ws-not-created")
    assert len(rows) == 1
    header = rows[0]
    assert header["lane"] == "header"
    assert header["workspace_token"] == "ws-not-created"
    assert header["journey_id"] is None
    assert header["intake_ids"] == []
    assert header["case_tokens"] == []
    counts = header["lane_counts"]
    assert isinstance(counts, dict)
    assert set(counts) == set(_TRACE_LANES)
    assert all(counts[lane] == 0 for lane in _TRACE_LANES)
    assert header["lane_errors"] == {}


def test_mixed_lane_ordering_is_stable_and_deterministic() -> None:
    header: dict[str, object] = {"lane": "header", "workspace_token": "ws"}
    body: list[dict[str, object]] = [
        {
            "lane": "ai_call",
            "ts": "2026-01-01T12:00:00+00:00",
            "seq_in_lane": 2,
        },
        {
            "lane": "history",
            "ts": "2026-01-01T12:00:00+00:00",
            "seq_in_lane": 1,
        },
        {
            "lane": "journey",
            "ts": "2026-01-01T12:00:00+00:00",
            "seq_in_lane": 1,
        },
        {
            "lane": "finding",
            "ts": "2026-01-02T00:00:00+00:00",
            "seq_in_lane": 1,
        },
    ]
    first = _order_rows([header, *body])
    second = _order_rows([header, *reversed(body)])
    assert first == second
    lanes = [row["lane"] for row in first if row["lane"] != "header"]
    assert lanes == ["history", "journey", "ai_call", "finding"]


def test_assemble_is_read_only(tmp_path: Path) -> None:
    import test_ticket_intake_service as h
    from parkingbreaker.llm import Usage

    vision = h.ScriptedVisionClient((h.reading_payload(), Usage()))
    fx = h.harness(tmp_path / "trace-ro.sqlite", vision)
    ws, _, _, _ = h.ready(fx)
    call = AiCall(AiWorker.INTAKE_READING, "fixture-model", AiCallStatus.OK, 10, 5, 1)
    fx.store.try_append_ai_call("intake-subject", call, datetime(2026, 1, 1, tzinfo=UTC))
    conn = fx.store._require_open()
    before_checksum = _db_checksum(fx.store)
    before_rows = deepcopy(all_rows(fx.store))
    assemble_case_trace(conn, workspace_token=ws)
    assert all_rows(fx.store) == before_rows
    assert _db_checksum(fx.store) == before_checksum
    fx.store.close()

    db_path = tmp_path / "copy.sqlite"
    shutil.copyfile(tmp_path / "trace-ro.sqlite", db_path)
    before_bytes = db_path.read_bytes()
    out_path = tmp_path / "trace.jsonl"
    assert (
        main(
            [
                "--sqlite",
                str(db_path),
                "--workspace",
                ws,
                "--out",
                str(out_path),
            ]
        )
        == 0
    )
    assert db_path.read_bytes() == before_bytes
    assert out_path.read_text(encoding="utf-8")


async def test_truncated_saugus_trace_collates_expected_lanes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, db_path = await _seed_truncated_saugus_workspace(tmp_path, monkeypatch)
    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        rows = assemble_case_trace(conn, workspace_token=ws)
    serialized = to_jsonl(rows)
    header = rows[0]
    assert header["lane"] == "header"
    assert header["intake_ids"]
    assert header["lane_errors"] == {}
    # STOPPED_NO_CHARGE at intake leaves pb_intake_records.case_token unset; AI research
    # still keys pb_ai_calls by the public case_id (== intake_id).
    counts = header["lane_counts"]
    assert isinstance(counts, dict)
    assert counts["ai_call"] >= 1
    assert counts["research_attempt"] >= 1
    assert counts["finding"] >= 1

    research_calls = [
        row
        for row in rows
        if row.get("lane") == "ai_call" and row.get("worker") == AiWorker.RESEARCH.value
    ]
    assert any(
        row.get("status") == AiCallStatus.FALLBACK_AFTER_FAILURE.value
        and row.get("input_tokens") == 18868
        and row.get("output_tokens") == 8188
        and row.get("cost_cents") == 3
        and row.get("response_sha256") is None
        and row.get("capture") == "not_recorded"
        for row in research_calls
    )

    attempt_errors = [
        error
        for row in rows
        if row.get("lane") == "research_attempt"
        for error in (row.get("error"),)
        if isinstance(error, str)
    ]
    assert any(error.startswith("unusable_response:output_limit") for error in attempt_errors)

    unknown_findings = [
        row
        for row in rows
        if row.get("lane") == "finding"
        and row.get("status") == FindingStatus.UNKNOWN.value
        and row.get("unknown_reason") is not None
    ]
    assert unknown_findings

    for row in rows:
        if row.get("lane") != "history":
            continue
        target = row.get("target")
        assert isinstance(target, str)
        assert target not in _FORBIDDEN_HISTORY_TARGETS

    for secret in (
        "private diagnostic detail",
        PNG_B64,
        "SIM273",
        "SAU-2026-1127",
        "Jordan Sample",
        "jordan.saugus@example.test",
    ):
        assert secret not in serialized


async def test_corrupt_research_json_surfaces_lane_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, source_db = await _seed_truncated_saugus_workspace(tmp_path, monkeypatch)
    corrupt_db = tmp_path / "corrupt-research.sqlite"
    shutil.copyfile(source_db, corrupt_db)
    with sqlite3.connect(corrupt_db) as conn:
        (intake_id,) = conn.execute(
            "SELECT intake_id FROM pb_intake_records WHERE workspace_token=?", (ws,)
        ).fetchone()
        conn.execute(
            "UPDATE pb_intake_research SET research_json=? WHERE intake_id=?",
            ("not-valid-research-json{{{", intake_id),
        )
        conn.commit()
    with sqlite3.connect(f"file:{corrupt_db}?mode=ro", uri=True) as conn:
        rows = assemble_case_trace(conn, workspace_token=ws)
    header = rows[0]
    lane_errors = header["lane_errors"]
    assert isinstance(lane_errors, dict)
    research_key = f"research:{intake_id}"
    assert research_key in lane_errors
    assert lane_errors[research_key] in {"ValueError", "JSONDecodeError", "KeyError", "TypeError"}
    counts = header["lane_counts"]
    assert isinstance(counts, dict)
    assert counts["research_attempt"] == 0
    assert counts["finding"] == 0


async def test_malformed_ai_call_row_surfaces_lane_error_without_leaking_payload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws, source_db = await _seed_truncated_saugus_workspace(tmp_path / "ai", monkeypatch)
    corrupt_db = tmp_path / "corrupt-ai-call.sqlite"
    shutil.copyfile(source_db, corrupt_db)
    malformed = "CORRUPT_AI_CALL_PAYLOAD_NOT_JSON{{"
    with sqlite3.connect(corrupt_db) as conn:
        row = conn.execute(
            "SELECT subject_token, seq, recorded_at FROM pb_ai_calls ORDER BY rowid DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        subject_token, seq, recorded_at = row
        conn.execute(
            "INSERT INTO pb_ai_calls VALUES (?, ?, ?, ?)",
            (subject_token, seq + 1, malformed, recorded_at),
        )
        conn.commit()
    with sqlite3.connect(f"file:{corrupt_db}?mode=ro", uri=True) as conn:
        rows = assemble_case_trace(conn, workspace_token=ws)
    serialized = to_jsonl(rows)
    header = rows[0]
    lane_errors = header["lane_errors"]
    assert isinstance(lane_errors, dict)
    assert any(key.startswith("ai_call:") for key in lane_errors)
    assert malformed not in serialized
