"""A signed carrier callback and private owner recovery act on the original order."""

import hashlib
import hmac
import json
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.api import schemas as s
from parkingbreaker.api.app import create_app
from parkingbreaker.api.customer_auth import SESSION_COOKIE, AuthHttp
from parkingbreaker.customer_access import AccessService
from test_access_email import ACCEPTED, ORIGIN, RecordingEmail
from test_access_email import service as email_service
from test_case_required_copies import request_recovery_link
from test_case_service import anyio_backend as anyio_backend
from test_case_service import approve_with_preview
from test_case_service import fake_resolution as fake_resolution
from test_customer_access import credential, issue_link
from test_t21_initial_timing import BOUNDARIES, adopt, timing_case

pytestmark = pytest.mark.anyio


@pytest.mark.parametrize("access", ["expired", "renewed", "unrelated"])
@pytest.mark.parametrize("callback", ["original", "conflicting", "unclaimed", "bad-signature"])
async def test_carrier_callback_across_private_link_recovery(
    tmp_path: Path,
    access: str,
    callback: str,
    record_property: Callable[[str, str], None],
) -> None:
    rule = BOUNDARIES[0]
    current, clock, lob = await timing_case(tmp_path, rule, rule.latest, accepted=True)
    try:
        case = current.case
        approval = approve_with_preview(current.real, case, adopt(current))
        assert current.real.approve(case, approval).state.value == "FROZEN"
        current.real.dispatch(case)
        current.real.dispatch(case)
        prior = current.real.status(case)
        assert prior.state.value == "IN_TRANSIT"
        assert prior.payment_state == "CAPTURED"
        record = current.real._intake(case)
        token = record.case_token
        assert token is not None
        original_order = current.real._store.get_case(token)
        assert original_order is not None
        assert original_order.authorization_ref
        manifest = current.real._store.get_approval_manifest(token, 1)
        assert manifest is not None
        assert manifest.provider_letter_id == "ltr_timing"
        before_mail, before_payment = list(lob.calls), list(current.transport.calls)
        assert len(before_mail) == 1
        assert sum(path.endswith("/capture") for _, path, *_ in before_payment) == 1
        baseline = current.real.tracking(case)

        owner_email = "owner@example.test"
        issue_link(
            current.real._store, credential(35), record.owner, owner_email, issued_at=clock.now
        )
        email_clock = [clock.now]
        outbox = RecordingEmail([ACCEPTED, ACCEPTED])
        notifications = email_service(current.real._store, outbox, email_clock)
        auth = AuthHttp(
            AccessService(current.real._store, clock=lambda: clock.now),
            notifications,
            origin=ORIGIN,
            clock=lambda: clock.now,
        )
        async with AsyncClient(
            transport=ASGITransport(app=create_app(current.real, customer_auth=auth)),
            base_url=ORIGIN,
        ) as browser:
            assert (
                await request_recovery_link(
                    browser, owner_email, record.workspace_token, notifications
                )
                == 1
            )
        expired_link = outbox.sent[-1][0].text.split("#token=", 1)[1].splitlines()[0]
        clock.now += timedelta(minutes=15)
        email_clock[0] = clock.now

        secret = "test-signature-only"
        event_id = "evt_private_link_carrier_update"
        event_type = "letter.delivered"
        tracking_number = "9400123456"
        resource: dict[str, object] = {
            "id": {"conflicting": "ltr_conflicting", "unclaimed": "ltr_unclaimed"}.get(
                callback, "ltr_timing"
            ),
            "tracking_number": tracking_number,
        }
        if callback != "unclaimed":
            resource["metadata"] = {"submission_token": before_mail[0][1].submission_token}
        payload = json.dumps(
            {
                "id": event_id,
                "event_type": {"id": event_type},
                "date_created": clock.now.isoformat(),
                "body": resource,
            }
        ).encode()
        stamp = str(int(clock.now.timestamp()))
        key = b"wrong-verification-key" if callback == "bad-signature" else secret.encode()
        signature = hmac.new(key, stamp.encode() + b"." + payload, hashlib.sha256).hexdigest()
        signed = {"lob-signature": signature, "lob-signature-timestamp": stamp}
        current.real._deps = replace(current.real._deps, lob_webhook_secret=secret)
        callback_statuses = []
        for duplicate in (False, True):
            current.reopen()
            async with AsyncClient(
                transport=ASGITransport(app=create_app(current.real)),
                base_url=ORIGIN,
            ) as carrier:
                event = await carrier.post("/webhooks/lob", headers=signed, content=payload)
            bad_signature = callback == "bad-signature"
            assert event.status_code == (400 if bad_signature else 200), event.text
            assert event.json() == (
                {"detail": "invalid_signature"}
                if bad_signature
                else {"received": True, "duplicate": duplicate}
            )
            callback_statuses.append(event.status_code)

        current.reopen()
        current.real.dispatch(case)
        store = current.real._store
        notifications = email_service(store, outbox, email_clock)
        auth = AuthHttp(
            AccessService(store, clock=lambda: clock.now),
            notifications,
            origin=ORIGIN,
            clock=lambda: clock.now,
        )
        origin = {"Origin": ORIGIN}
        async with AsyncClient(
            transport=ASGITransport(app=create_app(current.real, customer_auth=auth)),
            base_url=ORIGIN,
        ) as browser:
            expired = await browser.post(
                "/auth/confirm", headers=origin, json={"token": expired_link}
            )
            assert expired.status_code == 401
            assert SESSION_COOKIE not in browser.cookies
            if access == "renewed":
                assert (
                    await request_recovery_link(
                        browser, owner_email, record.workspace_token, notifications
                    )
                    == 1
                )
                renewed = outbox.sent[-1][0].text.split("#token=", 1)[1].splitlines()[0]
                assert renewed != expired_link
                assert (
                    await browser.post("/auth/confirm", headers=origin, json={"token": renewed})
                ).status_code == 200
                appeal = await browser.get("/auth/appeal")
                assert appeal.status_code == 200
                saved = s.WorkspaceView.model_validate_json(appeal.content)
                assert (saved.workspace_id, saved.case_id) == (record.workspace_token, case)
            elif access == "unrelated":
                other = credential(36)
                issue_link(store, other, "unrelated", "other@example.test", issued_at=clock.now)
                assert (
                    await browser.post("/auth/confirm", headers=origin, json={"token": other})
                ).status_code == 200
                assert (await browser.get("/auth/appeal")).json() is None

            status = await browser.get(f"/cases/{case}/status")
            tracking = await browser.get(f"/cases/{case}/tracking")
            http = {"renewed": 200, "expired": 401, "unrelated": 404}[access]
            assert tracking.status_code == status.status_code == http
            if access == "renewed":
                visible = s.Tracking.model_validate_json(tracking.content)
                assert visible == current.real.tracking(case)
                assert s.CaseStatus.model_validate_json(status.content).payment_state == "CAPTURED"
            else:
                assert set(tracking.json()) == {"detail"}
                assert set(status.json()) == {"detail"}

        observed = current.real.tracking(case)
        matches = callback == "original"
        events = [event for event in observed.events if event.event == event_type]
        assert len(events) == int(matches)
        assert observed.tracking_number == (
            tracking_number if matches else baseline.tracking_number
        )
        assert observed.state.value == "IN_TRANSIT"
        if events:
            assert "not stored delivery proof" in events[0].description
        assert current.real.status(case).payment_state == "CAPTURED"
        matched = (
            store._require_open()
            .execute(
                "SELECT case_token FROM pb_webhooks WHERE provider=? AND event_id=?",
                ("lob", event_id),
            )
            .fetchone()
        )
        assert matched == ((token,) if matches else None)
        backlog = store.backlog_row("lob", event_id)
        assert (backlog is not None) == (callback == "unclaimed")
        unmatched = (
            store._require_open()
            .execute(
                "SELECT reason FROM pb_webhook_unmatched WHERE provider=? AND event_id=?",
                ("lob", event_id),
            )
            .fetchone()
        )
        assert unmatched == (("CONFLICTING_LETTER",) if callback == "conflicting" else None)
        assert store.get_approval_manifest(token, 1) == manifest
        assert store.get(token, 2) is None
        recovered_order = store.get_case(token)
        assert recovered_order is not None
        assert recovered_order.authorization_ref == original_order.authorization_ref
        assert lob.calls == before_mail
        assert current.transport.calls == before_payment
        record_property(
            "observed",
            json.dumps(
                {
                    "callback_http": callback_statuses,
                    "status_http": status.status_code,
                    "tracking_http": tracking.status_code,
                    "original_event_count": len(events),
                    "owner_sees_carrier_event": matches and access == "renewed",
                    "unclaimed_event_parked": backlog is not None,
                    "conflicting_event_archived": unmatched is not None,
                    "original_authorization_preserved": True,
                    "mail_creates": len(lob.calls),
                    "payment_operations_after_callback": len(current.transport.calls)
                    - len(before_payment),
                },
                sort_keys=True,
            ),
        )
    finally:
        current.real._store.close()
