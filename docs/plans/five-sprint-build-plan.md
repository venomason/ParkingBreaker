---
name: "Five Sprint Build Plan"
overview: "Grade-S stacked execution: S1 hygiene; S2 OCR/outage; S3 Boston/Chicago $25/$15 + ops; S4 deploy harden; S5 verify + make check; then final verification + hosted Gate-1. External sign-offs tagged separately from engineering done."
todos:
  - id: "s1-push"
    content: "Sprint 1: push sprint-01-hygiene to origin (code 1.1-1.4 done)"
    status: completed
  - id: "s2-worktree"
    content: "Sprint 2: worktree sprint-02-ocr-resilience from sprint-01-hygiene"
    status: completed
  - id: "s2-gemini-usage"
    content: "Sprint 2.1: llm_gemini._read_usage thought-token billing + tests authored"
    status: completed
  - id: "s2-router-failover"
    content: "Sprint 2.2: RoutedTicketReader primary LlmProviderError -> secondary + primary_failed"
    status: completed
  - id: "s2-config-secondary"
    content: "Sprint 2.3: config Gemini secondary when secondary_preset != vision_preset"
    status: completed
  - id: "s2-outage-manual"
    content: "Sprint 2.4: provider_outage_manual REFUSED path + schema/web/api-types + tests authored"
    status: completed
  - id: "s2-gate1-prep"
    content: "Sprint 2.5: Saugus runner readiness note (no hosted run)"
    status: completed
  - id: "s3-worktree"
    content: "Sprint 3: worktree sprint-03-two-city-launch from sprint-02 tip"
    status: completed
  - id: "s3-pricing"
    content: "Sprint 3.1: $25/$15, LAUNCH_STANDARD_OFFERED, capture rules, policy fingerprint, Step4Offer"
    status: completed
  - id: "s3-cities"
    content: "Sprint 3.2: Boston+Chicago allowlist/rules; Chicago OCR>=0.90 or CUSTOMER_DIRECTED; Saugus qual-only"
    status: completed
  - id: "s3-72h-h9-h12"
    content: "Sprint 3.3: 72h Lob hold+email+alert one TX; H9 webhook 200; H12 cursor wakeup; tests authored"
    status: completed
  - id: "s4-worktree"
    content: "Sprint 4: worktree sprint-04-deploy-hardening from sprint-03 tip"
    status: completed
  - id: "s4-reboot"
    content: "Sprint 4.1: Automatic-Reboot false + reboot-required health surface; tests authored"
    status: completed
  - id: "s4-caddy"
    content: "Sprint 4.2: Caddyfile 8-path @private + security headers; topology assertion"
    status: completed
  - id: "s4-compose"
    content: "Sprint 4.3: production caddy no-new-privileges; private-vm drop NET_BIND_SERVICE"
    status: completed
  - id: "s4-support"
    content: "Sprint 4.4: SupportCommsService + PB_SUPPORT_INTAKE_SECRET in config.py"
    status: completed
  - id: "s5-worktree"
    content: "Sprint 5: worktree sprint-05-launch-readiness from sprint-04 tip"
    status: completed
  - id: "s5-verify-s3"
    content: "Sprint 5.1: verify S3 launch checklist; gap-fill unlocked files only"
    status: completed
  - id: "s5-tests-gate1"
    content: "Sprint 5.2: test_sprint5_launch_readiness + Saugus slice; runner cents sync"
    status: completed
  - id: "s5-checkpoint"
    content: "Sprint 5.3: make check checkpoint; fix unlocked files"
    status: in_progress
  - id: "s5-handoff"
    content: "Sprint 5.4: fill handoff template (status, files, consolidation debt)"
    status: pending
  - id: "final-verification"
    content: "Final: doctor, qual, web-check, Playwright, offline+hosted Gate-1 (Amir)"
    status: pending
isProject: false
---

# Five-Sprint Build Plan (Grade-S Execution Spec)

