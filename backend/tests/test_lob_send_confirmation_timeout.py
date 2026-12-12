"""72-hour Lob send-confirmation delay: timeout email and hold without refund or remail (12e)."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from mail_samples import make_request, seed_approval, seed_destination
from parkingbreaker import case_state as cs
from parkingbreaker.case_hold_store import HoldReason
from parkingbreaker.email_client import EmailOutcome, FakeEmailClient
from parkingbreaker.lob_send_confirmation_timeout import (
    SUBJECT as TIMEOUT_SUBJECT,
)
from parkingbreaker.lob_send_confirmation_timeout import (
    LobSendConfirmationTimeoutService,
)
from parkingbreaker.lob_submission import Uncertain
from parkingbreaker.submission_records import outcome_json
from parkingbreaker.tracking_email import TrackingEmailService
from parkingbreaker.transaction_store import SqliteTransactionStore
from parkingbreaker.workspace import Workspace
from test_submission_coordinator import NOW
from test_submission_coordinator import letter as submission_letter  # type: ignore[attr-defined]

ACCEPTED = EmailOutcome("accepted", provider_id="0b8f8f9e-2a43-4c1e-9a55-3c1d2f6e7a10")
START = NOW - timedelta(hours=73)


def _submitting_without_confirmation(store: SqliteTransactionStore) -> str:
    store.save_workspace("workspace", Workspace(), NOW)
    store.set_workspace_owner("workspace", "cust-1", NOW)
    intake_json = json.dumps({"contact": {"email": "customer@example.com"}})
    store.record_intake("intake-1", "workspace", intake_json, "{}", NOW)
    case = store.start_case("workspace", "auth", NOW, NOW + timedelta(days=5))
    for event in (
        cs.ResearchComplete(),
        cs.DraftReady(),
        cs.CustomerApproved(),
        cs.SubmitRequested(),
    ):
        case = submission_letter(store, case, event)
    seed_destination(store, case, NOW)
    store.prepare(case.case_token, 1, make_request(), NOW)
    seed_approval(store, case.case_token)
    saved = store.get_case(case.case_token)
    assert saved is not None
    assert saved.letter_state is cs.CaseState.SUBMITTING
    outcome = outcome_json(Uncertain("timeout", letter_id="ltr-unconfirmed"))
    database = store._require_open()
    database.execute(
        "INSERT INTO pb_submission_cursors VALUES (?, 1, ?, 1, ?, 0, 1, NULL, ?, ?)",
        (
            case.case_token,
            START.isoformat(),
            NOW.isoformat(),
            saved.revision,
            outcome,
        ),
    )
    assert (
        sum(
            row.event_name == "SubmitConfirmed" for row in store.transition_history(case.case_token)
        )
        == 0
    )
    return case.case_token


def test_72h_without_confirmation_sends_timeout_email_and_hold(tmp_path: Path) -> None:
    path = tmp_path / "timeout.sqlite"
    email = FakeEmailClient([ACCEPTED])
    clock = lambda: NOW  # noqa: E731

    with SqliteTransactionStore(path) as store:
        token = _submitting_without_confirmation(store)
        service = LobSendConfirmationTimeoutService(store, email, clock=clock)
        with store.submission_ownership():
            assert service.dispatch() == 1
            assert service.dispatch() == 0
        case = store.get_case(token)
        assert case is not None
        assert case.letter_state is cs.CaseState.SUBMITTING
        hold = store.case_hold(token)
        assert hold is not None
        assert hold.held
        assert hold.reason_code is HoldReason.INCIDENT
        history = store.transition_history(token)
        assert not any(row.event_name == "RemailRequested" for row in history)
        assert not any(
            row.event_name in {"RefundRequested", "ReturnedMailRefundRequested"} for row in history
        )
        (message,) = email._messages.values()
        assert message.subject == TIMEOUT_SUBJECT
        assert "not a refund" in message.text
        row = (
            store._require_open()
            .execute(
                "SELECT outcome FROM pb_lob_send_confirmation_timeout_emails WHERE case_token=?",
                (token,),
            )
            .fetchone()
        )
        assert row == ("accepted",)


def test_tracking_dispatch_runs_timeout_before_acceptance_email(tmp_path: Path) -> None:
    path = tmp_path / "tracking-timeout.sqlite"
    email = FakeEmailClient([ACCEPTED])
    clock = lambda: NOW  # noqa: E731

    with SqliteTransactionStore(path) as store:
        _submitting_without_confirmation(store)
        tracking = TrackingEmailService(store, email, clock=clock)
        with store.submission_ownership():
            assert tracking.dispatch() == 1
        keys = list(email._messages)
        assert keys[0].startswith("pb-lob-send-timeout-")
        assert store.due_tracking_emails(NOW) == ()
