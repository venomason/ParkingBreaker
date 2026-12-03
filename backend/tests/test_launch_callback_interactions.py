"""Original delivery events must survive route changes, delayed arrival and restart."""

import hashlib
import hmac
import json
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from parkingbreaker.api import schemas as s
from parkingbreaker.case_state import CaseState
from parkingbreaker.lob_fakes import FakeLobClient
from parkingbreaker.lob_submission import LetterEvidence, LobResponse
from parkingbreaker.payment_state import PaymentState
from test_case_service import stripe
from test_effect_dispatch import payment_fixture
from test_route_revocation_dispatch import SCOPE, ReadyCase, change_route, ready_case
from test_route_revocation_dispatch import anyio_backend as anyio_backend
from test_route_revocation_dispatch import (
    resolved_issuer_matches_saved_research as resolved_issuer_matches_saved_research,
)

pytestmark = pytest.mark.anyio


def notify(ready: ReadyCase, event_type: str, occurred: datetime) -> bool:
    body = json.dumps(
        {
            "id": "evt_" + event_type.replace(".", "_"),
            "date_created": occurred.isoformat(),
            "event_type": {"id": event_type},
            "body": {"id": "ltr_original", "tracking_number": "9400123"},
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
