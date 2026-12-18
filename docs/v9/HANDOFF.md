# Parking Breaker v9 · Resume here

**16 December 2026 · Private sandbox qualified · Paid intake closed**

> **Update 2026-12-17.** The customer reader now uses DeepSeek Flash (`deepseek-flash`) with an 8,000-token input cap; Gemini and Vertex adapters are removed. `qa.reader_trial` is offline-only (`--offline`) and the remote `--approved-gemini-seven` flag no longer exists. The seven-case synthetic DeepSeek trial passed 7/7; receipts are in `v9/output/evidence/deepseek-trial-*.json`. The current tree passes 275 tests. Historical Gemini/Vertex and 162-test notes below remain as recorded for the 16 December build; no old receipt is invalidated.

## Next action

**Do not repeat the external checks.** Both authorized Resend test messages were accepted. The account reported two sends used, with final events inaccessible to the send-only key. Two Gemini 2.5 Flash-Lite ticket attempts failed with HTTP 402 and no transcriptions. Google reported depleted prepaid credits. See [the current provider record](PILOT-ACCEPTANCE.md) before any further work. No top-up or billing change was made.

Read [the current qualification](STATUS.md) and use the [Santa Monica rehearsal record](LAUNCH.md). Keep the five-issuer architecture and the public sample separate from private paid checkout. The next work requires provider, operating and owner evidence. No paid order, external message or real mailing follows from the test results.

## Owner decisions and boundaries

**Canonical business policy:** [DECISION-GRILL.md](DECISION-GRILL.md) and Pass 1–3 records (closed 16 December 2026). **Do not** follow deleted planning docs (STAGE-PREP, RESEARCH-AND-TRACKING, Composer pre-route plans).

Amir wants the lead to code directly on interface and high-risk logic. No default delegation to Composer or DeepSeek. V8 is reference only (controlled recovery per grill). Never casually redeploy v8 to production.

Five-issuer engineering scope; **`active_for_sale[]`** only after evidence gates. Paid launch requires verified email, hybrid fulfillment + refund promise (no arrival/outcome guarantee), and signed release artifact. Standing ops after verified `OWNER-RELEASE.json` — not from grill text alone.

## Exact restart point

- Application `41db20e8779f66f367b150e9dd3180809fbd8b5af241f9c6421dbc36929cbe84`, profile `3d430c4dd479b5c8fb8e87958c152e01b3b805c2b1da166c9939030af87d7b8f`, terms 2026-12-16.1, local migration 0005.
- The root Git repository is initialized on main with signing enabled. No commit exists. Preserve the working files. V8, credentials, generated packets and browser data are excluded.
- Use `PB_DEMO_DATABASE=pb_qa_dec16v9` and `PB_DEMO_PORT=8879` in this workspace. Other preview listeners and the original pb_dev queue can be older. Never share a queue between versions.
- For a private restart use the [README](../../v9/README.md). Verify the current release hash and nine receipts first. A rebuilt archive is in `v9/output/parking-breaker-v9.zip`. Browser screenshots and provider records stay private.
- The minimum is 12 complete California business days remaining. Verified email is mandatory outside demo. LADOT offers only a held $30 Certified option. Alert after two hours without mailing confirmation.
- The verified local queue is clean. The earlier mixed-version Pasadena simulation remains held in pb_dev. Its records are separate. No public site, cloud, payout or business account settings were changed.

## Private review artifacts

- The source bundle is in `v9/output/parking-breaker-v9.zip`. The private full handoff is in `v9/output/v9-qualification-handoff.zip`. Verify the included manifests. Older archives have historical material only.
- Counsel review is in `v9/output/counsel-review.zip`. Its fictional examples are marked against mailing. Use only `v9/output/pdf/print-control.pdf` for a separately approved physical trial.
- `v9/output/evidence/provider-checks.json` summarizes the limited external checks. Preserve the existing receipt identifiers privately. Configuration and approval limits are in [PILOT-ACCEPTANCE](PILOT-ACCEPTANCE.md).

