# Post–Sprint 5 plan — final verification and 3.3 debt

**Worktree:** `/var/tmp/pb-sprint-05-launch`  
**Branch:** `sprint-05-launch-readiness`  
**Sprint 5 engineering todos:** all 24 completed (see Grade-S plan + Sprint 5 handoff).  
**V5-check:** green — `make check` exit 0, **15,078** pytest passed (`docs/verification/sprint-5-handoff.md`, log `/var/tmp/pb-s5-make-check.log`).

This document is the **ordered checklist** for everything after Sprint 5. It does **not** supersede [five-sprint-build-plan.md](five-sprint-build-plan.md) §1 (verification matrix) or §10 (final verification commands); it consolidates remaining gates, owners, and **Task 3.3 debt** called out in the S5.4 handoff.

**Rules (carry forward):**

- `export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"` for pytest, `make check`, and qual runs.
- Run **`make web-check` alone** — never concurrent with another Next.js build.
- No live keys, live mail, or **hosted** Gate-1 spend until **VF-hosted** and Amir’s window (**[EXTERNAL: Amir]**).
- Do not edit frozen research guard paths or `build-kit/state/guard-freeze.json` (§3 of five-sprint plan).

**Execution policy for this plan:** document-only checklist — do **not** start execution steps from this file until Amir or the consolidation lead assigns them.

**Out of scope (separate follow-on task):** regenerating the Desktop **20-part JSON review pack** (`ParkingBreaker-Codebase-review/consolidated-parts/`, schema `parkingbreaker-review-consolidation/v1`). That current-state export is not part of this plan.

---

## 0. Entry criteria

| # | Item | Owner | Status |
| --- | --- | --- | --- |
| 0.1 | [x] Sprint 5 tasks 5.1–5.4 complete; handoff pinned | Engineering | Done |
| 0.2 | [x] **V5-check** `make check` green on stacked tip | Engineering | Done (`bce33d4` / follow-up `2029cf7`) |
| 0.3 | [ ] Decide merge/rebase of `sprint-01` → … → `sprint-05` before or after final verification (branch not on `main`) | **Amir** | Open |

---

## 1. Task 3.3 engineering debt (consolidation blockers)

S5.1 marked 3.3 “present” for checklist purposes; S5.4 documents **two gaps** vs §3.3 concrete acceptance in [five-sprint-build-plan.md](five-sprint-build-plan.md). Close these **before** treating paid launch / 20-part consolidation as fully 3.3-complete.

### 1.1 H12 — cursor wakeup on `next_at`

**Spec (§3.3):** Worker sleep wake must include `MIN(non-terminal cursor next_at)` even when the effects outbox is empty.

| Step | Action | Owner |
| --- | --- | --- |
| 1.1.1 | [ ] Locate worker / scheduler sleep path (symbol anchors: effects outbox, case cursor `next_at`, non-terminal states) and compare implementation to §3.3 wording | Engineering |
| 1.1.2 | [ ] If missing or partial: implement wakeup query; document behavior in an unlocked ops/dev note if needed | Engineering |
| 1.1.3 | [ ] Add or extend a **targeted pytest** that proves the next sleep boundary respects `MIN(non-terminal cursor next_at)` with an empty outbox | Engineering |
| 1.1.4 | [ ] Re-run **V0** on new/changed tests only; if any production code changed, note whether **V5-check** must be re-run on the same commit | Engineering |

**Acceptance:** Test green; code review confirms sleep cannot oversleep past the earliest non-terminal `next_at`.

### 1.2 H9 — webhook contention and backlog persistence

**Current state (handoff):** HTTP layer returns **200** `{"received": true, …}` for busy / case-not-ready / contention scenarios suitable for provider retry semantics.

**Spec gap (§3.3):** On submission lock **`RevisionConflict`**: persist a **sanitized envelope** to webhook backlog (`BEGIN IMMEDIATE` on `pb_webhook_backlog` or equivalent); then return HTTP **200** `{"received": true, "duplicate": false}`. Unmatched Stripe `pi_` (no case / auth): metric + **200**. Full persistence path may be **thinner** than spec — re-audit required.

