# ParkingBreaker launch handoff

## Launch readiness audit (2026-12-13)

**Still NO-GO.** Tip `f652faf`. Zero of seven ROADMAP first-order gates are Yes.

- Full gate matrix and closed-invariant re-proof: [docs/verification/launch-readiness-audit-2026-12-13.md](docs/verification/launch-readiness-audit-2026-12-13.md)
- Next engineering: tip `make check` log `/var/tmp/pb-launch-make-check-tip.log`
- Next hosted: Gate-1 Saugus pair — **[EXTERNAL: Amir]**; do not resume failed run 11
- Do not open allowlist / live paid / R07 until Filing + activation receipts exist

## Focused UI front end (2026-12-13)

**A second front end is in flight on `focused-ui`. It changes presentation only — business, legal and copy content are reused, never re-authored.**

- **Sprint 0 shipped.** A zero-scroll (`100dvh`) shell behind `PB_FOCUSED_UI=1`, reached through a request-time rewrite in `web/proxy.ts`. With the flag unset or `0`, every request passes through untouched and the legacy journey keeps serving `/`.
- **Two gates, both required.** `web/proxy.ts` returns 404 for a direct `/start` request when the flag is off, and `web/app/(focused)/layout.tsx` calls `notFound()`. The focused route is an internal target of the rewrite, never a public URL.
- **Sprint 0 is hardened.** Carbon's adversarial audit found a direct-`/start` 404 gap, query-string loss on the rewrite and CSS that was unsafe under keyboard navigation and 200% zoom. All three are fixed.
- **Sprint 1 (Milestone 1 — Your ticket) is the next task and is not started.** Photo slots, the vision reading, fact comparison and confirmation, driven through the existing `lib/api.ts` calls and `lib/intake.ts` validation.
- **Full plan, architecture and invariants:** [docs/plans/focused-ui.md](docs/plans/focused-ui.md).

Do not enable `PB_FOCUSED_UI` outside the isolated rehearsal. The legacy journey is the shipping surface until the owner says otherwise.

## Pre-launch closed state (2026-12-12)

**We are not ready to launch. The public site is deliberately closed and must stay unusable by random visitors.**

- The customer API runs with an **empty launch allowlist**, so every agency is refused before any research, card hold, capture or mailing. See [deploy/LAUNCH-ALLOWLIST.md](deploy/LAUNCH-ALLOWLIST.md).
- `PB_ALLOW_LIVE=0` and the live provider keys are staged but **not** enabled. `PB_PROVIDER_MODE=test`.
- The live paid cohort cap stays **0** (or unset). Do not raise it to open the site.
- **Chicago is not a verified launch city** and must not be added to any allowlist: its city entry is `paused` and its appeal address is `unverified`.
- **Gate-1 (the hosted Saugus filing pair) is deliberately not run.** It remains the next required proof only *after* the site is deliberately reopened by an owner decision and the owner gates (live keys, Chase payouts, the two sign-offs) are passed.

## Engineering stack (2026-12-11)

Grade-S sprints **S1–S5** are consolidated on `main`. Local engineering gates: **`make check` 15,080 passed**; **VF-doctor, VF-qual, VF-web, VF-pw, VF-offline** green. Launch pricing **$25 Certified / $15 Standard** (`P2500` / `P1500`). **Paid launch cities:** Boston is verified in city data; Chicago is **customer-directed only** until appeal address is verified — use [deploy/LAUNCH-ALLOWLIST.md](deploy/LAUNCH-ALLOWLIST.md) + [docs/plans/boston-chicago-go-live.md](docs/plans/boston-chicago-go-live.md) for the owner flip (`PB_LAUNCH_ALLOWLIST`, `PB_LIVE_ALLOWLIST_OVERRIDE`). **Hosted Gate-1** remains **[EXTERNAL: Amir]** until `saugus_post_login.py run` receipts are archived.

**Closure evidence:** [docs/verification/sprint-5-handoff.md](docs/verification/sprint-5-handoff.md) · [docs/plans/post-sprint-5-plan.md](docs/plans/post-sprint-5-plan.md)

---

**Public preview only. Paid intake is closed. Seven first-order gates remain open except partial dispatch evidence (12e). National paid coverage is 0% of Census cities.**

**Operator sequence:** [docs/plans/launch-to-national-readiness.md](docs/plans/launch-to-national-readiness.md)  
**Bench hand-off (last unattended run):** `/var/tmp/pb-bench-out/OWNER-HANDOFF.md`

[Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Seven gates](docs/ROADMAP.md#definition-of-done-for-the-first-paid-order) · [Filing pin](docs/plans/gate-01-filing.md) · [Jurisdiction harness](docs/plans/jurisdiction-test-harness.md)

## Meaning of launch ready

National **fail-closed** (verified offer **or** a specific official stop). First **paid** slot is still one eligible Saugus order. Pipeline misfires on a known city are defects; official no-mail routes are exclusions.

**72-hour Lob hold-and-escalate.** If Lob has not confirmed the approved letter as **sent** within 72 hours: timeout email and hold. **No automatic re-mail, refund, or cancel** on a missing confirmation. Refunds only for rare lawful/just **anomalies** after a valid capture — never because the ticket was too late or the jurisdiction cannot be served (in-person / online-only); those cases stop **before** a hold so they are never charged. Ideal is **zero refunds**. `automatic_remail_allowed: false` matches this. [Task 12e](docs/plans/launch-to-national-readiness.md#12e--72-hour-hold-and-escalate-lob-send-confirmation).

## Where you are (2026-12-08, stopped mid–Step 6 retry)

| | |
| --- | --- |
| **Repo `main`** | `f33ab09` + this stop's commit: catch-all reading-failure logging, OCR overlay lint/mypy fixes, runner manifest pin, this handoff |
| **Filing pin** | `f50129c7647237180075c07a91af25f6c75a058a` |
| **Ops layout** | `~/Vault/Ops/runs/pb-f50129c.a7410687` · allocation `saugus-launch-f50129c-unattended` |
| **Runner manifest** | `6094d248cc5bd97532f0c5323800adfd7c6dc128c5ffecfc049fd6bacbb8a8a1` (Vault `qualified-runner/preflight-evidence.sha256`) |
| **Step 6 offline** | PASS (`saugus_post_login.py offline`) |
| **Step 6 hosted** | **FAIL** on run **11** — owner browser died on **`POST /ticket-reading` HTTP 409** with code **`ticket_reading_provider_unavailable`** (Gemini path `FALLBACK_AFTER_FAILURE`, not revision/`intake_already_submitted`). Evidence: `qualified-runner/browser.json`, `teardown-evidence.json`. |
| **OCR on `main`** | Schema unwrap + secondary parse (`304f1f5`); qual needs image built from pin source **plus** those fixes (see resume below). |
| **Canonical f50129c backend seal** | `sha256:10922f781040e679456048b836c01c54b14804b7921c41fe87c68a3e6ca5c924` (`deploy/private-images.json` in ops layout). Ad-hoc qual digests must not be hardcoded in the operator anymore. |
| **Launch todos still open** | **Step 13** `make check` + four-profile matrix (+ reseal if creds); **Step 15** test-mode Payments/Mailing/Alerts/Rollback/Access receipts from pin packet (no live cutover). Step 10 pipeline TDD deprioritized vs filing pair. |

## Digest / image policy (operator)

`saugus_post_login.py` no longer pins ad-hoc `0d1edef…` digests. When `build-status.json` has `pre_sealed: true`, digests must match optional `backend_digest` / `frontend_digest`, and backend must equal `canonical_backend_digest` unless `allow_qual_backend_override` is set.

**Vault runner (not in git) was pointed at `build-site.py submit`** (`pre_sealed: false`), `build-site.py` repo `=/var/tmp/pb-export-f50129c`, and `prepare-source.py` archives the **index tree** when OCR fixes are applied with `git cherry-pick --no-commit` while **HEAD stays at the pin**. Fresh `source.tar.gz` was regenerated; submission markers (`submitting`, `submission.json`, `uploaded.json`) were cleared.

**Do not resume run 11’s window.** Tear down stale receipts before a **new** `run` (see bench hand-off).

## Pin export workstation state

- `/var/tmp/pb-export-f50129c` at commit **`f50129c`** with **staged** OCR/checkout overlay from `304f1f5` (`cherry-pick --no-commit`). Keep HEAD on the pin for `verify_local`.

## Resume hosted filing (fresh session)

```bash
export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"
export OUT=/var/tmp/pb-bench-out
RUNNER=~/Vault/Ops/runs/pb-f50129c.a7410687/f50129c-execution/qualified-runner
STATE=~/Vault/Ops/runs/pb-f50129c.a7410687/f50129c-execution

# Stop expiry timers; remove stale window, durable, registry, browser, vm-starting (see OWNER-HANDOFF.md).
# Re-run prepare-source after any export overlay change; re-hash preflight-evidence.sha256 and bump MANIFEST in repo if runner files change.

cd ~/Desktop/ParkingBreaker-Codebase
backend/.venv/bin/python -IB tools/qualification/saugus_post_login.py offline
backend/.venv/bin/python -IB tools/qualification/saugus_post_login.py run   # new window — not resume
```

After **Step 6 PASS**: run Step **13b–13c** (`make check`, `synthetic_browser_matrix.py`), update `RUN-SUMMARY.json` roadmap gates from pin packet evidence.

## This stop (2026-12-08, after the Step 13 gates)

**Credentials — no rotation, no live keys.**

- The Gemini key is **unchanged and still valid**. Only its plaintext copy was removed from `pb-qual-backend-01` instance metadata. No key was rotated, deleted or reissued.
- Stripe and Lob stay **test/sandbox** (`sk_test_`, `test_`, Stripe CLI webhook forwarding, Lob sandbox). No live key was loaded and no production webhook was configured. Live cutover still requires D8 written authorization plus `PB_ALLOW_LIVE=1`.

**Launch VM `pb-qual-backend-01` (us-west1-a).**

- Re-bootstrapped with a **secret-free** startup script at `~/Vault/Ops/runs/pb-f50129c.a7410687/deploy/vm-bootstrap.sh`. It mounts `pb-qual-data-01`, restores Docker and logs env key **names** only.
- Currently **RUNNING**. Disk mounted, Docker 29.1.3, `/srv/parkingbreaker/env` is `root 0:600` and already holds `STRIPE_SECRET_KEY=sk_test_…`, `LOB_API_KEY=test_…`, `PB_TICKET_OCR_PRESET`, `PB_LLM_RESEARCH_PRESET`, `PB_WORKER_SECRET`, `GEMINI_API_KEY`, `PB_AUTH_LINK_KEY`, `RESEND_API_KEY`, plus the `dotgov-2026-11-26.csv` snapshot.
- It is **test-mode launch-ready**; no Secret Manager injection and no IAM grant were needed.

**Code.**

- `ticket_intake_service.py` catch-all now logs `exc_type` and `exc_detail` after the existing fields. `exc_detail` carries the message only for `LlmProviderError` (always built here with fixed text), redacted and bounded to 200 chars; any other exception logs `withheld` so a raw provider body can never reach the log.
- OCR overlay fixes: `findings.py` comment reflow, `ticket_ocr.py` duplicate annotations removed, `test_ticket_ocr.py` `JsonValue` annotations.
- `make check` on the pin export: **lint and mypy green (544 files)**; pytest **FAILED — 1 failed, 15034 passed** in 51m25s.
  - Failing test: `tests/test_saugus_and_prehold_checkout.py::test_saugus_browser_runner_records_auth_failures_and_enforces_mandatory_photo_gate` (`tests/test_saugus_and_prehold_checkout.py:3013`): `assert ready_line == "OWNER_OPEN_AT_HANDOFF"` got `''`.
  - Cause: that test `require`s `web/node_modules/playwright` from the pin export, and that directory does not exist there, so the Node helper exits before printing. Chrome and the Playwright browser cache are present on the workstation; only the npm package is missing in the export.
  - Unrelated to this stop's changes (OCR overlay, reading-failure logging). Remedy: `npm ci` in `/var/tmp/pb-export-f50129c/web`, then re-run that one test.
- Repo `main` still fails its own `make check` on unrelated bench debt from `ac70c82` (39 ruff errors, `test_bench_score` duplicate-module mypy error).

**Runner manifest moved to `6094d248…`** after `prepare-source.py` (archive `afc7e534…`, 469 files) and a regenerated `preflight-evidence.sha256` (backup `preflight-evidence.sha256.bak-20261208-135351`). The pin export's staged operator was stale at run 11's `4b44d736…` and was updated too; `tools/` is not in the archived source set, so it does not affect the image.

**Still open:** Step 13b closure (install `web` deps in the pin export and re-run the one failing test), local test-mode ticket-reading reproduction, Step 6 hosted retry, Step 15 test-mode gate receipts.

## Workstation

Disk-backed `TMPDIR` (e.g. `/var/tmp/pb-qual-tmp`). After each step: `STEP n PASS|FAIL|BLOCKED | HEAD sha | numbers | paths`.

## Reference

- [Controlled-beta](docs/operations/controlled-beta.md#december-5-shipping-rehearsal) · [Last hosted filing](docs/verification/saugus-hosted-destination-2026-12-05.json) · [Local qual f50129c](docs/verification/launch-local-qualification-f50129c-2026-12-08.json)