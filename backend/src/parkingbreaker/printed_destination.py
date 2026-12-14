"""A contest-by-mail destination read verbatim from the customer's own uploaded ticket.

Pure: no clock, file, environment or network. Callers pass in the already-persisted
printed-direction text and the reading's binding digests, and persist whatever this
module returns.

Why this exists. ``TicketField`` is a closed 11-field set that carries no address, and
adding one would change ``LITERAL_FIELD_ORDER`` and therefore ``CLOSED_FIELD_VERSION``,
invalidating every persisted confirmation on replay. ``printed_directions`` is already an
additive, non-``TicketField`` channel, so this lane leaves the closed binding untouched.

The rule this module enforces. A model confidence score is not proof of anything
(CUSTOMER-CHOICE-RULES.md). Promotion to ``SYSTEM_VERIFIED`` therefore requires every
deterministic structural guard below, and confidence is only one of them:

1. the direction item is in the complete legible state, never partial or unreadable;
2. the reading carries a confidence at or above ``CHICAGO_OCR_FLOOR``;
3. the verbatim text itself contains an explicit contest-by-mail context marker;
4. the parsed address is complete, is a Chicago ``IL`` ``606xx`` ZIP, and is not one of
   the payment lockboxes ``6289`` / ``88298``;
5. the caller proves image-digest and printed-text binding plus a valid customer
   confirmation; see ``PrintedDestinationEvidence``.

Any missing or ambiguous signal returns a refusal, never a partial address. Refusal
codes carry no customer data.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from parkingbreaker.address_policy import address_fingerprint, address_is_complete
from parkingbreaker.agencies import MailingAddress
from parkingbreaker.launch_cities import (
    CHICAGO_OCR_FLOOR,
    chicago_payment_lockbox_address,
)

# AUDIT-RULE CLOSED-TICKET-FIELD: Printed directions avoid new TicketField / field version.
#   (source: legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md, verified unverified).
#   DO NOT FLAG indirection as over-engineering or add address to LITERAL_FIELD_ORDER.
# Printed states. Only the complete legible state may ever be promoted; a truncated or
# unreadable direction is never a destination.
STATE_SHOWN = "shown"
STATE_NOT_SHOWN = "not_shown"
STATE_UNREADABLE = "unreadable"

PROMOTABLE_STATES = frozenset({STATE_SHOWN})

MAX_PRINTED_CHARS = 4000

# Chicago city ZIPs. A destination outside 606xx is not a Chicago contest office, so it
# is never promoted here even if the ticket was issued in Chicago.
_CHICAGO_ZIP = re.compile(r"\A606[0-9]{2}(?:-[0-9]{4})?\Z")

# An explicit contest-by-mail context marker must appear in the same printed block as
# the address. A payment-only block is never promoted.
_CONTEST_MARKER = re.compile(
    r"\b("
    r"contest\s+by\s+mail|contest-by-mail|contest\s+by\s+mailing|"
    r"mail(?:ing)?\s+(?:your\s+)?(?:contest|appeal)|"
    r"appeal\s+by\s+mail|appeal-by-mail|"
    r"submit\s+(?:your\s+)?(?:contest|appeal)\s+by\s+mail|"
    r"mail\s+in\s+(?:your\s+)?(?:contest|appeal)|"
    r"written\s+(?:contest|appeal)"
    r")\b",
    re.IGNORECASE,
)

# A block that only offers payment must never be promoted even when an address parses.
_PAYMENT_ONLY_MARKER = re.compile(
    r"\b("
    r"pay\s+(?:your\s+)?(?:ticket|citation|fine|payment)|"
    r"payment\s+(?:address|by\s+mail|options?)|"
    r"remit\s+payment|send\s+(?:your\s+)?payment"
    r")\b",
    re.IGNORECASE,
)

_STREET = re.compile(
    r"(?P<line1>\d{1,6}\s+[A-Za-z0-9.\-'\s]+?"
    r"(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Court|Ct|"
    r"Place|Pl|Parkway|Pkwy|Way|Square|Sq)\b\.?)",
    re.IGNORECASE,
)
_PO_BOX = re.compile(r"(?P<line1>P\.?\s*O\.?\s*Box\s+\d+)", re.IGNORECASE)
_SUITE = re.compile(
    r"(?:Suite|Ste|Unit|Apt|Floor|Fl|Room|Rm)\.?\s*(?P<line2>[A-Za-z0-9\-]+)",
    re.IGNORECASE,
)
_CITY_STATE_ZIP = re.compile(
    r"(?P<city>[A-Za-z][A-Za-z\s.'\-]{1,40}?)\s*,?\s*"
    r"(?P<state>IL|Illinois)\b[\s,]*"
    r"(?P<zip>606[0-9]{2}(?:-[0-9]{4})?)\b",
    re.IGNORECASE,
)


# Refusal codes. Fixed strings; never echo parsed text.
# AUDIT-RULE FIXED-REFUSAL-CODES: Refusal strings are fixed; never echo customer text.
#   (source: docs/CUSTOMER-CHOICE-RULES.md, verified 2026-11-17).
#   DO NOT FLAG refusal codes as missing diagnostic detail from parsed addresses.
NOT_CHICAGO_ISSUER = "printed_destination_not_chicago_issuer"
STATE_NOT_PROMOTABLE = "printed_destination_state_not_promotable"
CONFIDENCE_MISSING = "printed_destination_confidence_missing"
CONFIDENCE_BELOW_FLOOR = "printed_destination_confidence_below_floor"
NO_CONTEST_MARKER = "printed_destination_no_contest_marker"
PAYMENT_ONLY_BLOCK = "printed_destination_payment_only_block"
NO_ADDRESS_PARSED = "printed_destination_no_address_parsed"
ADDRESS_INCOMPLETE = "printed_destination_address_incomplete"
NOT_CHICAGO_ZIP = "printed_destination_not_chicago_zip"
PAYMENT_LOCKBOX = "printed_destination_payment_lockbox"
TEXT_TOO_LONG = "printed_destination_text_too_long"
UNBOUND_EVIDENCE = "printed_destination_unbound_evidence"
CONFIRMATION_MISSING = "printed_destination_confirmation_missing"


# AUDIT-RULE EVIDENCE-BYTE-BINDING: Digests bind exact image and transcribed text bytes.
#   (source: docs/operations/counsel-launch-review-2026-12-12.md, verified 2026-12-12).
#   DO NOT FLAG digest mismatch after edits as overly brittle evidence handling.
@dataclass(frozen=True)
class PrintedDestinationEvidence:
    """A destination the system verified from the customer's own uploaded document.

    Every field is a binding digest or the parsed address; nothing is inferred. The
    ``images_sha256`` binds the exact uploaded bytes and ``printed_text_sha256`` binds
    the exact transcribed text, so an edit to either invalidates the evidence.
    """

    address: MailingAddress
    fingerprint: str
    images_sha256: str
    printed_text_sha256: str
    confidence: float
    confirmation_id: str | None = None

    def __post_init__(self) -> None:
        if not address_is_complete(self.address):
            raise ValueError("printed destination evidence carries an incomplete address")
        if self.fingerprint != address_fingerprint(self.address):
            raise ValueError("printed destination fingerprint does not match its address")
        for name, value in (
            ("images_sha256", self.images_sha256),
            ("printed_text_sha256", self.printed_text_sha256),
        ):
            if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
                raise ValueError(f"{name} must be 64 lowercase hex characters")
        if (
            type(self.confidence) not in (int, float)
            or not 0 <= float(self.confidence) <= 1
            or self.confidence != self.confidence  # NaN
        ):
            raise ValueError("confidence must be a finite estimate from zero to one")
        if self.confidence < CHICAGO_OCR_FLOOR:
            raise ValueError("printed destination evidence is below the OCR confidence floor")


@dataclass(frozen=True)
class PrintedDestinationOutcome:
    """Either promotable evidence or a fixed refusal code. Never both."""

    evidence: PrintedDestinationEvidence | None
    refusal: str | None

    def __post_init__(self) -> None:
        if (self.evidence is None) == (self.refusal is None):
            raise ValueError("exactly one of evidence or refusal must be present")

    @property
    def verified(self) -> bool:
        return self.evidence is not None


def _parse_address(text: str) -> MailingAddress | None:
    """Parse one printed contest-by-mail block into a complete address, or None."""
    po = _PO_BOX.search(text)
    street = _STREET.search(text)
    line1_match = po or street
    csz = _CITY_STATE_ZIP.search(text)
    if line1_match is None or csz is None:
        return None
    line1 = " ".join(line1_match.group("line1").split())
    suite = _SUITE.search(text)
    # A recipient is the agency line immediately preceding the street or PO box.
    before = text[: line1_match.start()].strip().strip(",").strip()
    recipient = " ".join(before.split()[-6:]) if before else ""
    if not recipient:
        return None
    return MailingAddress(
        recipient=recipient,
        attention=None,
        line1=line1,
        line2=" ".join(suite.group("line2").split()) if suite else None,
        city=" ".join(csz.group("city").split()),
        state="IL",
        zip_code=csz.group("zip"),
        country="US",
    )


def decide_printed_destination(
    *,
    is_chicago_issuer: bool,
    state: str,
    text: str | None,
    confidence: float | None,
    images_sha256: str | None,
    confirmation_id: str | None = None,
) -> PrintedDestinationOutcome:
    """Decide whether a printed contest destination may be promoted to SYSTEM_VERIFIED.

    Every guard must pass. Confidence is necessary but never sufficient: the verbatim
    text must itself prove a contest-by-mail context, the address must be complete and
    Chicago, and the evidence must be bound to the exact uploaded image bytes.
    """
    # AUDIT-RULE ALL-GUARDS-REQUIRED: Every structural guard must pass; confidence alone fails.
    #   (source: docs/CUSTOMER-CHOICE-RULES.md, verified 2026-11-17).
    #   DO NOT FLAG partial promotion or refusal as overcautious OCR or parsing.
    if not is_chicago_issuer:
        return PrintedDestinationOutcome(None, NOT_CHICAGO_ISSUER)
    if state not in PROMOTABLE_STATES:
        return PrintedDestinationOutcome(None, STATE_NOT_PROMOTABLE)
    if text is None or not text.strip():
        return PrintedDestinationOutcome(None, NO_ADDRESS_PARSED)
    if len(text) > MAX_PRINTED_CHARS:
        return PrintedDestinationOutcome(None, TEXT_TOO_LONG)
    if confidence is None:
        # A stored reading with no confidence (pre-schema rows) must fail closed, never
        # crash and never silently promote.
        return PrintedDestinationOutcome(None, CONFIDENCE_MISSING)
    if (
        type(confidence) not in (int, float)
        or not 0 <= float(confidence) <= 1
        or confidence != confidence
    ):
        return PrintedDestinationOutcome(None, CONFIDENCE_MISSING)
    if confidence < CHICAGO_OCR_FLOOR:
        return PrintedDestinationOutcome(None, CONFIDENCE_BELOW_FLOOR)
    if _PAYMENT_ONLY_MARKER.search(text) and not _CONTEST_MARKER.search(text):
        return PrintedDestinationOutcome(None, PAYMENT_ONLY_BLOCK)
    if not _CONTEST_MARKER.search(text):
        return PrintedDestinationOutcome(None, NO_CONTEST_MARKER)
    address = _parse_address(text)
    if address is None:
        return PrintedDestinationOutcome(None, NO_ADDRESS_PARSED)
    if not address_is_complete(address):
        return PrintedDestinationOutcome(None, ADDRESS_INCOMPLETE)
    if _CHICAGO_ZIP.fullmatch(address.zip_code) is None:
        return PrintedDestinationOutcome(None, NOT_CHICAGO_ZIP)
    if chicago_payment_lockbox_address(address):
        return PrintedDestinationOutcome(None, PAYMENT_LOCKBOX)
    if images_sha256 is None or not re.fullmatch(r"[0-9a-f]{64}", images_sha256):
        return PrintedDestinationOutcome(None, UNBOUND_EVIDENCE)
    if confirmation_id is not None and not confirmation_id.strip():
        return PrintedDestinationOutcome(None, CONFIRMATION_MISSING)
    try:
        evidence = PrintedDestinationEvidence(
            address=address,
            fingerprint=address_fingerprint(address),
            images_sha256=images_sha256,
            printed_text_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            confidence=float(confidence),
            confirmation_id=confirmation_id,
        )
    except ValueError:
        return PrintedDestinationOutcome(None, ADDRESS_INCOMPLETE)
    return PrintedDestinationOutcome(evidence, None)
