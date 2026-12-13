"""Sprint 5 launch-readiness checklist (Boston/Chicago, pricing, qual-only Saugus)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from parkingbreaker.address_policy import AddressProvenance
from parkingbreaker.agencies import MailingAddress
from parkingbreaker.launch_cities import (
    BOSTON_LAUNCH_HOSTS,
    BOSTON_PAID_LAUNCH_HOSTS,
    CHICAGO_OCR_FLOOR,
    CHICAGO_PAYMENT_LOCKBOX_NUMBERS,
    SAUGUS_QUALIFICATION_HOSTS,
    chicago_appeal_address_eligible,
    chicago_blocks_system_destination,
    chicago_payment_lockbox_address,
    is_saugus_qualification_agency,
)
from parkingbreaker.lob_send_confirmation_timeout import LobSendConfirmationTimeoutService
from parkingbreaker.policy_record import (
    RECORDED_POLICY_FINGERPRINT,
    current_policy,
    policy_fingerprint,
)
from parkingbreaker.prices import CERTIFIED_CENTS, STANDARD_CENTS
from parkingbreaker.service_policy import (
    LAUNCH_ALLOWLIST,
    LAUNCH_STANDARD_OFFERED,
    on_launch_allowlist,
)
from samples import SAN_FRANCISCO

REPO = Path(__file__).resolve().parents[2]

BOSTON_HOST = "boston.gov"
CHICAGO_HOST = "chicago.gov"
SAUGUS_HOST = "saugus-ma.gov"


def test_launch_pricing_and_recorded_policy() -> None:
    assert (STANDARD_CENTS, CERTIFIED_CENTS) == (1500, 2500)
    policy = current_policy()
    assert policy.prices_cents == (1500, 2500)
    assert policy.certified_only is False
    assert policy_fingerprint(policy) == RECORDED_POLICY_FINGERPRINT


def test_launch_allowlist_and_saugus_qual_only() -> None:
    assert LAUNCH_STANDARD_OFFERED is True
    # Boston is the only verified paid launch city. There is no two-city set:
    # Chicago's appeal address is unverified, so it must never be combined into
    # something that could be handed to an allowlist.
    assert BOSTON_PAID_LAUNCH_HOSTS == BOSTON_LAUNCH_HOSTS
    assert CHICAGO_HOST not in BOSTON_PAID_LAUNCH_HOSTS
    assert BOSTON_HOST in LAUNCH_ALLOWLIST
    # Chicago is not a verified paid launch city: paused city entry, unverified
    # appeal address. It must never reach an allowlist that could serve it.
    assert CHICAGO_HOST not in LAUNCH_ALLOWLIST
    saugus = replace(
        SAN_FRANCISCO,
        id="MA:saugus-ma.gov",
        official_domains=(SAUGUS_HOST,),
    )
    assert on_launch_allowlist(saugus, LAUNCH_ALLOWLIST) is False
    assert SAUGUS_HOST in SAUGUS_QUALIFICATION_HOSTS
    assert is_saugus_qualification_agency(saugus)


def test_chicago_lockbox_and_ocr_floor() -> None:
    assert CHICAGO_OCR_FLOOR == 0.90
    lockbox = MailingAddress(
        "Payment Center", None, "P.O. Box 6289", None, "Chicago", "IL", "60680"
    )
    assert chicago_payment_lockbox_address(lockbox)
    assert set(CHICAGO_PAYMENT_LOCKBOX_NUMBERS) == {"6289", "88298"}
    assert (
        chicago_appeal_address_eligible(
            ocr_confidence=0.89, provenance=AddressProvenance.SYSTEM_VERIFIED
        )
        is False
    )
    assert chicago_appeal_address_eligible(
        ocr_confidence=0.90, provenance=AddressProvenance.SYSTEM_VERIFIED
    )
    assert chicago_appeal_address_eligible(
        ocr_confidence=None, provenance=AddressProvenance.CUSTOMER_DIRECTED_UNVERIFIED
    )
    chicago = replace(SAN_FRANCISCO, official_domains=(CHICAGO_HOST,))
    assert chicago_blocks_system_destination(
        chicago,
        ocr_confidence=None,
        provenance=AddressProvenance.SYSTEM_VERIFIED,
    )
    assert not chicago_blocks_system_destination(
        chicago,
        ocr_confidence=0.90,
        provenance=AddressProvenance.SYSTEM_VERIFIED,
    )
    assert not chicago_blocks_system_destination(
        chicago,
        ocr_confidence=None,
        provenance=AddressProvenance.CUSTOMER_DIRECTED_UNVERIFIED,
    )


def test_lob_send_confirmation_timeout_module_present() -> None:
    assert LobSendConfirmationTimeoutService is not None


def test_h9_webhook_contention_returns_200_ack() -> None:
    source = (REPO / "backend/src/parkingbreaker/api/app.py").read_text()
    assert "webhook_busy" in source
    assert "webhook_case_not_ready" in source
    assert 'return {"received": True, "duplicate": False}' in source
