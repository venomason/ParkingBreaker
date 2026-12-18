# Parking Breaker LA · v9

[Launch path](../docs/v9/LAUNCH-PATH.md) · [Qualification record](../docs/v9/STATUS.md) · [Policy index](../docs/v9/ONE-MIND.md) · [Rule register](../docs/v9/build-kit/AUDIT-RULE-REGISTER.md)

The local preview uses fictional orders. It never calls a reader, sends email, charges a card or mails a letter. Use fictional details and synthetic attachments. Keep the sibling `docs/v9/build-kit/issuers.la-metro.json` with this directory. Startup checks its SHA-256 fingerprint. The production start guard remains closed.

## Run locally

Use Linux x86-64, uv with Python 3.12, Node 24 with npm, OpenSSL 3 and Poppler utilities (pdftoppm and pdftotext) for verification and the DejaVu Sans regular and bold fonts under `/usr/share/fonts/truetype/dejavu`. Use a short absolute checkout path for the PostgreSQL Unix socket. From `v9/` run

```sh
./ops/bootstrap
./ops/demo
```

Open [the private preview](http://127.0.0.1:8799/). Choose Santa Monica, check the ticket, keep the sample details, verify with the displayed code, inspect the pages and approve the simulation. The sample order number and one-time recovery code appear on its receipt. Recovery invalidates the previous session. Use the sample Beverly Hills route with an image containing the word TEST in place of a signature. Torrance exercises the zero-charge refusal.

`Ctrl+C` stops the foreground web process and worker. `./ops/postgres stop` stops the local database. The database, local key and socket live inside `.private/` with access limited to your OS user. Losing the key makes encrypted data unrecoverable. Never expose this development setup through a tunnel or use it for personal tickets. If the initial transient preview is running, stop it with `systemctl --user stop parkingbreaker-v9-preview` before starting another copy.

### Isolate concurrent previews

Use a separate queue and port for each application revision. In this workspace, reserve port 8879 and database pb_qa_dec16v9 for the current rehearsal. Keep this environment in each local terminal running commands against this preview. Stop the matching worker and server before changing builds. Never reuse another version’s queue.

```sh
export PB_DEMO_DATABASE=pb_qa_dec16v9 PB_DEMO_PORT=8879
./ops/postgres
.venv/bin/python manage.py migrate --noinput
./ops/demo
```

The local preview accepts fictional inputs only. To verify published office instructions, run `manage.py office_check santa_monica` or `manage.py office_check lasd` with the project interpreter. Use `manage.py office_probe ladot`, `beverly_hills` or `pasadena` to inspect unresolved public sources. A probe cannot change eligibility. Approval requires the current cached address to match, and submission forces a fresh check.

## Verify independently

```sh
./ops/verify
.venv/bin/python -m qa.print_check
.venv/bin/python manage.py test orders.tests.test_policy
.venv/bin/python manage.py test orders.tests.test_journey
.venv/bin/python manage.py test orders.tests.test_adapters orders.tests.test_boundaries
.venv/bin/python manage.py test orders.tests.test_hosted_path
.venv/bin/python manage.py test orders.tests.test_transport orders.tests.test_readiness
.venv/bin/python manage.py readiness
.venv/bin/python manage.py readiness --require-live
```

The last command is expected to exit nonzero. Verification runs the TypeScript build, formatting, lint, migration drift, Django suite, deployment checks, live denial and matrix digest checks. PostgreSQL tests create and destroy a separate test database. Run one Django test invocation at a time. `output/evidence/matrix.json` lists 18 cases (LADOT P3000 certified only). Each `packet_sha256` resolves to `output/evidence/packets/<digest>.pdf`. The matrix is simulated. Do not mail a test packet.

The print check renders the matrix PDFs with Poppler at 144 dpi and checks page size, edge clearance, ordering, test marks and visible content. The matrix test compares the embedded receipt pixels and the separate Beverly Hills test mark against the expected image on a white page. A blank single-color signature image or an identical copy of the ticket, notice or supporting file fails validation. These checks cannot authenticate a signature or qualify the agency's form.

The transport tests exercise the installed Stripe SDK and HTTP request formats with in-process responses. No remote account is contacted. The readiness tests cover configuration, access codes and order history.

`./ops/verify` includes `ops/tls_drill.py`. It generates a temporary certificate, starts an isolated PostgreSQL instance with a restricted role and runs two Gunicorn workers on loopback. It checks certificate rejection, restart after approval, repeated worker runs and a closed test instance. Only simulated providers run. The drill removes its keys and database on exit. See `output/evidence/tls.json` and `verification.json` for the result and evidence hashes.

Install the matching browser binaries once using `npx playwright install chromium firefox webkit`. Use an OS with the matching browser libraries. `PB_WEBKIT` may supply a compatible local launcher. With the demo running, use

```sh
for engine in chromium webkit firefox
do
  PB_BROWSER="$engine" npm run journey || exit 1
  PB_BROWSER="$engine" .venv/bin/python manage.py test qa.checkout || exit 1
done
```

`journey` drives the sample app at port 8799 or `PB_DEMO_PORT` with accessibility checks and screenshots. `qa.checkout` uses a disposable Django server on loopback. It tests actual file upload, a reader outage, retry, email verification, browser refresh on the card step and the transition to a receipt. The test intercepts the card script, blocks outside browser requests and substitutes local providers. Never treat it as a payment certification. Rapid repeated runs against the same preview can hit request limits. Keep the limits active and allow the window to expire. Local screenshots can include sample access codes. Keep them private.

After finishing at least one sample and allowing all work to settle, run `.venv/bin/python ops/restore_drill.py` with PostgreSQL 17-compatible or newer `pg_dump` and `pg_restore` on PATH. The drill compares rows, decrypts and hashes restored files, ages completed orders in a uniquely named disposable copy, runs deletion and verifies that the original inventory did not change. The drill removes only its own database. This exercise covers a local snapshot. A hosted point-in-time recovery exercise remains necessary.

`.venv/bin/python qa/release.py` fingerprints the application, built assets, dependency locks, tests, operations scripts and issuer profile. `.venv/bin/python ops/bundle.py` creates `output/parking-breaker-v9.zip` after verification. Check `manifest.json` at the archive root. Documentation is covered by the archive manifest separately. No credentials, database, screenshots, test output or older app are included.

After verification, all browser runs and the authorized test-provider trials, run `.venv/bin/python -m qa.qualification`. It rejects stale, missing or mismatched evidence. It creates a private report under `output/evidence`. Only the actual hosted acceptance process can approve a release.

## Authorized sandbox integrations

Standard is $23 for a regular First-Class letter where allowed. Certified is $30. LADOT has only a held $30 Certified option with Lob electronic return receipt. Other issuers model regular First-Class or Certified without that add-on. Lob is the single mail provider for all five LA routes.

The [Stripe CLI](https://docs.stripe.com/cli) session for the selected test account is separate from the deployed application. After a sandbox trial has been authorized, use a test-only Lob key in the private credential store or `PB_LOB_KEY` and an authenticated CLI profile. For an expired profile use `stripe login -p parkingbreaker-v9` and confirm the intended sandbox locally. Never paste key material into chat, logs or a repository.

```sh
./ops/postgres
.venv/bin/python -m qa.provider_trial --test-providers --tier P2300
.venv/bin/python -m qa.provider_trial --test-providers --tier P3000
```

Each invocation uses a new local database and fictional Santa Monica order. The Stripe SDK uses the CLI test transport in `qa/stripe_cli.py` and a test payment method. The Lob SDK submits a test letter. The harness checks the provider identifiers, proof pages and test labels, verifies capture and a full test refund, then removes the disposable database. The receipts under `output/evidence/provider-*.json` bind each result to the tested candidate. The original provider proofs stay private. Inspect the provider dashboard for a pending operation if the trial stops unexpectedly. Resolve it before retrying.

This does not exercise browser card authentication, signed remote callbacks, SMTP, camera capture, OCR, postal scans, physical printing or production credentials. The sample storefront never uses the external harness. Hosted settings below must be provisioned separately.

## Module boundaries

| Files | Responsibility |
| --- | --- |
| `orders/policy.py` | Printed issuer, exclusions, notice match, LA dates, service choices and live guard |
| `orders/sources.py`, `orders/offices.py` | Pinned HTTPS source fetching, SSRF/redirect guards, section digests and LA-day freshness |
| `orders/configuration.py` | Offline provider, per-order customer return address, spend limit and service calendar validation |
| `orders/status.py` | Customer payment and mailing states and a history of recorded events |
| `orders/llm.py`, `orders/reader.py` | Single-attempt DeepSeek gateway, 8k input token cap, strict usage parsing and excerpt checks |
| `orders/ai_log.py`, `orders/articulation_check.py` | Immutable `AiCall`/`ArticulationRecord` audit helpers and deterministic restatement fidelity checks |
| `orders/billing/` | Pre-flight balance snapshots, shortfall queueing and refill circuit breakers |
| `orders/forms.py`, `orders/views.py`, `templates/`, `assets/` | Customer input, navigation, accessible approval, evidence ordering and recovery |
| `orders/packets.py`, `orders/vault.py` | Original bytes, file checks, encrypted storage, page rendering and printing |
| `orders/service.py`, `orders/models.py` | Revisions, frozen approval, duplicate prevention and action records |
| `orders/lob.py` | Lob service checks, approved bytes, proof metadata, guarded test and live responses |
| `orders/worker.py`, `orders/providers.py`, `orders/recovery.py` | Leases, effect gates, provider calls and reconciliation |
| `orders/posting.py` | Private redacted mailing updates, distinct from carrier proof |
| `orders/access.py`, `orders/ops.py` | Session rotation, codes, throttling, signed callbacks and staff assignments |
| `orders/management/commands/` | Worker, retention, queue monitoring and release checks |

## Private deployment runbook

Use this only after the corresponding private trial is authorized. Build from an empty directory, verify the manifest, sync `uv sync --frozen --no-dev`, run `npm ci` and `npm run build`, then `.venv/bin/python manage.py collectstatic --noinput`. Use one private test database and a separate role with no production access. Back up before `manage.py migrate`. Supply all secret values through the host's secret manager. Do not put them into a file in the checkout.

| Configuration | Requirements |
| --- | --- |
| `PB_MODE=test` | Hosted TLS settings, one exact `PB_HOST` without scheme, port or wildcard, different random `PB_SECRET` and `PB_DATA_KEY` of at least 64 characters, dedicated PostgreSQL `DATABASE_URL` with a server name matching its certificate. Use `sslmode=verify-full&sslrootcert=/path/to/trusted-ca.pem` with the approved trust root. Keep separate key backups. |
| Edge | Strip untrusted proxy headers. Use `PB_TRUST_TLS_PROXY=yes` only behind an isolated local reverse proxy (`REMOTE_ADDR` must be `127.0.0.1` or `::1`) that overwrites `X-Forwarded-For` with the real client address. In Caddy use `header_up X-Forwarded-For {remote_host}`. Only a single valid forwarded client address is trusted; spoofed or chained values from any other peer are ignored. Installed Caddy 2.6.2 has no built-in rate-limit module; application-level upload/OCR limits below stay active, and use an external proxy/CDN if edge per-client rate limiting is required. Limit requests to 30 MiB. Prevent access logs from capturing private paths, query strings, bodies or headers. Apply per-client limits at the edge where supported. |
| Staff | Private gateway with MFA, a dedicated high-entropy `PB_STAFF_GATE` of at least 48 characters, injected as `X-PB-Staff-Gate` only after MFA. Strip inbound copies. Create individual staff accounts. Only assigned superusers may decide a confirmed return. |
| Mailbox | `PB_SMTP_HOST`, `PB_SMTP_USER`, `PB_SMTP_PASSWORD`, `PB_FROM`, `PB_SUPPORT`. SMTP uses STARTTLS on port 587. Test mode requires `PB_TEST_RECIPIENTS` containing only explicitly authorized test addresses separated by commas. |
| Reader | `PB_DEEPSEEK_API_KEY`, approved `PB_DEEPSEEK_MODEL` and `PB_OCR_PERMITTED`. A configured key alone never enables reading. Set account spending limits before any exercise. Dedicated throttles protect upload and OCR routes: `PB_UPLOAD_IP_MAX` (default 8) and `PB_UPLOAD_SESSION_MAX` (default 4) per 10 minutes; `PB_READ_IP_MAX` (default 4) and `PB_READ_SESSION_MAX` (default 2) per 10 minutes; global fixed-window OCR caps `PB_OCR_GLOBAL_HOURLY` (default 60) and `PB_OCR_GLOBAL_DAILY` (default 300). Throttled attempts receive HTTP 429 with a customer-safe message. |
| Card | Stripe test secret `PB_STRIPE_KEY`, matching `PB_STRIPE_PUBLIC` and endpoint secret `PB_STRIPE_WEBHOOK`. Route signed intent events to `/events/stripe/`. |
| Letters | Set `PB_MAIL_PROVIDER=lob` (default), `PB_LOB_KEY` for the intended environment and a distinct `PB_LOB_WEBHOOK` secret for `/events/lob/`. Keep the customer return address and mail options tied to the approved packet. A verified event triggers reconciliation against a retrieved provider object. A rendered proof by itself qualifies in test mode only. |
| Cost, return address and mail-piece form | **V9-NO-OPERATOR-ADDRESS-ON-MAIL / V9-MAIL-NO-REJECTION-GROUNDS:** the mailed piece is the customer’s own appeal, not ParkingBreaker’s or Neural Draft’s. No Neural Draft LLC or other operator/business address, name, letterhead or footer may appear on any part of the physical mail piece (envelope, letter body, reply block, PDF metadata or any cover/address page). The envelope sender and letter reply address are the customer’s own name and address supplied per order (`driver`: `name`, `street`, `unit`, `city`, `state`, `zip`), never an operator address; only the issuing agency destination is printed alongside it. There is no owner-input `PB_RETURN_ADDRESS`; setting it fails configuration readiness. Construct the piece for replicability and defensibility with no procedural rejection grounds: plain black-and-white, single-sided, standard sans-serif font, normal one-inch margins, plain personal-letter layout, no color, no corporate template/header/footer rule, no bulk-mail indicia, no inserted commercial address/cover page, and no Lob/ParkingBreaker branding or third-party fulfillment marks. Lob uses `color=false`, `address_placement=top_first_page` (the first page reserves the provider address/barcode box; no inserted Lob address page); Certified adds one carrier cover page. Provider-level marks that cannot be removed in code (Lob address/barcode box, 2D barcode/serial, Certified cover/tracking label, envelope USPS indicia) must be flagged in qualification evidence and physical-trial records. Set `PB_MAX_POSTAGE_CENTS`. Live Lob also requires a verified `PB_LOB_RATES` JSON object with an ISO date `valid_until` and active service tables `standard` (proof pages 1–16), `certified` (2–17) and `certified_return_receipt` (2–17 for LADOT only), using decimal strings as keys. Each positive integer value must include complete printing and mailing costs in cents. Confirm billed sheet counts against actual billing. |
| Optional alternate sender | A separately qualified `PB_MAIL_PROVIDER=postalform` environment needs `PB_POSTALFORM_KEY`, `PB_POSTALFORM_WEBHOOK`, approved `PB_UPLOAD_HOSTS` and `/events/postalform/`. Use one sender per environment. Reconcile pending work before changing providers. |
| Timing | `PB_TIMING` is JSON keyed by issuer ID then service ID from the profile. Each entry needs a local `cutoff`, ISO date array `closures`, integer `workdays`, `transit` and `buffer`, documented `source` and ISO `valid_until`. Live transit and buffer are complete business days following projected send, excluding weekends, state holidays and recorded closures. Missing or expired entries close the relevant service. Never use test estimates for live mail. |

### Production controls

Use a verified Resend sender and a monitored support mailbox. Access codes use the configured SMTP transport. The outbox and inbound support use `PB_RESEND_ENABLED=yes`, a sending key in `PB_RESEND_KEY`, a distinct authorized inbound credential in `PB_RESEND_READ_KEY` and a separate `PB_RESEND_WEBHOOK` signing secret at `/events/resend/`. Configure inbound receipt, delivery, bounce, complaint, failure and suppression events. The worker drains the queue. `manage.py correspond` processes one bounded batch. Uncertain, sensitive or unmatched messages require review. Verify the monitoring path to Amir with a controlled rehearsal.

The unsigned [owner record](../docs/v9/OWNER-RELEASE.json) is a template. Keep the actual record and key material outside the checkout. Set `PB_OWNER_RECORD` to the approved JSON path with a sibling .json.sig containing the raw detached Ed25519 signature over the exact JSON bytes. Provision `PB_OWNER_PUBLIC_KEY` independently as the hex public key. Supply the matching full Git SHA in `PB_BUILD_COMMIT`, the candidate fingerprint in `PB_OWNER_RELEASE` and the private verification.json path in `PB_VERIFICATION_PATH`. The pricing manifest and verification receipts use SHA-256 over file bytes. The runtime configuration fingerprint comes from `orders.release.runtime_digest()`. Changing signed inputs, allowing approval to expire or losing the record blocks new live work. Preserve uncertain actions and reconcile them before resumption.

Run `manage.py readiness` in the intended environment. It reports missing and invalid setting names without their values. The checks are offline. A private trial can qualify one service at a time. Live intake requires valid timing for each active issuer and service. Leave `PB_INTAKE`, `PB_AUTHORIZE` and `PB_DISPATCH` closed outside an approved test or release. Live startup requires the global and selected issuer decisions and the owner's explicit approval of the exact application fingerprint in `PB_OWNER_RELEASE`. A change to the profile changes the application fingerprint and requires fresh verification.

### pb-test-01 Caddy edge

Caddy 2.6.2 on `pb-test-01` has no rate-limit module in its standard build. Its reverse proxy must explicitly overwrite the client address header so the application's `PB_TRUST_TLS_PROXY=yes` path cannot be fed spoofed values:

```caddy
reverse_proxy 127.0.0.1:8800 {
    header_up X-Forwarded-For {remote_host}
    header_up X-Forwarded-Proto https
    header_up -X-PB-Staff-Gate
}
```

Keep `log { output discard }` and `request_body { max_size 30MB }`. Application per-IP, per-session and global OCR limits remain the enforced server-side throttles; add an external proxy/CDN rate limiter if edge-level per-client limiting is required.

### Single-order CCPA purge

Operator-only; run on the app host with the target environment's settings loaded. Preview first, then execute with an explicit non-PII reason:

```sh
.venv/bin/python manage.py purge_order <order_id> --reason "CCPA deletion request" --dry-run
.venv/bin/python manage.py purge_order <order_id> --reason "CCPA deletion request" --execute
```

The command fails closed and refuses orders with `legal_hold`, an active `alert`, `ready`/`running`/`unknown` actions, unresolved payment/mailing, an active dispute, or pending correspondence. Dry run reports the deletion plan without writing. Execute deletes all encrypted artifacts including preserved statement artifacts, clears `Order.data`/`verified`/`identity` and rotates access, deletes related `Correspondence` and `Challenge` rows, scrubs `Event` references, redacts plaintext `ArticulationRecord` text through a controlled purge path, and writes a non-PII `PurgeAudit` plus `ccpa_purged` event. It never calls `Order.delete()`; the order tombstone, payment/mailing/cents, `Approval`, `AiCall`, and `PilotReservation` rows remain for ledger integrity.

Use `.venv/bin/gunicorn pb.wsgi:application --bind 127.0.0.1:8800 --workers 2 --timeout 60` behind the edge and one separately supervised `.venv/bin/python manage.py work`. Monitor `/health/` and worker liveness. The live worker runs `manage.py sweep` once per minute. Send `manage.py queue_report --fail-on-alert` exit failures to the designated on-call operator. The command alone sends no alerts. Configure an independent scheduler with `--notify-owner` and a distinct approved `PB_ALERT_TO` for aggregate email alerts with a 30-minute cooldown. Monitor scheduler failures independently. A missing, stale or mismatched live worker blocks new intake. A reader HTTP 402 blocks new intake and scans for 30 minutes and leaves existing fulfillment available. See the [rehearsal record](../docs/v9/PILOT-ACCEPTANCE.md). Establish the operator, escalation times, customer communication and audit retention before launch.

### Incident response

1. Close `PB_INTAKE` and `PB_AUTHORIZE`. Close `PB_DISPATCH` for a dispatch incident. Use `no` and restart all relevant processes. Confirm the new state in the intended environment. Previously in-flight requests may still complete.
2. Keep callbacks, monitoring, status, release of unused holds and authorized reconciliation running. Identify affected orders in `/ops/`. Claim an alert before acting. Check the original reference and current payment and mail states. Never submit a second job because of a timeout.
3. Escalate threatened deadlines immediately. At two hours without submission confirmation investigate the existing dispatch. Preserve every uncertain effect. A pending refund is unresolved. Treat a returned replacement or a disputed charge as an exception requiring a documented remedy.
4. For recovery, isolate the database copy from provider access. Verify hashes, keys, history, deletion and outstanding work. Compare with provider records before resuming the worker. Revert application binaries only to a schema-compatible version. Never restore over a live ledger or replay uncertain effects.
5. Keep external gates closed until the authorized candidate, route evidence, provider proofs, support staffing and release decisions match the [qualification record](../docs/v9/STATUS.md).
