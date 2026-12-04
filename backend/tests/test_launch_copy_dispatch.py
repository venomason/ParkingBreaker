"""Approved registration pages survive the first real dispatch path and lost acknowledgments."""

import base64
import hashlib
import io
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from PIL import Image
from pypdf import PdfReader

from parkingbreaker.api import schemas as s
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
from parkingbreaker.payment_state import PaymentState
from test_appeal_packet import image
from test_beta_dispatch_timing import LostAnswer
from test_case_service import stripe
from test_effect_dispatch import payment_fixture
from test_route_revocation_dispatch import SCOPE, change_route, ready_case
from test_route_revocation_dispatch import anyio_backend as anyio_backend
from test_route_revocation_dispatch import (
    resolved_issuer_matches_saved_research as resolved_issuer_matches_saved_research,
)

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("free", [False, True], ids=["paid", "no-charge"])
@pytest.mark.parametrize("reopen", [False, True], ids=["same-process", "reopened"])
@pytest.mark.parametrize("lost", [False, True], ids=["acknowledged", "reply-lost"])
@pytest.mark.parametrize("page_count", [1, 2], ids=["one-page", "two-pages"])
async def test_original_mailing_preserves_required_copies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    page_count: int,
    lost: bool,
    reopen: bool,
    free: bool,
) -> None:
    pages = tuple(image(color=c) for c in [(20, 100, 80), (30, 40, 130)][:page_count])
    async with ready_case(
        tmp_path, monkeypatch, free_beta=free, required_copy_pages=pages
    ) as order:
        change_route(order.store, SCOPE, 0, order.clock(), address=order.recipient)
        svc, case = order.service, order.case_id
        draft = svc.draft(case)
        svc.adopt_text(case, s.AdoptText(text=draft.text, text_sha256=draft.text_sha256))
        preview = svc.packet_preview(case, s.PacketPreviewRequest(adopted_sha256=draft.text_sha256))
        pdf = base64.b64decode(preview.pdf_base64)
        assert hashlib.sha256(pdf).hexdigest() == preview.packet_sha256
        rendered = PdfReader(io.BytesIO(pdf)).pages
        assert len(rendered) == 3 + page_count
        for index, original in enumerate(pages):
            page = rendered[3 + index]
            assert f"Page {index + 1} of {page_count}" in page.extract_text()
            (embedded,) = page.images
            assert embedded.image is not None
            with Image.open(io.BytesIO(original)) as selected:
                assert embedded.image.size == selected.size
                assert embedded.image.convert("RGB").tobytes() == selected.convert("RGB").tobytes()
        approved = svc.approve(
            case,
            s.Approve(
                adopted_sha256=draft.text_sha256,
                packet_sha256=preview.packet_sha256,
                envelope_sha256=preview.envelope_sha256,
            ),
        )
        assert approved.state is CaseState.FROZEN
        prepared = order.store.get(order.token, 1)
        assert prepared is not None
        assert prepared.request.pdf == pdf
        letter = "ltr_required_copy"
        printer = (
            LostAnswer(evidence=LetterEvidence.PRODUCTION, letter_id=letter)
            if lost
            else FakeLobClient([LobResponse(200, letter, evidence=LetterEvidence.PRODUCTION)])
        )
        # Lost replies settle after the original three-hour hold has expired.
        # Model the first read as still open, then a conclusive release of the same hold.
        final_payment = "canceled" if lost else "succeeded"
        payments, wire = stripe(
            payment_fixture(),
            payment_fixture(),
            payment_fixture(final_payment),
            payment_fixture(final_payment),
        )
        svc._deps = replace(
            svc._deps, lob=printer, payments=svc._deps.payments if free else payments
        )
        order.dispatch()
        if reopen:
            order.restart()
        if lost:
            pending = order.store.submission_cursor(order.token, 1)
            assert pending is not None
            assert isinstance(pending.outcome, Uncertain)
            order.clock.now = (
                pending.first_sent_at + VERIFIED_IDEMPOTENCY_WINDOW + timedelta(seconds=1)
            )
            with monkeypatch.context() as lookup:

                def incomplete(token: str) -> MetadataLookup:
                    printer.lookups.append(token)
                    return MetadataLookup(authoritative=False)

                lookup.setattr(printer, "find_by_metadata", incomplete)
                order.dispatch()
            unresolved = order.store.submission_cursor(order.token, 1)
            assert unresolved is not None
            assert isinstance(unresolved.outcome, Uncertain)
            assert order.service.status(case).state is CaseState.SUBMITTING
            assert not any(method == "post" for method, *_ in wire.calls)
            assert printer.calls == [(prepared.key, prepared.request)]
            order.clock.now = unresolved.next_at
            order.dispatch()
        order.dispatch()
        if lost and not free:
            pending_payment = order.store.payment_cursor(order.token)
            assert pending_payment is not None
            assert not pending_payment.done
            assert order.service.status(case).payment_state is PaymentState.CAPTURE_PENDING
            assert not any(method == "post" for method, *_ in wire.calls)
            order.clock.now = pending_payment.next_at
            order.dispatch()
            order.dispatch()
        status = order.service.status(case)
        assert status.state is CaseState.IN_TRANSIT
        expected_payment = PaymentState.WRITTEN_OFF if lost else PaymentState.CAPTURED
        assert status.payment_state is (PaymentState.NO_CHARGE if free else expected_payment)
        manifest = order.store.get_approval_manifest(order.token, 1)
        assert manifest is not None
        assert manifest.provider_letter_id == letter
        assert manifest.dispatched_pdf_sha256 == manifest.packet_pdf_sha256 == preview.packet_sha256
        assert manifest.envelope_sha256 == preview.envelope_sha256
        assert order.store.get(order.token, 1) == prepared
        assert order.store.get(order.token, 2) is None
        cursor = order.store.submission_cursor(order.token, 1)
        assert cursor is not None
        assert cursor.outcome == Accepted(letter)
        assert printer.calls == [(prepared.key, prepared.request)]
        assert printer.letters == {prepared.request.submission_token: letter}
        if lost:
            assert printer.lookups == [prepared.request.submission_token] * 2
        assert sum(call[1].endswith("/capture") for call in wire.calls) == int(
            not free and not lost
        )
        if lost:
            assert not any(method == "post" for method, *_ in wire.calls)


