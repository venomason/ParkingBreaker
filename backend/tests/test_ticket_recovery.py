"""Failure recovery uses customer facts without inventing extracted provenance."""

import json
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

import pytest
from httpx2 import ASGITransport, AsyncClient

import test_ticket_intake_service as h
from parkingbreaker import prehold
from parkingbreaker.api import schemas as s
from parkingbreaker.api.app import create_app
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.json_types import JsonValue
from parkingbreaker.llm import Usage
from parkingbreaker.ticket_fact_binding import TicketFactBinding, TicketFactBindingError
from parkingbreaker.ticket_intake_service import TicketIntakeServiceError
from parkingbreaker.ticket_vision import FIELD_ORDER, TicketField
from samples import SAN_FRANCISCO
from test_case_service import ALICE


@pytest.fixture
def fake_resolution(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def resolve(query: Any, *_args: object, **_kwargs: object) -> h.Resolved:
        seen.append(query.printed_issuer)
        return h.Resolved(SAN_FRANCISCO)

    monkeypatch.setattr(prehold, "resolve_ticket_issuer", resolve)
    return seen


def empty_literal() -> dict[str, None]:
    return {field.value: None for field in FIELD_ORDER}


def save_binding(
    harnessed: h.Harness[h.ScriptedVisionClient], workspace: str, binding: TicketFactBinding
) -> None:
    form = harnessed.service.workspace_view(workspace).intake_form
    assert form is not None
    harnessed.service.save_intake_form(
        workspace,
        s.SaveIntakeForm(
            expected_revision=h.revision(harnessed, workspace),
            form=form.model_copy(update={"ticket_fact_binding": h.payload(binding)}),
        ),
    )


@pytest.mark.parametrize("failure", ["refused", "unreadable", "not_shown", "provider_error"])
def test_customer_recovers_without_another_provider_call(
    tmp_path: Path, fake_resolution: list[str], failure: str
) -> None:
    data: JsonValue = (
        {}
        if failure == "refused"
        else {
            field.value: {
                "state": "unreadable" if failure == "unreadable" else "not_shown",
                "value": None,
            }
            for field in FIELD_ORDER
        }
    )
    client = (
        h.FailingVisionClient(RuntimeError("simulated provider failure"))
        if failure == "provider_error"
        else h.ScriptedVisionClient((data, Usage()))
    )
    fixture = h.harness(tmp_path / "pb.sqlite", client, gateway=True)
    binding = h.binding_for(empty_literal())
    workspace, _, front, back = h.ready(fixture, binding=binding)
    if failure == "provider_error":
        with pytest.raises(TicketIntakeServiceError, match="provider_unavailable"):
            fixture.coordinator.request_reading(workspace, "extract", 2)
    else:
        fixture.coordinator.request_reading(workspace, "extract", 2)
    before = client.calls if isinstance(client, h.FailingVisionClient) else len(client.calls)
    review = fixture.coordinator.request_review(workspace, "req-review", 2)
    assert review.status == "success"
    assert review.basis == "customer-supplied facts; no model comparison"
    assert review.fields == []
    assert fixture.coordinator.request_review(workspace, "req-review", 2) == review
    alias = fixture.coordinator.request_review(workspace, "review-alias", 2)
    assert alias.status == "success"
    assert fake_resolution == []
    with pytest.raises(ServiceConflict, match="ticket_confirmation_required"):
        fixture.service.submit(
            workspace,
            h.submit_body(binding, front, back).model_copy(
                update={"ticket_confirmation_command_id": None}
            ),
        )
    assert fake_resolution == []
    command = h.confirm_command(fixture, workspace)
    receipt = fixture.coordinator.confirm(workspace, command)
    assert fixture.coordinator.confirm(workspace, command) == receipt
    assert fixture.coordinator.status(workspace).confirmation.state == "current"
    # Reopen the actual SQLite state; confirmation survives process reconstruction.
    fixture.store.close()
    fixture = h.harness(tmp_path / "pb.sqlite", client, gateway=True, photos=fixture.photos)
    assert fixture.coordinator.status(workspace).review.basis == review.basis
    assert fixture.coordinator.status(workspace).confirmation.state == "current"
    body = h.submit_body(binding, front, back)
    submitted = fixture.service.submit(workspace, body)
    assert len(fake_resolution) == 1
    assert fixture.service.submit(workspace, body) == submitted
    record = fixture.store.get_intake(submitted.case_id)
    assert record is not None
    fixture.coordinator.revalidate_for_mailing(record, body)
    assert (
        client.calls if isinstance(client, h.FailingVisionClient) else len(client.calls)
    ) == before
    assert len(fake_resolution) == 1
    fixture.store.close()


def test_partial_O_zero_correction_keeps_both_provenances(tmp_path: Path) -> None:
    literal = h.literal_values()
    literal["license_plate"] = "DEM0926"
    adopted = h.adopted()
    adopted["license_plate"] = "DEMO926"
    binding = h.binding_for(literal, adopted)
    data = h.reading_payload()
    h.shown(data, TicketField.LICENSE_PLATE, "DEM0926")
    client = h.ScriptedVisionClient(
        (data, Usage()), (h.review_payload(binding.review_fields()), Usage())
    )
    fixture = h.harness(tmp_path / "pb.sqlite", client)
    workspace, _, _, _ = h.ready(fixture, binding=binding)
    fixture.coordinator.request_reading(workspace, "extract", 2)
    fixture.coordinator.request_review(workspace, "req-review", 2)
    assert "license_plate: DEM0926" in client.calls[-1].user
    assert "DEMO926" not in client.calls[-1].user
    fixture.coordinator.confirm(workspace, h.confirm_command(fixture, workspace))
    saved = fixture.service.workspace_view(workspace).intake_form
    assert saved is not None
    assert saved.ticket_fact_binding is not None
    assert saved.ticket_fact_binding.literal["license_plate"] == "DEM0926"
    assert saved.ticket_fact_binding.adopted["license_plate"] == "DEMO926"
    fixture.store.close()


@pytest.mark.parametrize("after_success", [False, True])
def test_forged_extracted_value_refused_even_in_customer_mode(
    tmp_path: Path, after_success: bool
) -> None:
    client = h.ScriptedVisionClient((h.reading_payload() if after_success else {}, Usage()))
    fixture = h.harness(tmp_path / "pb.sqlite", client)
    workspace, _, _, _ = h.ready(fixture)
    fixture.coordinator.request_reading(workspace, "extract", 2)
    forged = h.literal_values()
    forged["citation_number"] = "CUSTOMER-INVENTED-AS-OCR"
    save_binding(fixture, workspace, h.binding_for(forged))
    for manual in (False, True):
        with pytest.raises(TicketIntakeServiceError, match="provenance_mismatch"):
            fixture.coordinator.request_review(
                workspace,
                f"review-{manual}",
                h.revision(fixture, workspace),
                customer_supplied=manual,
            )
    assert len(client.calls) == 1
    fixture.store.close()


def test_failed_comparison_can_use_explicit_customer_confirmation(tmp_path: Path) -> None:
    client = h.ScriptedVisionClient((h.reading_payload(), Usage()), ({}, Usage()))
    fixture = h.harness(tmp_path / "pb.sqlite", client)
    workspace, _, _, _ = h.ready(fixture)
    fixture.coordinator.request_reading(workspace, "extract", 2)
    assert fixture.coordinator.request_review(workspace, "failed-review", 2).status == "refused"
    result = fixture.service.request_ticket_review(
        workspace,
        s.TicketReviewRequest(request_id="req-review", expected_revision=2, customer_supplied=True),
    )
    assert result.basis == "customer-supplied facts; no model comparison"
    fixture.coordinator.confirm(workspace, h.confirm_command(fixture, workspace))
    assert fixture.coordinator.status(workspace).confirmation.state == "current"
    assert len(client.calls) == 2
    fixture.store.close()


def test_incomplete_customer_facts_cannot_form_confirmable_envelope() -> None:
    for key in ["citation_number", "issue_date", "license_plate", "issuer_hint", "stage"]:
        incomplete = h.adopted()
        incomplete[key] = ""
        with pytest.raises(TicketFactBindingError):
            h.binding_for(empty_literal(), incomplete)


@pytest.mark.parametrize("manual", [False, True])
def test_new_review_and_submission_require_an_ocr_attempt(
    tmp_path: Path,
    manual: bool,
) -> None:
    fixture = h.harness(tmp_path / "required.sqlite", h.ScriptedVisionClient())
    workspace, binding, front, back = h.ready(fixture, binding=h.binding_for(empty_literal()))
    try:
        before = tuple(fixture.store._require_open().iterdump())
        with pytest.raises(ServiceConflict, match="ticket_reading_required"):
            fixture.service.request_ticket_review(
                workspace,
                s.TicketReviewRequest(
                    request_id="review-bypass", expected_revision=2, customer_supplied=manual
                ),
            )
        with pytest.raises(ServiceConflict, match="ticket_reading_required"):
            fixture.service.submit(workspace, h.submit_body(binding, front, back))
        assert tuple(fixture.store._require_open().iterdump()) == before
        assert fixture.client.calls == []
    finally:
        fixture.store.close()


def test_pending_reading_cannot_be_bypassed_by_customer_supplied_facts(tmp_path: Path) -> None:
    import sqlite3

    fixture = h.harness(tmp_path / "pending.sqlite", h.ScriptedVisionClient(({}, Usage())))
    workspace, _, _, _ = h.ready(fixture, binding=h.binding_for(empty_literal()))
    try:
        db = fixture.store._require_open()
        db.execute(
            "CREATE TRIGGER fail_ocr_completion BEFORE INSERT ON pb_journey_events "
            "BEGIN SELECT RAISE(ABORT, 'injected completion failure'); END"
        )
        with pytest.raises(sqlite3.IntegrityError, match="injected completion failure"):
            fixture.coordinator.request_reading(workspace, "extract", 2)
        assert fixture.coordinator.status(workspace).extraction.status == "pending"
        before = tuple(db.iterdump())
        with pytest.raises(TicketIntakeServiceError, match="ticket_reading_not_completed"):
            fixture.coordinator.request_review(
                workspace, "bypass-pending", 2, customer_supplied=True
            )
        assert tuple(db.iterdump()) == before
        assert isinstance(fixture.client, h.ScriptedVisionClient)
        assert len(fixture.client.calls) == 1
    finally:
        fixture.store.close()


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("commit", ["saved", "interrupted"])
@pytest.mark.parametrize("photo_pair", ["unchanged", "new-back"])
async def test_reading_recovery_keeps_exact_paired_photos_and_directions(
    tmp_path: Path,
    record_property: Callable[[str, object], None],
    commit: Literal["saved", "interrupted"],
    photo_pair: Literal["unchanged", "new-back"],
) -> None:
    def reading(direction: str) -> dict[str, JsonValue]:
        result = h.reading_payload()
        result["printed_directions"] = [
            {"state": "not_shown", "text": None},
            {"state": "shown", "text": direction},
        ]
        return result

    original_text = "Fictional instruction visible on the original back image."
    replacement_text = "Different fictional instruction visible on the replacement back image."
    client = h.ScriptedVisionClient(
        (reading(original_text), Usage(cost_cents=1)),
        (reading(replacement_text), Usage(cost_cents=2)),
    )
    database = tmp_path / "reading-recovery.sqlite"
    original = h.harness(database, client, gateway=True, directions=True)
    workspace, binding, _, _ = h.ready(original, back=True)
    reading_id = "original-reading"
    initial_revision = h.revision(original, workspace)
    connection = original.store._require_open()
    if commit == "interrupted":
        connection.execute(
            "CREATE TRIGGER fail_reading_finish BEFORE INSERT ON pb_journey_events "
            "BEGIN SELECT RAISE(ABORT, 'synthetic reading completion lost'); END"
        )
        with pytest.raises(sqlite3.IntegrityError, match="synthetic reading completion lost"):
            original.coordinator.request_reading(workspace, reading_id, initial_revision)
        connection.execute("DROP TRIGGER fail_reading_finish")
    else:
        result = original.coordinator.request_reading(workspace, reading_id, initial_revision)
        assert result.printed_direction_suggestion == original_text
    attempted = original.intake.operation_claim(reading_id)
    assert attempted is not None
    assert len(client.calls) == 1
    replacement = h.png_bytes((70, 80, 90))
    if photo_pair == "new-back":
        back = original.service.upload_photo(workspace, h.photo(replacement))
        form = original.service.workspace_view(workspace).intake_form
        assert form is not None
        original.service.save_intake_form(
            workspace,
            s.SaveIntakeForm(
                expected_revision=h.revision(original, workspace),
                form=form.model_copy(update={"ticket_back_photo_ref": back.photo_ref}),
            ),
        )
    original.store.close()

    reopened = h.harness(database, client, gateway=True, photos=original.photos, directions=True)
    try:
        current_revision = h.revision(reopened, workspace)
        prefix = f"/workspaces/{workspace}/ticket-reading"
        async with AsyncClient(
            transport=ASGITransport(app=create_app(reopened.service)),
            base_url="http://local.test",
        ) as browser:
            restored = await browser.get(prefix, headers=ALICE)
            assert restored.status_code == 200
            snapshot = s.TicketReadingStatus.model_validate_json(restored.content).extraction
            assert snapshot.status == ("success" if commit == "saved" else "pending")
            assert snapshot.current is (photo_pair == "unchanged")
            has_original = commit == "saved" and photo_pair == "unchanged"
            assert snapshot.printed_direction_suggestion == (
                original_text if has_original else None
            )
            repeated = await browser.post(
                prefix,
                headers=ALICE,
                json={"request_id": reading_id, "expected_revision": current_revision},
            )
            assert len(client.calls) == 1
            if photo_pair == "new-back":
                assert repeated.status_code == 409
                assert repeated.json() == {"detail": "request_id_reused_for_another_claim"}
                with pytest.raises(
                    TicketIntakeServiceError, match="ticket_reading_provenance_mismatch"
                ):
                    reopened.coordinator.request_review(
                        workspace, "stale-review", current_revision, customer_supplied=True
                    )
                save_binding(reopened, workspace, h.binding_for(empty_literal()))
                current_revision = h.revision(reopened, workspace)
                with pytest.raises(TicketIntakeServiceError, match="ticket_reading_required"):
                    reopened.coordinator.request_review(
                        workspace, "early-review", current_revision, customer_supplied=True
                    )
                fresh = await browser.post(
                    prefix,
                    headers=ALICE,
                    json={
                        "request_id": "replacement-reading",
                        "expected_revision": current_revision,
                    },
                )
                assert fresh.status_code == 200
                latest = s.TicketReadingSnapshot.model_validate_json(fresh.content)
                assert latest.current
                assert latest.printed_direction_suggestion == replacement_text
                assert latest.status == "success"
                assert client.calls[-1].images == (h.attachment(h.FRONT), h.attachment(replacement))
            else:
                assert repeated.status_code == 200
                latest = s.TicketReadingSnapshot.model_validate_json(repeated.content)
                assert latest == snapshot
                alias = reopened.coordinator.request_reading(
                    workspace, "alias-original", current_revision
                )
                assert alias == snapshot
            if latest.status == "pending":
                save_binding(reopened, workspace, h.binding_for(empty_literal()))
                with pytest.raises(TicketIntakeServiceError, match="ticket_reading_not_completed"):
                    reopened.coordinator.request_review(
                        workspace,
                        "pending-review",
                        h.revision(reopened, workspace),
                        customer_supplied=True,
                    )
            else:
                save_binding(reopened, workspace, binding)
                review = reopened.coordinator.request_review(
                    workspace, "req-review", h.revision(reopened, workspace), customer_supplied=True
                )
                assert review.status == "success"
                assert (
                    reopened.coordinator.confirm(
                        workspace, h.confirm_command(reopened, workspace)
                    ).command_id
                    == "cmd-confirm"
                )
        assert reopened.intake.operation_claim(reading_id) == attempted
        assert len(client.calls) == (2 if photo_pair == "new-back" else 1)
        store = reopened.store._require_open()
        assert store.execute("SELECT count(*) FROM pb_intake_records").fetchone() == (0,)
        assert store.execute(
            "SELECT count(*) FROM pb_intake_authorization_attempts"
        ).fetchone() == (0,)
        assert store.execute("SELECT count(*) FROM pb_mail_attempts").fetchone() == (0,)
        billed = store.execute("SELECT sum(settled_cents) FROM pb_ai_spend").fetchone()[0]
        assert billed == (3 if photo_pair == "new-back" else 1)
        record_property(
            "observed",
            json.dumps(
                {
                    "original_reading_current": snapshot.current,
                    "original_suggestion_returned": snapshot.printed_direction_suggestion
                    is not None,
                    "original_request_http": repeated.status_code,
                    "current_reading_status": latest.status,
                    "confirmed": reopened.coordinator.status(workspace).confirmation.state
                    == "current",
                    "simulated_model_calls": len(client.calls),
                    "simulated_settled_cents": billed,
                },
                sort_keys=True,
            ),
        )
    finally:
        reopened.store.close()


def test_replaced_photos_require_their_own_ocr_attempt(tmp_path: Path) -> None:
    fixture = h.harness(tmp_path / "changed-photo.sqlite", h.ScriptedVisionClient(({}, Usage())))
    workspace, _, _, _ = h.ready(fixture, binding=h.binding_for(empty_literal()))
    try:
        fixture.coordinator.request_reading(workspace, "original-reading", 2)
        replacement = fixture.service.upload_photo(workspace, h.photo(h.BACK))
        view = fixture.service.workspace_view(workspace)
        assert view.intake_form is not None
        fixture.service.save_intake_form(
            workspace,
            s.SaveIntakeForm(
                expected_revision=h.revision(fixture, workspace),
                form=view.intake_form.model_copy(
                    update={"ticket_photo_ref": replacement.photo_ref}
                ),
            ),
        )
        with pytest.raises(TicketIntakeServiceError, match="ticket_reading_required"):
            fixture.coordinator.request_review(
                workspace,
                "old-photo-bypass",
                h.revision(fixture, workspace),
                customer_supplied=True,
            )
        assert isinstance(fixture.client, h.ScriptedVisionClient)
        assert len(fixture.client.calls) == 1
    finally:
        fixture.store.close()
