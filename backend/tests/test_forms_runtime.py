"""Saved official forms flow through research, exact adoption, preview and freeze."""

from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient
from pypdf import PdfReader

import test_case_service as fixtures
from item2_helpers import FORM_TITLE, form_case
from parkingbreaker import case_service
from parkingbreaker.api.app import create_app
from parkingbreaker.api.schemas import CaseStatus
from parkingbreaker.appeal.drafting import Draft, DraftSentence
from parkingbreaker.appeal.fakes import FakeDrafter
from parkingbreaker.appeal.packet import ATTACHMENT_NAME
from parkingbreaker.case_state import CaseState
from parkingbreaker.lob_fakes import FakeLobClient
from parkingbreaker.lob_submission import (
    VERIFIED_IDEMPOTENCY_WINDOW,
    Accepted,
    LetterEvidence,
    LobResponse,
    MetadataLookup,
    Uncertain,
)
from parkingbreaker.mail_attempt_store import PreparedMailAttempt
from parkingbreaker.payment_state import PaymentState
from parkingbreaker.research.fulfilment import _widgets
from parkingbreaker.research.questions import PacketPlan
from parkingbreaker.research.resolution import VehicleRelationship
from parkingbreaker.research.run import ResearchResult
from parkingbreaker.research_records import decode_research
from parkingbreaker.transaction_store import SqliteTransactionStore
from prepared_packet_support import fetched_at
from test_beta_dispatch_timing import LostAnswer
from test_case_service import ALICE, WORKER
from test_case_service import fake_resolution as fake_resolution
from test_effect_dispatch import payment_fixture

STATEMENT = "The meter was blank.\nI photographed it."
REOPENED_FORM_CASES = {
    "current-unsubmitted": (False, False),
    "changed-unsubmitted": (True, False),
    "current-reply-lost": (False, True),
    "changed-reply-lost": (True, True),
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


async def verify_form_dispatch_after_reopen(
    real: case_service.CaseService,
    case: str,
    frozen: PreparedMailAttempt,
    monkeypatch: pytest.MonkeyPatch,
    changed: bool,
    lost: bool,
) -> dict[str, object]:
    from parkingbreaker.appeal import packet as packet_module

    token = frozen.case_token
    initial = real._store.get_approval_manifest(token, 1)
    assert initial is not None
    original_order = real._store.get_case(token)
    assert original_order is not None
    assert original_order.authorization_ref
    letter = "ltr_valid_form"
    lob = (
        LostAnswer(evidence=LetterEvidence.PRODUCTION, letter_id=letter)
        if lost
        else FakeLobClient([LobResponse(200, letter, evidence=LetterEvidence.PRODUCTION)])
    )
    terminal = "canceled" if changed or lost else "succeeded"
    payments, wire = fixtures.stripe(
        payment_fixture(), payment_fixture(), payment_fixture(terminal), payment_fixture(terminal)
    )
    clock = fixtures.Clock()
    object.__setattr__(real._deps, "clock", clock)
    object.__setattr__(real._deps, "payments", payments)
    object.__setattr__(real._deps, "lob", lob)
    if lost:
        real.dispatch(case)
        first = real._store.submission_cursor(token, 1)
        assert first is not None
        assert isinstance(first.outcome, Uncertain)
        clock.now = first.first_sent_at + VERIFIED_IDEMPOTENCY_WINDOW + timedelta(microseconds=1)

    path = real._store.path
    real._store.close()
    store = SqliteTransactionStore(path)
    reopened = case_service.CaseService(replace(real._deps, store=store))
    if changed:
        monkeypatch.setattr(packet_module, "_forms_match_required_items", lambda *args: False)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(reopened)), base_url="http://real.test"
        ) as customer:
            if lost:

                def incomplete(submission_token: str) -> MetadataLookup:
                    lob.lookups.append(submission_token)
                    return MetadataLookup(authoritative=False)

                with monkeypatch.context() as lookup:
                    lookup.setattr(lob, "find_by_metadata", incomplete)
                    reopened.dispatch(case)
                pending = store.submission_cursor(token, 1)
                assert pending is not None
                assert isinstance(pending.outcome, Uncertain)
                response = await customer.get(f"/cases/{case}/status", headers=ALICE)
                assert response.status_code == 200, response.text
                assert (
                    CaseStatus.model_validate_json(response.content).state is CaseState.SUBMITTING
                )
                assert lob.calls == [(frozen.key, frozen.request)]
                assert not any(method == "post" for method, *_ in wire.calls)
                clock.now = pending.next_at

            reopened.dispatch(case)
            reopened.dispatch(case)
            if lost:
                pending_payment = store.payment_cursor(token)
                assert pending_payment is not None
                assert not pending_payment.done
                assert reopened.status(case).payment_state is PaymentState.CAPTURE_PENDING
                clock.now = pending_payment.next_at
                reopened.dispatch(case)
            response = await customer.get(f"/cases/{case}/status", headers=ALICE)
            assert response.status_code == 200, response.text
            status = CaseStatus.model_validate_json(response.content)

        stopped = changed and not lost
        posts = [path.rsplit("/", 1)[-1] for method, path, *_ in wire.calls if method == "post"]
        manifest = store.get_approval_manifest(token, 1)
        assert manifest is not None
        assert manifest.packet_pdf_sha256 == initial.packet_pdf_sha256
        assert manifest.envelope_sha256 == initial.envelope_sha256
        assert store.get(token, 1) == frozen
        assert store.get(token, 2) is None
        recovered_order = store.get_case(token)
        assert recovered_order is not None
        assert recovered_order.authorization_ref == original_order.authorization_ref
        if stopped:
            assert status.state is CaseState.STOPPED_NO_CHARGE
            assert status.payment_state is PaymentState.RELEASED
            assert status.stop is not None
            assert status.stop.no_charge
            assert status.stop.work_preserved
            assert status.stop.reason_key == "stop.transaction_failure.letter_not_submittable"
            assert status.stop.message == (
                "We stopped before mailing because this letter could not be prepared for mailing. "
                "Nothing was charged. Your work is saved. "
                "You can review your saved details and try again."
            )
            assert posts == ["cancel"]
            assert manifest == initial
            assert not lob.calls
            assert not lob.letters
        else:
            assert status.state is CaseState.IN_TRANSIT
            assert status.stop is None
            assert status.payment_state is (
                PaymentState.WRITTEN_OFF if lost else PaymentState.CAPTURED
            )
            assert posts == ([] if lost else ["capture"])
            assert lob.calls == [(frozen.key, frozen.request)]
            assert lob.letters == {frozen.request.submission_token: letter}
            cursor = store.submission_cursor(token, 1)
            assert cursor is not None
            assert cursor.outcome == Accepted(letter)
            assert manifest.provider_letter_id == letter
            assert manifest.dispatched_pdf_sha256 == initial.packet_pdf_sha256
        assert lob.lookups == ([frozen.request.submission_token] * 2 if lost else [])
        return {
            "state": status.state.value,
            "payment": status.payment_state.value,
            "customer_stop": status.stop.reason_key if status.stop is not None else None,
            "customer_message": status.stop.message if status.stop is not None else None,
            "provider_creates": len(lob.calls),
            "original_lookups": len(lob.lookups),
            "payment_writes": posts,
            "approved_bytes_preserved": True,
            "original_authorization_preserved": True,
        }
    finally:
        store.close()