| Step | Action | Owner |
| --- | --- | --- |
| 1.2.1 | [ ] Trace Lob/Stripe webhook handlers: lock acquisition, `RevisionConflict`, and any backlog table writes | Engineering |
| 1.2.2 | [ ] Diff behavior against §3.3 H9 bullets (envelope shape, transaction boundary, duplicate vs new row) | Engineering |
| 1.2.3 | [ ] If backlog persistence is partial: implement missing `BEGIN IMMEDIATE` persist + sanitized envelope; keep HTTP 200 contract | Engineering |
| 1.2.4 | [ ] Ensure tests cover **RevisionConflict → backlog row** (not HTTP-layer-only mocks); extend existing webhook contention tests if present | Engineering |
| 1.2.5 | [ ] Document residual risk in handoff or consolidation notes if any provider edge case remains intentionally deferred | Engineering |

**Acceptance:** Contention test proves backlog row + 200 response; unmatched-`pi_` path emits metric + 200 per spec.

### 1.3 Task 3.3 already satisfied on tip (verify only, no debt)

| Item | Owner | Status |
| --- | --- | --- |
| 72h Lob confirmation timeout (single TX: hold + one email + operator signal; no auto re-mail/refund/cancel) | Engineering | [x] Asserted in backend tests / modules per S5 handoff |
| Saugus qual pytest slice at **2500** cents | Engineering | [x] Green on S5 tip |

---

## 2. Final verification gates (VF-*)

Run from repo root of the active worktree unless noted. **Skip re-running `make check`** if no code changed since the last green V5-check on the **same commit**; otherwise re-run V5-check from matrix §1.

### 2.1 Environment and kit

| ID | Step | Command / action | Owner | Status |
| --- | --- | --- | --- | --- |
| VF-doctor | [x] Kit / freeze integrity | `python3 build-kit/scripts/kit.py doctor` → `workspace_ready: true` | Engineering | Done (S5 session) |
| VF-env | [ ] Confirm `TMPDIR` and no concurrent Next build before web steps | `export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"` | Engineering | |

### 2.2 Qualification harness

| ID | Step | Command / action | Owner | Status |
| --- | --- | --- | --- | --- |
| VF-qual | [ ] Full qualification gate | `make qualification-check` | Engineering | Not run post–V5-check |

On failure: fix on owning sprint branch → rebase children (five-sprint plan §2) → resume from failing row.

### 2.3 Web and Playwright (VF-web + VF-pw)

**Known blocker (handoff):** Several `web/tests/*.spec.ts` files still mock **2499 / 2999** (e.g. `launch1.spec.ts`, `service-quality.spec.ts`, `pricing-assignment.spec.ts`, `beta-phase-gate.spec.ts`, and others). Paid launch constants are **2500 / 1500** (`CERTIFIED_CENTS`, `STANDARD_CENTS`, arms `P2500` / standard tier).

| Step | Action | Owner | Status |
| --- | --- | --- | --- |
| 2.3.1 | [ ] Sync Playwright mocks and assertions to **2500 / 1500** (and `P2500` / standard arm names where applicable) | Engineering | |
| 2.3.2 | [ ] Regenerate types if API contract changed: `npm run api-types` (from `web/` per project convention) | Engineering | |
| 2.3.3 | [ ] **VF-web** — run **alone** | `make web-check` | Engineering | |
| 2.3.4 | [ ] **VF-pw** — targeted Playwright (full suite or critical subset per §10): | Engineering | |
| | | • `beta-ticket-vision.spec.ts` (provider outage / REFUSED path) | | |
| | | • `launch1.spec.ts` (pricing / generated constants) | | |
| | | • `pricing-assignment.spec.ts` | | |
| | | • Sprint 3 BOS / CHI / 72h specs (as authored in S3–S5) | | |

### 2.4 Offline Gate-1 (VF-offline)