**Product scope (immutable):** Boston (MA) + Chicago (IL) paid launch; Saugus (MA) Gate-1 validation only; **$25 Certified** default / **$15 Standard** (no-guarantee) tier; Chicago appeals require **OCR confidence ≥ 0.90** (unedited) **or** customer-directed address with **explicit no-refund / consent disclosure**; then hand off to **20-part codebase consolidation**.

**Do not edit repository code until Agent execution is approved.** This document is the sole execution contract.

---

## 0. Execution state (2026-12-11)

| Line | Location | Status |
| --- | --- | --- |
| **Sprint stack** | See §2 | S1–S4 committed; **S5 verify in progress** (uncommitted on worktree) |
| S1 | `sprint-01-hygiene` → `/var/tmp/pb-sprint-01-hygiene` @ `c11cab2` | Pushed; S1 `make check` green (15,072 tests) |
| S2 | `sprint-02-ocr-resilience` → `/var/tmp/pb-sprint-02-ocr` @ `688d6c8` | Done |
| S3 | `sprint-03-two-city-launch` → `/var/tmp/pb-sprint-03-launch` @ `7194d71` | Done |
| S4 | `sprint-04-deploy-hardening` → `/var/tmp/pb-sprint-04-deploy` @ `3492201` | Done |
| S5 | `sprint-05-launch-readiness` → `/var/tmp/pb-sprint-05-launch` | 5.1–5.2 done; **5.3 `make test-fast`/`make check` open** |
| Desktop | `fix/make-check-green` | Parallel lint only — **never merge into sprint stack mid-flight** |
| Overlay | `/var/tmp/pb-export-f50129c` + `origin/backup/pb-export-f50129c-uncommitted-20261209` | Rescued; do not delete |

**S1 → S2 transition:** [x] Done (`c11cab2` on `origin/main` / `sprint-01-hygiene`).

---

## 1. Verification matrix (authoritative)

Always: `export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"`.

| ID | When | Command / action | Why | Blocks stacking next sprint? |
| --- | --- | --- | --- | --- |
| **V0** | Any sprint, **debug only** | Targeted `uv run pytest <paths>` (≤ few modules) | Isolate a failing assertion while coding | No |
| **V1-author** | S1–S4 end of each task | Author/update tests; **do not** run full suite | Keep bisectable commits without burning CI time | No |
| **V1-push** | End of S1 | `git push -u origin sprint-01-hygiene` | Offsite durability of freeze repair | **Yes** (S1 only) |
| **V2-prep** | End of S2 | Confirm Saugus runner tolerates new `escalation` literals; write operator note | Hosted Gate-1 readiness | No |
| **V5-slice** | S5 Task 5.2 (optional before V5-check) | `pytest` launch + Saugus slice (§8) | Cheap fail-fast before full suite | No |
| **V5-check** | S5 Task 5.3 **required** | `make check` on S5 worktree | First full lint+backend gate on stacked tip | Yes for final verification |
| **VF-doctor** | Final verification | `python3 build-kit/scripts/kit.py doctor` | Freeze / kit integrity (S1 gate) | — |
| **VF-qual** | Final | `make qualification-check` | Qual harness | — |
| **VF-web** | Final | `make web-check` (**alone**, never concurrent Next build) | Frontend + generated types | — |
| **VF-pw** | Final | Playwright specs authored in S2–S5 | Browser regressions | — |
| **VF-offline** | Final | `saugus_post_login.py offline` + `runner_syntax_preflight.py` | Gate-1 dry run | — |
| **VF-hosted** | Final | `saugus_post_login.py run` | Live Gate-1 — **[EXTERNAL: Amir window]** | — |
| **VF-ops** | Post-deploy (not code sprint) | Phone outage drill; quarantined restore | ROADMAP Alerts & Rollback — **[EXTERNAL: standing host]** | — |

**Rules of engagement**

