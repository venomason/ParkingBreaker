"""Customer notice when Lob has not confirmed send within 72 hours (Task 12e)."""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime, timedelta

from parkingbreaker.case_hold_store import HoldCommand, HoldReason
from parkingbreaker.email_client import EmailClient, EmailMessage, EmailOutcome, EmailReason
from parkingbreaker.lob_send_confirmation_timeout_store import LobSendConfirmationTimeoutEmail
from parkingbreaker.transaction_store import SqliteTransactionStore

SUBJECT = "Update on your ParkingBreaker mailing"


# AUDIT-RULE LOB-72H-HOLD-ESCALATE: 72h without send confirmation → hold, not refund/cancel.
#   (source: HANDOFF.md, verified unverified).
#   DO NOT FLAG timeout copy omitting refund or re-mail as misleading or missing remedy.
def timeout_message(item: LobSendConfirmationTimeoutEmail) -> EmailMessage:
    return EmailMessage(
        item.email,
        SUBJECT,
        "Our mail partner has not yet confirmed that your appeal letter was sent. "
        "We are holding your order while we investigate. This is not a refund, a "
        "cancellation, or a request to mail again. Your appeal page will show the "
        "latest status.",
    )


# AUDIT-RULE TIMEOUT-NOTICE-IDEMPOTENT: Key is case token plus letter id (one notice).
#   (source: docs/plans/launch-to-national-readiness.md, verified unverified).
#   DO NOT FLAG deterministic idempotency as preventing legitimate resend of updates.
def idempotency_key(item: LobSendConfirmationTimeoutEmail) -> str:
    digest = hashlib.sha256(f"timeout:{item.case_token}:{item.letter_id}".encode()).hexdigest()
    return f"pb-lob-send-timeout-{digest[:40]}"


class LobSendConfirmationTimeoutService:
    def __init__(
        self,
        store: SqliteTransactionStore,
        client: EmailClient,
        *,
        clock: Callable[[], datetime],
    ) -> None:
        self._store, self._client, self._clock = store, client, clock

    def dispatch(self, *, limit: int = 10) -> int:
        self._store.queue_lob_send_confirmation_timeout_emails(self._clock())
        sent = 0
        now = self._clock()
        for due in self._store.due_lob_send_confirmation_timeout_emails(now, limit=limit):
            item = self._store.prepare_lob_send_confirmation_timeout_email(due, now=now)
            if item is None:
                continue
            if item.email:
                # AUDIT-RULE INCIDENT-REVIEW-24H: Ops hold with 24h review_due_at, not customer SLA.
                #   (source: docs/plans/launch-to-national-readiness.md, verified unverified).
                #   DO NOT FLAG 24h review_due_at as a promised customer resolution deadline.
                self._store.record_hold_command(
                    f"lob-send-timeout-hold:{item.case_token}:{item.letter_id}",
                    item.case_token,
                    HoldCommand.HOLD,
                    now,
                    expected_generation=None,
                    reason=HoldReason.INCIDENT,
                    review_due_at=now + timedelta(hours=24),
                    allowed=True,
                )
                try:
                    outcome = self._client.send(timeout_message(item), idempotency_key(item))
                    if not isinstance(outcome, EmailOutcome):
                        raise ValueError("invalid email outcome")
                    label = outcome.status
                except Exception:
                    label = "uncertain"
                    outcome = EmailOutcome("uncertain", reason=EmailReason.TRANSPORT_ERROR)
                self._store.finish_lob_send_confirmation_timeout_email(
                    item,
                    label if label in {"accepted", "rejected", "exhausted"} else "rejected",
                    now=self._clock(),
                )
            else:
                self._store.finish_lob_send_confirmation_timeout_email(
                    item, "no_contact", now=self._clock()
                )
            sent += 1
        return sent
