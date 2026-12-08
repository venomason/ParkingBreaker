# ParkingBreaker agent workflow

**Stage:** public preview; paid intake closed; launch evidence **NO-GO** until [docs/BETA-READINESS.md](docs/BETA-READINESS.md) gates pass.

**Authority:** Amir’s current task and owner approvals supersede older notes. [HANDOFF.md](HANDOFF.md) resumes launch work. [docs/ROADMAP.md](docs/ROADMAP.md) owns remaining tasks. [docs/BETA-READINESS.md](docs/BETA-READINESS.md) owns the release decision and receipts only.

[CLAUDE.md](CLAUDE.md) and [GEMINI.md](GEMINI.md) are thin entry points. Architecture map: [docs/CURSOR-AGENT-ONBOARDING.md](docs/CURSOR-AGENT-ONBOARDING.md). Prior workflows: [legacy/docs/AGENTS-2026-11-workflow.md](legacy/docs/AGENTS-2026-11-workflow.md), [legacy/docs/AGENTS-2026-12-cursor-orchestration.md](legacy/docs/AGENTS-2026-12-cursor-orchestration.md).

---

## MiniMax M4 → Grok Build orchestration

Use this split when Amir runs **MiniMax M4 / mcode** as lead and wants implementation through **Grok Build** (not in-session bulk edits by the lead).

### Roles

| Role | Responsibility |
| --- | --- |
| **MiniMax M4 / mcode (lead)** | Architect, sprint planner, code reviewer, QA gatekeeper. Owns scope, launch gate order, and acceptance. |
| **Grok Build** (`/home/ghostmonday/.grok/bin/grok`) | Primary implementation engineer for delegated sprints. |
| **Cursor chat (when open)** | Same lead duties; may delegate to Grok **or** Composer 2.5 per Amir’s direction for that session. |

Grok and Composer are **implementers only**. They do **not** override owner spend caps, `R07`, live providers, or [HANDOFF](HANDOFF.md) pin without explicit approval.

### Invoke Grok Build (non-interactive)

Avoid TUI hangs: headless prompt, auto-approve tools, JSON output.

```bash
cd /home/ghostmonday/Desktop/ParkingBreaker-Codebase
grok --single "<scoped sprint prompt>" \
  --permission-mode bypassPermissions \
  --output-format json
```

Equivalents: `-p` for `--single`; `--always-approve` if bypass mode is unavailable.

- **`--worktree sprint-<name>`** (or `-w`): isolate risky refactors; lead inspects worktree diff before merge.
- **`--continue`** (`-c`): resume if `--max-turns` stopped mid-sprint.
- **`--worktree-ref <sha>`**: base worktree on the launch pin (e.g. `f50129c7647237180075c07a91af25f6c75a058a`), not moving `main` blindly.

After every Grok run: `git status -sb`, review diff, run the verification slice in **Verification and harness discipline** below. Reject or re-prompt on regressions, secrets, or dead code.

### Launch-readiness loop (ParkingBreaker)

1. **Audit:** Read **HANDOFF** → **BETA-READINESS** one-order decision → relevant **ROADMAP** gate (currently **Gate 1 Filing**: [docs/plans/gate-01-filing.md](docs/plans/gate-01-filing.md)). Check env, pin SHA, tests, and hosted rehearsal prerequisites—not generic “app launch.”
2. **Delegate:** Break missing work into atomic sprints; execute via `grok --single ...`. Hosted Google spend requires recorded owner ceiling (see owner pin / gate execution JSON under `docs/verification/`).
3. **Review:** Diff every sprint; enforce **Product, legal, storage and money invariants** below on all implementers.
4. **Verify:** Disk-backed `TMPDIR`; `make check`, `make web-check`, `make qualification-check` on the **exact pin SHA**; synthetic browser only per harness rules. Playwright MCP / browser tools for UI flows when the sprint touches the web journey—no substitute for filing or money gates.
5. **Gate:** Do not declare beta **GO** or check ROADMAP boxes without dated receipts in `docs/verification/`. Local green is not hosted proof.

---

## Cursor (when Grok is not the implementer)

If Amir does **not** direct Grok for a task, default remains:

- **Composer 2.5** (Cursor Task), bounded scope and explicit verification commands.
- **Composer 2.5 Fast:** only when Amir explicitly asks.
- **`mm` (MiniMax M3.1 Flash):** only when Amir explicitly asks.
- Log delegated jobs in [.cursor/model-usage.jsonl](.cursor/model-usage.jsonl).
- Do not take over jobs already on a worker.

Hooks: [.cursor/rules/orchestrator-only.mdc](.cursor/rules/orchestrator-only.mdc), [.cursor/rules/model-usage.mdc](.cursor/rules/model-usage.mdc).

## Other agents and review (`agy`, Claude Code, Gemini CLI)

