# Santa Monica pilot | Evidence and permissions

**Private preparation only • December 16, 2026 • Sales closed**

> **Update 2026-12-17.** The customer reader now uses DeepSeek Flash (`deepseek-flash`) with an 8,000-token input cap; Gemini and Vertex adapters are removed. `qa.reader_trial` is offline-only (`--offline`); the remote `--approved-gemini-seven` flag no longer exists. The seven-case synthetic DeepSeek trial passed 7/7, with receipts in `v9/output/evidence/deepseek-trial-*.json`. The Gemini HTTP 402 entries below are preserved as the historical 16 December record.

Use [STATUS](STATUS.md) for the exact fingerprint and [LAUNCH](LAUNCH.md) for the five route decisions, escalation examples and acquisition plan. This worksheet grants no permission. The target is a private demonstration of one eligible Santa Monica order through the actual provider chain before authorizing customer transactions.

## What is already established

| Check | Result | Boundary |
| --- | --- | --- |
| Cloud identity and public service | Google Cloud CLI reads the existing service. All public traffic goes to the older v9 sample revision ending in 86b51ed49e8203. | No redeployment. The Cloud SQL Admin API check could not enumerate databases. A private database remains unverified. |
| Stripe | The cloud account reported charges and payouts enabled, with no requirements currently due. No v9 callback was observed in the limited read. Both sandbox paths captured and refunded. | The destination business bank account and settlement are unconfirmed. Keep personal banking unchanged. |
| Lob | The cloud credential is test mode. A separate local live credential passed a read-only template listing. | Balance, billed rates, timing, customer-derived return address, mail-piece rejection-ground inspection and two physical classes remain unverified. Keep keys separate. |
| Resend | One synthetic notice each to delivered@resend.dev and bounced@resend.dev returned HTTP 200 with distinct receipt IDs. Quota headers moved from 0 to 2 daily and monthly. | Both event lookups, domain and webhook listing, and usage administration returned 401. No independent confirmation of the final events, inbound support or SMTP delivery. |
| Reader | The authorized Gemini 2.5 Flash-Lite requests for fictional Santa Monica and LASD examples received HTTP 402. The latter explicitly reported exhausted prepaid credits. No extraction or token record was returned. | Five of seven allowed attempts were unused. The separate offline reader misread all seven plates and is excluded from the customer path. |
| Operations | Synthetic TLS, duplicate callback, restart, queue, restore and refusal tests passed. | Live support routing, escalation delivery, external observation and on-call coverage need rehearsal. |

