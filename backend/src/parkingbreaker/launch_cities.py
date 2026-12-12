"""Boston and Chicago launch rules (pure helpers)."""

from __future__ import annotations

from parkingbreaker.address_policy import AddressProvenance
from parkingbreaker.agencies import MailingAddress, ResolvedAgency

CHICAGO_PAYMENT_LOCKBOX_NUMBERS = frozenset({"6289", "88298"})
BOSTON_LAUNCH_HOSTS = frozenset({"boston.gov", "www.boston.gov", "cityofboston.gov"})
CHICAGO_LAUNCH_HOSTS = frozenset({"chicago.gov", "parkingtickets.chicago.gov"})
SAUGUS_QUALIFICATION_HOSTS = frozenset({"saugus-ma.gov"})
CHICAGO_OCR_FLOOR = 0.90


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
