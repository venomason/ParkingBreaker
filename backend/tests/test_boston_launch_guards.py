"""Boston launch guards: tow/impound fail-closed stop and Standard-tier gating.

Both are pre-live launch blockers for the Boston-only paid open:
  * a towed/impounded Boston ticket must not be quoted the ordinary mail-in appeal;
  * the Standard ($15) tier must stay off until its capture copy matches the terms.
"""

from __future__ import annotations

import copy
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.api.app import create_app
from parkingbreaker.launch_cities import ticket_mentions_tow_or_impound
from parkingbreaker.payment_fakes import FakePaymentClient
from parkingbreaker.service_policy import IntakeStop
from test_case_service import ALICE, INTAKE, NOW, service, submit
from test_case_service import fake_resolution as fake_resolution
from test_stripe_payment import REF


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


# --- marker detection ------------------------------------------------------------


@pytest.mark.parametrize(
    "description",
    [
        "Vehicle towed for expired meter",
        "Towed vehicle - parking violation",
        "Booted for outstanding citations",
        "Impoundment notice",
        "Storage fee for towed vehicle",
        "Vehicle held pending release",
    ],
)
def test_tow_markers_are_detected(description: str) -> None:
    assert ticket_mentions_tow_or_impound(description)


@pytest.mark.parametrize(
    "description",
    [
        "Meter expired",
        "Parking violation - no permit",
        "Tow away zone violation",
        "Snow removal tow ban",
        "Loading zone violation",
    ],
)
def test_ordinary_tickets_do_not_trip_the_tow_guard(description: str) -> None:
    """Ordinary wording must not be refused; the guard is deliberately narrow."""
    assert not ticket_mentions_tow_or_impound(description)


def test_marker_matching_is_whole_word_only() -> None:
    assert not ticket_mentions_tow_or_impound("Tower parking violation")
    assert not ticket_mentions_tow_or_impound("Bootstrapped permit fee")


# --- the Boston pre-hold fail-closed stop ---------------------------------------


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("violation_description", "violation_code"),
    [
        ("Vehicle towed for expired meter", "SYN-METER"),
        ("Impoundment notice", "SYN-TOW"),
        ("Booted for outstanding citations", "SYN-METER"),
    ],
)
async def test_towed_ticket_stops_before_research_and_card(
    tmp_path: Path,
    fake_resolution: list[str],
    violation_description: str,
    violation_code: str,
) -> None:
    """A tow/impound ticket fails closed before any research, hold or capture."""
    payments = FakePaymentClient(REF)
    real = service(tmp_path / "towed.sqlite", payments)
    body = copy.deepcopy(INTAKE)
    body["ticket"]["violation_description"] = violation_description
    body["ticket"]["violation_code"] = violation_code
    body["ticket"]["issue_date"] = (NOW.date() - timedelta(days=2)).isoformat()
    async with AsyncClient(
        transport=ASGITransport(app=create_app(real)), base_url="http://offline.test"
    ) as api:
        _, receipt = await submit(api, body)
        case_id = receipt["case_id"]
        prehold = (await api.get(f"/cases/{case_id}/pre-hold", headers=ALICE)).json()
        assert receipt["state"] == "STOPPED_NO_CHARGE"
        assert prehold["kind"] == "stop"
        assert prehold["reason_key"].endswith("towed_or_impounded")
        assert prehold["no_charge"] is True
        assert "Nothing was charged." in prehold["message"]
        assert "towed, booted or impounded-vehicle ticket" in prehold["message"]
        assert "official instructions" in prehold["message"]
        # No issuer research, no card operation.
        assert fake_resolution == []
        assert payments.calls == []
        record = real._store.get_intake(case_id)
        assert record is not None
        assert record.case_token is None
        assert real._store.get_research(case_id) is None
        # The tier and authorization endpoints refuse the stopped case.
        for path, payload in [
            ("tier", {"tier": "CERTIFIED"}),
            ("authorization", {"terms_accepted": True, "payment_method_id": "pm_card_visa"}),
        ]:
            response = await (api.put if path == "tier" else api.post)(
                f"/cases/{case_id}/{path}", headers=ALICE, json=payload
            )
            assert response.status_code == 409


@pytest.mark.anyio
async def test_ordinary_ticket_still_reaches_the_offer(
    tmp_path: Path, fake_resolution: list[str]
) -> None:
    """The tow guard must not stop an ordinary ticket."""
    payments = FakePaymentClient(REF)
    real = service(tmp_path / "ordinary.sqlite", payments)
    body = copy.deepcopy(INTAKE)
    body["ticket"]["violation_description"] = "Meter expired"
    body["ticket"]["issue_date"] = (NOW.date() - timedelta(days=2)).isoformat()
    async with AsyncClient(
        transport=ASGITransport(app=create_app(real)), base_url="http://offline.test"
    ) as api:
        _, receipt = await submit(api, body)
        prehold = (await api.get(f"/cases/{receipt['case_id']}/pre-hold", headers=ALICE)).json()
    assert prehold["kind"] == "offer"
    assert prehold["tiers"][0]["amount_cents"] == 2500


def test_intake_stop_enum_carries_the_tow_reason() -> None:
    assert IntakeStop.TOWED_OR_IMPOUNDED.value == "towed_or_impounded"


# --- Standard tier gating --------------------------------------------------------


@pytest.mark.anyio
async def test_standard_tier_is_off_unless_owner_enables_it(
    tmp_path: Path, fake_resolution: list[str]
) -> None:
    """PB_OFFER_STANDARD_MAIL absent means a Certified-only offer."""
    from parkingbreaker.config import standard_offered_from_settings

    assert standard_offered_from_settings({}) is False
    assert standard_offered_from_settings({"PB_OFFER_STANDARD_MAIL": "0"}) is False
    assert standard_offered_from_settings({"PB_OFFER_STANDARD_MAIL": "1"}) is True

    payments = FakePaymentClient(REF)
    real = service(tmp_path / "certified-only.sqlite", payments, standard_offered=False)
    body = copy.deepcopy(INTAKE)
    body["ticket"]["issue_date"] = (NOW.date() - timedelta(days=2)).isoformat()
    async with AsyncClient(
        transport=ASGITransport(app=create_app(real)), base_url="http://offline.test"
    ) as api:
        _, receipt = await submit(api, body)
        prehold = (await api.get(f"/cases/{receipt['case_id']}/pre-hold", headers=ALICE)).json()
    assert [tier["tier"] for tier in prehold["tiers"]] == ["CERTIFIED"]
    assert prehold["tiers"][0]["amount_cents"] == 2500


@pytest.mark.anyio
async def test_standard_tier_appears_when_owner_enables_it(
    tmp_path: Path, fake_resolution: list[str]
) -> None:
    payments = FakePaymentClient(REF)
    real = service(tmp_path / "two-tier.sqlite", payments, standard_offered=True)
    body = copy.deepcopy(INTAKE)
    body["ticket"]["issue_date"] = (NOW.date() - timedelta(days=2)).isoformat()
    async with AsyncClient(
        transport=ASGITransport(app=create_app(real)), base_url="http://offline.test"
    ) as api:
        _, receipt = await submit(api, body)
        prehold = (await api.get(f"/cases/{receipt['case_id']}/pre-hold", headers=ALICE)).json()
    tiers = {tier["tier"]: tier["amount_cents"] for tier in prehold["tiers"]}
    assert tiers == {"CERTIFIED": 2500, "STANDARD": 1500}


def _unused(_: Any) -> None:  # pragma: no cover - typing helper
    return None
