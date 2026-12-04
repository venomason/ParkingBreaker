"""Run the closure against real SQLite with simulated standing containers."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
from typing import cast

import close_paid_admission as closer
import pytest
from parkingbreaker.api.service import ServiceConflict
from parkingbreaker.payment_records import PaymentOutcome
from test_case_service import fake_resolution  # noqa: F401 - register the autouse fixture
from test_t14_authorization_recovery import BODY, RecoveryCase, recovery

CANDIDATE = "00913b093791b2e5ff48c402b4dd923e583681cb"
CONTAINER = "cf9e5784ea1e"
HOST = "synthetic-standing"


class StandingApi:
    def __init__(self, case: RecoveryCase) -> None:
        self.case = case
        self.data_path = str(case.path.parent)
        self.container = CONTAINER
        self.revision = CANDIDATE
        self.cap = "1"
        self.lose_response = False
        self.refuse_write = False
        self.writes = 0
        self.calls: list[tuple[str, ...]] = []

    @property
    def scope(self) -> closer.Scope:
        return {
            "host": HOST,
            "candidate": CANDIDATE,
            "data_path": self.data_path,
            "intake_sha256": hashlib.sha256(self.case.case_id.encode()).hexdigest(),
            "activation_sha256": "e" * 64,
        }

    def __call__(self, *args: str) -> bytes:
        self.calls.append(args)
        if args[0] == "ps":
            return self.container.encode()
        assert args[-1] == CONTAINER or args[1] == CONTAINER
        if args[0] == "inspect":
            return json.dumps(
                [
                    {
                        "Type": "bind",
                        "Source": self.data_path,
                        "Destination": "/data",
                        "RW": True,
                    }
                ]
            ).encode()
        assert args[:3] == ("exec", CONTAINER, "python")
        if args[3:5] == ("-I", "-c"):
            subprocess.run(
                [sys.executable, *args[3:]],
                env={
                    "PB_BUILD_COMMIT": self.revision,
                    "PB_PROVIDER_MODE": "live",
                    "PB_ALLOW_LIVE": "1",
                    "PB_DATA_DIR": "/data",
                    "PB_PAID_COHORT_CAP": self.cap,
                    "PB_PAID_INTAKE_ID": self.case.case_id,
                },
                capture_output=True,
                check=True,
                timeout=10,
            )
            return b""
        assert args[3:7] == (
            "-m",
            "parkingbreaker.service_phase_cli",
            "--database",
            closer.DATABASE,
        )
        write = args[7] == "set"
        if write:
            self.writes += 1
            if self.refuse_write:
                raise subprocess.CalledProcessError(1, args)
        output = subprocess.run(
            [sys.executable, *args[3:6], str(self.case.path), *args[7:]],
            env=os.environ,
            capture_output=True,
            check=True,
            timeout=10,
        )
        if write and self.lose_response:
            raise subprocess.TimeoutExpired(args, 20)
        reply = json.loads(output.stdout)
        reply["database"] = closer.DATABASE
        return json.dumps(reply).encode()


@pytest.fixture
def standing(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> StandingApi:
    api = StandingApi(cast(RecoveryCase, request.getfixturevalue(recovery.__name__)))
    monkeypatch.setattr(closer, "_docker", api)
    monkeypatch.setattr(socket, "gethostname", lambda: HOST)
    return api


@pytest.mark.parametrize(
    "existing_hold", [False, True], ids=["new-order", "existing-uncertain-hold"]
)
def test_durable_closure_stops_new_card_work_and_keeps_original_recovery(
    standing: StandingApi,
    existing_hold: bool,
) -> None:
    service = standing.case.real
    payments = standing.case.payments
    order = standing.case.case_id
    if existing_hold:
        payments.next_response = PaymentOutcome(
            "uncertain", payments.object.authorization_ref
        )
        with pytest.raises(ServiceConflict, match="card_not_authorized"):
            service.authorize(order, BODY)
        assert standing.case.attempt.state == "uncertain"
        standing.lose_response = True
    prior = len(payments.calls)

    assert closer.close(standing.scope) == 1
    assert closer.close(standing.scope) == 1
    assert standing.writes == 1
    override = service._store.runtime_service_phase_status()
    assert override.revision == 1 and override.command_id == "r07-close-" + "e" * 64
    assert (
        override.stored_override is not None
        and override.stored_override.value == closer.PAUSED
    )
    if existing_hold:
        recovered = service.authorize(order, BODY)
        assert recovered.payment_intent_id == payments.object.authorization_ref
        assert payments.calls[-1][0] == "retrieve"
        assert len(payments.calls) == prior + 1
        standing.case.assert_one_case(recovered)
        assert len(payments.authorizations) == 1
    else:
        with pytest.raises(ServiceConflict, match="paid_orders_paused"):
            service.authorize(order, BODY)
        assert len(payments.calls) == prior == 0
        standing.case.assert_no_case()
    assert payments.captures == payments.releases == 0


@pytest.mark.parametrize(
    "mismatch", ["host", "mount", "multiple-api", "release", "intake", "cap"]
)
def test_target_mismatch_prevents_phase_write(
    standing: StandingApi, mismatch: str
) -> None:
    scope = standing.scope
    if mismatch == "host":
        scope["host"] = "other-host"
    elif mismatch == "mount":
        scope["data_path"] += "-other"
    elif mismatch == "multiple-api":
        standing.container = f"{CONTAINER}\n14b062497bfc"
    elif mismatch == "release":
        standing.revision = "a" * 40
    elif mismatch == "intake":
        scope["intake_sha256"] = "a" * 64
    else:
        standing.cap = "2"
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        closer.close(scope)
    assert standing.writes == 0
    assert standing.case.real._store.runtime_service_phase_status().revision is None


def test_refused_write_cannot_report_closure_and_can_retry(
    standing: StandingApi,
) -> None:
    standing.refuse_write = True
    with pytest.raises(ValueError, match="closure could not be verified"):
        closer.close(standing.scope)
    assert standing.case.real._store.runtime_service_phase_status().revision is None
    standing.refuse_write = False
    assert closer.close(standing.scope) == 1
    assert standing.writes == 2
