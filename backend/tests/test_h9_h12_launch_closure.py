"""Sprint 5 final closure: H9 backlog on lock contention and H12 cursor wakeup."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from parkingbreaker.lob_submission import LobResponse
from parkingbreaker.transaction_store import RevisionConflict, SqliteTransactionStore
from test_submission_coordinator import NOW
from test_t17_pieceB_review import distinct_event
from test_t20_webhook_recovery import app_for, land_cursor, letter_body, numbered_case, pending


def test_h12_earliest_wakeup_uses_submission_cursor_with_empty_outbox(tmp_path: Path) -> None:
    path = tmp_path / "cases.sqlite"
    with SqliteTransactionStore(path) as store:
        case = numbered_case(store, 12)
        land_cursor(store, case, LobResponse(200, "ltr_h12"))
        wake_at = NOW + timedelta(hours=3)
        db = store._require_open()
        for (effect_id,) in db.execute(
            "SELECT effect_id FROM pb_pending_effects WHERE case_token=?", (case.case_token,)
        ):
            db.execute("DELETE FROM pb_pending_effects WHERE effect_id=?", (effect_id,))
        db.execute(
            "UPDATE pb_submission_cursors SET next_at=? WHERE case_token=? AND attempt=?",
            (wake_at.isoformat(), case.case_token, case.attempt),
        )
        assert store.pending_effects(case.case_token) == ()
        assert store.earliest_worker_wakeup_at(NOW) == wake_at
        assert store.worker_sleep_seconds(NOW, cap=20_000.0) == pytest.approx(3 * 3600.0)


@pytest.mark.anyio
async def test_h9_revision_conflict_parks_lob_envelope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "cases.sqlite"
    token = pending(path)
    real = app_for(path)
    original = real._store.record_webhook

    def busy_record(*_args: object, **_kwargs: object) -> bool:
        raise RevisionConflict("injected")

    payload, headers = distinct_event(letter_body(), "letter.in_transit", NOW, "evt_h9_busy")
    try:
        monkeypatch.setattr(real._store, "record_webhook", busy_record)
        assert real.webhook("lob", payload, headers) is True
        assert real._store.backlog_row("lob", "evt_h9_busy") is not None
        assert real._store.tracking_payloads(token) == ()
        monkeypatch.setattr(real._store, "record_webhook", original)
        assert real.webhook("lob", payload, headers) is True
    finally:
        real._store.close()
