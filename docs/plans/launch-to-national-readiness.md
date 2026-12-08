# ParkingBreaker launch plan — unattended run to the owner wall

Canonical operator sequence for an agent that **must not wait for Amir mid-run**. Work **one step at a time, in order.** Anything that needs a human **ends the run** and writes the hand-off. Nothing in this file authorizes editing guards, frozen files, answer keys, or policy JSON.

[ROADMAP seven gates](../ROADMAP.md#definition-of-done-for-the-first-paid-order) · [Release decision](../BETA-READINESS.md#one-order-release-decision) · [Handoff](../../HANDOFF.md) · [Filing pin](gate-01-filing.md) · [Jurisdiction harness](jurisdiction-test-harness.md) · [Free-beta policy](../../build-kit/state/free-beta-policy.json)

## What “launch ready” means

The shipping app is **national fail-closed**: a first-stage municipal ticket from anywhere in the U.S. either gets a **verified Certified Mail offer** or a **specific official stop**. Pipeline quirks that misfire on a known city are **defects**. Official online-only / in-person / no-mail routes are **exclusions**.

The **first paid slot** is still one eligible Saugus order. Census “% served” only counts **already-signed** serviceable keys plus documented exclusions. [Nationwide baseline](../verification/nationwide-service-readiness-2026-11-26.json) (today: **0%**).

**Free beta is required for national-readiness evidence** (real users find remaining gaps). The agent **does not open it**. When the run reaches live mail, live money, account creation, written authorization, or a freeze exception, it **stops cleanly** and writes `$OUT/OWNER-HANDOFF.md`.

## Single chronology (this is the only step map)

| Step | Phase | What | Spend |
| --- | --- | --- | --- |
| 0–2 | A Baseline | Status, pin worktree, doctor, startup safety | $0 |
| 3–4 | B Offline jurisdiction | Fake bench + **harness classify** | $0 |
| 5–6 | C Hosted Filing | Name production model; Saugus C1/C2 **test** window | Filing ≤ $5 already approved; $0 Stripe/Lob |
| 7–9 | D Live keyed | Smoke $1; full keyed **$5 total**; score + **harness**; review sheet (no signing) | ≤ $6 this phase; **$15 run ceiling** |
| 10 | E Pipeline | Fix **only** `pipeline_backlog` outside freeze | $0 models |
| 11 | F Holdout | 30 fresh cities if schema allows; auto-grade; **never reuse a sample after a fix** | ≤ $5 |
| 12–13 | G Ops / candidate | Dispatch/screen/outage **tests**; **72-hour Lob send-confirmation hold-and-escalate**; `make check`; matrix; reseal | $0 live mail |
| 14–16 | H Owner wall | Free beta, remaining ROADMAP gates, R07 — **not performed** | — |

**Jurisdiction harness appears only at Steps 3–4, 8, and 11** (and Step 10 consumes Step 8’s `pipeline_backlog`). There is no second numbering.

After each step print exactly:

`STEP <n> <PASS|FAIL|CAPPED|SKIPPED> | HEAD <sha> | <numbers> | <paths>`

---

## Unattended decision rules (no mid-run waits)

These replace former D1–D5. Former D6–D9 are **not** mid-run waits; they are the **owner wall** (section “Hand-off”).

| Former | Autonomous rule |
| --- | --- |
| D1 Revision | Build on the SHA in the newest Gate 1 receipt: **`f50129c7647237180075c07a91af25f6c75a058a`**. If the checkout is dirty, log `git status`, `git worktree add` a clean tree at that pin, continue **there**. Never stash, reset, or discard Amir’s edits. |
| D2 Spend | Fixed caps: smoke **$1**, keyed live **$5 total**, holdout **$5**, hosted Filing **≤ $5** (pin packet). Hard **$15** ceiling for the whole run. A cap hit: save state, `STEP n CAPPED`, **resume the same `--out` if the bench supports it**, skip remaining **spend** steps, continue **zero-cost** steps, never raise a cap. |
| D3 Keys | Never run `sign-key`. Never edit answer-key files. Unsigned / uncertain cases score **unverified** and are **excluded** from accuracy claims. Write the review sheet; do not block. |
| D4 Holdout | A served result is CORRECT only if **every required fact** has a verbatim quote that **re-fetches** from an official source and passes existing guards. Anything else, including doubt, is WRONG. |
| D5 Bound | No numeric bound exists in ROADMAP / BETA-READINESS / free-beta-policy. Use **zero wrong filings among at least 30 served** holdout results. Not meeting it is **NOT-READY**, never “proceed anyway.” If holdout cannot run, record NOT-READY for D5 and continue independent steps. |
| Model | Production default: research **`deepseek-v4-pro`**, search **`brave`**, **one preset per run**. Never switch the production model. Do not add MiniMax M4 as a research preset. |

**69-case math:** KEY_A 17×3 plus KEY_SF 6×3 = 69 runs. At ~7¢/case that is ~$4.83 and **can hit $5**. If a command exits on cap: **resume the same `--out`**; do not raise `--cap-usd`. Mark CAPPED if the envelope is exhausted.

---

## Self-enforcing safety (startup and every step)

Run `$OUT/startup-preflight.sh` logic at the beginning of the run and **re-hash freeze files before and after every step**.

1. **TMPDIR:** must be set and on **disk**, not tmpfs (`df -T "$TMPDIR"`). If not: end the run. Results without it are not evidence.
2. **Freeze hashes:** the four paths in `build-kit/state/guard-freeze.json` plus that file. Any change: revert **the agent’s** edit if it was this process; `STEP n FAIL`; **end the run**. Never edit freeze files. Needing a freeze change is owner-wall **D9**.
3. **No weakened guards:** never edit guard logic, thresholds, or tests to make a case pass. A case that fails a guard is a **correct stop** (harness: `intentional_unserviceable` or `evidence_debt`, not a “fix”).
4. **Test-only money:** at startup, require Lob **test**, Stripe **test**, and preview/fake provider mode. If a live key or live mode is present: **end immediately** — nothing mailed, no charge. The agent never opens free beta, never creates a Lob **live** account, never captures live, never signs R07.
5. **`--cap-usd`** on every paid bench command, plus the **$15** run ledger (`$OUT/spend.jsonl`).
6. **Credentials:** environment only (names in `.env.example`). Never print values. Never commit them.
7. **Rollback:** before each **code-changing** step, record `HEAD`. On FAIL of that step, `git checkout` **that commit in the worktree only** (not Amir’s dirty main).
8. **No `sign-key`.** No invented expected families.

---

## Setup (once)

```bash
export REPO=/home/ghostmonday/Desktop/ParkingBreaker-Codebase
export PIN=f50129c7647237180075c07a91af25f6c75a058a
export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"
export OUT=/var/tmp/pb-bench-out && mkdir -p "$OUT"
export WT=/var/tmp/pb-launch-unattended
export PAGES=$REPO/build-kit/evidence/bench-pages
export KEY_A=$REPO/docs/bench/answer-key.jsonl
export KEY_SF=$REPO/docs/bench/sf-answer-key.jsonl
# After Step 1, REPO may become $WT
export PYTHONPATH=$REPO/backend/src
BENCH="python3 -m parkingbreaker.bench"
HARNESS="python3 $REPO/tools/qualification/jurisdiction_harness.py"
PRESET=deepseek-v4-pro
SEARCH=brave
```

`--cases` is **one file**. `--fake` is $0. There is **no** `make doctor`; use `python3 build-kit/scripts/kit.py doctor`.

**Spend table** (kill-switches, not quotes). Observed: flash-lite extraction ~1–2¢; hosted Saugus filing **12¢** / 7 calls. Postage ~$25 Lob **reserve** is **not** model spend.

| Work | Cap |
| --- | --- |
| Fake bench + harness | `--fake` |
| Smoke 1 live case | **$1** |
| KEY_A + KEY_SF, repeat 3 | **$5 total** (resume same `--out`) |
| Holdout 30 × 1 | **$5** |
| Hosted Filing (test, cap 0 paid intake) | **≤ $5** pin packet |
| Whole run | **$15** |

---

## Phase A — Baseline

### Step 0. Record state

```bash
git -C "$REPO" rev-parse HEAD && git -C "$REPO" status -sb
```

**PASS:** status logged to `$OUT/step-0-status.txt`. Dirty is **not** a wait.  
**FAIL:** git unavailable.

### Step 1. Pin worktree

If `HEAD` is `$PIN` and the tree is clean, use `$REPO`.  
If dirty or HEAD ≠ pin:

```bash
git -C "$REPO" worktree add "$WT" "$PIN"
export REPO=$WT PYTHONPATH=$WT/backend/src
HARNESS="python3 $WT/tools/qualification/jurisdiction_harness.py"
KEY_A=$WT/docs/bench/answer-key.jsonl
KEY_SF=$WT/docs/bench/sf-answer-key.jsonl
```

Copy **uncommitted harness files from the dirty tree into the worktree only if they already exist on disk and are not freeze/answer-key/policy files** — prefer running harness from the dirty tree’s script path **read-only** against the pinned application, or skip harness if the pin tree lacks it and record SKIPPED with path. **Never** copy edits onto freeze files or keys.

**PASS:** `git -C "$REPO" rev-parse HEAD` equals `$PIN`; worktree has no discarded main edits.  
**FAIL:** pin missing.

### Step 2. Environment + startup safety

```bash
cd "$REPO" && python3 build-kit/scripts/kit.py doctor
```

Also: TMPDIR disk check; freeze hashes written to `$OUT/freeze-before.json`; test-mode provider check; `$OUT/spend.jsonl` initialized at 0.

**PASS:** doctor passes; all startup checks pass. Log **names only** of unset credential vars.  
**FAIL (end run):** tmpfs TMPDIR, live keys, or freeze already dirty vs committed hashes.  
**If doctor guard mismatch:** FAIL, end run (owner-wall D9). Touch nothing.

---

## Phase B — Offline jurisdiction ($0)

National refinement **before** hosted spend and **before** live models.

### Step 3. Fake production-path bench

```bash
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_A" \
  --repeat 1 --out "$OUT/fake-a" --cap-usd 1 --fake
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_SF" \
  --repeat 1 --out "$OUT/fake-sf" --cap-usd 1 --fake
```

**PASS:** both finish; `recorded_usd=0`; `fake: true`.  
**FAIL:** network or keys used. Skip Steps 4 and 10’s dependence on fake backlog; continue Step 5.

### Step 4. Classify (harness)

```bash
$HARNESS summarize --cases "$KEY_A" --runs-dir "$OUT/fake-a" \
  --receipt "$OUT/jurisdiction-harness-fake-a.json"
$HARNESS summarize --cases "$KEY_SF" --runs-dir "$OUT/fake-sf" \
  --receipt "$OUT/jurisdiction-harness-fake-sf.json"
```

Copy receipts into `docs/verification/` **only** on a branch in the worktree, never onto Amir’s dirty main.

| Bucket | Treatment |
| --- | --- |
| `pipeline_defect` | Coding queue for Step 10 |
| `intentional_unserviceable` | Exclusion record; **not** a parser sprint |
| `evidence_debt` / unsigned | **Unverified**; exclude from accuracy claims |
| `verified_serviceable` | Claim only if the key row is **already** owner-signed in git |
| `excluded` | Ignore for % served |

**PASS:** receipts written.  
**If any trap B01–B13 or B17 is `pipeline_defect` or `wrong SERVICEABLE`:** do **not** wait. Run Step 10 method **before** Step 7 live spend. Hosted Filing (Step 6) may still proceed (Saugus is a separate hosted gate).  
**If harness missing on pin:** SKIPPED; continue.

---

## Phase C — Hosted Filing (ROADMAP Filing; test keys)

Saugus is the first **positive hosted** case. Do not wait for live national bench.

### Step 5. Confirm production model (no spend)

Read `llm_models.py`, `research_campaign.py` `PROFILE`, bench `PRESETS`.  
**PASS:** `PRESET=deepseek-v4-pro` and `SEARCH=brave` match production routing (issuer Flash in campaign is **not** a second bench preset; one preset per bench run).  
**FAIL:** undocumented production model. Do not invent MiniMax M4. Continue with the defaults above and record the mismatch.

### Step 6. Hosted Saugus pair (test, paid cap 0)

[controlled-beta](../operations/controlled-beta.md#december-5-shipping-rehearsal) · [gate-01-filing](gate-01-filing.md).

1. Cloud Build + seal runner for **`$PIN`** into a new Ops layout (`pb-f50129c-*`).  
2. `python3 tools/qualification/runner_syntax_preflight.py --runner <dir>`  
3. `tools/qualification/saugus-post-login <signed-operator-40>` `run` — C1 owner **offer**, C2 non-owner **permission stop**, **zero** Stripe/Lob.  
4. Write `$OUT/saugus-hosted-filing-pair.json` (and `docs/verification/` in the worktree if clean).

**PASS:** both outcomes; teardown complete; billed money $0.  
**FAIL / SKIPPED:** no allocation, operator still hardcoded to `00913b0`, or live keys. Record in hand-off; **do not wait**. Skip only hosted-dependent claims; continue Phase D if test keys and D2 remain.

---

## Phase D — Live keyed accuracy

### Step 7. Smoke (one case)

```bash
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_A" --case B04 \
  --repeat 1 --out "$OUT/smoke" --cap-usd 1
```

**PASS:** AI cents > 0; empty AI answers = 0; mailing address not blank; `preset` equals `$PRESET`; not fake.  
**If cents = 0 or empty answers:** retry **once**. Still failing: FAIL; skip Step 8; continue zero-cost.  
**If Brave requests = 0:** retry once; then FAIL as above.  
**If snapshot missing:** pass `--snapshot` to `dotgov-2026-10-13.csv` if present; else FAIL.  
**CAPPED:** skip remaining spend.

### Step 8. Full live run, score, harness

Ledger remaining D2 keyed envelope (**$5 total** for A+SF). Prefer running KEY_A first.

```bash
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_A" --repeat 3 \
  --out "$OUT/live-a" --cap-usd 5
```

If capped: **resume the same `--out`** only if spend remaining is > 0; else CAPPED, skip KEY_SF live, still **score whatever finished**.

```bash
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$KEY_SF" --repeat 3 \
  --out "$OUT/live-sf" --cap-usd 5
$BENCH score --runs "$OUT/live-a" --cases "$KEY_A" --out "$OUT/score-a.md" --production-use "$PRESET"
$BENCH score --runs "$OUT/live-sf" --cases "$KEY_SF" --out "$OUT/score-sf.md" --production-use "$PRESET"
$HARNESS summarize --cases "$KEY_A" --runs-dir "$OUT/live-a" --receipt "$OUT/jurisdiction-harness-live-a.json"
$HARNESS summarize --cases "$KEY_SF" --runs-dir "$OUT/live-sf" --receipt "$OUT/jurisdiction-harness-live-sf.json"
```

Score/harness are **zero-cost**; always run them on partial outs.

**PASS:** reports exist for whatever completed.  
**Claims:** unsigned rows = unverified, excluded. Trap `wrong SERVICEABLE` or `pipeline_defect` → Step 10, not a wait.  
**CAPPED:** continue Step 9–10, 12–13.

### Step 9. Review sheet (no signing)

Write `$OUT/review-sheet.md`: every trap and every uncertain field — case ID, expected, uncertain fields, page path, quotes.  
**PASS:** file written. Never `sign-key`. Never block.

---

## Phase E — Close only harness defects

### Step 10. `pipeline_backlog` only

One defect per loop. Method:

1. Official page URL on a **new** case file under `$OUT` (not the signed keys).  
2. `$BENCH verify-keys --cases NEW --pages-dir "$PAGES" --save-dir "$PAGES" --fetch-missing --out "$OUT/verify-NAME"`  
3. Failing test; implement **outside** freeze files; test passes.  
4. Re-score + harness. Trap `wrong SERVICEABLE` must stay 0 on **signed** rows.

**If freeze file required:** FAIL this item; list as owner-wall **D9**; do not edit freeze.  
**If no backlog:** PASS with empty list.  
**Rollback** `HEAD` if the code change FAIL.

Examples (only if they appear in backlog): wet-ink signature; `payment_forfeits_review`; portal-only; in-person prerequisite; lockbox-as-destination.

---

## Phase F — Holdout (coverage bound, not a paid-launch blocker)

### Step 11. Fresh cities

**11a** Frame: Census incorporated places pop ≥ 5,000, plus ~15% non-city issuers. Exclude both keys, `cities_2x`, deep-city dossiers, `guard-freeze.json`, Saugus.  
**11b** Draw 30, fixed seed → `$OUT/holdout/seed.txt`, `wave1.csv`.  
**11c** `wave1.jsonl`. **If `parse_answer_key` rejects unset `expected`:** SKIPPED (schema). Record D5 **NOT-READY**. Do **not** invent destinations. Continue Step 12.  
**Else:**

```bash
$BENCH run --preset "$PRESET" --search "$SEARCH" --cases "$OUT/holdout/wave1.jsonl" \
  --repeat 1 --out "$OUT/holdout-w1" --cap-usd 5
```

Resume same `--out` on cap; never raise.

**Grade (D4 rule):** CORRECT only if every required fact has a verbatim quote that **re-fetches** and passes guards. Else WRONG. Write `$OUT/holdout-w1/review.md`.

**D5:** zero WRONG among **≥ 30 served**. Else NOT-READY (still continue Step 12).  
**If any WRONG:** add a **proposed** keyed case under `$OUT` (not into git keys); do **not** sign it; **new seed** for any retry in this run; **never reuse** the sample a fix was made against. One retry wave max; then continue.

---

## Phase G — Dispatch, fulfillment, candidate (no live mail)

### Step 12. Dispatch, screen, outage, 72-hour Lob confirmation, beta ticket rule

**Tests and reads only. No Lob live account. No physical mail.**

- **12a** Re-fetch at dispatch: quotes must still appear; miss → `STOPPED_NO_CHARGE`. Test: altered page ⇒ no Lob **create**.  
- **12b** Approval screen: agency deadline, POSTMARK or RECEIPT, latest safe mail date. Browser test fails if any missing.  
- **12c** Research + approval time in deadline math. Holiday margin: if `LOB_CANCELLATION_WINDOW` / margin **unset**, record owner-wall **D6**; do not invent days; skip only the margin assertion.  
- **12d** Three consecutive 503s → backoff → fallback → `STOPPED_NO_CHARGE`.

#### 12e — 72-hour hold-and-escalate (Lob send confirmation)

**Rule (Amir, 2026-12-07, refined 2026-12-08).** ParkingBreaker mails the customer’s approved appeal through Lob. If Lob has **not confirmed the letter as sent within 72 hours**, the order is **held and escalated**: a **timeout email** to the customer explaining the delay. **No automatic re-mail. No refund. No cancel.** A missing confirmation alone never triggers a refund, a re-mail, or a cancellation.

**Refunds only on lawful, just anomalies** — not as a fulfillment path. The product is built to **refuse** (before any card hold) tickets that are too late and jurisdictions that cannot be served (in-person only, online-only, no written appeal). Those customers are never charged, so they are **never refunded**. The ideal is **zero refunds**: money is taken only for a verified, feasible mail-in contest. An anomaly is a rare system or provider failure after a lawful capture (for example a verified wrong office we caused), not a late ticket, an unserviceable city, a missing Lob ping, or a margin giveaway.

Hold-and-escalate beat auto-cancel in modeling at 0.1% and 3% Lob miss rates ($368 and $589 better per 1,000 orders at 72 hours). Defending that margin means **not** refunding or re-mailing our way out of ordinary delay.

**Pass condition (implementation task):** a test in which Lob gives **no send confirmation for 72 hours** must produce the timeout email and a hold, and must **not** re-mail, refund, or cancel. A separate test may refund **only** on a recorded lawful anomaly — never because the ticket was late, the issuer was unserviceable, or confirmation was merely late.

**If the test is missing or the behavior is refund-first, auto-remail, or auto-cancel:** FAIL 12e; do **not** change freeze files or `free-beta-policy.json`; record on the owner hand-off.

- **12f Start on a new ticket (beta):** `free-beta-policy.json`: `reuse_in_first_month: false`, `distinct_appeals: 1`, `distinct_submission_attempts: 1`. A beta customer starts a **new ticket**; they do not reuse a first-month jurisdiction for a second appeal. Verify existing tests (`test_later_batches_require_explicit_review_and_never_reuse_a_first_month_jurisdiction`). If missing or failing: FAIL 12f; do not edit policy.  
- **12g No automatic re-mail:** `automatic_remail_allowed: false` in `build-kit/state/free-beta-policy.json` **matches** this rule. Same-intent idempotent retry (lookup the original letter) remains required. Do not add a 72-hour re-mail path.

**PASS:** 12a–d tests pass; 12e produces timeout+hold with no re-mail/refund/cancel; 12f–g recorded.  
**FAIL:** follow rollback for code from this step; continue Step 13 if independent.

### Step 13. Candidate on this worktree HEAD

- **13a** Record HEAD.  
- **13b** `make check` with disk `TMPDIR`. 0 failures.  
- **13c** Matrix from this worktree:

```bash
python3 build-kit/scripts/synthetic_browser_matrix.py --preflight
python3 build-kit/scripts/synthetic_browser_matrix.py --out "$OUT/matrix-$(git -C "$REPO" rev-parse --short HEAD)"
```

**PASS:** `matrix.json` `"passed": true`, `checks.projects` = 4, new path, no symlinks.  
- **13d** Zero-cost: re-**score** + harness existing live outs against this HEAD’s keys (no new live run unless Step 8 was CAPPED and $15 remains — still never raise per-command caps).  
- **13e** Seal runner for this HEAD if Cloud Build test credentials exist; else SKIPPED + hand-off.

---

## Phase H — Owner wall (agent does not proceed)

The seven ROADMAP gates stay **unchanged**. The agent **does not** perform live mail, live capture, Lob account creation, free-beta opening, or R07.

### Step 14. Free beta — required evidence, not agent-run

Policy: 5 appeals, distinct jurisdictions, randomized, disclosure shown, exact packet confirm, **new ticket** (12f), `$0` customer charge, **no automatic re-mail** (`automatic_remail_allowed: false`, aligned with 12e). Refunds are not a beta feature; fail-closed intake is.  
`live_activation_authorized` is **false**. Four `activation_parameters_pending` are unset.

**SKIPPED** (always, for the agent). Write resume commands on the hand-off. **Do not mark optional.** National-readiness **without** this cohort is **NOT-READY** for “gaps found by real users,” even if Filing Yes.

### Step 15. Remaining ROADMAP checkboxes

Agent may mark **Filing Yes** only if Step 6 PASS. All others stay **open** unless a **test-mode** receipt already exists in git. Never mark Payments/Mailing/Alerts/Rollback/Access/Activation Yes from local-only work.

| Gate | Agent |
| --- | --- |
| **Filing** | Yes iff Step 6 PASS |
| **Payments** | Open — interrupted hosted checkout, test Stripe |
| **Mailing** | Open — test Lob letter + later physical proof |
| **Alerts** | Open — named phone, 5 minutes |
| **Rollback** | Open — backup ≤ 1 hour, isolated restore |
| **Customer access** | Open — real email, expiry, Android + iPhone |
| **Activation** | Open — live callbacks, signed **R07** |

### Step 16. End run + files

Write:

- `$OUT/RUN-SUMMARY.json` — per-step PASS/FAIL/CAPPED/SKIPPED, HEAD, spend, freeze hash after, gate status, D5 NOT-READY if applicable  
- `$OUT/OWNER-HANDOFF.md` — below  
- One final line: `STEP 16 PASS | HEAD <sha> | spend=<usd> | $OUT/RUN-SUMMARY.json`

**Then stop.** No live activation.

---

## Hand-off (former D6–D9 and live steps)

`$OUT/OWNER-HANDOFF.md` must list:

1. **Every ROADMAP gate** status and evidence path.  
2. **What Amir must do**
   - **D6** Lob account, real cancellation window, holiday margin.  
   - **Margins:** no automatic re-mail; refunds only on lawful/just anomalies; never refund late or unserviceable tickets (those stop before a hold).  
   - **D7** Four `free-beta-policy.json` pending parameters (agent never edits).  
   - **D8** Written live-activation authorization and postage budget.  
   - **D9** Freeze exception only with a captured official page.  
   - **D3 leftover** Sign keys from `$OUT/review-sheet.md` when he is back (`sign-key` is owner-only).  
   - Open **free beta** (Step 14) — required for remaining-gap discovery; not agent-run.  
   - **R07** then paid intake.  
3. **Exact resume command** from this point, e.g. worktree path, `OUT`, `PIN`, next owner-only procedure in `docs/operations/controlled-beta.md`.

---

## Why this order

Fake harness (3–4) before money. Hosted Saugus Filing (6) before live national bench, matching ROADMAP’s next gate. Live keyed (7–8) capped at **$5** with **resume**, matching ~$22-scale caution. Holdout (11) may be SKIPPED/NOT-READY without blocking Filing. Live users (14) stay **required** and **owner-gated**, so gaps are not deferred past paid launch **by the agent pretending the beta was optional**.
