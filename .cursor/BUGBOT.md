# Bugbot review rules — ParkingBreaker

Review **application code** first. Prefer findings in `backend/src/` and `web/` over docs, plans, or historical dumps.

## Scope

- **PRs into `main` only** (dashboard base-branch filter). Feature→feature PRs are out of scope.
- **Primary review surfaces**
  - `backend/src/parkingbreaker/**` — FastAPI, case/payment/OCR/Lob, stores, workers
  - `web/app/**`, `web/components/**`, `web/lib/**` — Next.js customer UI and API client
  - `backend/tests/**`, `web/tests/**` — only when they assert wrong behavior or hide a bug
  - `deploy/**`, `compose*.yaml`, Cloud Build — only for security/misconfig that would ship
- **Deprioritize / skip unless clearly broken**
  - `docs/**`, `legacy/**`, `docs/verification/**` receipts, consolidated review packs
  - Pure markdown / plan / handoff wording with no executable impact
  - Generated OpenAPI/`api-types` churn with no semantic contract change

## Goal

Find **real defects** in shipping code. High confidence only. Fewer comments, stronger ones.

## Always report (code)

### Correctness

- Wrong control flow, missed edge cases, race conditions, OFD/lock or cursor wakeup mistakes
- Pricing / tier bugs: launch offer is **$25 Certified (`2500` / `P2500`)** and **$15 Standard (`1500`)** when offered — not retired multi-arm visitor experiment arms
- Fail-closed regressions: missing `service_phase`, allowlist, OCR floor, destination verification, packet approval mismatch
- Webhooks that drop work, ack incorrectly, or skip backlog on `RevisionConflict`
- 72h Lob hold-and-escalate: timeout email + hold; **no** automatic re-mail / refund / cancel on missing send confirmation

### Security

- Authn/authz gaps, CSRF, secret leakage, SSRF, injection, unsafe deserialization
- Provider keys or customer PII in logs, client bundles, or error payloads
- Over-privileged deploy / IAM / ingress exposure

### Dead code & contracts

- Unreachable branches that mask bugs or leave insecure paths live
- Backend schema ↔ `web/lib/api.ts` / OpenAPI mismatches that break the customer journey
- UI that gates on retired pricing or prototype paths when `NEXT_PUBLIC_LIVE_API=1`

### Dependencies

- Vulns that affect runtime in `backend/` (Python/uv) or `web/` (Node/npm)

## Never report (suppress)

- Style, formatting, naming, import order, “prefer const”, comment tone
- Refactors or “could be cleaner” without a concrete bug
- Test-coverage nagging unless the change breaks an invariant
- Docs-only / plan-only suggestions
- Speculative micro-optimizations
- Nitpicking frozen research / verification JSON blobs

## How to comment

- Point at the **executable** path (`file:line` in `backend/src` or `web/`).
- State the failure mode a customer or money/mail path would hit.
- If unsure it is a real bug or security issue, **do not comment**.
- One finding per distinct issue; no stacked nits.

## Autofix / vulnerability remediation (dashboard)

- Scan **Python** (`backend/`, `pyproject.toml` / uv) and **TypeScript** (`web/`, lockfile).
- Open remediation PRs as **draft** only; **never** auto-merge.