@pytest.mark.parametrize("offset", [-1, 0, 1], ids=["before", "at", "after"])
@pytest.mark.parametrize("page_count", [1, 2], ids=["one-page", "two-pages"])
async def test_required_copy_source_cutoff_before_first_mailing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, page_count: int, offset: int
) -> None:
    pages = tuple(image(color=c) for c in [(20, 100, 80), (30, 40, 130)][:page_count])
    age = timedelta(hours=24, microseconds=offset)
    async with ready_case(
        tmp_path, monkeypatch, free_beta=False, required_copy_pages=pages, copy_source_age=age
    ) as order:
        change_route(order.store, SCOPE, 0, order.clock(), address=order.recipient)
        order.approve()
        order.restart()
        prepared = order.store.get(order.token, 1)
        assert prepared is not None
        current = offset < 0
        letter = "ltr_source_cutoff"
        printer = FakeLobClient([LobResponse(200, letter, evidence=LetterEvidence.PRODUCTION)])
        terminal = "succeeded" if current else "canceled"
        payments, wire = stripe(payment_fixture(), payment_fixture(), payment_fixture(terminal))
        order.service._deps = replace(order.service._deps, lob=printer, payments=payments)
        for _ in range(3):
            order.dispatch()
        status = order.service.status(order.case_id)
        actions = [path.rsplit("/", 1)[-1] for method, path, *_ in wire.calls if method == "post"]
        manifest = order.store.get_approval_manifest(order.token, 1)
        assert manifest is not None
        if current:
            assert status.state is CaseState.IN_TRANSIT
            assert status.payment_state is PaymentState.CAPTURED
            assert actions == ["capture"]
            assert printer.calls == [(prepared.key, prepared.request)]
            assert manifest.provider_letter_id == letter
        else:
            assert status.state is CaseState.STOPPED_NO_CHARGE
            assert status.payment_state is PaymentState.RELEASED
            assert status.stop is not None
            assert "stopped before mailing" in status.stop.message.lower()
            assert "review your saved details" in status.stop.message.lower()
            assert actions == ["cancel"]
            assert not printer.calls
            assert manifest.provider_letter_id is None
            assert manifest.dispatched_pdf_sha256 is None
        assert order.store.get(order.token, 2) is None


async def test_stopped_packet_reports_captured_and_refunded_original_charge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record_property: Callable[[str, str], None]
) -> None:
    from httpx2 import ASGITransport, AsyncClient

    from parkingbreaker.api.app import create_app
    from parkingbreaker.payment_fakes import FakePaymentClient
    from test_case_service import ALICE

    async with ready_case(
        tmp_path,
        monkeypatch,
        free_beta=False,
        required_copy_pages=(image(),),
        copy_source_age=timedelta(days=1),
    ) as order:
        change_route(order.store, SCOPE, 0, order.clock(), address=order.recipient)
        order.approve()
        # The bank reports a capture on the existing hold during the local non-mailing stop.
        payments, _ = stripe(payment_fixture(), payment_fixture(), payment_fixture("succeeded"))
        printer = FakeLobClient()
        order.service._deps = replace(order.service._deps, lob=printer, payments=payments)
        for _ in range(3):
            order.dispatch()
        assert order.service.status(order.case_id).payment_state is PaymentState.CAPTURED
        case = order.store.get_case(order.token)
        assert case is not None
        settled, _ = stripe(payment_fixture("succeeded"))
        bank = FakePaymentClient(case.authorization_ref)
        bank.object = settled.retrieve(case.authorization_ref)
        order.service._deps = replace(order.service._deps, payments=bank)
        for expected in [PaymentState.CAPTURED, PaymentState.REFUNDED]:
            if expected is PaymentState.REFUNDED:
                for _ in range(4):
                    cursor = order.store.payment_cursor(order.token)
                    assert cursor is not None
                    order.clock.now = max(cursor.next_at, order.clock())
                    order.dispatch()
            order.restart()
            async with AsyncClient(
                transport=ASGITransport(app=create_app(order.service)),
                base_url="http://stopped.test",
            ) as client:
                response = await client.get(f"/cases/{order.case_id}/status", headers=ALICE)
            assert response.status_code == 200
            public = response.json()
            assert public["payment_state"] == expected.value
            stop = public["stop"]
            assert stop["no_charge"] is False
            text = stop["message"].lower()
            assert "nothing was charged" not in text
            assert "not charged" not in text
            assert (
                "full refund is pending"
                if expected is PaymentState.CAPTURED
                else "full refund was issued"
            ) in text
            record_property(
                expected.value,
                json.dumps(
                    {
                        "message": stop["message"],
                        "reason": stop["reason_key"],
                        "url": stop.get("official_url"),
                        "quote": stop["official_quote"],
                        "paymentState": expected.value,
                        "hard_stop": stop["hard_stop"],
                        "no_charge": stop["no_charge"],
                    }
                ),
            )
            assert not printer.calls
        assert bank.refund_calls == 1
        assert bank.captures == 0
