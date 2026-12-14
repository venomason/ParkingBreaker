# Customer choices and the correct-office guarantee

Owner direction: November 17, 2026; prior November 16 causation rules remain in force. Full detail belongs in Rules and refund terms;
the customer journey gets one short notice linking to those rules. This concerns
clerical accuracy and entry into the agency's process, never argument quality.

## The driver’s appeal rules

After confirming the issuer and before preparing the letter, the driver can review the filing instructions verified for that agency and review stage. The appeal rules step shows the agency’s words and links to each source. Missing and conflicting instructions stay visible. If the agency requires a provision from the notice, ParkingBreaker displays the instruction. The driver decides what to write. ParkingBreaker can place driver-confirmed fields on the page and preserve the driver’s exact account. An unfulfilled compulsory instruction goes through the existing packet checks.

## Paid beta and required ticket reading

Beta describes service maturity, not free pricing. The launch offering uses the existing
paid flow; no free-beta entitlement batch is part of the current launch plan. Existing
no-charge records retain their original commitments and recovery behavior.

New intake requires a front ticket image, any necessary back image, and a completed OCR
attempt bound to those exact images before a new fact review, confirmation or submission.
A pending or absent attempt blocks progress. Customers may correct unreadable or refused
results; failed OCR stays failed, and customer facts do not become extracted facts.
OCR, customer confirmation, official-source research and exact-packet approval serve
different purposes. None substitutes for the other.

The intended service commitment is correct-office, on-time filing or refusal of service.
Admission must establish the official receiving office, applicable filing deadline and
filing rule, and a supported mailing path within that window. The same checks must remain
valid at dispatch. Qualification must establish the provider evidence and remedy backing
that promise before publication; local tests alone do not establish physical delivery.
Beta disclosures must state supported limitations without waiving existing commitments.

## Mailing class: Certified vs Standard

**Certified Mail ($25)** is the guaranteed path: available USPS tracking and automated
resend where that Certified path provides them. That guarantee is real.

**Standard / Ordinary First-Class ($15)** is a deliberate **no-guarantee** tier. It is
not Certified. It has **no** customer tracking number, **no** proof of delivery, **no**
delivery guarantee, and **no** automated resend. It exists so a customer who wants a
faster, cheaper mailing can accept that risk: the appeal is submitted promptly, and
whether it arrived is learned only from later agency mail (for example a second notice),
not from ParkingBreaker tracking. Card-hold capture rules (when the fee is charged) are
billing rules; they do not create a Standard delivery guarantee.

Public terms, privacy, checkout and the offer selector must state these Standard limits
explicitly before the customer authorizes payment. Enabling Standard on a live host
(`PB_OFFER_STANDARD_MAIL=1`) requires that published copy to match this rule.

## Admission and choice

- If the necessary submission details cannot be established, stop without charging
  for mailing. A model's confidence score or a customer acknowledgment is not
  independent evidence of an official destination or procedure.
- A customer-directed alternative may be used only where the application explicitly
  offers it, with complete required information and explicit confirmation of the
  exact choice. It must not bypass mandatory fulfillment checks.
- The current application stops unverified destinations and has retired new
  unverified-address consent. This wording does not re-enable that route. Existing
  address disclosure/consent records retain their original text and meaning.

## Review a corrected remail

If a returned mailing is eligible for a free remail to a different verified office, the
driver can inspect the corrected PDF, destination and return address. The case stays
returned until the driver expressly approves that pair. The corrected mailing requires
no additional charge. The system-address-error full refund remains independent of
remail approval.

## Narrow guarantee exclusion

An address, submission entry point or other customer-entered or deliberately replaced
fact is a customer choice. Examples include citation number, plate, dates and stage.
If evidence establishes that this exact choice caused misrouting, non-delivery,
return or clerical rejection before the argument was read, the correct-office
guarantee and its refund do not cover that customer-caused failure.

The choice alone is insufficient to deny a remedy. Record the exact approved value,
what was actually mailed, and the agency/carrier evidence linking the failure to
that value. An unknown cause stays unknown. A model comparison or merely checking
the accuracy acknowledgment does not establish customer fault. Do not apply the
exclusion to a merits decision or infer a pre-reading rejection from missing tracking.

Responsibility for ParkingBreaker service errors remains: mailing different content
or an address from what was approved, omitted required contents, duplicate charges,
and other service failures. A system-verified destination that proves wrong retains
the unconditional full-refund rule. A customer's review of a system-supplied value
does not alone transfer responsibility. Applicable-law rights remain preserved.

Existing automated returned-mail classification is address-specific and requires
saved customer-directed consent, exact-address mailing and evidence of sole address
cause. This change does not create a broader automatic refund-denial mechanism for
other data. Those incidents require evidence review under the rule above.

## Presentation and confirmation

`web/components/CustomerChoiceRules.tsx` supplies the detailed customer rules in both
Rules and refund terms. Ticket-fact and final-packet review show only:

> Your chosen details aren't covered by our correct-office refund guarantee if they cause the rejection.

The adjacent Rules button opens refund terms in the current page. It does not submit
or clear entries. Existing explicit fact confirmation and exact-packet approval remain
required. Customers can correct facts or stop before approval.

The ticket screen's explicit customer-supplied option forwards that choice to the
server; it must not silently request an AI comparison instead.

No live sale, provider call, refund, mailing or deployment is authorized by this file.
