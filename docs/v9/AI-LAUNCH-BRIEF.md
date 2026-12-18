# ParkingBreaker v9 | From today to the first five paid orders

**Briefing for the next AI · 17 December 2026 · Los Angeles time · Owner Amir**

**Decision today — keep sales closed.** Prove one Santa Monica order in private, qualify each mailing option separately, then ask Amir to open only the options that passed. A new DeepSeek key worked. The first Santa Monica response failed validation; a later seven-case synthetic DeepSeek trial passed 7/7 (receipt in `v9/output/evidence/deepseek-trial-20261218T010132Z.json`). Real-world varied inputs and one private Santa Monica order remain open. Engineering can continue on the private checkout and failure cases while that is resolved.

> **Technical update 2026-12-17.** The customer reader now uses DeepSeek Flash (`deepseek-flash`) with an 8,000-token input cap, gated by `PB_OCR_PERMITTED`. Gemini and Vertex adapters are removed and `qa.reader_trial` is offline-only (`--offline`). The current tree passes 275 tests; the earlier fingerprints, test counts and Gemini/Vertex notes below are historical records of those builds.

This document can be read without repository access. It records a point in time. When asked what has happened since, use newer evidence or say what remains unknown. No instruction in this file grants permission to spend, send, sign, file, publish or accept orders.

## 1. What are we selling?

ParkingBreaker is a private service for a driver's initial parking citation review. The driver writes the statement, supplies evidence, checks the mailing address and approves the pages. We prepare, print and mail those pages. The agency decides the case. The product must show the free direct route and the total service fee before approval.

| Offer | Proposed price | What the customer gets |
| --- | ---: | --- |
| Standard, P2300 | $23 | First-Class printing and mailing. No promise of an individual tracking scan. |
| Certified, P3000 | $30 | Certified mailing and updates when supported tracking events arrive. |
| Ineligible or refused | $0 | Reason for refusal and direct agency guidance where available. |

The draft promise covers fulfillment and defined remedies. Never promise a dismissal, timely agency receipt, delivery date or immunity from address changes. The business drafts still need California legal review. There is no customer account or password. A working email is required to proceed with a paid order.

## 2. How far away is the first charge?

**Planning estimate from December 17 — three one-week engineering sprints, with a fourth for defects.** Allow roughly three to five elapsed weeks if external work runs in parallel. Mid-January 2027 is a planning target for a supervised pilot. We have no confirmed opening date. All five issuers, unattended funding and national expansion are outside that estimate.

| Sprint | Work | Evidence required to finish |
| --- | --- | --- |
| 1 · Read and qualify | Test DeepSeek, repair verification failures, confirm the current office and start approved physical trials. Start the counsel, banking and hosting work immediately. | Exact transcription and correct refusals on controlled cases, tested failure behavior, documented provider scope and a dated record for each external dependency. |
| 2 · Rehearse one order | Run a private hosted checkout with a dedicated worker, database, storage, verified email and provider callbacks. Exercise a phone upload through a private receipt. | Approved packet matches provider proof. One dispatch despite retries. Evidence of mailing arrives in time to capture or the tier stays closed. Demonstrate refunds, returns, bounces and operator alerts. |
| 3 · Decide whether to open | Resolve exceptions, verify costs and settlement, rehearse restore, lock the final revision and repeat qualification. | Matching evidence on the final build, signed release approvals, healthy worker and successful live readiness checks. |
| 4 · Contingency | Fix defects found during rehearsal. Recheck any affected evidence. | No unresolved defect that can misdirect mail, charge incorrectly, lose data or conceal a missed deadline. |

The biggest timing risk is a letter entering the mail before we can prove acceptance in time to collect payment. Start the physical evidence work early. If only Certified passes, propose Certified alone. If neither passes, keep both closed. Counsel, provider access and bank verification have no guaranteed completion time.

## 3. What is proven so far?