## Planning artifacts (current)

| Document | Role |
| --- | --- |
| [DECISION-GRILL.md](DECISION-GRILL.md) | Closed policy grill (86 decisions) |
| [DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md) | Engineering acceptance checklist |
| [LAUNCH.md](LAUNCH.md) | Operations runbook |
| [PILOT-ACCEPTANCE.md](PILOT-ACCEPTANCE.md) | Results, blockers and controlled trial worksheet |
| [COUNSEL-REVIEW.md](COUNSEL-REVIEW.md) | Draft for a California review, unsent |
| [build-kit/](build-kit/) | Machine profiles and audit rules |
| [v9 runbook](../../v9/README.md) | Run, test, readiness |

Superseded plans (STAGE-PREP, RESEARCH-AND-TRACKING, Composer pre-route, early Cursor plans) were **removed** 16 December 2026.

## Historical notes before the 16 December qualification

The rest of this file is retained for traceability. The readiness and optional-email notes, commands and tasks below predate the tested build. Use the current restart point and [status](STATUS.md) above.

### What changed locally

- v9/orders/sources.py and offices.py add deterministic checks of pinned public review instructions, with no customer data or LLM in the request. Shared cache expires at LA midnight or 24 hours, whichever comes first. Worker rechecks before a hold and forces retrieval before new mail creation. The live worker refreshes Santa Monica. Demo and test use labeled samples. One real public-source check matched both Santa Monica documents. The LASD check correctly stopped on a mismatch.
- service.py, views.py, worker.py, forms.py and templates add address evidence to approval, a destination checkbox, separate submitted routing, optional email, and rotating private recovery keys. policy.py terms version changed. Preserve no-email access when editing, replacing, restarting and recovering a case. Explicit acknowledgement of a saved key is required before approval.
- models.py and migration 0003 add OfficeCheck and Correspondence. correspondence.py, support_intent.py, lob.py, ops.py, configuration.py and management commands implement a first draft of signed Resend callbacks, limited support answers, Certified event emails, retry and review. The initial Composer classifier task was stopped at Amir's request. Lead revised its implementation. Twelve classifier tests passed. No real LLM or Resend call was made. Only the optional classifier callback is present. No automated provider integration should be described as operational yet.
- Updated journey inputs in tests, QA and the TLS drill. Local checkpoint v9/.private/pre-route/sources.tgz was made after some classifier work. It is a partial source backup, never a complete rollback image.

### Earlier checks

From the workspace root, use only the private synthetic environment. Do not load live credentials.

```bash
test ! -e "$HOME/Vault/Ops/STOP" || exit 1
cd /home/ghostmonday/Desktop/ParkingBreaker-Codebase/v9
export PB_MODE=demo
unset PB_HOSTED PB_RESEND_ENABLED PB_EVIDENCE
.venv/bin/python qa/release.py
.venv/bin/python manage.py check
.venv/bin/python manage.py showmigrations orders
.venv/bin/python manage.py makemigrations --check --dry-run
.venv/bin/python manage.py test --noinput
.venv/bin/python manage.py readiness
```

**Handoff verification.** All 118 local Django tests passed on the current tree in 14.941 seconds. This did not exercise real providers or the new end-to-end mail and recovery paths. Django check and migration consistency passed. Ruff reported 18 lint findings and 17 files needing formatting. Logs are in v9/.private/handoff-20261216/. The full release verification, browser suite, provider qualification and hosted restore remain outstanding for this fingerprint. Paid readiness is false. Fix changed files only. After focused tests, run ./ops/verify, then the current runbook's Chromium, WebKit, Firefox, checkout and restore drills. Preserve historical evidence before replacing artifacts.

### Earlier work list