@pytest.mark.anyio
@pytest.mark.parametrize(
    "failure",
    [None, "unmapped", "does_not_fit", "new_form_check", "prior_intent", *REOPENED_FORM_CASES],
)
async def test_real_form_research_to_inspected_frozen_packet(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str | None,
    record_property: Callable[[str, object], None],
) -> None:
    intake = copy.deepcopy(fixtures.INTAKE)
    statement = "Customer words " * 150 if failure == "does_not_fit" else STATEMENT
    intake["customer_position"]["statement"] = statement
    monkeypatch.setattr(fixtures, "INTAKE", intake)
    research, template_plan, _ = form_case(
        extra_field="Hearing date" if failure == "unmapped" else None
    )
    research = replace(
        research,
        ticket=replace(
            research.ticket, issue_date=date.fromisoformat(intake["ticket"]["issue_date"])
        ),
    )
    client, real, case = await fixtures.researched_case(tmp_path, monkeypatch, research)
    plans: list[PacketPlan] = []

    def researched(*_args: object, **kwargs: object) -> ResearchResult:
        plan = kwargs["packet_plan"]
        assert isinstance(plan, PacketPlan)
        plans.append(plan)
        assert dict(plan.customer_fields)["customer_statement"] == statement
        assert dict(plan.customer_fields)["citation_number"] == intake["ticket"]["citation_number"]
        # Inject only the already fetched synthetic official template, not a prepared
        # packet or claim of fulfilment. Research must prove current fillability.
        return fetched_at(research, real._deps.clock()).reassess(
            packet_plan=replace(template_plan, customer_fields=plan.customer_fields)
        )

    monkeypatch.setattr(case_service, "run_research", researched)
    object.__setattr__(
        real._deps,
        "drafter",
        FakeDrafter(lambda *_: Draft((DraftSentence(statement, (f"note:0-{len(statement)}",)),))),
    )
    try:
        response = await client.post(
            f"/internal/cases/{case}/step", headers=WORKER, json={"step_id": "research"}
        )
        assert response.status_code == 200, response.text
        status = response.json()
        assert len(plans) == 1
        if failure in {"unmapped", "does_not_fit"}:
            assert status["state"] == "STOPPED_NO_CHARGE"
            assert status["stop"]["hard_stop"] == "S3"
            assert real._store.get_draft(case) is None
            return
        if status["state"] == "NEEDS_CUSTOMER":
            answered = await client.post(
                f"/cases/{case}/answers",
                headers=ALICE,
                json={
                    "question_id": "VEHICLE_RELATIONSHIP",
                    "answer": VehicleRelationship.REGISTERED_OWNER.value,
                },
            )
            assert answered.status_code == 200, answered.text
            status = answered.json()
        assert status["state"] == CaseState.DRAFTING.value
        saved_research = real._store.get_research(case)
        assert saved_research is not None
        restored = decode_research(saved_research.research_json)
        assert restored.packet_plan.frozen_pdf is None
        assert restored.packet_plan.form_templates == template_plan.form_templates
        draft_response = await client.post(
            f"/internal/cases/{case}/step", headers=WORKER, json={"step_id": "draft"}
        )
        assert draft_response.status_code == 200, draft_response.text
        draft = (await client.get(f"/cases/{case}/draft", headers=ALICE)).json()
        assert f"Enclosures: Copy of citation; 1 evidence photo; {FORM_TITLE}" in draft["text"]
        adopted = await client.post(
            f"/cases/{case}/adoption",
            headers=ALICE,
            json={"text": draft["text"], "text_sha256": draft["text_sha256"]},
        )
        assert adopted.status_code == 200, adopted.text
        body = {"adopted_sha256": adopted.json()["adopted_sha256"]}
        preview_response = await client.post(
            f"/cases/{case}/packet-preview", headers=ALICE, json=body
        )
        assert preview_response.status_code == 200, preview_response.text
        preview = preview_response.json()
        assert (
            await client.post(f"/cases/{case}/packet-preview", headers=ALICE, json=body)
        ).json() == preview
        pdf = base64.b64decode(preview["pdf_base64"])
        assert hashlib.sha256(pdf).hexdigest() == preview["packet_sha256"]
        reader = PdfReader(io.BytesIO(pdf))
        assert len(reader.pages) == preview["page_count"] == 4
        assert reader.attachments[ATTACHMENT_NAME] == [draft["text"].encode()]
        assert reader.pages[-1].extract_text().startswith(FORM_TITLE)
        values = {str(w["/T"]): str(w["/V"]) for w in _widgets(reader.pages[-1])}
        assert values == {
            "Citation number": intake["ticket"]["citation_number"],
            "Explanation": statement,
        }
        approved = await client.post(
            f"/cases/{case}/approval",
            headers=ALICE,
            json={
                **body,
                "packet_sha256": preview["packet_sha256"],
                "envelope_sha256": preview["envelope_sha256"],
            },
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["state"] == CaseState.FROZEN.value
        record = real._intake(case)
        assert record.case_token is not None
        frozen = real._store.get(record.case_token, 1)
        assert frozen is not None
        assert frozen.request.pdf == pdf
        if failure is not None and failure in REOPENED_FORM_CASES:
            changed, lost = REOPENED_FORM_CASES[failure]
            observed = await verify_form_dispatch_after_reopen(
                real, case, frozen, monkeypatch, changed, lost
            )
            record_property("observed", json.dumps(observed, sort_keys=True))
            return
        original_manifest = real._store.get_approval_manifest(record.case_token, 1)
        payments, transport = fixtures.stripe(
            payment_fixture(), payment_fixture(), payment_fixture("canceled")
        )
        lob = FakeLobClient(
            [
                LobResponse(None)
                if failure == "prior_intent"
                else LobResponse(200, "ltr_valid_form", evidence=LetterEvidence.PRODUCTION)
            ]
        )
        object.__setattr__(real._deps, "payments", payments)
        object.__setattr__(real._deps, "lob", lob)
        clock = fixtures.Clock()
        object.__setattr__(real._deps, "clock", clock)
        if failure == "prior_intent":
            real.dispatch(case)
            cursor = real._store.submission_cursor(record.case_token, 1)
            assert cursor is not None
            assert isinstance(cursor.outcome, Uncertain)
            clock.now = cursor.next_at

            def unavailable(token: str) -> MetadataLookup:
                lob.lookups.append(token)
                return MetadataLookup(authoritative=False)

            monkeypatch.setattr(lob, "find_by_metadata", unavailable)
        if failure in {"new_form_check", "prior_intent"}:
            from parkingbreaker.appeal import packet as packet_module

            # Synthetic validator revision: these previously approved form bytes no
            # longer satisfy the current form checker. The saved PDF/manifest stay exact.
            monkeypatch.setattr(packet_module, "_forms_match_required_items", lambda *args: False)
        real.dispatch(case)
        assert real._store.get(record.case_token, 1) == frozen
        if failure is None:
            assert real.status(case).state is CaseState.IN_TRANSIT
            assert len(lob.calls) == 1
            assert lob.calls[0][1].pdf == pdf
        elif failure == "new_form_check":
            real.dispatch(case)
            assert not lob.calls
            assert real.status(case).state is CaseState.STOPPED_NO_CHARGE
            assert real.status(case).payment_state is PaymentState.RELEASED
            assert any(call[1].endswith("/cancel") for call in transport.calls)
            assert real._store.get_approval_manifest(record.case_token, 1) == original_manifest
        else:
            assert len(lob.calls) == 1
            cursor = real._store.submission_cursor(record.case_token, 1)
            assert cursor is not None
            assert isinstance(cursor.outcome, Uncertain)
            assert real.status(case).payment_state is PaymentState.AUTHORIZED
            assert not any(call[1].endswith("/cancel") for call in transport.calls)
        assert not any(call[1].endswith("/capture") for call in transport.calls)
    finally:
        await client.aclose()
