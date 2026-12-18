# Parking Breaker LA · v9 implementation plan

**Approved for implementation · 14 December 2026**

> **Policy authority (16 Dec 2026):** [DECISION-GRILL.md](DECISION-GRILL.md) supersedes conflicting text in this file. Reconcile on implementation; do not treat pre-grill remedy or timing wording as current business policy.

[Current build, verification and unresolved release conditions](STATUS.md) · [Run and test v9](../../v9/README.md) · [Grill implementation](DECISION-GRILL-IMPLEMENTATION.md)

Build the shortest trustworthy path from a picture of one parking ticket to an
approved, printed request that reaches the right agency. A driver must be able to
inspect exactly what will be mailed, understand the price and come back to see what
actually happened. A driver we cannot serve should learn that early and owe nothing.

[Build kit](build-kit/README.md) · [Rules and official sources](build-kit/AUDIT-RULE-REGISTER.md) · [Five mailing profiles](build-kit/issuers.la-metro.json)

## 1. The decision before coding

**Build one complete Santa Monica order first.** Its letter route
exercises the entire customer experience and the distinction between contest and payment
addresses. Use synthetic inputs and simulated providers. In the same first milestone,
prove we can represent the harder LADOT mailing and Beverly Hills signature requirements
without charging or sending anything. Then extend the working path across all five issuers.

The target includes LASD, Beverly Hills, Santa Monica, Pasadena and LADOT. No second
market, reusable city discovery platform, customer accounts or live agent research.
No inherited interface. Keep production effects off throughout development.

### Implementation defaults and remaining owner decisions

| Decision | Recommended default | What could change it |
| --- | --- | --- |
| LADOT value | One proposed $30 Certified product with electronic return receipt, tracking and mailing record. | Block Standard. Hold all LADOT orders until official routing is reconciled. |
| Mail | Use Lob for all five issuers, including LADOT Certified with Lob's electronic return receipt. PostalForm remains an optional env-wide alternate sender, not a LADOT-only path. Mailed piece is the customer's own submission: per-order customer return address, plain black-and-white personal letter, no operator/business address or commercial rejection-ground marks (`V9-NO-OPERATOR-ADDRESS-ON-MAIL`, `V9-MAIL-NO-REJECTION-GROUNDS`). | If Lob fails a required route, stop that route and reconsider with Amir. Never connect two live senders in one environment. Flag provider-level marks in qualification evidence. |
| Order recovery | Use a private session plus an emailed one-time code for later access. Ask for a verified email only when the driver wants to proceed beyond eligibility. | Confirm the transactional email service and sender. No marketing opt-in, password or customer profile. |
| Unfulfilled orders | Cancel an unused hold. For a confirmed failure to provide the purchased mailing, refund the service fee if captured. Offer one eligible corrected replacement at no additional charge after a confirmed return. | Approve the remedy wording, later returns, dispute handling and automatic write-off rule before taking money. A rejected contest is a different outcome from failed fulfillment. |
| Operations | Use a single application, one background worker, PostgreSQL and private file storage. Develop locally first. | Select a production host and spending ceiling only after estimating storage, email, OCR, print, postage and support at realistic order sizes. |

For an approved replacement, require a settled original payment with
no refund or dispute. Any other payment state goes to reconciliation or the
approved remedy without a new hold.

These are development defaults. Approving a build does not approve live provider use,
test mail, a charge, a submission, infrastructure spending or a public release.

## 2. Customer experience

The first screen should answer three questions at a glance. Can you help with this
ticket? What will it cost? What happens to my photo? Lead with one direct action,
**Check my ticket**. Name the five issuers, the $23 and $30 service prices, the free
agency route and our independent role. Avoid a long marketing page before the tool.

Use the actual document as the visual center of the experience. On a phone, selecting
a fact brings its source into view. On a wide screen, keep the ticket and editable
facts side by side. The final preview becomes the record the customer gets to keep.
Use clear type, purposeful motion and quiet progress cues. Do not imitate government
seals, add artificial urgency or hide the total. The lead designs, codes and inspects
all visual work, including loading, refusal, correction, recovery and operator screens.

