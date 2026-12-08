# ParkingBreaker launch handoff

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
| **Repo `main`** | `304f1f5` + pending commit: pre-sealed digest policy, runner manifest pin, this handoff |
| **Filing pin** | `f50129c7647237180075c07a91af25f6c75a058a` |
| **Ops layout** | `~/Vault/Ops/runs/pb-f50129c.a7410687` · allocation `saugus-launch-f50129c-unattended` |
| **Runner manifest** | `9d7098e8f8c154ff2c444cde7b8693e2eb0c6ef8ea92f824f28abbba3e86e852` (Vault `qualified-runner/preflight-evidence.sha256`) |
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

## Workstation

Disk-backed `TMPDIR` (e.g. `/var/tmp/pb-qual-tmp`). After each step: `STEP n PASS|FAIL|BLOCKED | HEAD sha | numbers | paths`.

## Reference

- [Controlled-beta](docs/operations/controlled-beta.md#december-5-shipping-rehearsal) · [Last hosted filing](docs/verification/saugus-hosted-destination-2026-12-05.json) · [Local qual f50129c](docs/verification/launch-local-qualification-f50129c-2026-12-08.json)