- S1–S4: **prefer author-only** tests. **V0 targeted pytest is allowed** when a task cannot proceed without knowing pass/fail of that task’s modules. Do **not** run `make check`, `make web-check`, `make qualification-check`, `kit.py doctor`, full Playwright, or hosted Gate-1 during S1–S4.
- S5: **V5-check required**. V5-slice recommended before V5-check.
- Final: skip re-running `make check` if V5-check just passed on the **same commit**; re-run if any fix landed after.
- Line numbers in older notes are **hints only**. Locate work by **symbol / constant / file path** (§3).

---

## 2. Worktrees, commits, failure recovery

### Conventions

| Sprint | Branch | Worktree path | Create from |
| --- | --- | --- | --- |
| 1 | `sprint-01-hygiene` | `/var/tmp/pb-sprint-01-hygiene` | `main` / export overlay (exists) |
| 2 | `sprint-02-ocr-resilience` | `/var/tmp/pb-sprint-02-ocr` | `sprint-01-hygiene` |
| 3 | `sprint-03-two-city-launch` | `/var/tmp/pb-sprint-03-launch` | `sprint-02-ocr-resilience` |
| 4 | `sprint-04-deploy-hardening` | `/var/tmp/pb-sprint-04-deploy` | `sprint-03-two-city-launch` |
| 5 | `sprint-05-launch-readiness` | `/var/tmp/pb-sprint-05-launch` | `sprint-04-deploy-hardening` |

```bash
# Pattern (example S2):
git -C /var/tmp/pb-sprint-01-hygiene worktree add -b sprint-02-ocr-resilience \
  /var/tmp/pb-sprint-02-ocr sprint-01-hygiene
```

- **One commit per task** (e.g. `s3-pricing`, `s4-caddy`). Message = task id + one-line why.
- Work only inside the active sprint worktree. Do not commit Desktop `fix/make-check-green` into the stack.

### Recovery when an earlier sprint needs a fix

1. Identify owning sprint `N` (commit / task id).
2. Check out worktree for `sprint-0N-…`. Cherry-pick or amend **only if** that commit is not yet depended on by children **and** not pushed; otherwise **new fix commit** on `N`.
3. Rebuild children with **rebase onto parent tip** (not merge):

```bash
# After fix commit on sprint-0N:
git -C /var/tmp/pb-sprint-0N-… push origin sprint-0N-…   # if already tracking
# For each child M = N+1 … 5, in order:
git -C /var/tmp/pb-sprint-0M-… rebase sprint-0(M-1)-…
# Resolve conflicts in child worktree; continue rebase; re-run V0/V5 as needed
```

4. Never force-push `main`. Force-push sprint branches only if Amir explicitly allows and branch is not shared beyond this machine.
5. Re-run verification from the **lowest** failing matrix row upward.

---

## 3. Safety invariants (never waive)

| Invariant | Rule |
| --- | --- |
| Frozen R1 | No edits to `backend/src/parkingbreaker/research/{support,procedure,route_requirements,findings}.py` except **S1 only**: remove four `# pb-margin:` lines from `findings.py` |
| Freeze file | No edits to `build-kit/state/guard-freeze.json` |
| Answer keys / beta policy | No edits to answer keys or `free-beta-policy.json` |
| Legacy docs pinned by tests | Do not delete `legacy/backend/docs/api-contract.md` or `legacy/docs/architecture-v8.md` |
| Lifecycle fencing | Preserve `deploy/lifecycle.sh` stop-before-start, `RESTORE_QUARANTINE.json` refusal, directory-FD flock single-writer |
| Support PII | `support_comms.py`: PB-XXXXX lookup only — never log citation, plate, street, agency name |
| TMPDIR | `/var/tmp/pb-qual-tmp` for pytest / `make check` |
| Web builds | Single `make web-check`; never concurrent with another Next build |
| Spend caps | Extraction ceiling **25¢**/call (`DEFAULT_EXTRACTION_CEILING_CENTS`); intake reading subject cap **50¢** (`WORKER_CAPS_CENTS` / intake reading) |
| Live spend | No live keys, live mail, or paid hosted runs until **VF-hosted** |
| P01 / clerical | Mandatory OCR attempt; literal vs adopted facts; no O/0 guessing; edits invalidate confirmations; never mutate customer statements |

