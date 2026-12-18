# Parking Breaker LA · Product rules and evidence

Reviewed 14 December 2026. [Scope and release checks](README.md) · [Machine profiles](issuers.la-metro.json)

The rules below distinguish public instructions, product choices and open evidence.
Cite a stable `V9-…` ID when implementing a consequential rule. The five profiles are
the entire service area. A stopped order never falls through to an alternate route.

## 1. Decide whether we can help

| Rule | Required behavior |
| --- | --- |
| `V9-LA-FIVE-ISSUERS` | Accept only the five printed issuers in section 2 for parking citations. Refuse every other issuer and nonparking document. One citation per order. A matching delinquency notice can accompany it. |
| `V9-ISSUER-PRINTED-NAME-ONLY` | Identify the issuing agency from its printed role. Hints in the data are examples, never substring rules. A location, ZIP, plate state, shared counter, envelope, processor or generic “LA” cannot qualify a ticket. An unsupported agency containing a city's name still fails. |
| `V9-DUAL-GOV-STOP` | Two distinct government agencies named on a ticket stop the order even if one is supported. Never choose between them. A repeated name or its acronym is one agency. Citation Processing Center, Conduent, Data Ticket and Duncan beside one issuer are vendors. |
| `V9-TORRANCE-EXCLUDE` | Torrance stays outside the written service even when a vendor matches or a later hearing accepts mail. No referral to a payment flow. |
| `V9-STAGE1-WRITTEN` | Only a first written administrative review. Refuse a paid or already contested case, hearing, court appeal, payment plan, transfer or other separate procedure. No appearance, fine payment or hearing deposit through this service. |
| `V9-RESTRICTED-SCRIBE` | Format only the customer's facts and chosen evidence. No invented defenses, unsupported claims, merits scoring, representation, legal advice or outcome promises. Clearly identify an independent paid preparation and mailing service. Explain the free direct review option before purchase. |