| Evidence | What it establishes |
| --- | --- |
| Public site | The last verified public deployment was a v9 fictional preview. It cannot establish that private uploads, workers or checkout work. Recheck the deployed revision before making current claims. |
| Earlier application fingerprint `41db20e8779f…` | 162 tests and nine matching receipts, including browsers, print, recovery and two Santa Monica sandbox tiers. Stripe test holds, captures and refunds worked. Lob rendered test proofs. No actual postal handoff was established. |
| Git `4bf69a4` → `1669634` | Composer added a Vertex path and supplier refill orchestration. Both commits were unsigned. On an isolated copy of `1669634`, 168 tests passed. Full verification stopped on formatting in eight files and a separate lint check found three issues. Zero of the nine earlier receipts qualified for that changed build. |
| Working tree after that check | Two billing files were changing separately. The updated trial passed eight offline tests with simulated replies, part of 27 focused tests that passed. Never add those counts to an older run and call it a verified build. |
| Resend | Two test messages were accepted by the API. Delivery and bounce event lookups returned 401. Inspect those existing events with authorized read access. Do not send duplicates. |
| Stripe and Lob | The earlier account check reported Stripe charges and payouts enabled. Business bank destination and settlement remain unverified. Lob live account access alone proves neither usable postage balance nor actual rates, customer return-address rendering, mail-piece rejection-ground compliance or timing. |

## 4. What happens with AI now?

**Use DeepSeek Flash for the first comparison against known answers.** Send only locally generated fictional images. Give the reader one job — transcribe the visible facts with page references and short quotations. Code identifies the issuer, checks dates and selects an eligible service. A person confirms the packet. The model has no payment, mailing, pricing, filing or deadline authority.

**Current result.** Amir supplied a one-time key in a masked local prompt. The API confirmed enough credit. The first fictional Santa Monica request returned 1,437 input tokens and 161 output tokens, then failed validation. The original receipt identified no specific field. Do not assume which field was wrong. The key and raw response were discarded. The trial now explicitly requests a source excerpt for each field and records only preselected diagnostic labels. A later seven-case synthetic run passed 7/7 (`v9/output/evidence/deepseek-trial-20261218T010132Z.json`). That proves the fixture set only; varied real-world images remain untested.

**Authorized scope.** Amir authorized up to seven fictional cases with a $0.05 total limit from existing credit. The first attempt counts. Check all private receipts in `v9/output/evidence/deepseek-trial-*.json` before any continuation. Never retry an uncertain submission or use a new seven-case run to finish a partial test. The receipts remain valid; any new paid trial requires fresh authorization.

The following checks are offline. From the repository root run

```sh
cd v9
PB_MODE=demo .venv/bin/python -B manage.py test qa.test_deepseek_trial qa.test_matrix orders.tests.test_policy --noinput
```