**Symbol anchors (prefer these over line numbers):** `_read_usage`, `RoutedTicketReader.extract`, `TicketIntakeService.request_reading`, `LAUNCH_STANDARD_OFFERED`, `LAUNCH_ALLOWLIST`, `CERTIFIED_CENTS` / `STANDARD_CENTS`, `_refuse_payment_address`, `mailing_gate`, `create_app`, `SupportCommsService`, `Unattended-Upgrade::Automatic-Reboot`, Caddy `@private`.

---

## 4. External vs engineering done tags

Items tagged **`[ENGINEERING]`** can be marked done when code + authored tests exist (and V5-check / VF rows as applicable).

Items tagged **`[EXTERNAL]`** do **not** block engineering “done”; they block **go-live / counsel / hosted pass**. Track them in Sprint 5.4 handoff as open until cleared.

| Tag | Examples |
| --- | --- |
| `[ENGINEERING]` | Price constants, UI toggle, allowlist hosts, Chicago OCR/lockbox code, 72h TX, Caddy, SupportComms wiring, pytest |
| `[EXTERNAL: counsel/Amir]` | Policy fingerprint owner record; public terms for Standard capture-on-`SubmitConfirmed`; Chicago `CUSTOMER_DIRECTED_UNVERIFIED` vs “retired consent” wording in CUSTOMER-CHOICE-RULES / ROADMAP |
| `[EXTERNAL: .gov evidence]` | Boston mailed-deadline / towed-window re-verify from fresh captured `.gov` page before enablement |
| `[EXTERNAL: Amir Gate-1 window]` | Hosted `saugus_post_login.py run` |
| `[EXTERNAL: standing host]` | Phone outage drill; quarantined backup restore |

---

## 5. Sprint 1 — Repo hygiene, freeze repair `[ENGINEERING]`

**Baseline:** `main` @ `e430ccf` + `/var/tmp/pb-export-f50129c`.  
**Worktree:** `/var/tmp/pb-sprint-01-hygiene` (`sprint-01-hygiene`).

| Task | Done when |
| --- | --- |
| **1.1 H4** Rescue export | Keepers committed on named branch; `origin/backup/pb-export-f50129c-…` exists; `/var/tmp/pb-repo-backup.bundle` exists |
| **1.2 H5** Freeze SHA | `findings.py` SHA = `98feed0b128b04d1e4d765a577efef9c0eb326423a38e419b845bbedf2049350`; note relocated out of frozen file |
| **1.3 H11** Tripwire | `test_frozen_research_guards_match_guard_freeze_json` in `backend/tests/test_policy_record.py` |
| **1.4 H17a** Lint + npm | Ruff/mypy debt cleared on branch; `npm ci` in relevant `web/` |

**Status:** 1.1–1.4 done (`abcaf5b`, `4669f7c`). **Remaining:** V1-push.

**S1 gate commands** (VF-doctor / VF via `make check` later — not required to stack S2):

```bash
python3 build-kit/scripts/kit.py doctor
make check && make qualification-check && make web-check
```

---

## 6. Sprint 2 — OCR resilience, outage fallback, Gate-1 prep `[ENGINEERING]`

**Worktree:** `/var/tmp/pb-sprint-02-ocr` from `sprint-01-hygiene`.

### 2.1 Gemini thought-token usage — `llm_gemini._read_usage` (H1a)

- Accept `total_tokens >= prompt + completion`; reject only when total is **below** sum (plus existing `_count` invalids).
- Surplus billed as **output** tokens so cost ledgers stay honest.
- Optional `completion_tokens_details.reasoning_tokens`: validate if present; never reject solely for absence.
- **Tests authored:** `backend/tests/test_llm_gemini.py`.

### 2.2 Secondary on primary provider failure — `RoutedTicketReader.extract` (H1b)

