# Cursor and agent onboarding

Read [AGENTS.md](../AGENTS.md) first for workflow, models, and invariants. This page orients new sessions on **architecture** and **where to edit** without loading the full consolidation export.

**Integration line:** `main` at the time of your session (`git rev-parse HEAD`). A December 2026 consolidation audit used snapshot `b028a5d`; newer merges (MiniMax research, Flash key setup) may be ahead of that audit—always trust the Git tree you are building.

## What ParkingBreaker does

Clerical citation processing for municipal parking contests: the customer confirms ticket facts and wording; the system verifies official filing rules; the customer adopts an exact statement and packet; Certified Mail (or qualified First-Class beta paths) goes through Lob. **Not a law firm:** no legal advice, no win promises, no injected statutes.

## Two invariants

1. **Clerical boundary** — `appeal/proofread.py` (`BANNED_PHRASES`), byte-for-byte adoption (`appeal/adoption.py`), no selectable legal references (`appeal/references.py`).
2. **Fail-closed mail and research** — verified quotes and procedure, route freshness before checkout, lockbox filtering (`address_policy.py`), stops with stable reason keys (e.g. `HardStop.S2`). Frozen guard hashes: `build-kit/state/guard-freeze.json`.

## Case lifecycle (backend)

States in `case_state.py` include `INTAKE` → `RESEARCHING` → `NEEDS_CUSTOMER` → `DRAFTING` → `AWAITING_ADOPTION` → `FROZEN` → mail/postal states → `STOPPED_NO_CHARGE` when the route cannot be verified.

HTTP entry: `backend/src/parkingbreaker/api/` (`app.py`, `service.py`). Production logic in `case_service.py` with test parity in `api/fakes.py`.

## Subsystems map

| Area | Path |
|------|------|
| Research / filing | `backend/src/parkingbreaker/research/` (`run.py`, `extractor.py`, `findings.py`, `fulfilment.py`) |
| Appeal / PDF | `backend/src/parkingbreaker/appeal/` |
| Money | `transaction_store.py`, `payment_coordinator.py`, `ledger.py`, `paid_capture_evidence.py` |
| Mail | `lob_submission.py`, `lob_webhook.py`, `returned_mail.py` |
| Web journey | `web/app/`, `web/components/`, legal copy `web/lib/legal.ts` |
| Launch rehearsal | `tools/qualification/` (Saugus post-login, teardown, rollback CLIs) |
| Synthetic browser | `build-kit/scripts/synthetic_browser_matrix.py`, `synthetic_rehearsal.py` |

## Tests and evidence

- Backend tests outnumber src modules; milestone files `test_t14_*` … `test_t75_*` cover recovery, mail timing, research reuse, returned mail, disputes. Extend the closest milestone test when touching those domains.
- `docs/verification/*.json` are **immutable receipts**—add new dated files, do not rewrite old ones.
- Bench issuers: `docs/bench/answer-key.jsonl` requires `owner_signed_at` before treating rows as qualified for paid expansion (post-launch governance).

## Consolidation tool (read-only context)

`tools/consolidate-codebase.py` builds a deterministic text snapshot from `git ls-files`. Excludes `legacy/`, lockfiles, and binaries; catalogs excluded paths in the manifest. Use for offline architecture review, not as proof a build passed tests.

## Legacy archive

`legacy/` holds moved specs and old handoffs (`legacy/manifest.json` records SHA-256). Regression tests may still cite archived paths—do not delete the tree.

## Launch read order

1. [HANDOFF.md](../HANDOFF.md) — pin, runner, ordered next steps  
2. [BETA-READINESS.md](BETA-READINESS.md#one-order-release-decision) — GO/NO-GO  
3. [ROADMAP.md](ROADMAP.md) — gate you are closing  
4. Named source + tests for that gate only  