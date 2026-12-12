# Sprint 5 Handoff — 2026-12-11 — branch `sprint-05-launch-readiness` tip

## Status

- [x] 5.1 pricing/tiers (`CERTIFIED_CENTS=2500`, `STANDARD_CENTS=1500`, `LAUNCH_STANDARD_OFFERED`)
- [x] 5.1 Chicago OCR/lockbox/disclosure (`CHICAGO_OCR_FLOOR=0.90`, lockboxes 6289/88298)
- [x] 5.1 allowlist BOS+CHI / Saugus qual-only (`test_sprint5_launch_readiness`, `test_launch_allowlist`)
- [x] 5.1 Task 3.3 (72h Lob module, H9 webhook 200 ack) — **H12 cursor wakeup not verified in code** (handoff debt)
- [x] V5-check `make check` exit 0 — log `/var/tmp/pb-s5-make-check.log` (lint, mypy, **15078** pytest passed ~52m)
- [x] Saugus pytest slice green (`tools/qualification/test_saugus_*`, cutover **2500**)
- [x] `make test-fast` green — `/var/tmp/pb-s5-test-fast-final2.log` (**15078** passed)
- [x] VF-doctor `kit.py doctor` (`workspace_ready: true`)
- [ ] VF-qual `make qualification-check` (not run this session)
- [ ] VF-web `make web-check` (Playwright price literals still **2499/2999** in several specs)
- [ ] VF-offline `saugus_post_login.py offline` (not run this session)
- [ ] VF-pw targeted Playwright (not run this session)

## Files touched (exhaustive; no frozen research guard paths)

**backend/src/parkingbreaker:** `api/app.py`, `case_service.py`, `config.py`, `launch_cities.py`, `lob_send_confirmation_timeout.py`, `lob_send_confirmation_timeout_store.py`, `prices.py`, `retention_inventory.py`, `retention_plan.py`, `ticket_intake_service.py`, `ticket_ocr.py`, `transaction_store.py`

**backend/tests:** `fixtures/api-contract-launch1.json`, `samples.py`, `test_sprint5_launch_readiness.py` (new), and launch/pricing/intake/t14/t16/t20/t22/t24/t30/t39/stripe/support/prehold/retention/journey/payment suites (see `git diff --name-only` on commit)

**tools/qualification:** `saugus_cutover.py`, `test_saugus_cutover_target.py`, `test_saugus_post_login.py`

**docs:** `plans/five-sprint-build-plan.md` (execution state sync), this handoff

**deploy / web / data/cities_2x:** unchanged on S5 tip (S4 deploy commit `3492201` parent)

Frozen paths **not** modified: `research/support.py`, `procedure.py`, `route_requirements.py`, `findings.py` (guard SHA), `build-kit/state/guard-freeze.json`, `free-beta-policy.json`, legacy api-contract/architecture archives.

## External blockers (not engineering-done)

- [ ] counsel/Amir: Standard capture + Chicago consent wording
- [ ] .gov: Boston deadline/towed evidence refresh
- [ ] Amir: hosted Gate-1 (`saugus_post_login.py run`)
- [ ] standing host: alert + restore drills

## Open debt / risks for 20-part consolidation

1. **H12:** Worker sleep should include `MIN(non-terminal cursor next_at)` when effects outbox empty — not located/verified on tip; treat as consolidation follow-up.
2. **H9 backlog:** HTTP 200 on contention implemented; full `RevisionConflict` → `pb_webhook_backlog` persistence may be partial vs 3.3 spec — re-audit before prod.
3. **Prod `launch_allowlist=None`** vs test-injected `LAUNCH_ALLOWLIST` (fake/preview vs production composition).
4. **Playwright / web:** `web/tests/launch1.spec.ts`, `service-quality.spec.ts`, `pricing-assignment.spec.ts`, `beta-phase-gate.spec.ts`, etc. still mock **2499/2999** — blocks `make web-check` until updated + `npm run api-types`.
5. **Branch not on `main`:** `sprint-05-launch-readiness` stacked on S4; merge/rebase plan before consolidation.
6. **Chicago city JSON / disclosure copy** — confirm counsel-approved strings on consolidation branch.

## Recommended next consolidation entry points

1. Merge stack `sprint-01` → … → `sprint-05` into consolidation worktree; run `make web-check` after Playwright cent sync.
2. Close H12 with a targeted test on worker/sweep wakeup query + scheduler documentation.
3. Run VF-qual + offline Saugus; schedule VF-hosted with Amir.