- On `LlmProviderError` (incl. `LlmUnusableResponse`), if secondary configured and budget remains, call secondary; set `escalation="primary_failed"` on success.
- Do not escalate on `LlmBudgetExceeded`, `TicketVisionInputError`, `UnboundableRequestError`.
- Secondary fail → re-raise **primary** error; secondary refuse → `escalation="manual"`.
- Schema/web: add `primary_failed` to escalation unions; banner in `TicketFactReview`.
- **Tests authored:** `test_ticket_ocr.py`, observability expectations as needed.

### 2.3 Distinct Gemini secondary — `config` OCR assembly (H1c)

- Wire secondary when `secondary_preset != vision_preset` (and existing non-fake / key checks), not “never if primary is gemini-*”.
- **Tests authored:** `test_config.py` OCR escalation parametrization.

### 2.4 Total outage → manual — `TicketIntakeService.request_reading` (H1d)

- On residual `LlmProviderError` after router: durable `ClaimStatus.REFUSED`, `escalation="provider_outage_manual"`, HTTP **200** (not 409).
- Web copy for outage path; `npm run api-types` after schema change (codegen, not a gate).
- **Tests authored:** intake service/API tests; Playwright case in `beta-ticket-vision.spec.ts` (run at VF-pw).

### 2.5 Gate-1 prep `[ENGINEERING]` / note for `[EXTERNAL: Amir Gate-1 window]`

- Confirm qualification runners tolerate new escalations; adapt only if they treat `refused` as hard fail incorrectly.
- Operator note: clear Run 11 markers (`HANDOFF.md`), regenerate `source.tar.gz` from S2+ tip, test keys, `PB_PAID_COHORT_CAP=0`. **No hosted run here.**

---

## 7. Sprint 3 — Two-city launch build `[ENGINEERING]` (+ external tags)

**Worktree:** `/var/tmp/pb-sprint-03-launch` from `sprint-02-ocr-resilience`.  
**S3 builds product; S5 verifies.** Prefer helpers in new `launch_cities.py` + unlocked modules only.

### 3.1 Pricing & tiers — `$25` / `$15`

| Artifact | Target |
| --- | --- |
| `prices.CERTIFIED_CENTS` / `STANDARD_CENTS` | `2500` / `1500` |
| `ALLOWED_PRICE_CENTS` / `PRICE_ARMS` | Launch two-tier (retire T56 three-arm assignment) |
| `service_policy.LAUNCH_STANDARD_OFFERED` | `True` |
| `policy_record` + fingerprint | Update `[ENGINEERING]`; owner acknowledgment `[EXTERNAL: counsel/Amir]` |
| Capture | Certified: existing USPS-scan / near-expiry. Standard: capture on Lob `SubmitConfirmed` + PDF/envelope SHA; no scan-based delivery-guarantee auto-refund for Standard |
| `Step4Offer` | Both radios; authorize uses **selected** tier cents; Standard “no guarantee” copy |
| Web prices | `export-prices.py` → `web/lib/prices.ts`; update Playwright literals |

### 3.2 Boston + Chicago (+ exclusions)

| City | Engineering done | External |
| --- | --- | --- |
| **Allowlist** | `LAUNCH_ALLOWLIST` = Boston + Chicago hosts (`boston.gov`, `cityofboston.gov`, `chicago.gov`, `parkingtickets.chicago.gov`); update `test_launch_allowlist.py`. Saugus **not** on paid list. Prod may keep `config` `launch_allowlist=None` (nationwide); tests inject allowlist. | — |
| **Boston** | Fail-closed mail eligibility (P.O. Box 55800 / 21-day math via city data + unlocked policy); towed pre-hold stop if missing | Fresh `.gov` capture `[EXTERNAL: .gov evidence]` |
| **Chicago** | System destination only if OCR ≥ **0.90** and unedited; else `CUSTOMER_DIRECTED_UNVERIFIED` + disclosure/consent; refuse lockboxes **6289** / **88298**; suppress wrong-address auto-refund for unverified provenance; owner confirmation pre-hold; 10-digit ticket on every PDF page; 7-day windshield → stop with NOV 21-day copy when timing fails | Consent wording vs “retired consent” `[EXTERNAL: counsel/Amir]` |
| **Excluded** | NYC (B12), DC (B17) stop before card hold | — |
| **Saugus** | Gate-1 qual only — not paid launch | Hosted run later |