| Pass | Verify and finish before sign-off |
| --- | --- |
| 1 · Official address and promise | Test LA midnight, DST, exactly 24h, failed refresh, payment-only text, conflicting duplicates, timed-out sources, changed address before hold and after authorization. Preserve original quote, URL, digest and time alongside exact Lob request and matching response. Current submitted_office reconstructs the provider target from the profile. Replace that with a durable record of actual provider-verified fields including on recovery. Never blindly retry an uncertain create. |
| 2 · Five issuers | Santa Monica initial review uses Box 515214. Payment box 515213 is forbidden. The [form](https://prdwmq.etimspayments.com/santamonica/docs/initial_review.pdf) uses postmark, while [web instructions](https://prdwmq.etimspayments.com/santamonica/dev/review.htm) describe timing differently. LASD PDF lacks the kit's extra bureau line. Confirm jurisdiction. Beverly Hills form returned 404. Pasadena machine fetch returned 403 and letter versus form remains unresolved. LADOT 30247 conflicts with 30420; both tiers use Lob Certified (electronic return receipt). Last three have no approved live parser. Resolve individually. |
| 3 · OCR and LLM | Five synthetic issuer fixtures plus ambiguous, misleading and missing instructions. Test timeout, invalid output, hallucinated quote and injection. A model may propose text only. Validate the exact passage, context and address deterministically. Measure cost and latency. No paid model calls or customer documents without approval. |
| 4 · Guarantee, terms and privacy | Compare every checkout, receipt, marketing, help and email statement to actual code. Keep a commitment to the approved office distinct from arrival, postmark, agency acceptance and outcome. Resolve remedy, proof and exceptions with Amir and legal review. Check California clerical-service rules, processor disclosures, storage, logs, deletion, backups, complaints and notices. Consent does not erase responsibility for an error. |
| 5 · Private access and UX | Test blank email on both tiers, stale key replay, session invalidation, losing email mid-flow, old challenge reuse, replacement and edit. Require a true destination confirmation at the service boundary. Keep recovery keys out of logs, messages and exported evidence. Test small screens, keyboard, zoom, error states and screen readers. |
| 6 · Resend and support | Verify sending domain, SPF/DKIM, separate inbound subdomain MX, authenticated sender, webhook secret and environment separation without disturbing current mail. SMTP codes and Resend API email are separate. Test signed raw payloads, forged From and Reply-To, replay, provider delays, complaint suppression, auto-reply loops and 23h retry cap. Only reply to the verified stored recipient. No disclosure from an order number. Add a monitored review queue and documented handling for customers without email. Schedule the bounded correspond command separately. No scheduled job exists yet. |
| 7 · Payments and post | Test hold expiry, duplicate/out-of-order scans, absent scans, returned mail, unauthorized capture, ambiguous sends and refunds. Confirm real Lob rate and page limits, actual mail type, tracking IDs and evidence. A scan observation cannot by itself prove a postmark. Prove one charge, one letter and one notification per distinct event. Controlled trial needs approved recipient, budget and time. Verify Stripe business identity, settlement and payout independently. |
| 8 · Reliability and security | Test concurrent office checks and worker leases, time spent holding locks, upstream outages, download limits, webhook ordering, email backlog, retention and isolated restore. Verify hosted TLS, secrets, least privilege, staff MFA, logging redaction and monitoring. Stop new orders when unsafe while existing lookups and hold releases continue. No v8 rollback. |
| 9 · Economics and operations | Verify margins after printing, postage, processing, OCR, refunds, support and hosting. Define daily spend, order and alert ceilings, named exception owner and urgent response times. Exercise service outages without a duplicate letter. Track refusals, delivery evidence, returns, support volume and net contribution per tier. |
| 10 · Release | Resolve all applicable blockers. The current gate is global. A smaller Santa Monica pilot requires a tested exact-scope gate and separate owner approval. Bind evidence to the current digest, profile, terms and deployment. Owner must approve issuer, services, spend, order limits, dates and remedies. Keep preview available until approval. Verify each first order and pause expansion on any unaccounted payment, letter, missed deadline or privacy incident. |

Do not use a future date, CLI authentication, a positive credit balance or a passing local test as permission to turn on real transactions.
