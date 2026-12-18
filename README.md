# Parking Breaker LA · v9

**Controlled-launch parking citation contest preparation & mail dispatch for Los Angeles Metro issuers.**

> **Current status:** `main` is verified locally (**275 tests passing**, Ruff clean) with **sales and live mailing closed** pending Milestone 1 (supervised Santa Monica pilot) evidence and signed owner release. Legacy v8 history is preserved at [`archive/v8-main`](https://github.com/venomason/ParkingBreaker/tree/archive/v8-main).

---

## Overview

Parking Breaker LA v9 prepares and dispatches written administrative parking citation contest packets while keeping **deterministic code—not language models—in control of eligibility, deadlines, pricing, mailing addresses, and release gates**.

- **DeepSeek Flash reader (`deepseek-flash`):** Consent-gated optical transcription with source-excerpt validation and a strict **8,000-token input budget** enforced before any provider call.
- **Deterministic LA Metro policy engine:** Explicit per-issuer profiles, California business-day intake windows, zero-charge deterministic refusals (e.g., Torrance), and dual-agency stops.
- **Provenance & SSRF-hardened office checks:** Pinned HTTPS official sources, redirect/media-type/size/wall-clock bounds, section digest matching, and LA-day freshness verification.
- **Payment & mail separation:** Stripe temporary authorization holds paired with Lob print/mail dispatch, idempotent worker leases, and Ed25519-signed release verification.
- **Audit & articulation foundation:** Append-only `AiCall` and `ArticulationRecord` models, retention-safe `sweep`, and deterministic `articulation_check` rules (unit-tested; statement flow remains **verbatim-only** until wired).

```mermaid
flowchart LR
    A["Ticket Upload"] --> B["DeepSeek Reader<br/>(8k token cap, excerpt check)"]
    B --> C["Deterministic Policy &<br/>Pinned Office Provenance"]
    C -->|"Ineligible / Refusal"| D["$0 Refusal<br/>(No Mail)"]
    C -->|"Eligible"| E["Customer Review &<br/>Explicit Approval"]
    E --> F["Stripe Hold &<br/>Lob Dispatch"]
    F --> G["Qualifying Scan &<br/>Capture / Reconciliation"]
```

---

## Repository Layout

| Path | Purpose |
| --- | --- |
| [`v9/`](v9/README.md) | Django 5.2 / Python 3.12 application, TypeScript/CSS assets, `ops/` scripts, and `qa/` verification harnesses |
| [`docs/v9/LAUNCH-PATH.md`](docs/v9/LAUNCH-PATH.md) | Ordered operational path to Milestone 1 (supervised Santa Monica pilot) |
| [`docs/v9/ONE-MIND.md`](docs/v9/ONE-MIND.md) | Policy index & decision-grill authority |
| [`docs/v9/STATUS.md`](docs/v9/STATUS.md) | Qualification record & historical build snapshots |
| [`docs/v9/build-kit/issuers.la-metro.json`](docs/v9/build-kit/issuers.la-metro.json) | Issuer rules, pinned review sources, and release flags |
| [`docs/v9/OWNER-RELEASE.json`](docs/v9/OWNER-RELEASE.json) | Unsigned release template (external Ed25519 signature required for live) |

---

## Quick Start (Local Demo)

Requires **Linux x86-64**, **Python 3.12** (`uv`), **Node 24** (`npm`), **OpenSSL 3**, **Poppler** (`pdftoppm`, `pdftotext`), and DejaVu Sans fonts. Keep the checkout on a short path so the PostgreSQL Unix socket path stays within OS limits.

```sh
cd v9
./ops/bootstrap
./ops/demo
```

Open **`http://127.0.0.1:8799/`** for the local fictional-only preview (`Santa Monica`, `Beverly Hills`, and `Torrance` refusal paths). Stop with `Ctrl+C`, and stop PostgreSQL with `./ops/postgres stop`.

---

## Verification & Quality Gates

Run all checks from `v9/`:

```sh
# Full local verification (assets, Ruff format/lint, migration check, 275 tests, Poppler print check, TLS drill, readiness)
./ops/verify

# Standalone checks
.venv/bin/ruff format --check orders pb qa ops manage.py --exclude orders/migrations
.venv/bin/ruff check orders pb qa ops manage.py --exclude orders/migrations
PB_MODE=demo .venv/bin/python -B manage.py test --noinput
PB_MODE=demo .venv/bin/python -B manage.py readiness
```

- See [`v9/README.md`](v9/README.md) for isolated concurrent previews, Playwright 3-browser E2E (`chromium`, `webkit`, `firefox`), restore drills, sandbox Stripe/Lob trials, and the private deployment runbook.

---

## Key Application Modules

| Module | Responsibility |
| --- | --- |
| `v9/orders/policy.py` | Issuer eligibility, exclusions, notice matching, LA business dates, and live gates |
| `v9/orders/sources.py`, `v9/orders/offices.py` | SSRF-hardened source fetching, pinned URL/section digests, quote and freshness verification |
| `v9/orders/llm.py`, `v9/orders/reader.py` | Single-attempt DeepSeek gateway, 8k token cap, strict JSON/usage validation, excerpt checks |
| `v9/orders/ai_log.py`, `v9/orders/articulation_check.py` | Immutable `AiCall`/`ArticulationRecord` audit logging and deterministic restatement fidelity checks |
| `v9/orders/billing/` | Fail-visible pre-flight balance checks, shortfall queueing, and circuit breakers |
| `v9/orders/models.py`, `v9/orders/service.py` | Order revisions, frozen approvals, duplicate prevention, and append-only audit records |
| `v9/orders/packets.py`, `v9/orders/vault.py`, `v9/orders/lob.py` | Encrypted artifact storage, PDF rendering/print checks, and guarded Lob dispatch |
| `v9/orders/worker.py`, `v9/orders/providers.py`, `v9/orders/recovery.py` | Leased background worker, effect gates, and reconciliation |
| `v9/orders/release.py`, `v9/qa/release.py` | Deterministic candidate fingerprinting and Ed25519 detached owner-release verification |

---

## Release & Safety Boundaries

- **Sales remain closed** until Milestone 1 verification receipts match the final candidate fingerprint, external `TIME` / `DATA` / counsel gates are closed, and an external Ed25519 `OWNER-RELEASE.json` signature is provisioned.
- **Mail-piece rule (`V9-NO-OPERATOR-ADDRESS-ON-MAIL`, `V9-MAIL-NO-REJECTION-GROUNDS`):** the mailed item is the customer’s own submission, not ParkingBreaker’s or Neural Draft’s. No Neural Draft LLC or other operator/business address, name, letterhead or footer may appear anywhere on the physical mail piece; the envelope sender and letter reply address are the customer’s own address supplied per order. Construct the piece for replicability and defensibility with no procedural rejection grounds (plain black-and-white personal letter, no bulk-mail indicia, commercial cover/address page, color, corporate template or third-party fulfillment marks). There is no operator `PB_RETURN_ADDRESS`; setting it fails readiness. See `v9/AGENTS.md`.
- **No secrets or real customer PII** belong in the repository; runtime keys and database credentials are supplied exclusively via the environment/secret manager (`PB_*`).
