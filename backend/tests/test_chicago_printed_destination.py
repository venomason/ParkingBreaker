"""Chicago printed-destination lane: the deterministic guards behind SYSTEM_VERIFIED.

A model confidence score is not proof of anything, so promotion requires every
structural guard in printed_destination, not the floor alone.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest

from parkingbreaker.address_policy import (
    DETERMINISTIC_EVIDENCE_KINDS,
    AddressProvenance,
    EvidenceKind,
    address_fingerprint,
)
from parkingbreaker.agencies import MailingAddress
from parkingbreaker.launch_cities import CHICAGO_OCR_FLOOR
from parkingbreaker.printed_destination import (
    PrintedDestinationEvidence,
    decide_printed_destination,
)

IMAGES = hashlib.sha256(b"chicago ticket back bytes").hexdigest()

CONTEST_BLOCK = (
    "To contest by mail, send your appeal to:\n"
    "City of Chicago Department of Administrative Hearings\n"
    "200 West Madison Street Suite 400\n"
    "Chicago, IL 60602"
)


def decide(**overrides: Any) -> Any:
    base: dict[str, Any] = {
        "is_chicago_issuer": True,
        "state": "shown",
        "text": CONTEST_BLOCK,
        "confidence": 0.95,
        "images_sha256": IMAGES,
    }
    base.update(overrides)
    return decide_printed_destination(**base)


def test_contest_block_above_the_floor_is_promoted() -> None:
    outcome = decide()
    assert outcome.verified
    evidence = outcome.evidence
    assert isinstance(evidence, PrintedDestinationEvidence)
    assert evidence.address.state == "IL"
    assert evidence.address.zip_code == "60602"
    assert evidence.images_sha256 == IMAGES
    assert evidence.printed_text_sha256 == hashlib.sha256(CONTEST_BLOCK.encode("utf-8")).hexdigest()


def test_confidence_at_the_exact_floor_is_promoted() -> None:
    assert decide(confidence=CHICAGO_OCR_FLOOR).verified


@pytest.mark.parametrize("confidence", [0.89, 0.5, 0.0])
def test_confidence_below_the_floor_is_refused(confidence: float) -> None:
    outcome = decide(confidence=confidence)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_confidence_below_floor"


def test_missing_confidence_fails_closed_without_crashing() -> None:
    """A stored reading predating per-direction confidence must refuse, never promote."""
    outcome = decide(confidence=None)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_confidence_missing"


@pytest.mark.parametrize("state", ["not_shown", "unreadable", "", "partial"])
def test_only_the_complete_legible_state_promotes(state: str) -> None:
    outcome = decide(state=state)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_state_not_promotable"


def test_address_without_a_contest_marker_is_refused() -> None:
    outcome = decide(text="Hearing office at 200 West Madison Street Chicago, IL 60602")
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_no_contest_marker"


def test_payment_only_block_is_never_promoted() -> None:
    outcome = decide(
        text=(
            "Pay your ticket by mail. Send payment to:\n"
            "City of Chicago\n"
            "200 West Madison Street\n"
            "Chicago, IL 60602"
        )
    )
    assert not outcome.verified
    assert outcome.refusal in {
        "printed_destination_payment_only_block",
        "printed_destination_no_contest_marker",
    }


@pytest.mark.parametrize("lockbox", ["6289", "88298"])
def test_payment_lockboxes_are_refused(lockbox: str) -> None:
    outcome = decide(
        text=(
            "To contest by mail, send your appeal to:\n"
            f"City of Chicago Payment Center PO Box {lockbox}\n"
            "Chicago, IL 60680"
        )
    )
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_payment_lockbox"


def test_non_chicago_zip_is_refused() -> None:
    outcome = decide(
        text=(
            "To contest by mail, send your appeal to:\n"
            "City Clerk\n"
            "100 Main Street\n"
            "Springfield, IL 62701"
        )
    )
    assert not outcome.verified
    assert outcome.refusal in {
        "printed_destination_no_address_parsed",
        "printed_destination_not_chicago_zip",
    }


def test_non_chicago_issuer_is_refused() -> None:
    outcome = decide(is_chicago_issuer=False)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_not_chicago_issuer"


def test_unbound_evidence_is_refused() -> None:
    """Without a binding to the exact uploaded bytes there is no evidence at all."""
    outcome = decide(images_sha256=None)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_unbound_evidence"


@pytest.mark.parametrize("bad", ["", "   ", "not-a-digest", "A" * 64])
def test_malformed_image_digest_is_refused(bad: str) -> None:
    outcome = decide(images_sha256=bad)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_unbound_evidence"


def test_blank_text_is_refused() -> None:
    assert not decide(text="").verified
    assert not decide(text=None).verified


def test_overlong_text_is_refused() -> None:
    outcome = decide(text=CONTEST_BLOCK + " " * 5000)
    assert not outcome.verified
    assert outcome.refusal == "printed_destination_text_too_long"


def test_outcome_carries_exactly_one_of_evidence_or_refusal() -> None:
    for outcome in (decide(), decide(confidence=0.1)):
        assert (outcome.evidence is None) != (outcome.refusal is None)


def test_evidence_below_the_floor_cannot_be_constructed() -> None:
    """The dataclass itself refuses an under-floor record, not only the decision path."""
    address = MailingAddress(
        "City of Chicago", None, "200 West Madison Street", None, "Chicago", "IL", "60602"
    )
    with pytest.raises(ValueError, match="confidence floor"):
        PrintedDestinationEvidence(
            address=address,
            fingerprint=address_fingerprint(address),
            images_sha256=IMAGES,
            printed_text_sha256=hashlib.sha256(b"x").hexdigest(),
            confidence=0.10,
        )


def test_printed_address_is_deterministic_evidence() -> None:
    """SYSTEM_VERIFIED requires deterministic evidence; this kind must qualify."""
    assert EvidenceKind.TICKET_PRINTED_ADDRESS in DETERMINISTIC_EVIDENCE_KINDS
    assert EvidenceKind.LLM_SUMMARY not in DETERMINISTIC_EVIDENCE_KINDS


def test_typed_customer_address_can_never_reach_system_verified() -> None:
    """A customer-typed address has no image-bound reading, so it cannot promote."""
    outcome = decide_printed_destination(
        is_chicago_issuer=True,
        state="shown",
        text=None,
        confidence=0.99,
        images_sha256=IMAGES,
    )
    assert not outcome.verified
    assert AddressProvenance.SYSTEM_VERIFIED.value == "SYSTEM_VERIFIED"


def test_closed_field_binding_version_is_untouched() -> None:
    """This lane must never change the closed literal binding or its digest."""
    from parkingbreaker.ticket_fact_binding import CLOSED_FIELD_VERSION, LITERAL_FIELD_ORDER
    from parkingbreaker.ticket_vision import FIELD_ORDER

    assert CLOSED_FIELD_VERSION == "ticket-fact-binding-v1"
    assert tuple(field.value for field in FIELD_ORDER) == LITERAL_FIELD_ORDER
    assert "printed_contest_address" not in LITERAL_FIELD_ORDER
    assert len(LITERAL_FIELD_ORDER) == 11