A recipient-free validation request returned the [Free plan quota headers](https://resend.com/docs/api-reference/rate-limit). The [included limits](https://resend.com/docs/knowledge-base/account-quotas-and-limits) were sufficient. Only the two [reserved test addresses](https://resend.com/docs/dashboard/emails/send-test-emails) were used. No live customer, charge, physical item or provider setting change was involved.

## Decisions that release the next work

1. **Provider follow-up.** The two email sends are complete. Inspect those same receipts in the authenticated dashboard or via authorized read access. Never resend to establish delivery. The earlier $0.10 cap did not authorize a credit purchase. Confirm the OCR project has sufficient prepaid credit and get a fresh scope for any additional paid qualification after the prior run.
2. **Identity and counsel.** Confirm the operating entity and support owner. Confirm the mail-piece rule (`V9-NO-OPERATOR-ADDRESS-ON-MAIL`, `V9-MAIL-NO-REJECTION-GROUNDS`): every mailed item is the customer’s own submission, uses the customer’s own per-order address as return/reply address, never includes a Neural Draft LLC or other operator/business address, name, letterhead or footer anywhere, and is constructed for replicability and defensibility with no procedural rejection grounds (no bulk-mail indicia, commercial cover/address page, color, corporate template or third-party fulfillment marks). There is no operator `PB_RETURN_ADDRESS`. Send the [review brief](COUNSEL-REVIEW.md) to selected California counsel only after recipient and any fee are approved. Record a dated disposition. Confirm the business bank in the Stripe dashboard after opening it. Keep bank numbers, keys and signatures out of the repository.
3. **Private hosting.** Agree on the test host, access group, region, time window and maximum incremental cloud spend. Use fully separate storage, encrypted database, secrets and restricted worker. Authorize any DNS or provider configuration changes separately. Reserve a private staff gateway with MFA, a monitored escalation address and a backup owner.
4. **Physical qualification.** Approve an exact consenting non-agency address, per-order customer sender address, trial count, class, total spend and date range. Use only the two-page print control document described below. Real ticket packets and government recipients are excluded. Inspect the provider proof for any operator/business address or rejection-ground element and record provider-level marks that cannot be removed in code. Obtain account-specific costs before spending.
5. **Final release.** Approve the signed revision and final issuer and tier list only after the remaining checks pass. Controls require a separate owner record and detached signature. Preparation, sandbox testing, a bank connection or receiving a letter cannot authorize paid intake.

## Operator sequence

### Isolated test configuration

Start from the [private deployment runbook](../../v9/README.md). Use test mode, an explicit recipient allowlist and closed intake. Install a dedicated test worker beside the private app. Keep the public sample independent. The callback receiver must preserve raw body and signature headers. Prove authentication, HSTS scope, database certificate checks, encrypted restore and a private health alarm before enabling any test interaction.

- Use separate credentials for transactional sends and inbound reads. Keep the send-only credential in PB_RESEND_KEY. Store the independently authorized receiving credential in PB_RESEND_READ_KEY. Restrict secret access to the required service. Use PB_RESEND_WEBHOOK only for signatures. Do not replace the current root MX. Verify a dedicated inbound subdomain, for example replies.parkingbreaker.com, following the [Resend receiving instructions](https://resend.com/docs/dashboard/receiving/custom-domains). Point PB_SUPPORT at a tested mailbox. Preserve a separate route to the on-call operator.
- Register environment-specific HTTPS callbacks at /events/stripe/, /events/lob/ and /events/resend/. Confirm the delivery, failure, bounce, complaint and inbound email scenarios. Verify exactly one customer notice for a replayed scan, isolation of unverifiable senders, no disclosure to a substituted reply address and handling of a lost response. A provider API response alone proves no delivery. Keep a safe receipt for the callback and the outcome.
- Use an independent scheduler every minute for the command below. Keep its dashboard private. Alert externally if the job misses two successive intervals or returns nonzero, including when the database is unreachable. PB_ALERT_TO must be authorized, different from the sender and support address, and explicitly allowlisted in test. The email cooldown is 30 minutes. Production admission checks a matching worker heartbeat within three minutes, stalled work, uncertainties and unresolved active alerts. Test this by pausing a private rehearsal worker and observing that recovery remains possible.

```sh
.venv/bin/python manage.py queue_report --fail-on-alert --notify-owner
```

### Reader, payments and delivery

Run the following from v9 in local demo mode. The offline diagnostic requires Tesseract. The second command reads only provider metadata and can access configured secrets. Output omits key values and account IDs.

```sh
.venv/bin/python -B -m qa.reader_trial --offline
.venv/bin/python -B ops/provider_status.py --read-only
```

The completed attempt used the previous build and inspected the requested model on both Google endpoints. Google describes [prepaid account behavior](https://ai.google.dev/gemini-api/docs/billing#prepay) separately from general Cloud billing. The 30-minute reader pause on a billing refusal is covered by offline tests on the current build. The remote Gemini flag `--approved-gemini-seven` has been removed; `qa.reader_trial` now runs only locally with `--offline`, and the DeepSeek synthetic trial is `qa/deepseek_trial.py`. Do not start a new paid trial without fresh authorization. For qualification verify the provider, request bound and budget. Check names, amount, date, leading zeros, plate and classification. Unsupported and dual-authority cases must stop. Camera evidence, first notices, consent and deletion need independent proof.

Exercise the hosted test billing path with the approved Stripe test account, including authentication challenge, cancellation, retry, signed callbacks and complete refund. Record the payment-specific expiry using [Stripe’s authorization guidance](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method). Compare with the first qualifying postal event under the selected class. When acceptance is unknown, reconcile the existing job. Never duplicate a send or treat rendering as capture evidence.

### Physical trial log

Use `v9/output/pdf/print-control.pdf` only. Its SHA-256 is `03e0dfc51ba4e2f20e020851c21e5884e8f65375b97ab9d106c1732fce68119b`. Verify the proof, recipient, customer return address, absence of operator/business addresses or commercial/rejection-ground marks (`V9-NO-OPERATOR-ADDRESS-ON-MAIL`, `V9-MAIL-NO-REJECTION-GROUNDS`), cost, service class and actual number of sheets before releasing anything. Record these values privately for each class.

| Evidence to record | Standard | Certified |
| --- | --- | --- |
| Authorized spend, customer return address and recipient references | Pending | Pending |
| Mail-piece inspection: no operator address/letterhead/footer, color, commercial cover, bulk indicia or branding; provider-level marks flagged | Pending | Pending |
| Approved file hash and address proof match | Pending | Pending |
| Submission, production, first qualifying evidence and arrival times with zone | Pending | Pending |
| Actual billed cost and any extra sheets or services | Pending | Pending |
| Legibility and page order reported by recipient | Pending | Pending |
| Hold expiry margin and missing-scan behavior | Pending | Pending |
| Signed event, tracking notice, replay and return handling | Where supported | Pending |

Use measured processing times and conservative open-day budgets after sending. [Lob’s mailing guidance](https://help.lob.com/print-and-mail/building-a-mail-strategy/mailing-classes-and-postage) gives estimates only. Include provider closures, weekends and holiday scenarios. A route that cannot reliably meet the agreed timing and capture policy stays inactive. Record the supporting document, expiry and observed upper bound per service. Check actual margins and the operator reserve before marking costs verified.

### Release check

After all relevant evidence exists, review the exact pricing manifest, office evidence, active issuer list and service map. Rebuild and repeat the tests against the final profile. Keep issuer-level holds independent. Do not mark the unsigned template as evidence. Verify the signed revision, external owner record, runtime configuration and candidate in the intended environment. Require `manage.py readiness --require-live` and a successful independent queue check. Monitor the first five individually, including refunds, returns and support actions. The separate paid opening decision remains with Amir.
