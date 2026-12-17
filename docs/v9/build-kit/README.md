# Parking Breaker LA · v9 build kit

**14 December 2026 · One market, five issuers · Product rules only**

A driver can photograph a parking ticket, see whether we can help, explain what happened,
review the exact request and evidence, then pay us to prepare and mail it. The agency's
first review is free. We never pay the fine, represent the driver or promise dismissal.

**The 15 December target is a planning date.** This kit defines what a release must prove.
No application, paid intake, real filing, spending or public release is approved by this document.
Amir separately approved the [implementation plan](../IMPLEMENTATION-PLAN.md).
See [STATUS.md](../STATUS.md), [DECISION-GRILL.md](../DECISION-GRILL.md) (canonical business policy), and [DECISION-GRILL-IMPLEMENTATION.md](../DECISION-GRILL-IMPLEMENTATION.md).

## Scope and ownership

Amir confirmed the LA metro scope on 14 December. One ticket, one supported issuer,
one written initial review and one approved packet per order. No nationwide lookup,
hearing, fine payment, deposit, account system or fallback model chain.

| Printed agency | Initial review destination | Packet |
| --- | --- | --- |
| Los Angeles County Sheriff's Department (LASD) | Box 30629 | Written request |
| City of Beverly Hills | Box 515258 | Administrative Review Request with signature and date |
| City of Santa Monica | Box 515214 | Letter with applicable evidence |
| City of Pasadena, California | 100 N. Garfield Ave, Room N106 | Written statement with evidence |
| City of Los Angeles (LADOT) | Box 30247 | Written initial review; held, Certified only with Lob electronic return receipt |

Use the full address lines in [the issuer data](issuers.la-metro.json). Never construct
an envelope from this summary. Everyone else, including Torrance, gets no mailing and
a zero charge. Location, a vendor logo or a payment address cannot select an issuer.

**Build ownership.** Per [DECISION-GRILL.md](../DECISION-GRILL.md), the lead agent owns the integrated system and may delegate bounded tasks with tests. Composer/DeepSeek are not default implementers.

**Keep the service small.** A new rule, external dependency or operator task should
solve a demonstrated problem for one of these five routes. Make no customer research
call to rediscover a fixed address. Never add a second provider just to mask a failure.

**Build first.** Defer independent model reviews until the entire v9 app is implemented
and its end-to-end workflow works. Verify behavior with tests throughout development.
Keep Grok out of planning, writing and review during the build, including small snippets.
After that milestone, reserve Grok 4.7 Extra High (`grok-4.7-xhigh` in Cursor) for
focused defensive red-team review and small, isolated backend snippets only. The lead
decides which findings to act on. No automatic review passes or live testing permission.

**Context budget.** A GPT-6.3 Astra subagent may gather specific facts from v9 when
doing so saves the lead from loading extensive material. Return concise evidence
pointers and uncertainties. Keep accepted decisions, test results and remaining work
in project records so a new session can resume cheaply.

**Clean start.** The only standing exception for older source is Amir's permission for
a bounded, read-only Composer search for reusable v8 modules. The lead and Astra workers
do not open older source. Scouting does not grant permission to import it.
See the [decision history](V8-LINEAGE.md) for the boundary and what changed.

## How to read the kit

1. Start here for scope, unsettled decisions and the release standard.
2. Use the [rule register](AUDIT-RULE-REGISTER.md) for behavior, exceptions and sources.
   Keep stable rule IDs on consequential decisions. The linked public instructions support
   specific facts. They do not approve our pricing, risk limits or implementation.
3. Use [issuers.la-metro.json](issuers.la-metro.json) for the five allowed profiles,
   exact tier outcomes, dates, required evidence and stops. Each row expresses intended
   coverage. Live permission is separate. Reject malformed, incomplete or contradictory
   profiles before taking money. Never guess which copy is right.

The current owner direction and this kit replace conflicting handoff notes for v9.
Change the register and data together when a decision changes. Flag contradictory new
agency evidence for that route. Keep working on unaffected paths. A missing specimen is
a coverage gap, never permission to guess at a customer's ticket.

## Decisions to close before taking affected orders

