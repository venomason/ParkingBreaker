"""Boston and Chicago launch rules (pure helpers)."""

from __future__ import annotations

from parkingbreaker.address_policy import AddressProvenance
from parkingbreaker.agencies import MailingAddress, ResolvedAgency

CHICAGO_PAYMENT_LOCKBOX_NUMBERS = frozenset({"6289", "88298"})
BOSTON_LAUNCH_HOSTS = frozenset({"boston.gov", "www.boston.gov", "cityofboston.gov"})
CHICAGO_LAUNCH_HOSTS = frozenset({"chicago.gov", "parkingtickets.chicago.gov"})
SAUGUS_QUALIFICATION_HOSTS = frozenset({"saugus-ma.gov"})
CHICAGO_OCR_FLOOR = 0.90

# A towed, booted or impounded ticket is not the ordinary first-level contest. Its
# hearing route, deadline and destination differ, so the ordinary mail-in appeal
# quote must never be offered for it. These markers are read from the customer's
# own ticket wording; a match stops the case before any research or card hold.
TOWED_TICKET_MARKERS = frozenset(
    {
        "towed",
        "towing",
        "tow truck",
        "impound",
        "impounded",
        "impoundment",
        "booted",
        "storage fee",
        "storage fees",
        "vehicle hold",
        "vehicle held",
        "recovered stolen",
    }
)

# Boston is the only verified paid launch city. There is deliberately no
# two-city constant: Chicago's appeal mailing address is unverified, so it must
# never be combined into a set that could be handed to PB_LAUNCH_ALLOWLIST.
# See deploy/LAUNCH-ALLOWLIST.md.
BOSTON_PAID_LAUNCH_HOSTS: frozenset[str] = BOSTON_LAUNCH_HOSTS

# Chicago is NOT a verified paid launch city. Its city entry is paused and its
# appeal mailing address is unverified, so it must never reach an active
# allowlist. These helpers exist for the existing local qualification checks and
# the operator pause surface; they are not a reason to serve Chicago.
CHICAGO_LAUNCH_NOT_VERIFIED = (
    "Chicago is not a verified paid launch city: its appeal mailing address is "
    "unverified and its filing windows differ for a new ticket and a Notice of "
    "Violation. It stays excluded until the address is verified and the owner "
    "decides to open it."
)


def _hosts(agency: ResolvedAgency) -> frozenset[str]:
    hosts = (s.host for s in agency.delegated_scopes)
    return frozenset({agency.id, *agency.official_domains, *hosts})


def is_boston_launch_agency(agency: ResolvedAgency) -> bool:
    return not _hosts(agency).isdisjoint(BOSTON_LAUNCH_HOSTS)


def is_chicago_launch_agency(agency: ResolvedAgency) -> bool:
    return not _hosts(agency).isdisjoint(CHICAGO_LAUNCH_HOSTS)


def is_saugus_qualification_agency(agency: ResolvedAgency) -> bool:
    return not _hosts(agency).isdisjoint(SAUGUS_QUALIFICATION_HOSTS)


def chicago_payment_lockbox_address(address: MailingAddress) -> bool:
    folded = address.line1.lower().replace(" ", "")
    if "box" not in folded:
        return False
    return any(num in folded for num in CHICAGO_PAYMENT_LOCKBOX_NUMBERS)


def chicago_appeal_address_eligible(
    *,
    ocr_confidence: float | None,
    provenance: AddressProvenance,
) -> bool:
    if provenance is AddressProvenance.CUSTOMER_DIRECTED_UNVERIFIED:
        return True
    return ocr_confidence is not None and ocr_confidence >= CHICAGO_OCR_FLOOR


def chicago_blocks_system_destination(
    agency: ResolvedAgency | None,
    *,
    ocr_confidence: float | None,
    provenance: AddressProvenance,
) -> bool:
    if agency is None or not is_chicago_launch_agency(agency):
        return False
    if provenance is AddressProvenance.CUSTOMER_DIRECTED_UNVERIFIED:
        return False
    return not chicago_appeal_address_eligible(ocr_confidence=ocr_confidence, provenance=provenance)


def ticket_mentions_tow_or_impound(*texts: str | None) -> bool:
    """Whether the customer's own ticket wording signals a towed or impounded vehicle.

    The match is on whole words only, so ordinary words that merely contain a
    marker ("tower", "bootstrapped") never trip it. The result is a fail-closed
    stop, so a false positive only refuses service; a false negative would let a
    tow dispute be quoted an ordinary mail-in appeal window.
    """
    for text in texts:
        if not text:
            continue
        lowered = text.lower()
        if any(_whole_word(lowered, marker) for marker in TOWED_TICKET_MARKERS):
            return True
    return False


def _whole_word(lowered_text: str, marker: str) -> bool:
    """Whether the marker appears as a whole word (not inside a longer word)."""
    index = lowered_text.find(marker)
    while index != -1:
        before = lowered_text[index - 1] if index > 0 else " "
        end = index + len(marker)
        after = lowered_text[end] if end < len(lowered_text) else " "
        if not before.isalnum() and not after.isalnum():
            return True
        index = lowered_text.find(marker, index + 1)
    return False
