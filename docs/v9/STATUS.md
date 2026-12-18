# Parking Breaker LA v9 · qualification record

> **Update 2026-12-17.** The current tree uses DeepSeek Flash (`deepseek-flash`, 8,000-token input cap) for the customer reader; Gemini and Vertex adapters are removed. `qa.reader_trial` is offline-only (`--offline`). The seven-case synthetic DeepSeek trial passed 7/7 (`v9/output/evidence/deepseek-trial-*.json`) and the current tree passes 275 tests. The 16 December fingerprint, 162-test build and Gemini HTTP 402 records below are historical snapshots; DATA review now applies to DeepSeek terms, retention and deletion.

## 16 December 2026 · Private transaction build

**Decision · Keep paid intake and live mailing closed.** No issuer is active for sale. A local release check deliberately exited 1. The public sample has not been republished in this exercise. The first candidate for a controlled rehearsal is Santa Monica.

| Record | Result |
| --- | --- |
| Application | `41db20e8779f66f367b150e9dd3180809fbd8b5af241f9c6421dbc36929cbe84` |
| Issuer profile | `3d430c4dd479b5c8fb8e87958c152e01b3b805c2b1da166c9939030af87d7b8f` |
| Verification receipt SHA-256 | `b578de8ecd93347624d9cca48e33c87c3e228b7934ed6086f8d0d85494494624` |
| Repository | Local Git initialized on main. No commit, signature, tag or push. V8 and local data excluded. |
| Build | TypeScript, Ruff, migrations and 162 automated tests passed. Synthetic dispatch tests cover source changes before send, receipt and tracking, simultaneous approvals, signed test fixtures and refusal paths. |
| Print | 18 sample combinations with 36 PDF pages. The matrix exercises both document types. It does not imply eligibility for the 14-day notice window. |
| Browsers | Chromium, Firefox and WebKit each passed six sample routes across 320–1440 px plus a mobile checkout with simulated OCR outage, retry, verification, card refresh and fulfillment. No automated accessibility findings in the checked states. Manual assistive technology testing remains open. |
| Local preview | Rebuilt the sample application and tested 320, 390 and 1440 px in Chromium, Firefox and WebKit. No public publication. The support rehearsal passed three additional tests. |
| External sandbox | Santa Monica Standard and Certified. Stripe test authorizations, captures and full refunds confirmed. Lob test readback and 3- and 4-page proofs confirmed. No physical pieces, postage charges or live tracking. |
| Operations | Loopback TLS, database isolation, restart and live denial passed. The restore drill verified 60 synthetic orders and deletion on a restored copy. The final isolated queue showed 200 completed actions and no pending, uncertain or failed work. Django reports W005 and W021 pending domain-wide HSTS decisions. |
| Evidence | `v9/output/evidence/qualification.json` matched nine receipts to the application above. Recheck with `.venv/bin/python -m qa.qualification` inside v9. Only matching receipts count. |

The original shared demo database has a held synthetic Pasadena order after different worker versions shared a queue. No mailing or payment occurred. The passing runs used isolated database `pb_qa_dec16v9`. Keep the original database separate and preserve its diagnostics.

### Route decisions

