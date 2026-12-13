"""Launch two-tier pricing is recorded on authorization."""

from pathlib import Path

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.api.app import create_app
from parkingbreaker.config import build_services, load_settings
from parkingbreaker.prices import (
    ALLOWED_PRICE_CENTS,
    CERTIFIED_CENTS,
    PRICE_ARMS,
    STANDARD_CENTS,
    assigned_price,
    price_arm,
)
from test_config import ALICE, SECRET, held_case

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def test_launch_prices_and_default_assignment() -> None:
    assert {1500, 2500} == ALLOWED_PRICE_CENTS
    assert CERTIFIED_CENTS == 2500
    assert STANDARD_CENTS == 1500
    assert assigned_price("alice") == CERTIFIED_CENTS
    assert assigned_price("bob") == CERTIFIED_CENTS
    assert {price_arm(cents) for cents in ALLOWED_PRICE_CENTS} == set(PRICE_ARMS)
    with pytest.raises(ValueError, match="price-test amount"):
        price_arm(2900)
    with pytest.raises(ValueError, match="customer id"):
        assigned_price(" ")


async def test_prehold_offers_both_launch_tiers(tmp_path: Path) -> None:
    settings = load_settings(
        {
            "PB_PROVIDER_MODE": "fake",
            "PB_WORKER_SECRET": SECRET,
            "PB_DATA_DIR": str(tmp_path),
            # The Standard tier is owner-enabled, not on by default.
            "PB_OFFER_STANDARD_MAIL": "1",
        },
        tmp_path / "no.env",
    )
    services = build_services(settings)
    app = create_app(services, worker_secret=settings.worker_secret)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://fake.test") as c:
        case = await held_case(c)
        offer = (await c.get(f"/cases/{case}/pre-hold", headers=ALICE)).json()
    amounts = sorted(t["amount_cents"] for t in offer["tiers"])
    assert amounts == [STANDARD_CENTS, CERTIFIED_CENTS]


async def test_prehold_is_certified_only_without_the_owner_setting(tmp_path: Path) -> None:
    """The launch default offers Certified only; Standard needs the owner switch."""
    settings = load_settings(
        {"PB_PROVIDER_MODE": "fake", "PB_WORKER_SECRET": SECRET, "PB_DATA_DIR": str(tmp_path)},
        tmp_path / "no.env",
    )
    services = build_services(settings)
    app = create_app(services, worker_secret=settings.worker_secret)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://fake.test") as c:
        case = await held_case(c)
        offer = (await c.get(f"/cases/{case}/pre-hold", headers=ALICE)).json()
    assert [t["amount_cents"] for t in offer["tiers"]] == [CERTIFIED_CENTS]