| ID | Finding | Evidence that closes it |
| --- | --- | --- |
| LA | LADOT's contest page gives 30247. Its linked form and a separate mail page give 30420. | Record current confirmation of the written-letter route for 30247 or a documented owner disposition of the conflict with supporting evidence. Preserve the 30247-only policy. Never silently switch boxes. |
| BH | The Beverly Hills form gives 515258 and asks for a signature. The city's current contest link leads to another provider. | Confirm the current form, address and acceptable signature method. Show a completed sample with valid customer consent. Never synthesize a signature. |
| VALUE | LADOT has a single proposed $30 Certified service. | Keep Standard disabled and confirm the electronic receipt and cost before sale. |
| TIME | The agency clocks do not establish our production, pickup or transit times. | Record measured or documented cutoff, processing, transit, closure calendar and buffer for each service. Recheck feasibility before sending. |
| DATA | The selected Gemini service, customer disclosures and retention limits need operational proof. | Record permitted data use, age and account eligibility, cost limits, deletion periods and an access/deletion test. No personal tickets on an unpaid Gemini service. |

These are the open findings from this review. Resolving one does not authorize deployment.
An unresolved route stays in scope for testing. Any smaller public launch needs Amir's decision.

## What a launch candidate must demonstrate

Run these checks against the same identified release and configuration. These are
acceptance criteria. The [qualification record](../STATUS.md) distinguishes local evidence from outstanding work.

| Check | Required observation |
| --- | --- |
| A1 · Offer to envelope | Cover four issuers with both tiers plus LADOT Certified, each across two windows. Verify 18 distinct sample cases and reject LADOT Standard. For each, compare photographed facts, preview, final print pages, full envelope, postage service, payment amount and status. Include a signed Beverly Hills sample. Use LASD-issued cases here and test partner boundaries in A2. |
| A2 · Stops | Exercise each missing critical field separately, ambiguous and dual issuers, city plus vendor, unsupported issuer, wrong box, wrong stage, missing evidence, changed bytes and outage. Assert the reason, displayed outcome, provider call counts, zero unauthorized holds, charges and mail. |
| A3 · Time | With a controlled LA clock test on either side of the internal cutoff, local midnight, DST, weekends, closures, first vs later notice, conflicting dates and a queue delay after approval. No invented extension or advertised mail-by date. |
| A4 · Money and dispatch | Prove authorization, cancellation, successful capture, refund, expired hold and unknown outcome. Replay double approval, concurrent jobs, bad or repeated callbacks and a crash after each external action. Reconcile to one original mailing and at most one correct charge. Test the 30-minute margin, 72-hour exception and one re-mail cap. |
| A5 · Customer experience | Personally inspect on a small phone and desktop, including real camera upload, touch, keyboard, assistive technology, zoom and reduced motion. Check slow network, denied camera, corrections, interrupted checkout, refusal and return to status without an account. Compare downloaded proof and printed output with approval. |
| A6 · Privacy and recovery | Prove one customer cannot open another order, files stay private, sensitive data stays out of logs, retention works, a restore preserves order history, intake can close while outstanding orders reconcile, and alerts reach an accountable operator. |
| A7 · Hosted proof | Rehearse on the deployed candidate with synthetic records, actual configured OCR under permitted terms, payment test mode and mail proofs. Separately document an authorized harmless physical fulfillment trial, including receipt handling, returns and cost. Never file a test contest with an agency. |
| A8 · Go live | Review service scope and applicable obligations, truthful offers, independent-service disclosure, terms, privacy, refund policy, support, spend limits and unresolved failures. Record the exact candidate and Amir's explicit release and paid-intake permissions. Exercise rollback without losing accepted orders. |

For each check retain the revision, configuration fingerprint, date, environment,
redacted case IDs, expected and observed results, evidence location, reviewer and
remaining limits. Separate simulated results, provider tests and physical proof.
Recheck affected evidence after changes. A failed, skipped or unrun check is never a pass.

**Phase boundary.** Implementation is approved. Release, paid intake, actual
provider tests, public terms and live mail require their own evidence and authority.

## Kit review record

On 14 December 2026, the v9 document review checked the five full destinations
against the incoming profiles, all ten tier dispatch choices, clock settings, price
arithmetic, refusal rules, approval and live defaults, source mappings and internal
links. All passed. The consistency checks rejected 12 deliberately corrupted copies
in memory, including wrong boxes, a downgraded LADOT mailing and premature authorization.
Schema version 2 makes the service explicit for each issuer and tier. The register
retains 44 prior rule IDs, renames the price-display rule and adds order privacy.
These results apply only to the initial kit review, before A1–A8 work began.
