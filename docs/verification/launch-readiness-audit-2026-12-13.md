# Launch readiness audit — 2026-12-13

**Tip SHA:** `f652faf1dbdabaf8e8dac2cb2426120f8e49aff8` (`main` / `origin/main`)  
**Release decision:** **NO-GO** (unchanged). Public preview only; paid intake closed.  
**Authority:** [docs/BETA-READINESS.md](../BETA-READINESS.md) · [docs/ROADMAP.md](../ROADMAP.md) · [HANDOFF.md](../../HANDOFF.md)

This audit classifies every first-order gate against **current** evidence. Local green is not hosted proof. ROADMAP checkboxes stay unchecked until dated receipts match the stated environment.

---

## Closed pre-launch invariants (must stay true)

| Invariant | Status on tip | Evidence |
| --- | --- | --- |
| Empty launch allowlist (every agency refused before research/hold) | **HOLDING** | [deploy/LAUNCH-ALLOWLIST.md](../../deploy/LAUNCH-ALLOWLIST.md); `CLOSED_LAUNCH_ALLOWLIST` in `config.py` |
| Live mode refused without `PB_ALLOW_LIVE=1` | **HOLDING** | `config.py` live start gate |
| Paid cohort cap 0 / unset on public path | **HOLDING** | LAUNCH-ALLOWLIST.md; HANDOFF |
| Chicago not a verified system-destination launch city | **HOLDING** | `us-il-chicago.json` `status=paused`, address `unverified`, `launch_status_note` |
| Saugus is qualification-only, not a paid launch city | **HOLDING** | LAUNCH-ALLOWLIST.md; `SAUGUS_QUALIFICATION_HOSTS` |
| Focused UI flag off in deploy | **HOLDING** | No `PB_FOCUSED_UI` in deploy/compose/cloudbuild; [docs/plans/focused-ui.md](../plans/focused-ui.md) |

**2026-12-13 re-proof (this workstation):** `pytest` on `test_sprint5_launch_readiness.py` + `test_launch_allowlist.py` + `test_boston_launch_guards.py` → **29 passed** (`/var/tmp/pb-launch-closed-invariants.log`). `kit.py doctor` → `workspace_ready: true` (`/var/tmp/pb-launch-doctor.log`).

---

## ROADMAP — seven first-order gates

| Gate | Classification | What would prove PASS | Latest evidence | Gap |
| --- | --- | --- | --- | --- |
| **Payments** | **OPEN** | Hosted interrupted checkout + callback replay → exactly one Stripe **test** capture at approved amount; rejected path → zero holds/captures | Nov 27 seeded sandbox (`launch-qualification-2026-11-27.json`); local packet approval. Dec 5 hosted stopped **before** authorization | Needs Gate-1 hosted pair + interrupted sandbox checkout on shipping SHA |
| **Mailing** | **PARTIAL (12e eng)** | Same order → one Lob **test** letter with approved PDF/envelope hashes; physical Certified readable; 72h hold-and-escalate (no auto re-mail/refund/cancel) | Engineering: 72h Lob module + H9/H12 tests on Sprint 5 tip. Physical mail + hosted letter **open** | Hosted letter + physical proof + standing 72h drill |
| **Alerts** | **OPEN / EXTERNAL** | Off-host outage alert to named phone &lt;5 min; human ack timed | Standing backup/route monitors **absent** on qual VM (BETA-READINESS) | Standing host + responder drill |
| **Rollback** | **PARTIAL (local)** | Off-host backup ≤1h restored to isolated authority copy; signed fallback reads intake/form/research/tx; zero new charges/letters | Local: `735d85c` vs writer `00913b0` cross-version replay. Standing-host rollback **open** | Production standing restore receipt |
| **Filing** | **BLOCKED_EXTERNAL** | Hosted signed build: Saugus owner → verified Certified offer; non-owner → permission stop before hold | Pin `f50129c`; local layout `94de89f` / Dec 5 local green. Hosted Dec 5 stopped on address conflict; Step 6 run 11 failed OCR provider. **VF-hosted not run** | Owner window: `saugus_post_login.py run` — [gate-01-filing.md](../plans/gate-01-filing.md) |
| **Customer access** | **OPEN / EXTERNAL** | Real access email inbox + expiry fail; exact packet on physical Android + iPhone | Local Chrome / email baseline receipts; physical devices open | Live email + device matrix on shipping SHA |
| **Activation** | **OPEN / EXTERNAL** | Live Stripe+Lob callbacks verify/replay with paid intake **closed**; signed **R07** | Live callbacks unverified; R07 unsigned; allowlist empty by design | Owner packet + live callback drill |