| ID | Step | Command / action | Owner | Status |
| --- | --- | --- | --- | --- |
| VF-preflight | [ ] Runner syntax preflight | `python3 tools/qualification/runner_syntax_preflight.py` | Engineering | |
| VF-offline | [ ] Offline Saugus dry run | `backend/.venv/bin/python -IB tools/qualification/saugus_post_login.py offline` | Engineering | |

**Note:** S5 already ran the **pytest slice** (`tools/qualification/test_saugus_*`, cutover **2500**). VF-offline is the **script** dry run, distinct from pytest.

### 2.5 Hosted Gate-1 (VF-hosted) — **[EXTERNAL: Amir]**

| ID | Step | Command / action | Owner | Status |
| --- | --- | --- | --- | --- |
| VF-hosted-prep | [ ] Amir confirms window, spend caps, and cleared Run 11 markers | **Amir** | |
| VF-hosted-run | [ ] Live Gate-1 | `tools/qualification/saugus_post_login.py run` (only after approval) | **Amir** + Engineering observe |
| VF-hosted-receipt | [ ] Archive receipt under `docs/verification/`: C1 certified offer, C2 non-owner stop before hold, **zero** Stripe/Lob spend | Engineering | |

**Do not** execute VF-hosted without Amir’s explicit window and approval (live spend invariant, five-sprint plan §3).

---

## 3. Recommended execution order

Execute in this sequence unless a fix forces a rewind (see §4).

1. **§1.1 H12** and **§1.2 H9** (debt closure + targeted tests).  
2. If code changed: **V5-check** or minimal targeted pytest per matrix.  
3. **§2.3** Playwright cent sync → **VF-web**.  
4. **VF-qual** (`make qualification-check`).  
5. **VF-preflight** + **VF-offline**.  
6. **VF-pw** targeted specs (can overlap with 2.3.3 if `make web-check` already runs Playwright — follow Makefile; do not double-build Next).  
7. **VF-hosted** only with **Amir** (§2.5).  
8. **§0.3** stack merge to consolidation / `main` when gates and external sign-offs allow.

---

## 4. On failure

1. Identify failing **VF-* ID** or debt step (§1).  
2. Fix in the correct **sprint branch** worktree if the bug predates S5; otherwise fix on `sprint-05-launch-readiness` (or consolidation branch after merge).  
3. Rebase child worktrees per [five-sprint-build-plan.md](five-sprint-build-plan.md) §2.  
4. Resume from the **lowest** failing matrix row (do not skip VF-qual because web-check passed, etc.).

---

## 5. External blockers (not VF commands)

These do not replace engineering gates but **block go-live** and consolidation sign-off:

| Item | Owner | Status |
| --- | --- | --- |
| Counsel / Amir: Standard capture + Chicago consent wording | **Amir** / counsel | [ ] |
| Boston deadline / towed evidence refresh (.gov capture) | **Amir** / ops | [ ] |
| Prod `launch_allowlist=None` vs test-injected `LAUNCH_ALLOWLIST` documented for production composition | Engineering + **Amir** | [ ] |
| Standing host: alert + quarantined restore drills (VF-ops, post-deploy) | **standing host** | [ ] |

---

## 6. Completion definition

Post–Sprint 5 work is **engineering-complete** for launch consolidation when:

- [ ] §1.1 H12 and §1.2 H9 acceptance checkboxes are satisfied.  
- [ ] VF-qual, VF-web, VF-offline, and VF-pw steps in §2 are green on the chosen consolidation commit.  
- [ ] VF-hosted receipt archived **or** explicitly deferred with Amir’s written waiver for a later window.  
- [ ] Handoff / consolidation entry updated with commit SHA and log paths (mirror `docs/verification/sprint-5-handoff.md` style).

---

## References

- [five-sprint-build-plan.md](five-sprint-build-plan.md) — §1 verification matrix, §3.3 acceptance, §10 final verification commands  
- [../verification/sprint-5-handoff.md](../verification/sprint-5-handoff.md) — V5-check evidence, VF gaps, debt list  
- [../BETA-READINESS.md](../BETA-READINESS.md) — release evidence (if present on branch)  
- Cursor plan UI: `five_sprint_build_plan_ac5a5138.plan.md` — mark `final-verification` when §2 completes