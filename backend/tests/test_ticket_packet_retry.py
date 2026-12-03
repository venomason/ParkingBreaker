"""A checkout retry cannot adopt an edit or change the original approved packet."""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path

import pytest

from parkingbreaker.api import schemas as s
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.case_state import CaseState
from test_case_service import ALICE, PM, approve_with_preview, drafting_case
from test_case_service import anyio_backend as anyio_backend
from test_case_service import fake_resolution as fake_resolution


@pytest.mark.anyio
async def test_frozen_edit_and_checkout_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record_property: Callable[[str, str], None]
) -> None:
    client, service, case = await drafting_case(tmp_path, monkeypatch)
    try:
        service.step(case, s.WorkerStep(step_id="draft"))
        draft = service.draft(case)
        service.adopt_text(case, s.AdoptText(text=draft.text, text_sha256=draft.text_sha256))
        approval = approve_with_preview(service, case, draft.text_sha256)
        assert service.approve(case, approval).state is CaseState.FROZEN
        token = service._intake(case).case_token
        assert token is not None
        manifest = service._store.get_approval_manifest(token, 1)
        frozen = service._store.get(token, 1)
        assert manifest is not None
        assert frozen is not None
        with pytest.raises(ServiceConflict, match="draft_not_editable"):
            service.edit(
                case,
                s.EditDraft(
                    text=draft.text + " A different statement.", expected_sha256=draft.text_sha256
                ),
            )
        replay = await client.post(f"/cases/{case}/authorization", headers=ALICE, json=PM)
        assert replay.status_code == 200, replay.text
        assert service.approve(case, approval).state is CaseState.FROZEN
        assert service._store.get_approval_manifest(token, 1) == manifest
        assert service._store.get(token, 1) == frozen
        with sqlite3.connect(tmp_path / "pb.sqlite") as db:
            assert db.execute(
                "SELECT COUNT(*) FROM pb_intake_authorization_attempts"
            ).fetchone() == (1,)
            assert db.execute("SELECT COUNT(*) FROM pb_submission_operations").fetchone() == (0,)
            assert db.execute("SELECT COUNT(*) FROM pb_payment_operations").fetchone() == (0,)
            record_property(
                "observed",
                json.dumps(
                    {
                        "checkout_status": replay.status_code,
                        "approved_manifest_preserved": service._store.get_approval_manifest(
                            token, 1
                        )
                        == manifest,
                        "original_request_preserved": service._store.get(token, 1) == frozen,
                        "authorization_attempts": db.execute(
                            "SELECT COUNT(*) FROM pb_intake_authorization_attempts"
                        ).fetchone()[0],
                        "submission_operations": db.execute(
                            "SELECT COUNT(*) FROM pb_submission_operations"
                        ).fetchone()[0],
                        "payment_operations": db.execute(
                            "SELECT COUNT(*) FROM pb_payment_operations"
                        ).fetchone()[0],
                    }
                ),
            )
    finally:
        await client.aclose()
        service._store.close()