| Step | Customer sees and controls | Completion condition |
| --- | --- | --- |
| Start | Coverage, total service prices, free official alternative, privacy summary and camera or file choice | No account, payment, mandatory contact details or provider request |
| Add the ticket | A legible preview with replace, remove and optional additional side. A separate slot accepts the first delinquent notice. | Server validates the file. Driver explicitly starts reading after the disclosure. Choosing a file alone does not invoke OCR. |
| Check facts | Issuer, citation number, issue date and printed ticket amount, each beside its source. Clarify that the amount on the ticket is not our fee. | Resolve legible transcription errors against the image. Ask for a clearer image only when needed. Stop on exclusions or uncertainty before collecting payment. |
| Explain | A plain question about what happened, supporting photos or files in chosen order and only the fields this route needs | Customer supplies the facts. No suggested legal theory. Confirm issuer-specific evidence and a real customer signature where required. |
| Address and service | Manual customer name and return address supplied per order (never an operator/business address), optional permitted one-time prefill, verified recovery email and eligible offers | Confirm the agency reply address, exact mailing method, total, fees and any timing limits. Do not depend on social sign-in for a postal address. Mail item must meet `V9-NO-OPERATOR-ADDRESS-ON-MAIL` and `V9-MAIL-NO-REJECTION-GROUNDS`. |
| Review | Full-size printable pages, attachments, address panel, tier, total, hold and capture explanation, terms and edit controls | All pages available in accessible reading order. Any change rebuilds the preview and invalidates old approval. |
| Commit | A deliberate slide or equivalent accessible confirmation. Card entry uses hosted fields. | A single server-recorded approval permits one authorization. Handle extra payment authentication and browser interruption without initiating a second order. |
| Receipt and status | Plain-language payment and mailing events, safe downloads, support and next steps. The agency decides and replies directly. | The same order survives refresh and later recovery. Distinguish a bank hold, charge, mailing acceptance, postal handoff, delivery and agency response. |

**Failure examples.** A confirmed unsupported ticket gets “We can't mail this request.
$0.00 charged. Nothing was sent.” A reader outage gets a retry with the existing upload.
An uncertain send gets “We're checking whether your request was sent. Please don't submit
it again.” Show the appropriate official contact route and warn of time sensitivity without
claiming a deadline extension. Never present a payment retry when fulfillment is unresolved.

**Visual acceptance.** Inspect at 320, 390, 768 and 1440 CSS pixels, landscape and
200% zoom. Complete the flow with a keyboard, screen reader and single-pointer taps.
Check reduced motion, focus restoration, error announcements, contrast and large text.
Exercise actual iOS Safari and Android Chrome camera selection, image orientation and
interrupted uploads. A simulated viewport cannot close the physical-device check.

## 3. Small, explicit system

The new source root is `v9/` alongside `docs/`.
Keep older directories outside the project, worker inputs, package discovery, tests,
container contexts and deploy artifacts. The [profile file](build-kit/issuers.la-metro.json)
is the sole maintained source of issuer data. Package a validated, fingerprinted copy
with the release. Never scan the workspace to find it. Keep customer specimens outside
the app and deployment.

| Boundary | Proposed implementation | Ownership |
| --- | --- | --- |
| Web | Python 3.12, Django 5.2 LTS, server-rendered templates, custom CSS and small TypeScript modules for camera, evidence order, preview and approval | Lead |
| Domain | Typed Python decisions for evidence, eligibility, clocks, offers, approval and all transitions. No model or network calls in decision functions. | Lead |
| Storage | PostgreSQL for records and durable work. Private storage for immutable bytes. One migration history. No extra cache or broker. | Lead sets constraints and permissions. Composer may implement routine mappings against those contracts. |
| Integrations | One adapter per stage for Gemini, transactional email, card payment and fulfillment. Separate test and production credentials. | Lead owns sensitive requests and every external effect. Composer can implement isolated non-sensitive parsing and reporting. |
| Tests and operations | Fixed clock, deterministic provider simulations, Python tests, real database concurrency tests, browser journeys, private operations queue and point-in-time recovery exercise | Lead owns acceptance cases. Composer may implement fixture plumbing and result formatting. |