[California Vehicle Code §40215(a)](https://leginfo.legislature.ca.gov/faces/codes_displaySection.xhtml?lawCode=VEH&sectionNum=40215.)
establishes free initial review and permits a written request. The service limits above
are narrower than all possible agency procedures.

### Distinguish a refusal from a failed check

- **Known exclusion** · `V9-REFUSAL-LEDGER`. Show why, **REFUSED — NOT MAILED** and
  **$0.00 CHARGED**. No payment hold, mail order or forced signup. Offer the agency's
  current instructions when useful. Do not tell a customer their legal rights expired.
- **Unable to verify** · `V9-PROVIDER-ERROR-NOT-REFUSAL`. If a service is down or a
  route, timing or document is unresolved, explain what could not be verified. Before
  authorization show no charge and no mailing, and allow a safe retry. Never turn this
  into an unsupported-issuer verdict.
- **Action may already have occurred** · Show pending verification of the specific action.
  Never infer a zero balance, cancellation or successful filing from an exception. Section 5
  governs recovery.

## 2. Exact mailing profiles

`V9-CVC-40215-NOT-SHARED` · A shared statute does not establish a common form, address,
signature requirement or timing rule. Match the printed issuer first. Resolve the
destination only from the corresponding machine row. A materially conflicting printed
contest instruction requires checking before mailing. Ignore payment instructions for routing.

| Rule | Sole intended destination | Required packet and limits |
| --- | --- | --- |
| `V9-LASD-30629` | Los Angeles County Sheriff's Department, Parking Violations Bureau, P.O. Box 30629, Los Angeles, CA 90030-0629 | Written first-level request for LASD's unincorporated county service. Partner processing requires explicit printed Sheriff instructions. A partner alone never qualifies. CHP plus LASD names two government agencies and must stop even when processing is explicit. |
| `V9-BH-515258` | City of Beverly Hills, P.O. Box 515258, Los Angeles, CA 90051-6558 | Complete the Administrative Review Request with name, address, telephone, plate, citation and violation numbers, date of issue, customer's statement, actual customer signature and date. Confirm delivery route and signature acceptance before use. |
| `V9-SM-515214-NOT-515213` | City of Santa Monica, P.O. Box 515214, Los Angeles, CA 90051-6514 | Use a letter. Include all applicable supporting copies with it. Never use payment Box 515213. |
| `V9-PASADENA-N106` | City of Pasadena Parking Office, 100 N. Garfield Ave, Room N106, Pasadena, CA 91101 | Use the written statement route with supporting copies. Preserve the room. Never use payment Box 10479. |
| `V9-LADOT-30247-ONLY` | Parking Violations Bureau, P.O. Box 30247, Los Angeles, CA 90030 | Use a clear written letter. Include documentation for extenuating circumstances. Every piece uses Certified Mail through Lob (electronic return receipt), same provider as the other four issuers. Never send to 30420 or both boxes. Exclude the alternate box and internal dispute from generated customer content. |

### Evidence for the five rows

- **LASD** · The [Sheriff's first-level instructions, page 2](https://lasd.org/wp-content/uploads/2025/07/Publications_Parking_Enforcement_PED_HOW_TO_PAY_ENG.pdf#page=2)
  support the department, box, partner context and 21/14 windows. The bureau attention
  line is retained from the product profile. Results may go to the registered address.
- **Beverly Hills** · The [request form](https://prdwmq.etimspayments.com/beverlyhills/docs/initial_review.pdf)
  supports the box and fields. The [police page](https://www.beverlyhills.org/709/Traffic-Bureau)
  limits payments to online and links to [Data Ticket](https://beverlyhills.citationinfo.com/).
  It does not establish that written reviews are barred or that the older form is current.
  Keep finding BH open.
- **Santa Monica** · The [review instructions](https://prdwmq.etimspayments.com/santamonica/dev/review.htm)
  allow a letter. The [form](https://prdwmq.etimspayments.com/santamonica/docs/initial_review.pdf)
  calls for all applicable copies, includes a signature line and specifies postmark timing.
  The [payment page](https://prdwmq.etimspayments.com/santamonica/dev/payment.htm) uses a different box.
- **Pasadena** · The [city FAQ](https://www.cityofpasadena.net/transportation/parking-info/parking-faqs/)
  supports a statement. The [contest page](https://www.cityofpasadena.net/transportation/parking-info/pay-contest-citation/)
  also provides a form and distinguishes the payment address. Preserve the customer's
  signature and date if an approved form path is used.
- **LADOT** · The [contest page, first step](https://ladotparking.org/adjudication-division/contest-a-parking-citation/)
  lists 30247. Its own [linked request form](https://prodpci.etimspayments.com/pbw/include/laopm/adminrevreq.pdf)
  and [mail instructions](https://prodpci.etimspayments.com/pbw/include/laopm/review2.html)
  list 30420. [The bureau](https://prodpci.etimspayments.com/pbw/include/laopm/adminrev.htm)
  specifies receipt. The 30247 choice is a v9 direction. Certified delivery cannot
  establish that a disputed destination processes contests. Retain finding LA.

## 3. Intake, consent and the exact packet

1. **Before extraction** · `V9-REFUSAL-BEFORE-SPEND`. Check local upload validity,
   supported file type, actual decoded size, access and consent first. Reject known
   exclusions without external calls. An unknown issuer on a photo requires extraction
   before it can be checked. No checkout or mail requests during extraction.
2. **Read the ticket** · `V9-GEMINI-OCR-ONLY`, `V9-ONE-TOOL-PER-STAGE` and
   `V9-GEMINI-NOT-PROVENANCE`. Gemini alone reads tickets and handles any model-based
   research. No fallback model or per-ticket address discovery. Treat uploaded text and
   model responses as untrusted data. Only the approved profile can supply routing.
   Preserve original bytes privately. Limit retakes to actual readability problems.
3. **Check the facts** · `V9-UNREADABLE-STOP` and `V9-AMOUNT-FROM-TICKET`. Require
   legible agency name, citation number including leading zeroes, issue date and amount
   due on the ticket. If any is unreadable, refuse that attempt at zero and offer a
   clearer upload. A user can correct a transcription against visible evidence.
   Never invent a missing value, replace the printed fine with a later balance or
   charge the customer the ticket amount. Additional form fields depend on the route.
4. **Complete the request** · `V9-NO-ACCOUNTS`, `V9-NO-OPERATOR-ADDRESS-ON-MAIL` and
   `V9-MAIL-NO-REJECTION-GROUNDS`. Capture the customer's name, confirmed mailing
   address, own statement and relevant supporting copies. The customer's own address
   supplied for this order is the return address on the envelope and the reply address
   in the letter; no Neural Draft LLC or other operator/business address, name,
   letterhead, footer or sender block may appear anywhere on the physical mail piece
   (envelope, letter body, PDF metadata or inserted cover/address page). There is no
   operator-level `PB_RETURN_ADDRESS`; setting it fails configuration readiness.
   Construct the piece for replicability and defensibility so no city or issuer has a
   procedural ground to reject or flag it: the customer is sending their own appeal
   through the service, not ParkingBreaker's or Neural Draft's submission. No bulk-mail
   indicia, commercial address/cover page, color printing, corporate template or
   colored header/footer rule, Lob/ParkingBreaker/Neural Draft branding or watermark,
   or standardized machine-readable service mark that flags third-party fulfillment;
   use standard fonts, normal margins, pure black text and plain white paper
   appearance. Identify the ticket unambiguously. Collect a plate, violation code,
   telephone or signature when required. Apple or Google may prefill once with consent
   where available. Always allow manual address entry and correction. No account or
   retained identity token. Missing required documentation stops checkout. Never
   fabricate or auto-sign a form.
5. **Preview every page** · `V9-EVIDENCE-BYTE-BINDING`. Show the exact packet, page
   order, attachments, readable return and destination addresses, selected service,
   total, terms and timing limitations. Check that the final print output is legible,
   complete and free of clipped photos or overlapping addresses. Bind approval to
   original and attachment hashes, confirmed fields, rendered packet hash, recipient,
   customer return address, issuer profile version, tier, price, terms version and time. Edits
   invalidate the old approval. Never mutate an already dispatched packet.
6. **Approve once** · `V9-SLIDE-COMMIT-GATE` and `V9-APPROVAL-NOT-PROVENANCE`.
   Require an explicit **SLIDE TO APPROVE & MAIL** commitment or an equally deliberate
   accessible equivalent. Support keyboard and [single-pointer use without dragging](https://www.w3.org/WAI/WCAG22/Understanding/dragging-movements).
   Neither tier selection, scrolling, a partial gesture nor a repeat submission commits
   a new order. Approval cannot cure bad evidence, waive a deadline or validate an address.

### Data boundary

`V9-PRIVATE-ORDER` · Set the processor terms, data inventory, retention periods, deletion
and customer notice before processing real uploads. [Gemini API terms](https://ai.google.dev/gemini-api/terms)
restrict use by services directed toward or likely to be accessed by minors and prohibit
personal, sensitive or confidential input on unpaid services. Verify the actual arrangement.
Use synthetic or authorized redacted material for tests. Keep public specimens out of
live processing, demos and worker prompts.

Protect private files and status with order-scoped access, expiration and revocation.
Do not put customer details, payment credentials, raw images, model transcripts or
access links in analytics, logs or public URLs. Use provider-hosted card entry.
Restrict operator access, record sensitive actions and test deletion including temporary
files and restored backups. Retain only the minimal authorized financial and audit record.

## 4. Eligibility, price and dispatch

**Window** · `V9-CLOCK-21-14` and `V9-CALENDAR-DAYS-LA`. Count calendar dates in
America/Los_Angeles from the issue date plus 21 days, or from mailing of the first
matching delinquent notice plus 14 days. Use the second path only with evidence of
the same citation, first notice and mailing date. Never restart the clock on upload,
receipt by the driver or a repeat notice. Do not assume a reminder date is its mailing
date. If the initial window independently suffices, no notice is required.

Section 40215(a) includes an exclusion of time for qualifying copy requests. Agency
wording also varies. If eligibility depends on an exception, an uncertain date or a
different interpretation, stop for verification. No automatic weekend extension.
A later window needs its own evidence. Never report a statutory conclusion about a
customer's remaining options from our conservative service cutoff.

**Feasibility** · `V9-NO-CUSTOMER-MAIL-BY`. For every issuer use projected arrival
by the window end as the product safety standard, including where a form uses postmark.
Record the date basis and the earliest supported dispatch after printing, local cutoffs
and closures. Add documented transit and contingency time for the actual service.
Require projected arrival on or before the applicable limit at authorization and again
at dispatch. Missing assumptions, an unsafe delay or an expired window stops the order.
Do not promise timely receipt, suspension of penalties or a computed last-safe-mail date.

| Rule | Required behavior |
| --- | --- |
| `V9-PRICE-ARMS` | P3000 is $30 Certified with Certified Mail. P2300 is $23 Standard with no delivery guarantee. Show only the total service price in USD. No added postage line. Neither promises a decision, deadline or delivery date. |
| `V9-PRICE-DISPLAY` | Selection, review, payment, ledger and receipt agree on tier and amount. Client input cannot set the price or downgrade dispatch. A changed selection needs new approval. |
| `V9-LADOT-ABSORB-CERT-ON-23` | Both LADOT tiers use USPS Certified Mail via Lob (electronic return receipt). Parking Breaker absorbs the certified retail example on the $23 tier. Do not claim the cost represents the complete fulfillment expense. |
| `V9-TRACKING-NOT-RECEIPT` | A generated label, provider acceptance, postal handoff, delivery scan, signed electronic receipt and agency decision are separate facts. Report only evidenced states. None of these postal events alone proves timely agency intake. |

[USPS Notice 123](https://pe.usps.com/text/dmm300/Notice123.htm), effective 4 October 2026,
gives $0.82 for a stamped one-ounce letter and $5.55 for certification. Price the
actual packet before accepting it. [Lob's documented Certified option](https://help.lob.com/print-and-mail/building-a-mail-strategy/mailing-classes-and-postage/certified-mail-or-registered-mail)
provides electronic return-receipt evidence. Lob is the single mail provider for all
five LA issuers, including LADOT.

## 5. Money, mail and recovery

Track payment and fulfillment independently. Save an ordered history. A customer's
approval authorizes the following sequence only for the exact approved order.

| Point | Decision and required evidence |
| --- | --- |
| Before a hold | `V9-AUTH-AFTER-ELIGIBILITY` · Require a fresh eligible ticket, complete packet, verified route, feasible timing, active service, approved offer and matching commitment. Reserve only the service price with manual capture. A declined or incomplete authorization cannot release mail. |
| Before each external effect | `V9-INTENT-BEFORE-CALL` · Persist the order version, action, unique operation key and expected result first. Use that key across retries. Serialize competing attempts. Bind responses to the correct account, environment and order. Verify callbacks, deduplicate and reconcile out-of-order events. |
| Before original dispatch | `V9-EXPIRY-MARGIN` · Require a confirmed authorization, matching amount and expiry known from the provider. Leave enough time for acceptance and capture with more than 30 minutes remaining. At or inside the margin do not dispatch or initiate capture. An expired hold before mailing requires fresh approval and authorization after reconciliation. |
| Accept the mailing | `V9-CAPTURE-AFTER-MAIL-ACCEPT` · Require a durable, uniquely identified acceptance for the approved packet, destination and service. For staffed handoff require a postal acceptance receipt and required add-ons. A draft, queue entry, preview or label purchase is insufficient. Record the evidence before requesting one capture. |
| Settle | `V9-AMOUNT-MISMATCH-UNCERTAIN` · Confirm the payment ID, currency, exact tier cents and terminal provider state. A mismatch goes to reconciliation. Never mark paid from a browser redirect or an attempted call. |
| Cancel before mailing | `V9-RELEASE-ONLY-AUTHORIZED` · Only a confirmed outstanding authorization with no pending capture or possible dispatch may be released. Verify cancellation. Distinguish a temporary bank hold from money collected. After capture use the refund path. |

These are product safeguards. Stripe describes [separate authorization and capture](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method),
[request idempotency](https://docs.stripe.com/api/idempotent_requests) and
[webhooks](https://docs.stripe.com/webhooks). Provider keys alone do not prevent
duplicates indefinitely. Persist our own outcome history across restarts.

### Exceptions that must survive a restart

- **Unknown result** · `V9-EXCEPTION-NEVER-SUCCESS` and `V9-RECON-LOG-ONLY`.
  Query the original transaction before any further effect. No blind retry, second
  charge link or new mail job. After bounded retries, keep the unresolved record,
  alert the operator and communicate the uncertainty. Keep the filing clock visible
  to operations even if the customer leaves.
- **Accepted mail, failed capture** · `V9-NO-OPERATOR-WRITEOFF`. Never mail again
  to recover payment. Resolve provider status first. A confirmed uncollectible amount
  follows a documented automatic write-off policy only. Until defined, escalate and
  preserve the balance. No operator write-off or unapproved second authorization.
- **Wrongful capture** · `V9-UNEXPECTED-CAPTURE-COMPENSATION`. Reconcile the charge,
  initiate a single compensating refund for the improper amount and record its outcome.
  A pending or failed refund remains open. Never describe an attempted refund as settled.
- **Missing confirmation** · `V9-72H-HOLD-NOT-REFUND`. Investigate any threatened
  deadline immediately. At 72 hours past the expected send time without evidence,
  flag the case for operational review. No automatic refund, new dispatch or extension
  of card authorization based on this timer alone.
- **Returned mail** · `V9-ONE-REMAIL-CAP`. Allow at most one replacement after a
  confirmed return, corrected and verified cause, renewed feasibility and fresh packet
  approval. Require a reconciled, settled original payment with no open refund or dispute.
  Link the replacement to that order. Never create another hold, capture or checkout.
  An unknown first send never qualifies.
  When recovery is unsafe, stop and apply the disclosed remedy. Record how the customer
  was informed.

## 6. Release and continuity

`V9-LIVE-START-REFUSED` and `V9-LIVE-DOUBLE-GATE` · Default to no paid orders and
no real mail. Require both owner authority for the exact live scope and a matching
enabled, verified deployment configuration. A date, active issuer, approved plan,
test permission or successful rehearsal cannot substitute for either. Test credentials,
test callbacks and test orders must never reach live effects.

Before enabling an offer, attach evidence for the [acceptance checks](README.md),
the exact provider configuration, current routing, support and remedy procedures,
and an operator responsible for every unresolved order. Prove intake can be halted
quickly while authorized existing orders, refunds, status and reconciliation remain
accounted for. A rollback must never repeat payment or mailing.