**Verdict:** Zero of seven ROADMAP boxes may be marked Yes. Release stays **NO-GO**.

---

## BETA-READINESS phase tracker (vs Dec 8 JSON)

Source baseline: [launch-readiness-gates-2026-12-08.json](launch-readiness-gates-2026-12-08.json). Tip has moved; classifications below are re-stated for `f652faf`.

| Phase | Status | Notes |
| --- | --- | --- |
| 0 Owner pin | recorded | Confirm before Google spend / R07 |
| 1 Local qualify | **engineering green on tip path** | Sprint 5 VF-* green Dec 11; tip adds focused UI (flag-off) + api-types + review maps. Full `make check` on `f652faf` started 2026-12-13 (`/var/tmp/pb-launch-make-check-tip.log`) |
| 2 Hosted Saugus pair | **blocked EXTERNAL** | Amir allocation + sealed runner; proves owner offer, non-owner stop, interrupted checkout |
| 3 Physical delivery | blocked | Real mail, Resend, phones, R04 ack |
| 4 Standing backup/rollback | blocked | Standing host + monitors + upgraded-data rollback |
| 5 R07 activation | blocked | Phases 2–4 + signed B01/R07 |

---

## Boston / Chicago (paid launch cities — not Gate-1)

| City | Engineering | External before flip |
| --- | --- | --- |
| **Boston** | `active`; P.O. Box 55800; tow/boot fail-closed; allowlist hosts documented | Fresh .gov capture archived ([boston-gov-appeal-refresh-2026-12-12.json](boston-gov-appeal-refresh-2026-12-12.json)); towed-window wording still `not_captured_this_pass` |
| **Chicago** | `paused` / address `unverified`; customer-directed only; OCR floor 0.90; lockboxes refused | Counsel/owner before any allowlist inclusion; do **not** add to active allowlist |

Opening either city requires explicit `PB_LAUNCH_ALLOWLIST` + live override — see [boston-chicago-go-live.md](../plans/boston-chicago-go-live.md). **Do not flip while Gate-1 / R07 open.**

---

## Focused UI (orthogonal to launch GO)

Sprint 0 shipped behind `PB_FOCUSED_UI=1` (inert in deploy). Synthetic rehearsal 2026-12-13: **175/175** (`/var/tmp/pb-sprint0-rehearsal/rehearsal.json`). Does **not** satisfy any ROADMAP gate.

---

## Next actions (ordered)

1. **Engineering (in flight):** Finish `make check` on tip `f652faf`; archive result into this audit when complete.
2. **EXTERNAL: Amir:** Hosted Gate-1 (`saugus_post_login.py run`) after sealed runner on filing pin line — do not resume failed run 11.
3. **EXTERNAL: Amir / ops:** Standing host alerts + off-host restore; physical mail/device; live callbacks with intake closed; R07.
4. **Counsel / .gov:** Chicago consent; Boston towed-window capture.
5. **Do not:** Raise cohort cap, set `PB_ALLOW_LIVE=1` for public paid, enable nationwide allowlist, or mark ROADMAP Yes without hosted receipts.

---

## Evidence index (this pass)

| Artifact | Path |
| --- | --- |
| Closed-invariant pytest | `/var/tmp/pb-launch-closed-invariants.log` |
| Kit doctor | `/var/tmp/pb-launch-doctor.log` |
| Tip `make check` (running/result) | `/var/tmp/pb-launch-make-check-tip.log` |
| Prior Sprint 5 suite | `/var/tmp/pb-s5-make-check-post-debt.log` (15,080; 2026-12-11) |
| Tip synthetic browser | `/var/tmp/pb-sprint0-rehearsal/rehearsal.json` |
