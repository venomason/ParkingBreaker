"""The owner-only ticket-reading API: routes, auth scope, revisions and readback."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import openai
import pytest
from fastapi import FastAPI
from httpx2 import ASGITransport, AsyncClient, Request, Response

from parkingbreaker.api import schemas as s
from parkingbreaker.api.app import create_app
from parkingbreaker.api.fakes import FakeServices
from parkingbreaker.journey_events import CostStatus, JourneyEventKind, read_journey_events
from parkingbreaker.llm import LlmFailureKind, Usage
from parkingbreaker.llm_gemini import GeminiLlmClient
from parkingbreaker.oplog.ai_journal import AiWorker
from parkingbreaker.ticket_intake_service import TicketIntakeServiceError
from parkingbreaker.ticket_intake_store import ClaimStatus
from test_llm_gemini import Transport, config, response
from test_ticket_intake_service import (
    BACK,
    FRONT,
    ScriptedVisionClient,
    attachment,
    b64,
    binding_for,
    harness,
    payload,
    reading_payload,
    review_payload,
)

pytestmark = pytest.mark.anyio
ORIGIN = "http://ticket.test"
ALICE = {"Authorization": "Bearer fake-alice"}
BOB = {"Authorization": "Bearer fake-bob"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def app_for(tmp_path: Path, client: ScriptedVisionClient) -> tuple[FastAPI, Any]:
    harnessed = harness(tmp_path / "api.sqlite", client)
    return create_app(harnessed.service), harnessed


def form_json(binding: Any, front_ref: str, back_ref: str | None = None) -> dict[str, Any]:
    return s.IntakeForm(
        values={"story": "Saved words"},
        ticket_photo_ref=front_ref,
        ticket_back_photo_ref=back_ref,
        ticket_fact_binding=payload(binding),
    ).model_dump(mode="json")


async def upload(client: AsyncClient, workspace: str, data: bytes) -> str:
    response = await client.post(
        f"/workspaces/{workspace}/photos",
        headers=ALICE,
        json={"content_type": "image/png", "data_base64": b64(data)},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["photo_ref"])


def assert_no_operator_internals(body: dict[str, Any]) -> None:
    text = repr(body)
    assert "claim_token" not in text
    assert "claim_token_sha256" not in text
    assert "binding_sha256" not in text


async def test_owner_routes_reading_review_confirmation_and_readback(tmp_path: Path) -> None:
    binding = binding_for()
    client = ScriptedVisionClient(
        (reading_payload(), Usage(cost_cents=2)),
        (review_payload(binding.review_fields()), Usage(cost_cents=2)),
    )
    app, _ = app_for(tmp_path, client)
    async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as api:
        workspace = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
            "workspace_id"
        ]
        front = await upload(api, workspace, FRONT)
        back = await upload(api, workspace, BACK)
        saved = await api.put(
            f"/workspaces/{workspace}/intake-form",
            headers=ALICE,
            json={"expected_revision": 1, "form": form_json(binding, front, back)},
        )
        assert saved.status_code == 200, saved.text
        assert saved.json()["ticket_reading_required"] is True

        status = await api.get(f"/workspaces/{workspace}/ticket-reading", headers=ALICE)
        assert status.status_code == 200
        assert status.json()["enabled"] is True
        assert status.json()["required"] is True
        assert status.json()["extraction"]["status"] == "missing"
        assert_no_operator_internals(status.json())

        reading = await api.post(
            f"/workspaces/{workspace}/ticket-reading",
            headers=ALICE,
            json={"request_id": "req-extract", "expected_revision": 2},
        )
        assert reading.status_code == 200, reading.text
        assert reading.json()["status"] == "success"
        assert reading.json()["request_id"] == "req-extract"
        assert {item["field"] for item in reading.json()["fields"]}
        assert_no_operator_internals(reading.json())

        review = await api.post(
            f"/workspaces/{workspace}/ticket-review",
            headers=ALICE,
            json={"request_id": "req-review", "expected_revision": 2},
        )
        assert review.status_code == 200, review.text
        assert review.json()["status"] == "success"
        assert review.json()["basis"] == "model comparison only; not external verification"
        assert_no_operator_internals(review.json())

        confirmation = await api.post(
            f"/workspaces/{workspace}/ticket-confirmation",
            headers=ALICE,
            json={
                "command_id": "cmd-confirm",
                "expected_revision": 2,
                "review_request_id": "req-review",
                "expected_confirmation_generation": 0,
                "accuracy_acknowledged": True,
                "resolved_fields": {},
            },
        )
        assert confirmation.status_code == 200, confirmation.text
        assert confirmation.json()["generation"] == 1
        assert confirmation.json()["discrepancy_status"] == "none"
        assert_no_operator_internals(confirmation.json())

        restored = (await api.get(f"/workspaces/{workspace}/ticket-reading", headers=ALICE)).json()
        assert restored["extraction"]["status"] == "success"
        assert restored["extraction"]["current"] is True
        assert restored["review"]["status"] == "success"
        assert restored["confirmation"]["state"] == "current"
        assert restored["confirmation"]["generation"] == 1
        assert restored["next_confirmation_generation"] == 1

        # A story/contact-only edit keeps the ticket-only confirmation current.
        edited = await api.put(
            f"/workspaces/{workspace}/intake-form",
            headers=ALICE,
            json={
                "expected_revision": 2,
                "form": {
                    "values": {"story": "A different story", "contact.name": "Someone"},
                    "ticket_photo_ref": front,
                    "ticket_back_photo_ref": back,
                },
            },
        )
        assert edited.status_code == 200, edited.text
        assert edited.json()["intake_form"]["ticket_fact_binding"] is not None
        kept = (await api.get(f"/workspaces/{workspace}/ticket-reading", headers=ALICE)).json()
        assert kept["confirmation"]["state"] == "current"

        # Wrong owner and unknown workspace are indistinguishable.
        assert (
            await api.get(f"/workspaces/{workspace}/ticket-reading", headers=BOB)
        ).status_code == 404
        assert (
            await api.post(
                f"/workspaces/{workspace}/ticket-reading",
                headers=BOB,
                json={"request_id": "req-bob", "expected_revision": 4},
            )
        ).status_code == 404
        assert (
            await api.get("/workspaces/ws_missing/ticket-reading", headers=ALICE)
        ).status_code == 404

        # Stale revision and malformed commands are refused without a new provider call.
        stale = await api.post(
            f"/workspaces/{workspace}/ticket-reading",
            headers=ALICE,
            json={"request_id": "req-stale", "expected_revision": 2},
        )
        assert stale.status_code == 409
        assert stale.json() == {"detail": "workspace_changed_reload_required"}
        invalid = await api.post(
            f"/workspaces/{workspace}/ticket-confirmation",
            headers=ALICE,
            json={
                "command_id": "cmd-invalid",
                "expected_revision": 3,
                "review_request_id": "req-review",
                "expected_confirmation_generation": 1,
                "accuracy_acknowledged": True,
                "resolved_fields": {"not_a_field": "ABSENCE_ACKNOWLEDGED"},
            },
        )
        assert invalid.status_code == 422
        assert invalid.json() == {"detail": "invalid_request"}
    assert len(client.calls) == 2


@pytest.mark.parametrize(
    ("scenario", "kind", "http_status", "outcome"),
    [
        ("provider_rejection", LlmFailureKind.HTTP_ERROR, 400, ClaimStatus.REFUSED),
        ("provider_unavailable", LlmFailureKind.HTTP_ERROR, 503, ClaimStatus.REFUSED),
        ("connection_error", LlmFailureKind.CONNECTION_ERROR, None, ClaimStatus.REFUSED),
        ("timeout", LlmFailureKind.CONNECTION_ERROR, None, ClaimStatus.REFUSED),
        ("invalid_wire_json", LlmFailureKind.UNUSABLE_RESPONSE, None, ClaimStatus.REFUSED),
        ("invalid_sdk_response", LlmFailureKind.UNUSABLE_RESPONSE, 200, ClaimStatus.REFUSED),
        ("missing_usage", LlmFailureKind.UNUSABLE_RESPONSE, None, ClaimStatus.REFUSED),
        ("invalid_usage", LlmFailureKind.UNUSABLE_RESPONSE, None, ClaimStatus.REFUSED),
        ("invalid_ticket_schema", LlmFailureKind.UNUSABLE_RESPONSE, None, ClaimStatus.REFUSED),
        ("unexpected_error", LlmFailureKind.UNKNOWN, None, ClaimStatus.UNKNOWN),
    ],
)
async def test_two_photo_gemini_failure_diagnostics_preserve_one_attempt(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    scenario: str,
    kind: LlmFailureKind,
    http_status: int | None,
    outcome: ClaimStatus,
) -> None:
    secret = "PRIVATE_RAW_PROVIDER_BODY"
    request = Request("POST", "https://gemini.test/chat", headers={"Authorization": secret})
    upstream = Response(http_status or 200, text=secret, request=request)
    errors = {
        "provider_rejection": openai.APIStatusError(secret, response=upstream, body=secret),
        "provider_unavailable": openai.APIStatusError(secret, response=upstream, body=secret),
        "connection_error": openai.APIConnectionError(message=secret, request=request),
        "timeout": openai.APITimeoutError(request),
        "invalid_wire_json": json.JSONDecodeError("invalid JSON", secret, 0),
        "invalid_sdk_response": openai.APIResponseValidationError(upstream, secret),
        "unexpected_error": RuntimeError(secret),
    }
    results = {
        "missing_usage": SimpleNamespace(),
        "invalid_usage": SimpleNamespace(usage=SimpleNamespace(prompt_tokens=secret)),
        "invalid_ticket_schema": response(content=json.dumps({"unexpected": secret})),
    }
    transport = Transport(result=results.get(scenario), error=errors.get(scenario))
    model = GeminiLlmClient(config(), "unused-offline-key", transport=transport)
    path = tmp_path / "api.sqlite"
    first = harness(path, model, gateway=True)
    async with AsyncClient(
        transport=ASGITransport(app=create_app(first.service)), base_url=ORIGIN
    ) as api:
        workspace = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
            "workspace_id"
        ]
        front = await upload(api, workspace, FRONT)
        back = await upload(api, workspace, BACK)
        saved = await api.put(
            f"/workspaces/{workspace}/intake-form",
            headers=ALICE,
            json={"expected_revision": 1, "form": form_json(binding_for(), front, back)},
        )
        assert saved.status_code == 200
        route = f"/workspaces/{workspace}/ticket-reading"
        original_id = "request-with-private-correlation-id"
        failed = await api.post(
            route, headers=ALICE, json={"request_id": original_id, "expected_revision": 2}
        )
        if outcome is ClaimStatus.UNKNOWN:
            assert failed.status_code == 409
            assert failed.json() == {"detail": "ticket_reading_provider_unavailable"}
        else:
            assert failed.status_code == 200
            assert failed.json()["status"] == outcome.value
        assert secret not in failed.text
    first.store.close()

    restored = harness(path, model, gateway=True, photos=first.photos)
    async with AsyncClient(
        transport=ASGITransport(app=create_app(restored.service)), base_url=ORIGIN
    ) as api:
        for request_id in (original_id, "alias-of-original"):
            replay = await api.post(
                route, headers=ALICE, json={"request_id": request_id, "expected_revision": 2}
            )
            assert replay.status_code == 200
            assert replay.json()["request_id"] == original_id
            assert replay.json()["status"] == outcome.value
            assert replay.json()["fields"] == []

    (sent,) = transport.payloads
    messages = sent["messages"]
    assert isinstance(messages, list)
    assert messages[1]["content"][1:] == [
        {"type": "image_url", "image_url": {"url": attachment(data).data_url()}}
        for data in (FRONT, BACK)
    ]
    claim = restored.intake.operation_claim(original_id)
    assert claim is not None
    assert claim.status is outcome
    db = restored.store._require_open()
    (reservation,) = db.execute(
        "SELECT reserved_cents, settled_cents FROM pb_ai_spend WHERE subject_token=? AND worker=?",
        (claim.intake_id, AiWorker.INTAKE_READING.value),
    ).fetchall()
    (event,) = [
        item
        for item in read_journey_events(db, workspace_token=workspace).events
        if item.kind in (JourneyEventKind.TICKET_READ_UNKNOWN, JourneyEventKind.TICKET_READ_REFUSED)
    ]
    if outcome is ClaimStatus.UNKNOWN:
        assert claim.result_json is None
        assert claim.usage_json is None
        assert reservation == (25, None)
        assert event.cost_status is CostStatus.UNKNOWN
        assert event.cost_cents is None
    else:
        assert claim.usage_json is not None
        usage_cost = json.loads(claim.usage_json).get("cost_cents", 0)
        assert reservation[0] == 25
        assert reservation[1] in (None, usage_cost)
    for table in ("pb_intake_authorization_attempts", "pb_payment_operations", "pb_mail_attempts"):
        assert db.execute(f"SELECT COUNT(*) FROM {table}").fetchone() == (0,)
    assert event.context is not None
    (message,) = [line for line in caplog.messages if line.startswith("ticket_reading_failure ")]
    assert f"attempt_ref={event.context.attempt_ref.opaque_id}" in message
    assert f"outcome={outcome.value} failure={kind.value} provider_http={http_status}" in message
    assert "exc_type=" in message
    assert "exc_detail=" in message
    assert secret not in caplog.text
    assert original_id not in caplog.text
    restored.store.close()


async def test_quorum_replays_and_story_edits_do_not_invalidate_confirmation(
    tmp_path: Path,
) -> None:
    binding = binding_for()
    client = ScriptedVisionClient(
        (reading_payload(), Usage(cost_cents=1)),
        (review_payload(binding.review_fields()), Usage(cost_cents=1)),
    )
    app, _ = app_for(tmp_path, client)
    async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as api:
        workspace = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
            "workspace_id"
        ]
        front = await upload(api, workspace, FRONT)
        await api.put(
            f"/workspaces/{workspace}/intake-form",
            headers=ALICE,
            json={"expected_revision": 1, "form": form_json(binding, front)},
        )
        first = await api.post(
            f"/workspaces/{workspace}/ticket-reading",
            headers=ALICE,
            json={"request_id": "req-extract", "expected_revision": 2},
        )
        assert first.status_code == 200
        repeat = await api.post(
            f"/workspaces/{workspace}/ticket-reading",
            headers=ALICE,
            json={"request_id": "req-extract", "expected_revision": 2},
        )
        assert repeat.status_code == 200
        assert repeat.json()["request_id"] == "req-extract"
        assert len(client.calls) == 1

        await api.post(
            f"/workspaces/{workspace}/ticket-review",
            headers=ALICE,
            json={"request_id": "req-review", "expected_revision": 2},
        )
        confirmed = await api.post(
            f"/workspaces/{workspace}/ticket-confirmation",
            headers=ALICE,
            json={
                "command_id": "cmd-confirm",
                "expected_revision": 2,
                "review_request_id": "req-review",
                "expected_confirmation_generation": 0,
                "accuracy_acknowledged": True,
                "resolved_fields": {},
            },
        )
        assert confirmed.status_code == 200
        # The exact command replay returns the original historical result.
        replayed = await api.post(
            f"/workspaces/{workspace}/ticket-confirmation",
            headers=ALICE,
            json={
                "command_id": "cmd-confirm",
                "expected_revision": 2,
                "review_request_id": "req-review",
                "expected_confirmation_generation": 0,
                "accuracy_acknowledged": True,
                "resolved_fields": {},
            },
        )
        assert replayed.status_code == 200
        assert replayed.json() == confirmed.json()


async def test_preview_is_disabled_until_explicitly_injected() -> None:
    app = create_app(FakeServices())
    async with AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN) as api:
        workspace = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
            "workspace_id"
        ]
        status = await api.get(f"/workspaces/{workspace}/ticket-reading", headers=ALICE)
        assert status.status_code == 200
        assert status.json()["enabled"] is False
        assert status.json()["required"] is False
        refused = await api.post(
            f"/workspaces/{workspace}/ticket-reading",
            headers=ALICE,
            json={"request_id": "req-preview", "expected_revision": 1},
        )
        assert refused.status_code == 409
        assert refused.json() == {"detail": "ticket_reading_disabled"}


def test_media_attachments_are_exact_owner_images() -> None:
    # The API never accepts a client media label in place of the stored bytes; the
    # coordinator detects JPEG/PNG structurally. This asserts the helper stays exact.
    assert attachment(FRONT) == attachment(base64.b64decode(b64(FRONT)))
    assert attachment(FRONT).media_type == "image/png"


def test_service_refusal_reason_is_a_fixed_key() -> None:
    error = TicketIntakeServiceError("ticket_confirmation_required")
    assert str(error) == "ticket_confirmation_required"
    assert "alice" not in str(error)