### 3.3 Ops: 72h Lob, H9, H12 `[ENGINEERING]` concrete acceptance

**72h Lob confirmation timeout**

- Trigger: `now - first_sent_at >= 72h` and no `SubmitConfirmed`.
- In **one SQLite transaction**, **no HTTP inside**:
  1. Idempotent case hold (`HoldReason.LOB_CONFIRMATION_TIMEOUT` or documented `INCIDENT`).
  2. Enqueue **one** customer delay email (tracking email queue pattern).
  3. Operator escalation signal (health/monitor).
- Must **not** auto re-mail, refund, or cancel (`automatic_remail_allowed: false` — read only).

**H9 Lob / Stripe webhook**

- On submission lock `RevisionConflict`: persist sanitized envelope to webhook backlog (`BEGIN IMMEDIATE`); return HTTP **200** `{"received": true, "duplicate": false}`.
- Unmatched Stripe `pi_` (no case / auth): metric + **200**.

**H12 cursor wakeup**

- Worker sleep wake includes `MIN(non-terminal cursor next_at)` even when effects outbox empty.

**Tests authored:** `test_customer_checkout.py`, `test_case_hold_store.py`, webhook contention, Playwright for BOS/CHI/72h (run at VF-pw).

**S3.3 vs S5:** S3.3 is **required engineering** on the S3 branch. If somehow absent at S5 tip, S5.1 gap-fills or S5.4 lists it as **blocking consolidation debt** — V5-check may still pass if those tests are not yet in tree; do not ship launch claiming 3.3 done when absent.

---

## 8. Sprint 4 — Single-VM hardening `[ENGINEERING]`

**Worktree:** `/var/tmp/pb-sprint-04-deploy` from `sprint-03-two-city-launch`.

| Task | Change | Tests authored |
| --- | --- | --- |
| **4.1 H6a** | `provision-host.sh`: `Unattended-Upgrade::Automatic-Reboot "false"`. `health_service`: surface `/var/run/reboot-required` | `test_t22_lifecycle.py`, `test_t22_topology.py` |
| **4.2 H7/H13** | `deploy/Caddyfile` `@private` = same 8 paths as `Caddyfile.private`; headers `X-Content-Type-Options nosniff`, `Referrer-Policy no-referrer`; assert before `reverse_proxy` | `test_t22_topology.py` (mirror cloudrun overlay assertion) |
| **4.3 H6b** | `compose.production.yaml` caddy: `security_opt: [no-new-privileges:true]`. `compose.private-vm.yaml` caddy: drop `cap_add: [NET_BIND_SERVICE]` | topology expectations; `lifecycle.sh --rehearse` at final/ops only |
| **4.4 H18** | `config.py`: construct `SupportCommsService` when `PB_SUPPORT_INTAKE_SECRET` set; distinct from worker/overseer secrets; pass into `create_app` | `test_support_comms.py` + config tests |

Preserve lifecycle fencing and zero-PII support (§3).

---

## 9. Sprint 5 — Verify launch + Saugus + checkpoint `[ENGINEERING]`

**Worktree:** `/var/tmp/pb-sprint-05-launch` from `sprint-04-deploy-hardening`.

### 5.1 Verify Sprint 3 deliverables (gap-fill only)

| Check | Pass |
| --- | --- |
| Pricing / UI | 2500/1500; Standard offered; selected-tier authorize |
| Chicago | OCR ≥ 0.90 or CUSTOMER_DIRECTED + disclosure; lockboxes refused |
| Allowlist | BOS+CHI hosts; Saugus not paid |
| 3.3 | Present on tip **or** listed as open debt in 5.4 |

