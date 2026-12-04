"""Original delivery events must survive route changes, delayed arrival and restart."""

import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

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
from parkingbreaker.payment_state import PaymentEffect, PaymentState
from test_case_service import stripe
from test_effect_dispatch import payment_fixture
from test_route_revocation_dispatch import SCOPE, ReadyCase, change_route, ready_case
from test_route_revocation_dispatch import anyio_backend as anyio_backend
from test_route_revocation_dispatch import (
    resolved_issuer_matches_saved_research as resolved_issuer_matches_saved_research,
)
from test_ticket_replay_boundaries import LostAcceptance

pytestmark = pytest.mark.anyio


def notify(
    ready: ReadyCase, event_type: str, occurred: datetime, *, submission_token: str | None = None
) -> bool:
    resource: dict[str, object] = {"id": "ltr_original", "tracking_number": "9400123"}
    if submission_token is not None:
        resource["metadata"] = {"submission_token": submission_token}
    body = json.dumps(
        {
            "id": "evt_" + event_type.replace(".", "_"),
            "date_created": occurred.isoformat(),
            "event_type": {"id": event_type},
            "body": resource,
        }
    ).encode()
    stamp = str(int(ready.clock().timestamp()))
    signature = hmac.new(b"local-only", stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return ready.service.webhook(
        "lob", body, {"lob-signature": signature, "lob-signature-timestamp": stamp}
    )


@pytest.mark.parametrize("edited", [False, True], ids=["original-text", "edited-text"])
@pytest.mark.parametrize("free", [True, False], ids=["no-charge", "paid"])
@pytest.mark.parametrize("route", ["original", "changed-address", "revoked"])
@pytest.mark.parametrize("late_arrival", [False, True], ids=["ordered", "newest-first"])
async def test_original_delivery_survives_changed_filing_rules(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    free: bool,
    route: str,
    late_arrival: bool,
    edited: bool,
) -> None:
    async with ready_case(tmp_path, monkeypatch, free_beta=free) as ready:
        start = ready.clock()
        change_route(ready.store, SCOPE, 0, start, address=ready.recipient)
        draft = ready.service.draft(ready.case_id)
        if edited:
            changed = ready.service.edit(
                ready.case_id,
                s.EditDraft(
                    text=draft.text + "\nI confirmed the meter display.",
                    expected_sha256=draft.text_sha256,
                ),
            )
            assert changed.text_sha256 != draft.text_sha256
        ready.approve()
        manifest = ready.store.get_approval_manifest(ready.token, 1)
        assert manifest is not None
        lob = FakeLobClient([LobResponse(200, "ltr_original", evidence=LetterEvidence.PRODUCTION)])
        payments, transport = stripe(
            payment_fixture(), payment_fixture(), payment_fixture("succeeded")
        )
        object.__setattr__(ready.service._deps, "lob", lob)
        object.__setattr__(ready.service._deps, "lob_webhook_secret", "local-only")
        if not free:
            object.__setattr__(ready.service._deps, "payments", payments)
        for _ in range(3):
            ready.dispatch()
        if route == "revoked":
            change_route(ready.store, SCOPE, 1, start, status="revoked")
        elif route == "changed-address":
            change_route(
                ready.store,
                SCOPE,
                1,
                start,
                address=replace(ready.recipient, line1="987 Separate Example Avenue"),
            )
        ready.clock.now = start + timedelta(minutes=15)
        events = [("letter.in_transit", start), ("letter.delivered", start + timedelta(minutes=5))]
        if late_arrival:
            events.reverse()
        assert notify(ready, *events[0])
        ready.restart()
        assert notify(ready, *events[1])
        assert not notify(ready, *events[0])
        assert not notify(ready, *events[1])
        ready.dispatch()
        status = ready.service.status(ready.case_id)
        bound = ready.store.get_approval_manifest(ready.token, 1)
        assert bound is not None
        assert bound.provider_letter_id == "ltr_original"
        assert bound.dispatched_pdf_sha256 == manifest.packet_pdf_sha256
        assert bound.envelope_sha256 == manifest.envelope_sha256
        # Postal scans appear once in tracking. Only stored proof can advance the case to DELIVERED.
        assert status.state is CaseState.IN_TRANSIT
        tracking = ready.service.tracking(ready.case_id)
        assert tracking.tracking_number == "9400123"
        assert [event.event for event in tracking.events].count("letter.delivered") == 1
        assert [event.event for event in tracking.events].count("letter.in_transit") == 1
        assert any(
            "not stored delivery proof" in event.description
            for event in tracking.events
            if event.event == "letter.delivered"
        )
        assert status.payment_state is (PaymentState.NO_CHARGE if free else PaymentState.CAPTURED)
        assert len(lob.calls) == 1
        assert sum(x[1].endswith("/capture") for x in transport.calls) == int(not free)


@pytest.mark.parametrize(
    "payment_timeout", [False, True], ids=["canceled", "timeout-then-canceled"]
)
async def test_expired_paid_order_recovers_original_mail_from_late_scan(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    payment_timeout: bool,
    record_property: Callable[[str, str], None],
) -> None:
    async with ready_case(tmp_path, monkeypatch, free_beta=False) as ready:
        start = ready.clock()
        change_route(ready.store, SCOPE, 0, start, address=ready.recipient)
        ready.approve()
        case = ready.store.get_case(ready.token)
        prepared = ready.store.get(ready.token, 1)
        manifest = ready.store.get_approval_manifest(ready.token, 1)
        assert case is not None
        assert prepared is not None
        assert manifest is not None
        lob = LostAcceptance([LobResponse(201, "ltr_original", evidence=LetterEvidence.PRODUCTION)])
        payment_readback = (
            [TimeoutError("synthetic Stripe readback timeout")] if payment_timeout else []
        )
        payments, transport = stripe(
            payment_fixture(), *payment_readback, payment_fixture("canceled")
        )
        object.__setattr__(ready.service._deps, "lob", lob)
        object.__setattr__(ready.service._deps, "lob_webhook_secret", "local-only")
        object.__setattr__(ready.service._deps, "payments", payments)
        ready.dispatch()
        initial = ready.store.submission_cursor(ready.token, 1)
        assert initial is not None
        assert isinstance(initial.outcome, Uncertain)
        assert lob.letters == {prepared.request.submission_token: "ltr_original"}

        change_route(ready.store, SCOPE, 1, start, status="revoked")
        ready.clock.now = max(
            initial.first_sent_at + VERIFIED_IDEMPOTENCY_WINDOW,
            case.authorization_expires_at,
        ) + timedelta(seconds=1)
        ready.restart()

        def incomplete_lookup(token: str) -> MetadataLookup:
            lob.lookups.append(token)
            return MetadataLookup(authoritative=False)

        monkeypatch.setattr(lob, "find_by_metadata", incomplete_lookup)
        ready.dispatch()
        uncertain = ready.store.submission_cursor(ready.token, 1)
        assert uncertain is not None
        assert uncertain.lookup_only
        assert isinstance(uncertain.outcome, Uncertain)
        assert ready.service.status(ready.case_id).state is CaseState.SUBMITTING
        assert ready.service.status(ready.case_id).payment_state is PaymentState.AUTHORIZED

        event = ("letter.in_transit", initial.first_sent_at + timedelta(minutes=1))
        assert notify(ready, *event, submission_token=prepared.request.submission_token)
        assert not notify(ready, *event, submission_token=prepared.request.submission_token)
        ready.dispatch()
        if payment_timeout:
            uncertain_payment = ready.store.payment_cursor(ready.token)
            assert uncertain_payment is not None
            assert uncertain_payment.outcome.status == "uncertain"
            assert not uncertain_payment.done
            assert ready.service.status(ready.case_id).payment_state is PaymentState.CAPTURE_PENDING
            ready.clock.now = max(ready.clock() + timedelta(seconds=1), uncertain_payment.next_at)
            ready.restart()
            ready.dispatch()

        ready.restart()
        assert not notify(ready, *event, submission_token=prepared.request.submission_token)
        ready.dispatch()
        status = ready.service.status(ready.case_id)
        tracking = ready.service.tracking(ready.case_id)
        final = ready.store.get_approval_manifest(ready.token, 1)
        settled = ready.store.submission_cursor(ready.token, 1)
        money = ready.store.payment_cursor(ready.token)
        assert status.state is CaseState.IN_TRANSIT
        assert status.original_mailing_evidence == "usps_scan"
        assert tracking.tracking_number == "9400123"
        assert sum(row.event == event[0] for row in tracking.events) == 1
        assert status.payment_state is PaymentState.WRITTEN_OFF
        assert money is not None
        assert money.done
        assert money.outcome.status == "canceled"
        assert money.authorization_ref == case.authorization_ref
        assert (
            sum(
                row.effect is PaymentEffect.CAPTURE_PAYMENT
                for row in ready.store.effects(ready.token)
            )
            == 1
        )
        assert settled is not None
        assert isinstance(settled.outcome, Accepted)
        assert settled.outcome.letter_id == "ltr_original"
        assert final is not None
        assert final.provider_letter_id == "ltr_original"
        assert final.dispatched_pdf_sha256 == manifest.packet_pdf_sha256
        assert final.envelope_sha256 == manifest.envelope_sha256
        assert lob.calls == [(prepared.key, prepared.request)]
        assert lob.lookups == [prepared.request.submission_token]
        assert not lob.cancels
        assert ready.store.get(ready.token, 2) is None
        assert len(transport.calls) == 2 + int(payment_timeout)
        assert all(
            call[:2] == ("get", f"/v1/payment_intents/{case.authorization_ref}")
            for call in transport.calls
        )
        record_property(
            "observed",
            json.dumps(
                {
                    "unavailable_payment_readback": payment_timeout,
                    "mail": status.state.value,
                    "payment": status.payment_state.value,
                    "mailing_evidence": status.original_mailing_evidence,
                    "postal_scan_rows": sum(row.event == event[0] for row in tracking.events),
                    "mail_creates": len(lob.calls),
                    "payment_reads": len(transport.calls),
                    "payment_writes": sum(call[0] == "post" for call in transport.calls),
                }
            ),
        )