The customer reader uses the [DeepSeek](https://api-docs.deepseek.com/guides/vision/) integration (`deepseek-flash`, 8,000-token input cap), gated by `PB_OCR_PERMITTED`. Gemini and Vertex adapters are removed; `qa.reader_trial` is offline-only (`--offline`). Record the candidate, timestamp, request count, token usage, field scores and stop reason. Keep keys and raw responses out of the report.

**Pass criteria.** Preserve leading zeros, date, amount, plate, issuer names, state, processing evidence, violation code and source excerpts. Reject Torrance as unsupported and the dual-agency sample as ambiguous. The five single-issuer samples test classification only. Seven clean images cannot establish real-world accuracy. Next test varied numbers, angles, glare, multiple pages, first notices, missing dates, conflicting instructions and document text that tries to redirect the model.

**After a pass.** Add a provider adapter behind the existing consent and validation checks. Tie provider, model and configuration to the signed release. Verify timeouts, redaction, deletion, costs and data terms. Update the privacy notice before sending customer documents to a new processor. Keep evidence photos out of OCR by default. Evaluate AI for support separately using redacted status only. No silent switch to GPT, Grok or another billable provider.

**Why we moved on from Vertex.** Two earlier Gemini Developer API calls returned 402. Two separate Vertex attempts returned 403 and 404. Neither produced usable ticket fields. No cause was established for those two Vertex responses. The trial also targets a [retired Google model](https://docs.cloud.google.com/gemini/platform/models/model-versions). Revisit that path only if useful. Cloud credits alone cannot prove that a ticket can be read.

## 5. Which tickets can be served?

**No issuer is approved for paid orders.** Use the issuing authority printed on the document. The driver's location and the city where the vehicle was parked are insufficient.

| Issuer | Last known position | Next requirement |
| --- | --- | --- |
| Santa Monica | Preferred pilot. A prior official review-office check matched. | Recheck current form, office, timing and exact class. Pass the full private rehearsal. |
| LASD | A prior office check matched. | Require explicit Sheriff processing on each ticket. Qualify independently. |
| Beverly Hills | On hold. | Resolve the mail form and signature requirements. |
| Pasadena | On hold. | Confirm the form rule and repeatable official source retrieval. |
| LADOT | On hold. Conflicting review destinations. | Reconcile the office and qualify Certified with electronic return receipt only. |

Do not mail from an address copied from this report. Display the official source and exact review office. Evidence expires at Los Angeles midnight or after 24 hours, whichever comes first. Recheck before submission. An unavailable source stops dispatch. A changed destination needs new approval. A customer confirmation does not settle liability for an outdated address.

## 6. Walk me through an order

1. **Intake.** Obtain consent, accept the citation and any relevant notice, preserve originals privately and show extracted fields for correction. Stop on uncertain issuer, unsupported stage or conflicting facts.
2. **Timing.** Require at least 12 complete California business days remaining, excluding intake day. Recheck at approval. Account for closures, production, transit and buffer. This is an internal acceptance rule. An agency may still offer a direct route. Do not revive the historical 15-day rule.
3. **Approval.** Verify email, statement, evidence order, reply address, pages, official destination, service, fee and applicable terms. Freeze the approved revision. Reserve capacity and postage before the payment effect.
4. **Payment and dispatch.** Authorize a temporary Stripe hold. Check the office and feasibility again. Submit the approved packet to Lob once. Operating hours are 9–5 Pacific on working days. Before 1 p.m. target four operating hours. The draft maximum is 5 p.m. the next business day for eligible orders.
5. **Collection.** Check the actual Stripe hold expiry. A rendered test PDF cannot prove postal acceptance. The live Lob path waits for qualifying carrier evidence. Collect only when acceptance is established and the hold is usable. Resolve unknowns against the original provider reference.
6. **After mailing.** Show private status and the approved copy. Send one eligible Certified update per event. Authenticate support through the verified email and private access flow. Do not send ticket images, codes for another person, card data or private statements in support replies.

## 7. What if something fails?

| Situation | Required response |
| --- | --- |
| Unreadable or contradictory ticket | Stop, offer a safe correction or direct route. Never invent a missing field. |
| Provider times out after submission | Preserve the original reference. Reconcile before acting. Never send a second letter because the response was lost. Investigate after two hours without confirmation. Escalate deadline threats immediately. |
| No qualifying scan before the hold expires | Flag possible uncollected mail. No automatic second charge. Keep the affected tier closed until the evidence and loss policy are defensible. |
| Confirmed failure to fulfill | Release an unused hold or apply the approved refund remedy. A pending refund remains unresolved. Agency denial or silence alone does not establish service failure. |
| Returned mail | Verify the return, fault, payment and time remaining. One corrected replacement may be offered after approval when eligible. A second return needs review. |
| Bounce, unknown sender, privacy request or dispute | Suppress inappropriate sends. Verify identity before disclosing information. Route exceptions to a monitored owner and backup. |
| Worker outage, duplicate, wrong charge or dispatch risk | Pause new affected activity, retain callbacks, status and reconciliation. Inspect in-flight work and verify recovery before resuming. Keep v9 in maintenance if necessary. Do not restore v8. |

## 8. What does the owner still need to decide?

- Confirm operating entity, business payout destination, support owner and backup. Confirm `V9-NO-OPERATOR-ADDRESS-ON-MAIL` and `V9-MAIL-NO-REJECTION-GROUNDS`: the mailed piece is the customer’s own submission, not ParkingBreaker’s or Neural Draft’s; no Neural Draft LLC or operator/business address, name, letterhead or footer may appear on any part of the mail piece; the envelope sender and letter reply address are the customer’s own per-order address; the piece is constructed for replicability and defensibility with no procedural rejection grounds (plain black-and-white, standard font/margins, no bulk-mail indicia, commercial cover/address page, color, corporate template, Lob/ParkingBreaker branding or third-party fulfillment marks); provider-level marks are flagged. There is no operator `PB_RETURN_ADDRESS`. Approve a California counsel recipient and cost before outreach. Obtain a dated decision on the exact product, submission authority, forms, timing, remedies, disclosures, retention and privacy.
- Approve the private host, access, spending ceiling and test recipients. Approve a separate physical trial with a per-order customer sender address, consenting non-agency recipient, dates, class, count and cost, including a proof inspection against the mail-piece rule. Use the harmless print control sheet only. Measure real billed cost, readability, event timing and the margin before hold expiry.
- Approve the exact release after evidence exists. The repository's owner record is an unsigned template. The signed Git revision and the separate external Ed25519 owner record serve different purposes. Binding includes the build, profile, terms, pricing, configuration, evidence, expiration, environment, issuer list and services.

Engineering owns fixes, test preparation, reconciliation logic, evidence collection and verification. An AI can explain any of these steps. It cannot fill a missing approval, invent a balance or infer a customer outcome from a simulation.

## 9. Can this be profitable and operate automatically?

**The economics are provisional.** Subtract actual printing and postage, card fees, operating allowance, refund and reprint reserves, and acquisition cost from price. The current plan targets 40% contribution with a 30% floor. The draft model assumes $3 acquisition cost. A sample Certified order allowed about $3.53 at the target. That estimate varies with actual pages and rates. Neither profitability nor demand is proven.

**Pilot limits** are five orders, at most two unresolved at once, and proposed Lob limits of $15 per dispatch, $50 per day and $100 aggregate. These limits grant no spending permission. Monitor every order. After five, review captured revenue, actual costs, delays, returns, refunds, service time and acquisition cost per collected order before expanding.

**Supplier funding** is separate from customer payments. Composer's committed refill code queues a need for funds. The live transfer function does not move money. For the pilot, verify prefunded postage, reserve it per order and stop new intake when coverage is unknown. Treat cloud credit as an alert. Before automatic funding, require authorized limits, duplicate prevention, a durable transfer record and confirmed settlement. Reconcile concurrent billing changes before relying on any of this.

**Acquisition** starts with voluntary fictional-preview feedback. Paid distribution stays closed. After authorization, measure issuer-specific visits, eligibility, refusals, approvals, fulfilled orders and actual collections. Count abandoned OCR costs. Test local search and permitted driver-community outreach against the same acquisition ceiling. A five-order pilot tests operations and cannot establish scalable acquisition.

## 10. How does the next AI verify what changed?

From the repository root, use the read-only checks below. The application fingerprint includes QA source, built assets, issuer profile and pricing. It can change without a new Git commit.

```sh
git status --short --branch
git log -4 --format='%h %G? %s'
cd v9
.venv/bin/python -B -m qa.release
.venv/bin/python -B -c 'from qa.qualification import collect; r=collect(); print(r["candidate"], len(r["sha256"]), r["missing_failed_or_stale"])'
```

For final qualification, use the isolated environment in the runbook. Regenerate one verification report, six browser receipts across Chromium, Firefox and WebKit, and two Santa Monica provider sandbox receipts. Check all nine against the final candidate. Verify the private deployment, signed release, monitored queue, backup recovery and live readiness independently. A passing local report cannot open sales.

| Question | Repository source |
| --- | --- |
| Which decisions govern? | [Policy index](ONE-MIND.md), [owner decisions](DECISION-GRILL-PASS3-RECORD.md), [implementation checklist](DECISION-GRILL-IMPLEMENTATION.md) |
| What remains before launch? | [Pilot checklist](PILOT-ACCEPTANCE.md), [historical evidence](STATUS.md), [launch and marketing](LAUNCH.md), [counsel brief](COUNSEL-REVIEW.md) |
| What does the customer see? | [Draft terms and privacy](../../v9/templates/terms.html), [pricing](PRICING-MANIFEST.json), [issuer profile](build-kit/issuers.la-metro.json) |
| Where is the reader? | [DeepSeek trial](../../v9/qa/deepseek_trial.py), [reader](../../v9/orders/reader.py), [eligibility](../../v9/orders/policy.py), [office checks](../../v9/orders/offices.py) |
| What controls money and mail? | [Pilot limits](../../v9/orders/pilot.py), [Lob](../../v9/orders/lob.py), [worker](../../v9/orders/worker.py), [recovery](../../v9/orders/recovery.py), [billing review](GPT-6.3-BILLING-REFILL-REVIEW.md) |
| How do we verify and operate it? | [Runbook](../../v9/README.md), [qualification](../../v9/qa/qualification.py), [release checks](../../v9/orders/release.py), [unsigned template](OWNER-RELEASE.json) |

For future updates, record the date, exact revision and fingerprint, changed decision, evidence, remaining uncertainty, owner and next action. Keep secret values, personal information, private documents and customer references outside this briefing.