### 5.2 Tests + Saugus slice (V5-slice)

Add `backend/tests/test_sprint5_launch_readiness.py`. Sync `tools/qualification/saugus_post_login.py` (and cutover tests) to **2500** if they still pin T56 cents.

```bash
cd backend && uv run pytest \
  tests/test_sprint5_launch_readiness.py \
  tests/test_launch_allowlist.py \
  tests/test_prices.py \
  tests/test_policy_record.py \
  tests/test_saugus_and_prehold_checkout.py -q --tb=short
```

### 5.3 Checkpoint (V5-check)

```bash
make check
```

Fix **unlocked** files only.

### 5.4 Handoff template (fill completely)

```markdown
# Sprint 5 Handoff — <ISO-date> — commit <sha>

## Status
- [x] 5.1 pricing/tiers
- [x] 5.1 Chicago OCR/lockbox/disclosure
- [x] 5.1 allowlist BOS+CHI / Saugus qual-only
- [x] 5.1 Task 3.3 (72h / H9 / H12) present — H12 wakeup verify open in handoff debt
- [ ] V5-check `make check` exit 0
- [x] Saugus pytest slice green (qual cutover + `test_sprint5_launch_readiness`; hosted Gate-1 external)

## Files touched (exhaustive; no frozen paths)
- backend: …
- web: …
- deploy: …
- tools/qualification: …
- data/cities_2x: …

## External blockers (not engineering-done)
- [ ] counsel/Amir: Standard capture + Chicago consent wording
- [ ] .gov: Boston deadline/towed evidence
- [ ] Amir: hosted Gate-1
- [ ] standing host: alert + restore drills

## Open debt / risks for 20-part consolidation
1. …
2. …
(Include: prod `launch_allowlist=None` vs test allowlist; Chicago JSON status;
 Playwright price literals; branch not on main; any missing 3.3.)

## Recommended next consolidation entry points
1. …
```

---

## 10. Final verification (after V5-check green)

```bash
export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"
python3 build-kit/scripts/kit.py doctor
make qualification-check
make web-check
# Playwright: beta-ticket-vision, launch1, pricing-assignment, S3 BOS/CHI/72h specs
python3 tools/qualification/runner_syntax_preflight.py
backend/.venv/bin/python -IB tools/qualification/saugus_post_login.py offline
```

**VF-hosted `[EXTERNAL: Amir Gate-1 window]`:** clear Run 11 markers; `saugus_post_login.py run`. Pass = receipt under `docs/verification/`: C1 certified offer, C2 non-owner stop before hold, **zero** Stripe/Lob spend.

On failure: fix on owning sprint branch → rebase children (§2) → resume from failing matrix row.

---

## 11. Sprint ownership map (quick)

| Sprint | Owns | First required heavy gate |
| --- | --- | --- |
| 1 | Hygiene / freeze | V1-push; doctor/check in final |
| 2 | OCR / outage | Author tests; hosted in final |
| 3 | **Build** BOS/CHI + $25/$15 + 3.3 | Author tests |
| 4 | Deploy / Caddy / support | Author tests |
| 5 | **Verify** + `make check` + handoff | **V5-check** |

```mermaid
flowchart TB
  S1[S1_hygiene_push]
  S2[S2_OCR_outage]
  S3[S3_build_launch]
  S4[S4_deploy_harden]
  S5[S5_verify_make_check]
  FV[Final_doctor_web_Gate1]
  S1 --> S2 --> S3 --> S4 --> S5 --> FV
```

---

## 12. Risks

| Risk | Mitigation |
| --- | --- |
| Deferred full gates S1–S4 | Per-task commits; V0; V5-check |
| S3.3 missing at S5 | Gap-fill or blocking debt in 5.4 |
| Schema / `api-types` drift | VF-web + `npm run api-types` |
| Secondary Gemini spend | 25¢/call, 50¢/subject |
| Allowlist prod vs test | Document in 5.4; inject in tests |
| External sign-offs lag | Engineering done independent; go-live blocked |