- Implementing agents **must obey** the product and verification sections below regardless of host.
- **Gemini 4 Carbon** via `agy` (`gemini-4-carbon-high`): **read-only** review at **launch phase boundaries** (rehearsal pin, pre–private-window, standing cutover)—not every edit.
- Verify external review independently; never treat model output as test evidence without running checks.

## Efficient context

- Run `git status -sb` and inspect the relevant diff first; preserve unrelated uncommitted work.
- Read order: **HANDOFF** → **BETA-READINESS** → **ROADMAP** slice → named files/tests. Use `rg` and bounded reads.
- Do not load full consolidation exports (~20 MB) or entire `docs/verification/` trees for a narrow change.
- For substantive code changes, state defect/requirement, intended behavior, affected files, invariants, and acceptance checks briefly before editing.
- Complete authorized reversible work locally without stalling on **NO-GO** for unrelated gates. Ask only for material owner decisions or explicit spend/activation approval (`B01` / `R07`, Google allocation, live mail, production cutover). Tool approval denials are final for that path. Keys in `.env` or Secret Manager are **not** spending or activation authority.

## Product, legal, storage and money invariants

- **Clerical scope:** Customers supply and confirm their own facts and wording. Enforce `appeal/proofread.py` (`BANNED_PHRASES`)—never invent legal arguments, cite unverified statutes, estimate win odds, or promise dismissal. Keep disclosures, hold-expiry terms, refund rules, and price arms consistent across web views, proof pages, and emails (`P08`).
- **Mandatory OCR and fail-closed `.gov` routing:** Intake cannot bypass OCR on current ticket photos; keep `literal` vs customer-`adopted` distinct with zero `O`/`0` guessing; invalidate confirmations on edit (`P01`). Require verified official mail-in contest eligibility for the exact issuer and stage plus triple-gated `latest_safe_send_date` feasibility. Stop before card hold or mail on payment-only boxes, online-only portals, wet-signature/original-stub requirements, or unresolved facts. After research-path edits, run `python3 build-kit/scripts/kit.py doctor` against [build-kit/state/guard-freeze.json](build-kit/state/guard-freeze.json).
- **Single durable authority:** Single-writer SQLite (`PYTHON=/usr/bin/python3.12`, Linux OFD locks), append-only `pb_case_history` and `pb_journey_events`, evidence-backed `ledger.py`. Atomic milestone writes; zero HTTP inside SQLite write transactions. Failed attempts need durable evidence; never leave success after rollback. Reconcile uncertain provider state (`RESTORE_QUARANTINE.json` / `NEEDS_EXTERNAL`) from pre-interruption anchors before retry. Register new tables in `retention_inventory.py` and `retention_plan.py` (`R05`).
- **Four-state money and remedies:** Keep `no_authorization`, `requires_capture`, `cancelled/released`, and `captured_and_dispatched` distinct. Persist idempotency keys, customer-approved PDF + envelope SHA-256 manifests, and decision-time Lob evidence (`paid_capture_evidence.py`) before capture. Deterministic full refunds for verified non-mailing or system-address errors without manual chat delay (`P07`). Scope ledgers and cohort reports (`paid_beta_report.py`) on or after `2026-11-16`.

## Verification and harness discipline

- Add regression tests for meaningful behavior changes. Run focused tests first; include recovery, atomicity, retention, and integrity suites when storage, lifecycle, auth, money, or mail code changes.
- **Backend / qualification:** `make check`, `make qualification-check` on candidates.
- **Frontend:** `make web-check` sequentially—never concurrent with another Next.js build or browser rehearsal.
- **This workstation:** use disk-backed `TMPDIR` for full suites (local `/tmp` tmpfs is too small for SQLite WAL tests).
- Synthetic browser: disk-backed `--out /tmp/pb-…`; one `application_fingerprint` per campaign; do not edit tracked harness files while `synthetic_rehearsal.py` or `synthetic_browser_matrix.py` runs.
- Release images: full 40-char lowercase SHA and candidate-specific tags (`deploy/check-build-inputs.sh`); `staging` and `latest` forbidden.
- Markdown-only edits: diff, link, and consistency checks unless a gate requires full suite.
- Inspect the final diff. Never weaken assertions, widen types to `Any`, suppress unexpected failures, or accept unverified worker claims as proof.

## Telemetry and completion

- Journey economics: `estimated`, `reserved`, and `billed` are distinct. Client observations (`J02`) and AI diagnoses are not authoritative business facts.
- Redact diagnostics; no secrets, bearer links, payment identifiers, or raw customer PII/photos in logs, Slack, or bundles ([TELEMETRY-FOUNDATION.md](docs/TELEMETRY-FOUNDATION.md#owner-investigation-requirements)).
- Distinguish `implemented`, `tested`, `configured`, `live`, and `measured`. Local or synthetic passes do not prove live provider delivery, physical devices, or profitability.
- Finish with what changed, exact check results, limits, and the next task—update canonical docs when the pin or evidence moves, not parallel handoff files.