Use a maintained patch release of [Django 5.2 LTS](https://www.djangoproject.com/download/)
with [Python 3.12](https://docs.djangoproject.com/en/5.2/faq/install/). Pin resolved
dependencies and fonts at build time. Record their versions with the tested release.
Serve the app from one origin. The web process records commands and returns promptly.
One worker claims durable actions with a short database lease. A scheduled sweep
reconciles expired leases and retention. Do not hold a database lock while awaiting
a network call. Scale only after measurements show a need.

### Durable records

| Record | Required facts and invariant |
| --- | --- |
| Order | Opaque ID, environment, revision, lifecycle, verified contact reference and active access grants. Customer access is scoped to this order. |
| Artifact | Owner order, purpose, private object reference, media type, size, content hash and deletion date. Originals remain unchanged. A derivative records its parent. |
| Reading and decision | Artifact hashes, confirmed fields and source locations, corrections, rule IDs, timing inputs, profile digest, tier service and decision reason. Unknown is a real outcome. |
| Packet and approval | Ordered attachment hashes, immutable PDF, normalized addresses, tier, currency, total, service, terms version, approval method and instant. One approval per frozen revision. No mutable pointer can replace approved bytes. |
| Payment and mailing | Separate histories and provider references. One original mailing and at most one authorized replacement. Only the original can trigger a payment. Store price, confirmed amount, expiration, quote and service choices separately. |
| Action and event | Unique order, revision, operation and attempt purpose. Persist the stable operation key before any effect. Deduplicate provider events by environment, provider and event ID. Record redacted evidence, response state and next check. |

Use integer USD cents, exact strings for citation identifiers, LA civil dates for
eligibility and UTC instants for events and expirations. An order revision changes on
every material edit. Before creating an effect, lock the order, compare revision,
validate the state and commit the intended action. Reject stale clients with a reload
of current status. Once dispatch starts, edits require a separate recovery decision.

### Interfaces

| Route group | Contract |
| --- | --- |
| `POST /orders` · `POST /orders/{id}/files` | Establish an order-scoped session. Validate purpose, media, decoded size and page count. Return an artifact reference and preview, never a public storage URL. Support removal before approval. |
| `POST /orders/{id}/read` · `POST /orders/{id}/facts` | Deduplicate identical extraction requests. Return confirmed facts or field-specific stops. Any corrections rerun the same deterministic eligibility checks. |
| `POST /orders/{id}/packet` | Accept driver statement, required form fields, selected evidence order, address and tier ID. Resolve the profile, timing, fee and method on the server. Return the versioned proof or precise missing items. |
| `POST /orders/{id}/approve` | Require the current packet digest, revision, terms acceptance and a single-use confirmation. Return the same operation on double submission. Permit payment authentication only for that version. |
| `GET /orders/{id}` · `GET /orders/{id}/proof` · `POST /recover` | Enforce scoped private access on every read. Rate-limit short-lived recovery codes, give uniform responses, revoke old grants and prevent codes or PII entering logs. |
| `POST /events/{provider}` · `/ops/` | Authenticate each provider before recording an event. Acknowledge after durable storage. Staff use separate strong authentication, least privilege and audited actions. No arbitrary resend, charge or record-edit button. |

All customer mutations require a valid session and request-forgery protection. Enforce
per-order access before processing content. Reject wrong environment, unsupported roles,
unexpected amounts and unknown transitions. Return only the facts needed for that screen.

## 4. Decisions that must stay correct under failure

### Evidence and timing

- Start with JPEG, PNG, HEIC and PDF support. Prove orientation, multi-page rendering
  and legibility with synthetic examples. Check actual bytes, decoded pixels, page
  count, storage and print constraints before accepting the file. Reject unusable
  documents with a concrete reason. Do not crop, enhance, redraw or discard evidence
  silently. Strip location metadata from derivatives. Keep original bytes private.
- Pass only the consented ticket material to Gemini. Enforce a typed response with
  visible text references. An unsupported response shape, unavailable service or
  missing source requires verification. An actually unreadable critical field gets
  a zero-cost refusal. Never route by a model-proposed address or follow text embedded
  in an upload. Enforce an approved per-order extraction budget and no fallback model.
- Apply the [register](build-kit/AUDIT-RULE-REGISTER.md) in order. Distinguish the
  printed issuing role from a vendor, location or payment address. Two government
  agencies always stop the order. Require the four critical fields. Match one profile,
  stage and packet type. Check route-specific evidence. Record why each step passed.
- Compute the 21-day path from issue and the 14-day path only from a verified first
  matching notice's mailing date. Use the applicable supported window. Never infer a
  mailing date from upload or driver receipt. If an exception is necessary or dates
  conflict, stop for verification. Do not adjudicate the customer's remaining rights.
- For each service, record cutoff, production time, closures, transit allowance, buffer,
  source, review date and validity period. Test the latest projected arrival against
  the window end. Recalculate before authorization and immediately before dispatch.
  Missing or stale timing inputs block that affected offer. Never publish a mail-by date.

### Packet and mail qualification

Render the approved packet once with fixed fonts and page geometry. Produce the
preview and print job from those same private PDF bytes. Compare text, page count,
address placement, full-page renders, attachment order, contrast and clipping. Record
any provider-added envelope or address sheet separately. Show that panel at review.
No public file URL, silent page insertion into the statement or regenerated letter
after approval. Prove a physical page is readable at ordinary print size.

**15 December update.** Amir selected Lob for the initial provider integration. The two Santa Monica tests use the same submitted packet bytes for the SDK and local preview. Record the separate front address sheet and the additional certified blank page. Only test mode accepts a rendered proof as a simulation of acceptance. In live mode require authoritative carrier evidence. Verify account-specific rates and timing before opening a route. [Lob's return receipt](https://help.lob.com/print-and-mail/building-a-mail-strategy/mailing-classes-and-postage/certified-mail-or-registered-mail) is electronic; LADOT uses that same Lob Certified path.

PostalForm remains an optional environment-wide alternate (`PB_MAIL_PROVIDER=postalform`) with PDF uploads, quotes and keyed order creation. It is not required for LADOT. Include the address sheet in the quote. Require the actual price for each representative packet including extra pages and color. Retail USPS examples in the kit are **not vendor quotes**.

A quote must reference the intended document and service. Recheck expiry before
submission. An internal price change within approved cost limits needs no customer
change if the exact packet, service, timing and customer total are identical. Otherwise
stop, reconcile any existing hold and obtain new approval if terms changed. Test address
normalization without losing box, room or ZIP. A simulated delivery cannot verify postal routing.

### Payment and recovery

Use [Stripe's separate authorization and capture](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method)
with eligible cards and [hosted payment fields](https://docs.stripe.com/payments/accept-a-payment-deferred).
Do not record card details. The server owns the allowed amount, live/test mode, expiry
and current status. The browser never declares an order paid or mailed.

| Observed state | Single permitted next action | Forbidden shortcut |
| --- | --- | --- |
| Eligible and approved | Create or resume the original manual authorization. Resolve any required cardholder action. | Authorize on tier selection or repeat approval |
| Hold confirmed | Recheck proof, quote, price, timing, permissions and remaining validity. Dispatch the original once only if acceptance and capture can finish with over 30 minutes left. | Send with unknown expiry, at the margin or after material edits |
| Queued, submitted or submission uncertain | Retrieve the same mail order and reconcile. Alert immediately if the filing window is threatened. | Treat queueing as acceptance or send another letter |
| Fulfillment accepted | Verify the provider's acceptance evidence against the packet and service. Capture the exact authorized amount once while safely outside the margin. | Capture on PDF creation, a timer, label generation or an unverified callback |
| No dispatch confirmed | Cancel only a confirmed open, uncaptured authorization without a competing action. Verify cancellation. | Release while capture or dispatch might be pending |
| Mailing accepted, card result unknown or expired | Continue fulfillment tracking. Reconcile the original payment. Escalate any unresolved shortfall. | Mail again, force a late capture or charge a different card |
| Confirmed wrongful charge | Issue one compensating refund for the improper amount. Track pending, failed and settled states distinctly. | Mark refunded on request submission |
| Confirmed return | Check original settlement, no refund or dispute, corrected cause, current eligibility and new approval. Permit one replacement without payment actions. Otherwise use the approved remedy. | Re-mail on missing tracking alone or create another hold |

Before accepting a callback, verify its signed raw body, expected environment and
provider identity. Fetch the authoritative record on inconsistencies. Never regress
state due to event arrival order. Keep local uniqueness across provider key expiry.
After an interrupted call, reconcile before deciding whether an action is safe to
resume. A permanent unknown remains visible to staff. Check [Stripe webhooks](https://docs.stripe.com/webhooks)
and [idempotency behavior](https://docs.stripe.com/api/idempotent_requests) as part of adapter tests.

### Privacy and operations

- Initially use fabricated tickets, payment test mode and a local mailbox. Keep
  all outbound effects off unless the exact test is authorized. Confirm the proposed
  Gemini account, audience, billing and [data terms](https://ai.google.dev/gemini-api/terms)
  before any personal upload. Limit consent to the actual service and keep third-party
  analytics off private screens.
- I propose expiring abandoned uploads after 24 hours of inactivity.
  For fulfilled orders, propose 30 days after resolution for raw evidence and packet
  copies. Define resolution, return and dispute exceptions, required transaction
  retention, backup expiry and provider deletion separately before live use. Never
  delete material needed by an unresolved action. Test deletion after restore.
- Keep a staff queue ordered by time risk. Show the affected order, verified actions,
  next safe operation and assigned operator. Escalate missing evidence immediately
  when timing is at risk. At two hours without dispatch confirmation,
  mark for investigation even if no earlier alert fired. No automatic re-mail or refund.
- Separate intake, new authorizations and physical sends from reconciliation and
  remedies. Exercise closing intake with work in progress. On rollback, preserve
  event history, pending callbacks, active commitments and outstanding refunds.
  Reconcile restored records with providers before permitting any new dispatch.
  Redact logs, restrict file access and demonstrate restoration using a disposable copy.

## 5. Build order and completion tests

Each milestone leaves a runnable path and a short
record of what changed, the exact verification performed and what remains open.
Keep one lead decision record and one result per check. Do not re-read old work
or repeat the full suite for each small change.

| Milestone | Work | Exit condition |
| --- | --- | --- |
| M0 · Boundaries | Create the isolated v9 project, locked dependencies, configuration validation, private storage interface, local database, synthetic clock and provider doubles. Define run, test and recovery commands. | Fresh setup works. Test mode cannot reach real effects. A malformed profile, mismatched environment or missing authority cannot open checkout. |
| M1 · First complete order | Build Santa Monica capture through status with one statement, one photo, both prices and a restart. Prototype the Beverly Hills signed form and LADOT Lob Certified path against doubles. | A phone-sized browser can finish the journey. Repeated approval yields one original letter and one simulated charge. The precise printable packet is inspectable. |
| M2 · All five issuers | Complete route-specific forms, letters, evidence, timing windows, refusal and outage states. Resolve mobile interactions, recovery, keyboard access and proof readability. | A1 covers 20 unique cases. A2 and A3 exercise contrary evidence and boundaries. Open real-world findings stay visible. |
| M3 · External effects | Integrate one authorized test service at a time. Exercise real permitted OCR, test authorization, interrupted checkout, replay, posting evidence, cancellation, refunds and a return. | A4 passes with database concurrency and restart evidence. Each adapter identifies its environment and records the relevant provider proof. |
| M4 · Whole application | Finish the operator queue, accessible experience, privacy controls, support, alerting, telemetry, backup, deletion, rollback and deploy packaging. | A5 and A6 demonstrated. Full synthetic and approved test journeys work on the same candidate. Only now can independent model review be considered. |
| M5 · Release qualification | Rehearse on a private hosted candidate after deployment permission. With separate approval, send a harmless physical sample to a controlled recipient. Test each materially different postal service. Record receipt location, timing, quality, exceptions and full cost. | A7 and A8 evidenced. Open findings resolved for the intended offer. No real contest filed as a trial. Record the exact candidate and Amir's release and paid-intake decisions separately. |

### Evidence standard

**A1 matrix.** Independently freeze the expected keys using the five issuer IDs,
P2300 and P3000 (LADOT P3000 only), and two sample windows. The test oracle records the expected
recipient, service, packet, cents and state independently of production routing.
A lead-controlled fixture covers deliberate failures separately. Exercise both timely
and too-late boundaries with a fixed clock. Synthetic fixture dates are never imported
as operational timing assumptions.

Require one result per expected key in the same run, candidate and configuration.
Validate record shape, run identity, case membership, uniqueness, completeness and
outcome in that order. Require a resolvable, matching evidence reference for each
pass. Fail on skipped, missing, duplicate, unexpected or mixed records. Report counts,
case keys and reason codes without private data. A run containing 18 passes with
one duplicated key and one missing key fails. Matrix success alone never authorizes launch.

**Failure suite.** Independently alter each critical field, notice, hash, form, address,
service and amount. Exercise both LASD and CHP together, a named vendor beside one
government issuer, Torrance and a payment-only box. Inject an interruption immediately
before and after each external effect, invalid callbacks, duplicate events, two browser
tabs, two worker claims, uncertain handoff and restored state. Assert each final
ledger, number of provider calls, mail count, alert and driver-facing message.

**Release record.** For every [A1–A8 check](build-kit/README.md), retain the exact revision,
configuration and profile digests, environment, dates, redacted evidence, reviewer,
result and unresolved limitations. Label synthetic, provider-test, physical and live
evidence separately. Missing evidence stays open. Re-run only affected checks after
a change, then run the integrated suite at the release milestone.

## 6. Current handoff

| Finding | First concrete evidence to collect | Scope while pending |
| --- | --- | --- |
| LA | Resolve the conflicting LADOT first-review mailing instructions for 30247 using the evidence standard in the kit. | Never substitute 30420 or send to both. |
| BH | Confirm the current form, 515258 destination and accepted customer signature method. | Test with a synthetic signed example only. |
| VALUE | Approve meaningful $30 proof and tracking benefits or revise the offer. | Exercise both prices without offering indistinguishable tiers for sale. |
| TIME | Validate service-specific cutoffs, calendars, buffers, transit and escalation owner. | Controlled clocks only. No live feasibility claim. |
| DATA | Confirm permitted account, customer notice, processor conditions, deletion schedule, test limits and data handling. | Use synthetic inputs until cleared. |

**Planning receipt.** On 14 December 2026 from 22:06:24 to 22:06:40 Pacific,
Cursor CLI Plan Mode with Composer 2.5 received one synthetic reporting brief in a
temporary workspace. Its file remained unchanged. The lead accepted the deterministic
validation sequence above and added evidence resolution and configuration matching.
The CLI reported 10,147 input and 995 output tokens. Billed cost is unknown.
The optional command sandbox could not initialize. The successful run used read-only
Plan Mode with the normal CLI defaults and no project files in its working directory.

**Draft verification.** The four Markdown documents parsed with all relative links
intact. Five profile pairs, six findings and eight acceptance checks matched. A
temporary in-memory check accepted the 20 expected case keys in either order
and rejected 11 malformed batches, including 20 passes hiding a duplicate and a
missing key. This checked the reporting proposal before implementation. See the current record for test results.

**Implementation update · 15 December 2026.** Amir accepted this plan and authorized
work on Santa Monica followed by all five issuers. The local app and verification
evidence are described in [STATUS.md](STATUS.md). Hosted qualification, actual
provider effects, test mail, paid intake and public release remain separate decisions.
