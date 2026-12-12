# Sprint 5 Handoff — 2026-12-11 — branch `sprint-05-launch-readiness`

## Status

- [x] 5.1 pricing/tiers (`CERTIFIED_CENTS=2500`, `STANDARD_CENTS=1500`, `LAUNCH_STANDARD_OFFERED`)
- [x] 5.1 Chicago OCR/lockbox/disclosure (`CHICAGO_OCR_FLOOR=0.90`, lockboxes 6289/88298)
- [x] 5.1 allowlist BOS+CHI / Saugus qual-only (`test_sprint5_launch_readiness`, `test_launch_allowlist`)
- [x] 5.1 Task 3.3 (72h Lob module, H9 webhook backlog on contention, H12 cursor wakeup) — closure tests in `test_h9_h12_launch_closure.py`
- [x] **V5-check** `make check` exit 0 — `/var/tmp/pb-s5-make-check-post-debt.log` (**15,080** pytest passed)
- [x] Saugus pytest slice green (`tools/qualification/test_saugus_*`, cutover **2500**)
- [x] Playwright cents sync (**2500 / 1500**, arms `P2500` / `P1500`); `npm run api-types` run on closure pass
- [x] **VF-doctor** `python3 build-kit/scripts/kit.py doctor` exit 0 — `/var/tmp/pb-s5-vf-doctor.log` (`workspace_ready: true`)
- [x] **VF-qual** `make qualification-check` exit 0 — `/var/tmp/pb-s5-vf-qual-final.log`
- [x] **VF-web** `make web-check` exit 0 — `/var/tmp/pb-s5-vf-web-check-final.log`
- [x] **VF-pw** targeted Playwright exit 0 — `/var/tmp/pb-s5-vf-pw-final.log` (`pricing-assignment`, `launch1`, `destination-choice`, `service-quality`; **47** passed). Requires production build with `NEXT_PUBLIC_LIVE_API=1` served on **3001** for pricing-assignment mocks.
- [x] **VF-pw** synthetic ticket-reading harness exit 0 — `/var/tmp/pb-s5-vf-pw-vision-2.log`, evidence `/var/tmp/pb-s5-synthetic-vision-2/rehearsal.json` (`build-kit/scripts/synthetic_rehearsal.py --ticket-reading-preview`; **21** specs in `beta-ticket-vision.spec.ts`, tier locator fix for two-tier `#tierset`).
- [x] **VF-offline** exit 0 — preflight `/var/tmp/pb-s5-vf-offline-preflight.log`; offline `/var/tmp/pb-s5-vf-offline-saugus.log` (`saugus_post_login.py offline` prints success line when clean). **Replay note:** `component-replay.py` must run against sealed candidate source — use `PYTHONPATH=/var/tmp/pb-export-f50129c/backend/src` with the worktree venv when the host interpreter’s `backend/src` has drifted from pin `f50129c`.
- [ ] **VF-hosted** `[EXTERNAL: Amir window]` — not run (live Gate-1 spend)

**BOS / CHI / 72h browser specs:** no dedicated `web/tests/*` filenames; coverage is backend pytest (`test_sprint5_launch_readiness.py`, `test_launch_allowlist.py`, `test_lob_send_confirmation_timeout.py`, H9/H12 closure) inside **V5-check**.

## Final engineering gates (summary)

| Gate | Exit | Evidence |
| --- | ---: | --- |
| V5-check | 0 | `/var/tmp/pb-s5-make-check-post-debt.log` (15,080 passed) |
| VF-doctor | 0 | `/var/tmp/pb-s5-vf-doctor.log` |
| VF-qual | 0 | `/var/tmp/pb-s5-vf-qual-final.log` |
| VF-web | 0 | `/var/tmp/pb-s5-vf-web-check-final.log` |
| VF-pw (core) | 0 | `/var/tmp/pb-s5-vf-pw-final.log` |
| VF-pw (synthetic vision) | 0 | `/var/tmp/pb-s5-synthetic-vision-2/rehearsal.json` |
| VF-offline | 0 | `/var/tmp/pb-s5-vf-offline-preflight.log`, `/var/tmp/pb-s5-vf-offline-saugus.log` |
| VF-hosted | — | `[EXTERNAL: Amir]` |

## Files touched (S5 closure; frozen research paths unchanged)

**backend/** (prior commits on branch; **no further production edits** on final verification pass): H9/H12 webhook backlog + cursor wakeup; launch readiness tests; deploy `LAUNCH-ALLOWLIST.md`.

**web/tests:** Playwright **2500/1500** mocks; `beta-ticket-vision.spec.ts` certified-tier selector (`input[value="certified"]`); `pricing-assignment.spec.ts` Sprint 3.1 standard-tier title.

**docs:** this handoff, `docs/plans/post-sprint-5-plan.md`.

Frozen paths **not** modified: `research/support.py`, `procedure.py`, `route_requirements.py`, `findings.py`, `build-kit/state/guard-freeze.json`, `free-beta-policy.json`.

## External blockers (not engineering-done)

- [ ] counsel/Amir: Standard capture + Chicago consent wording
- [ ] .gov: Boston deadline/towed evidence refresh
- [ ] Amir: hosted Gate-1 (`saugus_post_login.py run`)
- [ ] standing host: alert + restore drills

## Risks for consolidation

1. **Prod `launch_allowlist`** must be set to BOS+CHI for nationwide launch (`deploy/LAUNCH-ALLOWLIST.md`); default `None` in config is not launch nationwide.
2. **VF-pw pricing-assignment** requires `NEXT_PUBLIC_LIVE_API=1` at **build** time and the same env when serving; without it, production shell shows unavailable and mocks never attach.
3. **VF-offline replay** pinned to `f50129c` export checkout; keep `/var/tmp/pb-export-f50129c` at candidate SHA for sealed scorer bytes.
4. **Branch not on `main`:** merge `sprint-05-launch-readiness` after review (`origin/main` at `c11cab2`).

## Recommended next steps

1. Fast-forward or merge `sprint-05-launch-readiness` into consolidation / `main`.
2. Schedule **VF-hosted** with Amir; archive receipt under `docs/verification/` on pass.
3. Close counsel / .gov / standing-host rows before go-live.