- [Santa Monica instructions](https://prdwmq.etimspayments.com/santamonica/dev/review.htm) and [form](https://prdwmq.etimspayments.com/santamonica/docs/initial_review.pdf) matched the review office at Box 515214.
- [LASD instructions, page two](https://lasd.org/wp-content/uploads/2025/07/Publications_Parking_Enforcement_PED_HOW_TO_PAY_ENG.pdf#page=2) matched the Sheriff’s Department at Box 30629 after correcting the recipient line. Each ticket must still show Sheriff processing.
- Beverly Hills has no verified current mail form and signature rule. Pasadena needs confirmation of the form requirement and a repeatable direct fetch. LADOT has conflicting instructions for Boxes 30247 and 30420. All three stay on hold. See [route evidence and rehearsal](LAUNCH.md).

The office checks are point-in-time and expire at Los Angeles midnight or 24 hours, whichever comes first. The system checks again before sending. The 12-business-day rule is an intake policy. A standalone 14-calendar-day notice window cannot qualify. No delivery deadline or dismissal is promised.

### External checks and recovery

Two authorized synthetic Gemini 2.5 Flash-Lite attempts on the preceding build received HTTP 402. Google reported depleted prepayment credits. No transcription or token usage was returned. Five attempts were left unused. A separate offline OCR diagnostic identified issuer names and core fields on all seven fixtures. It misread the plate on all seven. It is excluded from the customer path.

See the limited external results in `v9/output/evidence/provider-checks.json`. This build detects a provider billing refusal, pauses new reads and intake for 30 minutes, preserves existing fulfillment and flags the independent monitor. The deployment must schedule that monitor. Local tests also cover tier-specific authorization, staff review of exceptional messages, worker drift, and signed Lob and Resend callbacks over private HTTPS.

Resend accepted one synthetic message per authorized address using two included sends. Delivery and bounce readback each returned 401. Do not send duplicates. See [the operator worksheet](PILOT-ACCEPTANCE.md) for evidence boundaries and trial steps.

### Remaining release evidence

Close TIME and DATA, including verified business-day schedules, physical trials for each offered service, carrier acceptance timing relative to the Stripe hold, verified pricing, bank settlement and counsel review. Qualify consented ticket reading and retention. Rehearse real Resend delivery, inbound support and owner escalation in an approved private environment. Test the actual hosted configuration and obtain a signed revision plus a detached owner approval for the final fingerprint. Any code, pricing manifest or route-profile change requires fresh evidence.

---

## Historical record · 15 December 2026

Earlier fingerprints, test counts, tier descriptions and deployment observations below describe the prior preview only.


**15 December 2026 · Public v9 preview deployed. Paid intake and real fulfillment remain closed.**

> **Policy authority (16 Dec 2026):** [DECISION-GRILL.md](DECISION-GRILL.md). Qualification snapshots below may predate grill decisions; re-run verify on the current candidate before release.

[Public preview](https://parkingbreaker.com/) · [Customer help](https://parkingbreaker.com/help/) · [Pilot operations](LAUNCH.md) · [Unit economics](MARGINS.html) · [Decision grill](DECISION-GRILL.md)

At 20:06 Pacific, the existing Cloud Run service switched all traffic to the isolated v9 sample container. The six public routes and www redirect matched the local files. The public Chromium walkthrough passed at 320, 390 and 1440 pixels. The same build passed those widths in local Chromium, WebKit and Firefox. A public sample has no access to the business database or any providers. The private transaction application below has a different deployment boundary. The owner requested forward fixes only and no reversion to v8. No bank details or stored v8 data were edited. The previous revision’s sidecar is absent from this preview.

The public image has a separate digest and source manifest in `v9/output/evidence/public-preview.json`. The local transaction bundle is a separate artifact. Its qualification record is a snapshot at packaging time. The public launch materials and later support rehearsal are in the workspace, outside that bundle.

Amir approved implementation of one LA metro service for Santa Monica, LADOT, LASD, Beverly Hills and Pasadena. The local app supports the two price selections and both review windows for all five. Nothing here authorizes paid intake, hosting spend, processing personal documents, test mail or submission of a contest.

[Runbook](../../v9/README.md) · [Architecture](IMPLEMENTATION-PLAN.md) · [Rules](build-kit/AUDIT-RULE-REGISTER.md) · [Profiles](build-kit/issuers.la-metro.json)

## Tested candidate

| Item | Value |
| --- | --- |
| Application SHA-256 | `65bfe2521fc1d647a17ca3cc056df9488bf912f7404223245fec13ae5e04a5af` |
| Profile SHA-256 | `5d9346cddeaf00444b3279694e3ab1072de11d1a6e1761056665d07cb6d02ed5` |
| Review scope | Lead integration and local verification. Independent model review deferred. |
| Platform | Linux x86-64, Python 3.12.12, Django 5.2.20, PostgreSQL 17.12, Node 24.18.0 |
| Environment | Local `demo` with synthetic data. A separate loopback test server uses `test` settings and provider doubles. Separate external trials used an authenticated Stripe CLI test profile and Lob test SDK. No credentials in the bundle. |

Local evidence is under `v9/output/evidence/`. The source archive omits runtime evidence. Use the runbook to reproduce it. The profile now prices Standard at $23 and Certified at $30. Its release flags remain unapproved. The profile describes authorization. This record describes tests.

## Customer flow under consideration

The separate workspace prototype in `docs/v9/FRONTEND-COMPARISON.html` uses fictional Santa Monica data. The lead recommends guided entry followed by a checklist that reopens any section and returns directly to review. The letters and evidence need a separate reading area. Preserve scrolling when zoom, the keyboard, validation or long content needs it. The final transactional interaction is still open for review. The private transactional app still has its existing continuous details form. The public demo now uses the combined approach. The design file is retained separately from the application and the application fingerprint.

The recommended combination passed 210 layout checks in `design.json`. The six sample entry screens and editable review required no scrolling across ten viewport sizes in each of Chromium, Firefox and WebKit. The long example letter scrolls inside its reading panel where needed. A separate simulated keyboard test checked the action and focused field. No physical device was used. The short prototype omits real file capture, verification and payment. Test those separately in the final interaction.

The current app adds a sample letter, issuer selection from coverage, a responsive ticket illustration, live file and price summaries and a document viewer with keyboard navigation and zoom. The viewer preserves the underlying download links. Server-side approval still binds the reviewed packet and price.

## Santa Monica integration trials

| Evidence | Payment | Lob proof |
| --- | --- | --- |
| `provider-P2300.json` | $23 test hold, capture and full refund confirmed | First-Class · 3 pages |
| `provider-P3000.json` | $30 test hold, capture and full refund confirmed | Certified · 4 pages |

Each test used a fictional order and two marked content pages. Lob inserted an address page and a blank reverse page for Certified. An early Certified trial stopped on the unexpected extra page. The unused test hold was canceled and the expected count corrected. Both recorded runs match the current application digest. The SDK used Stripe API version `2025-09-30.clover` through the CLI test transport. The trial read back the payment, letter operation and refund. A rendered Lob proof supplies simulated acceptance in test mode only. There was no physical mailing, real payment or filing.

Separate verification remains necessary for browser authentication, real signed callbacks, camera input, OCR, email, billing, postal acceptance, delivery and any hosted environment. Use the [runbook](../../v9/README.md) for configuration. Lob is the selected sender for all five issuers, including LADOT Certified with Lob's electronic return receipt. All five profiles remain represented in the local simulation.

## Results and limits

The integrated run passed 106 Django and Python tests, static type checking, asset build, lint, formatting and migration drift checks. Browser runs below are additional. The local worker queue ended with zero unresolved alerts and zero running, ready or unknown actions.

| Gate | Observed | Still required |
| --- | --- | --- |
| A1 | `matrix.json` has 20 distinct successes, zero skipped, zero failures. The 20 two-page PDFs in `packets/` are retrievable by digest. `print.json` records 40 pages rendered by Poppler at 144 dpi with at least 44 pixels of clear margin on every side. Server tests checked destination lines, price, selected mailing options, stored bytes, proof, repeat approval, ledger and private downloads. | Test actual extraction, current BH form and carrier-generated address sheet, including clipped or reordered pages and physical print quality. |
| A2 | `tests.log` covers wrong role, two agencies, vendors, missing critical fields, wrong box, mismatched notice, outage, changes after review, unauthorized access and closed intake. The browser displays a zero-charge Torrance refusal. | Validate on permitted representative specimens. Confirm provider behavior with adverse inputs and service outages. |
| A3 | Controlled clocks cover LA calendar boundaries, cutoff, DST, weekends, closure, notice matching and a delayed job. | Measured route and service timings, expiry and an operational owner. No local estimate qualifies. |
| A4 | Database tests include concurrent approval, competing workers, expired leases, callback replay, authorization margin, uncertain dispatch, capture reconciliation, compensation, 72-hour escalation and one replacement. | Hosted test coverage, crash boundaries, account and dispute handling, real billing and acceptance semantics, remedy and write-off decisions. |
| A5 | `browsers.json` records six journeys in each of Chromium 145, Firefox 146 and WebKit 26, plus a separate upload and checkout journey per engine. All 21 passed on the recorded runs. WebKit initially timed out during navigation. A software-rendered WebKit rerun passed with unchanged assertions and timeouts. Tested sample widths include 320, 360, 390, 768, 1024 and 1440 pixels plus landscape. Checks include narrow-screen evidence ordering, keyboard and slide approval, order history and recovery, downloaded PDFs, interrupted checkout and reader retry. Automated axe scans reported no violations on scanned states. A 200% CSS zoom test identified and then verified a fix for navigation overflow across four public pages at three viewport widths in Chromium. See `zoom.json`. | Real iOS Safari and Android Chrome cameras, denied camera and interrupted network cases, assistive technology, manual zoom, actual hosted payment authentication and printed output. |
| A6 | `restore.json` records a disposable local snapshot with 146 synthetic orders, 363 artifacts, 496 actions, 1167 events and 124 approvals. Row fingerprints, decryption, file digests and deletion in the restored copy passed. The source inventory stayed unchanged. Staff ownership, access revocation, rate limiting and closure controls have local tests. | Hosted recovery and reconciliation, backups and deletion schedules, trusted MFA boundary, log verification and alerts delivered to a staffed destination. |
| A7 | `hosted.log` checks a dummy configuration. WSGI and command startup both rejected unauthorized live mode. Django reports W005 and W021 for HSTS subdomain coverage and preload. Those settings require domain ownership and a TLS decision. | An authorized private deployment, verified test accounts, controlled harmless mail trials, Lob routing for all five issuers, timing, returns and cost. No actual agency filings for qualification. |
| A8 | `readiness.json` reports false. `readiness --require-live` exits nonzero. The local application does not have deployable provider settings. | Close the open findings below. Approve the exact candidate and configuration, terms, support, spend, rollback and live actions. Obtain separate public release, live mail and paid intake authorization. |

### What the local checks established

- The first test matrix reused the same ticket image for evidence and signature. The current suite uses a matching fictional parking session receipt and a separate test mark. It checks the embedded image pixels on the correct pages. The app rejects uniform signature images and exact file duplicates across signature and other document fields. A visual check covered each agency's first page and a sample attachment. Signature validity and acceptance by the agency remain unverified.
- Historical evidence for the previous `23654f67` candidate covers a slow connection and a lost preview page in Chromium touch emulation. The incomplete preview blocked approval. When the response was lost after approval, switching to the earlier v9 web build with workers stopped preserved the pending order. Returning to the candidate and draining the queue produced one simulated dispatch and one charge. Switching versions again preserved the receipt and exact PDF bytes. Both local builds used identical migrations. It did not test a database downgrade. The earlier build predates the current price identifiers. Validate rollback against a version that understands the new order tiers before deployment.

- The installed Stripe SDK exposed a metadata access error that plain dictionary test doubles had missed. The corrected code exercises the SDK against an in-process transport, including manual capture, cancellation and refund. PostalForm and reader request formats also have offline transport tests. See the two external trials above for current scope.
- A matching signed callback can recover an operation ID when creation times out. Tests deliver notices before and after the timeout, check the original transaction by reference and reject mismatched results. An expired quote stops dispatch. Unknown delivery or payment outcomes require reconciliation before another effect.
- `tls.json` records a loopback HTTPS trial with temporary credentials and two Gunicorn workers. PostgreSQL negotiated TLS 1.3 and rejected the wrong hostname. Restarting after approval, closing intake and draining the worker twice produced one simulated mailing and charge. The approved packet stayed unchanged. A closed test instance rejected access from the demo session. Sample markers were absent from the logs checked.
- The release guard checks the whole candidate fingerprint. `verification.json` binds the local test logs, matrix, print result, TLS result and deployment checks to the packaged code. The local bundle has a separate manifest for documentation and source files. The loopback suite is independent of the separate external test accounts.

## Open unresolved findings

1. **LA**. On 15 December the [LADOT initial review page](https://ladotparking.org/adjudication-division/contest-a-parking-citation/) directed mail to 30247 while its [linked initial review form](https://prodpci.etimspayments.com/pbw/include/laopm/adminrevreq.pdf) printed 30420. The preview retains 30247 only. Verify the written-letter route before dispatch. No automatic switch.
2. **BH**. [Beverly Hills Traffic Bureau](https://www.beverlyhills.org/709/Traffic-Bureau) currently links to a [citation lookup portal](https://beverlyhills.citationinfo.com/CitationSearch.aspx). The old form could not be confirmed as current. The generated layout uses a separate transparent TEST ONLY image in the signature slot. Verify the accepted form, 515258 address and signature practice before use.
3. **VALUE**. Both LADOT options use Certified Mail via Lob. The $30 sample adds tracking and a redacted PDF of observed mailing events. A provider acceptance alone cannot generate a real posting record. This summary does not establish a USPS postmark or timely agency receipt. Determine whether carrier evidence meets the proposed offer before selling it.
4. **TIME**. Verify processing days, postal pickup, local cutoff, closures, transit, buffer and escalation owner for each service. The app closes a service when the non-demo timing entry is absent, stale or unsafe.
5. **DATA**. Confirm the approved Gemini plan, [data terms](https://ai.google.dev/gemini-api/terms), audience, disclosures, processor arrangements, SMTP identity, spending caps and retention. Test deletion at each provider and after restoration. Until then, use synthetic inputs only.

## Implementation choices

- Private PostgreSQL storage holds encrypted originals, revisions, rendered packets and provider references. A single worker handles effects. External calls run after a durable action is claimed. A lost response remains unresolved until the original transaction can be verified.
- Consent precedes extraction. One explicit retry can reuse an uploaded ticket. Corrections cannot silently extend the supported deadline. Only currently feasible tiers appear. Address entry is manual. Demonstration recovery uses a rotating sample code. Hosted recovery uses a one-time email code.
- The [Stripe manual capture flow](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method) has local tests and two external test captures with full refunds. Authorization, mailing acceptance and capture are distinct. Staff cannot trigger an arbitrary resend, charge or write-off.
- The local run uses a private Unix socket and loopback-only web access. The transient preview service ends after at most one day or when stopped. Use `./ops/demo` to restart it. Physical-device and private hosted rehearsal remain separate.

## Delegation record

Cursor Composer 2.5 worked directly in the writable `v9/` directory on synthetic fixtures and matrix reporting, driver field validation and aggregate queue reporting. The lead integrated the code, owned the interface and handled payment, mailing, recovery and release control. The [v8 lineage note](build-kit/V8-LINEAGE.md) records the narrow historical lookup. No older source was imported.

| 14 December, Pacific | Composer 2.5 task | Reported input / output tokens |
| --- | --- | --- |
| 22:14–22:15 | Matrix and fixture utilities | 18,321 / 7,852 |
| 22:15–22:16 | Form validation | 15,087 / 4,946 |
| 22:19–22:20 | Queue report | 12,325 / 6,304 |
| 22:24–22:25 | Read-only historical lookup | 21,058 / 1,424 |

These are task receipts, excluding planning and capability checks. Billed cost is unknown.
