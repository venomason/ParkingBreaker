# ParkingBreaker filesystem audit — 2026-12-09

Repo: `/home/ghostmonday/Desktop/ParkingBreaker-Codebase` · branch `main` @ `e430ccf`
Scope: read-only audit. **Nothing has been deleted or moved.**

---

## 1. Bottom line

**Your current codebase is NOT on Google Drive.** Drive holds only pre-repo material from
2026-10-14; this repository was initialized 2026-11-14 and has 369 commits, none of which exist
on Drive.

What actually protects your work today is **GitHub** (`origin` = `venomason/ParkingBreaker`):
local `main` is identical to `origin/main`, and every local branch tip is already contained in an
origin ref. So all *committed* work is safe offsite — just not on Drive.

A small amount of work is protected by **nothing** (machine-only): 20 commits in local-only refs,
uncommitted edits in one worktree, 2 untracked test files, and ~380 MB of ignored run artifacts.
See §4.

---

## 2. Google Drive audit

Two rclone Drive remotes exist. `googledrive:` is **empty** (0 B of a 15 GiB free-tier quota).
The real account is `srorapid:`.

| Drive path | Contents | Size | Date | Covers current repo? |
|---|---|---|---|---|
| `ParkingBreaker backups/2026-10-14/` | `parkingbreaker-legacy-20261014.bundle` (main @ `a077746`), `parkingbreaker-fresh-20261014.bundle` (agent checkpoint refs), `parkingbreaker-fresh-uncommitted-20261014.tar.gz` | 12.7 MiB | 2026-10-14 | **No** — predates the repo by a month |
| `Backups/GhostMachine-mirror/home/` | home directory mirror (`.config`, `.codex`, `.claude`, …) | unverified (API quota error) | 2026-10-14 | **No** — same date, pre-repo |
| `Backups/amirs files/Personal Drive Backups/` | `rclone size` reports 86 objects / 95.5 GiB, but `lsf`/`lsjson` return an empty listing | 95.5 GiB (claimed) | 2026-10-03 | **Unverified** — cannot enumerate, do not count on it |
| `ParkingBreaker print packet 2026-12-08/` | `00-ParkingBreaker-print-packet-combined.pdf` | small | 2026-12-08 | No — a print packet, not a backup |
| Drive root | loose docs: `ParkingBreaker source part 1–4.md`, several `.docx`/`.xlsx` | — | — | No — legacy exports |

**Drive coverage of the current repo: 0 of 369 commits.**

---

## 3. What is genuinely backed up

- **`main`** — `e430ccf` local = `e430ccf` `origin/main`. 0 unpushed commits.
- **All 49 local branches** — every tip is contained in an origin ref (0 commits unique per branch).
- **All 51 worktree HEADs** — each commit is reachable from `origin/main` or
  `origin/consolidated/all-work-20261206-234450`.
- **Tracked content** — 1,200 files, 35 MB, all in git history (`.git` = 98.8 MB, 4 packs, 26.2 MiB
  packed + 11.1 MiB loose, 201 prune-packable objects).

---

## 4. Machine-only material (no backup anywhere)

| Item | Detail | Risk |
|---|---|---|
| `refs/stash` | 2 commits — "Preserve local edits verified in the ParkingBreaker launch integration" (2026-11-21) | lost if repo deleted |
| `refs/recovery/consolidation-before-publication-prune` | 1 commit | lost if repo deleted |
| `refs/agents/*/checkpoints/turn/*` | 13 commits across 5 agent sessions (2026-11-28 → 11-30) | lost if repo deleted |
| `/var/tmp/pb-export-f50129c` | **6 modified source files, uncommitted**: `customer_checkout.py`, `research/findings.py`, `ticket_ocr.py`, `ticket_vision.py`, `test_ticket_ocr.py`, `tools/qualification/saugus_post_login.py` | **highest** — lives in `/var/tmp` |
| `backend/tests/mm_check_fake_seams.py`, `backend/tests/test_bench_fakes.py` | untracked in main repo | lost if repo deleted |
| `output/` | 352.6 MB, 4,968 files of browser/OCR run artifacts (git-ignored) | lost if repo deleted |
| `build-kit/evidence/checks/` | 30.3 MB, 653 files (git-ignored) — **referenced by tracked `docs/verification/*.json`** | breaks verification docs |
| `parkingbreaker.sqlite*` (root + `backend/`) | local app DBs | app data |
| `.env`, `backend/.env.qualification` | secrets, intentionally unbacked | — |

Total: **20 commits + 1 dirty worktree + 2 untracked files + ~383 MB of artifacts** exist only on
this disk.

---

## 5. Annotated file tree

Sizes are apparent size; `[size, N files]` per directory. Generated 2026-12-09.

```text
TOTAL 1.3G in 45677 files (apparent size, incl. .git)
├── .agents/  [2B, 1 files]
│ └── worktrees/  [2B, 1 files]
├── .codex/  [112B, 1 files]
│ └── environments/  [112B, 1 files]
├── .cursor/  [3.8K, 4 files]
│ ├── rules/  [705B, 2 files]
│ │   · model-usage.jsonl  [2.8K]
│ │   · README.md  [284B]
├── .git/  [98.8M, 1394 files]
├── .hypothesis/  [178.9K, 266 files]
├── .mypy_cache/  [33.6M, 18 files]
├── .playwright-cli/  [372.9K, 18 files]
│ │   · page-2026-11-16T17-43-53-938Z.png  [170.3K]
│ │   · page-2026-11-16T17-45-14-497Z.png  [162.2K]
│ │   · console-2026-11-19T00-32-45-470Z.log  [13.5K]
│ │   · page-2026-11-19T00-31-23-318Z.yml  [3.5K]
│ │   · page-2026-11-19T01-02-23-254Z.yml  [3.2K]
│ │   · page-2026-11-19T01-39-51-389Z.yml  [3.2K]
│ │   · … 12 more files [17.0K]
├── .pytest_cache/  [23.5K, 5 files]
├── .ruff_cache/  [3.6K, 16 files]
├── .vscode/  [42B, 1 files]
│ │   · settings.json  [42B]
├── backend/  [358.3M, 15177 files]
│ ├── .hypothesis/  [513.4K, 546 files]
│ ├── .mypy_cache/  [93.6M, 18 files]
│ ├── .pytest_cache/  [6.8M, 5 files]
│ ├── .ruff_cache/  [73.4K, 13 files]
│ ├── .venv/  [222.7M, 13353 files]
│ ├── data/  [156.1K, 47 files]
│ │ ├── cities_2x/  [152.0K, 45 files]
│ ├── src/  [8.7M, 456 files]
│ │ └── parkingbreaker/  [8.7M, 456 files]
│ ├── tests/  [24.7M, 734 files]
│ │ ├── __pycache__/  [19.6M, 377 files]
│ │ ├── fixtures/  [542.4K, 19 files]
│ │   · parkingbreaker.sqlite  [1020.0K]
│ │   · uv.lock  [101.4K]
│ │   · Dockerfile  [1.6K]
│ │   · pyproject.toml  [1.0K]
│ │   · .env.qualification  [312B]
├── build-kit/  [37.2M, 839 files]
│ ├── evidence/  [36.8M, 825 files]
│ │ ├── bench-pages/  [5.4M, 128 files]
│ │ ├── benchmark-source-gaps-2026-11-14/  [688.7K, 11 files]
│ │ ├── checks/  [30.3M, 653 files]
│ │ ├── customer-choice-rules-20261116-mobile/  [88.6K, 7 files]
│ │ ├── ocr-routing-20261116-mobile/  [34.8K, 7 files]
│ │ ├── ocr-routing-20261116-mobile-2/  [82.8K, 7 files]
│ │ ├── ocr-routing-20261116-mobile-3/  [86.6K, 7 files]
│ │ └── task-T37-2026-10-22/  [149.5K, 5 files]
│ ├── fixtures/  [22.0K, 1 files]
│ ├── scripts/  [362.1K, 11 files]
│ │ ├── __pycache__/  [251.5K, 6 files]
│ └── state/  [6.8K, 2 files]
├── deploy/  [50.6K, 22 files]
│ ├── systemd/  [1.6K, 6 files]
│ │   · lifecycle.sh  [10.8K]
│ │   · render-private-frontend.py  [6.7K]
│ │   · backup.sh  [4.8K]
│ │   · cloudrun-frontend.service.yaml  [4.6K]
│ │   · compose.private-vm.yaml  [4.4K]
│ │   · compose.production.yaml  [4.3K]
│ │   · … 10 more files [13.4K]
├── docs/  [5.5M, 106 files]
│ ├── bench/  [188.0K, 3 files]
│ ├── operations/  [85.5K, 2 files]
│ ├── plans/  [28.9K, 3 files]
│ ├── verification/  [5.0M, 90 files]
│ │ ├── ticket-scenarios/  [3.8M, 22 files]
│ │ ├── unfamiliar-issuer-fixtures/  [97.1K, 2 files]
│ │   · BETA-READINESS.md  [86.0K]
│ │   · ROADMAP.md  [29.3K]
│ │   · PARKINGBREAKER-ENGINEERING-STORY.md  [24.4K]
│ │   · TELEMETRY-FOUNDATION.md  [20.9K]
│ │   · CONSOLIDATION.md  [7.2K]
│ │   · CUSTOMER-CHOICE-RULES.md  [5.6K]
│ │   · … 2 more files [9.0K]
├── legacy/  [284.8K, 10 files]
│ ├── backend/  [52.2K, 1 files]
│ │ └── docs/  [52.2K, 1 files]
│ ├── docs/  [224.5K, 6 files]
│ │ ├── reports/  [10.0K, 1 files]
│ │   · HANDOFFlegacy.md  [6.0K]
│ │   · manifest.json  [1.4K]
│ │   · README.md  [684B]
├── output/  [352.6M, 4968 files]
│ ├── android-usability/  [26.4M, 218 files]
│ │ ├── curbside-ocr/  [59.0K, 8 files]
│ │ ├── curbside-paid/  [24.1M, 158 files]
│ │ ├── paid-ocr/  [57.2K, 8 files]
│ ├── brand/  [323.9K, 3 files]
│ │ └── parkingbreaker-logo/  [323.9K, 3 files]
│ ├── filing-rules-disk-paid/  [24.1M, 158 files]
│ │ ├── browser/  [23.9M, 150 files]
│ ├── filing-rules-mobile/  [123.7K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── filing-rules-mobile-stable/  [122.1K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── filing-rules-ocr-stable/  [57.0K, 8 files]
│ ├── hurtle-identity-mobile-final/  [123.1K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── hurtle-identity-paid-01/  [513.2K, 36 files]
│ │ ├── browser/  [335.9K, 28 files]
│ ├── hurtle-identity-paid-final/  [24.0M, 158 files]
│ │ ├── browser/  [23.8M, 150 files]
│ ├── hurtle-identity-paid-ocr-final/  [57.1K, 8 files]
│ ├── hurtle-verified-mobile/  [121.1K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── hurtle-verified-paid/  [12.2M, 158 files]
│ │ ├── browser/  [11.9M, 150 files]
│ ├── hurtle-verified-paid-ocr/  [55.8K, 8 files]
│ ├── hurtles-block-text-mobile/  [123.0K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── hurtles-block-text-paid/  [23.9M, 158 files]
│ │ ├── browser/  [23.7M, 150 files]
│ ├── hurtles-block-text-paid-ocr/  [57.2K, 8 files]
│ ├── launch-first-legacy-free-ocr/  [121.4K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── launch-first-legacy-paid/  [25.9M, 158 files]
│ │ ├── browser/  [25.7M, 150 files]
│ ├── launch-first-paid-ocr-joined/  [55.6K, 8 files]
│ ├── launch-r02-20261118-jkh7vR/  [53.3M, 429 files]
│ │ ├── after-fix-firefox/  [310.9K, 12 files]
│ │ ├── after-fix-mobile/  [119.2K, 12 files]
│ │ ├── after-fix-paid/  [25.9M, 158 files]
│ │ ├── after-fix-paid-ocr/  [53.8K, 8 files]
│ │ ├── firefox-mobile-ocr/  [313.8K, 12 files]
│ │ ├── mobile-ocr/  [120.9K, 12 files]
│ │ ├── paid/  [25.9M, 158 files]
│ │ ├── paid-ocr/  [54.8K, 8 files]
│ │ ├── webkit-diagnostic/  [96.7K, 9 files]
│ │ ├── webkit-final/  [146.1K, 10 files]
│ │ ├── webkit-local/  [66.7K, 10 files]
│ │ ├── webkit-proxy-fixed/  [158.4K, 10 files]
│ │ └── webkit-repeat/  [156.2K, 10 files]
│ ├── local-release-f90fd82dfcff/  [11.0M, 9 files]
│ ├── ocr-slice-validation-20261117/  [8.2M, 161 files]
│ │ ├── browser-evidence/  [22.6K, 9 files]
│ │ ├── browser-final/  [189.3K, 14 files]
│ │ ├── logs/  [6.3M, 22 files]
│ │ ├── tmp/  [1.7M, 113 files]
│ ├── paid-cohort-browser-20261118/  [23.7M, 158 files]
│ │ ├── browser/  [23.5M, 150 files]
│ ├── paid-cohort-mobile-20261118/  [122.8K, 11 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── paid-cohort-ocr-20261118/  [59.2K, 8 files]
│ ├── pdf/  [212.8K, 1 files]
│ ├── playwright/  [43.0M, 143 files]
│ │ ├── brand-preview-20261116/  [539.3K, 5 files]
│ │ ├── card-motion-20261116/  [1023.0K, 8 files]
│ │ ├── city-light-20261116/  [1011.9K, 8 files]
│ │ ├── curbside-statement/  [33.4M, 96 files]
│ │ ├── hurtle-identity/  [1.7M, 9 files]
│ │ ├── hurtle-journey/  [1.4M, 6 files]
│ │ └── hurtles-block/  [3.9M, 11 files]
│ ├── release-20261117/  [26.1M, 184 files]
│ │ ├── ocr-browser/  [120.8K, 12 files]
│ │ ├── paid-browser/  [85.4K, 8 files]
│ │ ├── paid-browser-final/  [25.9M, 158 files]
│ │ ├── timing-results/  [45B, 1 files]
│ ├── source-export/  [124.0K, 2 files]
│ ├── t/  [13.8M, 2497 files]
│ │ ├── node-compile-cache/  [12.2M, 2465 files]
│ │ └── playwright-transform-cache-1000/  [1.6M, 32 files]
│ ├── t02-browser-ocr-mobile-20261117/  [121.5K, 12 files]
│ │ ├── browser/  [297B, 3 files]
│ ├── t02-browser-paid-20261117/  [21.3K, 8 files]
│ ├── t02-browser-paid-20261117-retry/  [25.9M, 158 files]
│ │ ├── browser/  [25.7M, 150 files]
│ ├── t02-verification-20261117/  [6.9M, 10 files]
│ │   · paid-cap-collection-20261118.log  [1.5M]
│ │   · launch-first-integrated-check.log  [54.7K]
│ │   · launch-first-integrated-final.log  [16.7K]
│ │   · launch-first-increment1-check.log  [16.5K]
│ │   · paid-cap-backend-20261118.log  [16.0K]
│ │   · launch-first-increment1.patch  [13.0K]
│ │   · … 12 more files [23.9K]
├── scripts/  [1.5K, 1 files]
│ │   · flash-key.sh  [1.5K]
├── support-system/  [33.3K, 7 files]
│ ├── apps-script/  [15.1K, 5 files]
│ ├── tests/  [11.7K, 1 files]
│ │   · README.md  [6.5K]
├── tools/  [1.6M, 83 files]
│ ├── control-dashboard/  [30.8K, 3 files]
│ ├── deepseek-delegate/  [34.3K, 3 files]
│ ├── qualification/  [1.4M, 67 files]
│ │ ├── __pycache__/  [435.5K, 16 files]
│ │ ├── vision-data/  [510.4K, 10 files]
│ ├── source-review/  [171.1K, 6 files]
│ │ ├── __pycache__/  [126.6K, 3 files]
│ ├── tests/  [17.0K, 3 files]
│ │ ├── __pycache__/  [13.3K, 2 files]
│ │   · consolidate-codebase.py  [14.6K]
├── web/  [488.1M, 22721 files]
│ ├── app/  [326.9K, 29 files]
│ │ ├── access/  [384B, 2 files]
│ │ ├── design-preview/  [6.5K, 6 files]
│ │ ├── dev-worker/  [1.1K, 1 files]
│ │ ├── motion-preview/  [7.6K, 4 files]
│ │ ├── outcomes/  [410B, 2 files]
│ │ ├── privacy/  [1.0K, 1 files]
│ │ ├── refund-policy/  [999B, 1 files]
│ │ ├── terms/  [1.2K, 1 files]
│ │ ├── try-hurtle/  [728B, 1 files]
│ ├── components/  [422.4K, 62 files]
│ │ ├── brand/  [86.0K, 12 files]
│ ├── lib/  [356.1K, 10 files]
│ ├── node_modules/  [473.6M, 22512 files]
│ ├── public/  [10.5M, 55 files]
│ │ ├── fonts/  [633.7K, 33 files]
│ │ └── images/  [9.9M, 22 files]
│ ├── scripts/  [281B, 1 files]
│ ├── test-results/  [2.1M, 5 files]
│ ├── tests/  [431.7K, 36 files]
│ │ ├── support/  [4.3K, 2 files]
│ │   · package-lock.json  [220.1K]
│ │   · tsconfig.tsbuildinfo  [150.6K]
│ │   · playwright.beta.config.ts  [4.2K]
│ │   · next.config.ts  [3.1K]
│ │   · package.json  [1.1K]
│ │   · Dockerfile  [928B]
│ │   · … 5 more files [2.0K]
│   · parkingbreaker.sqlite-wal  [1.8M]
│   · ParkingBreaker-PLAN-v2.md  [62.6K]
│   · parkingbreaker.sqlite-shm  [32.0K]
│   · HANDOFF.md  [8.5K]
│   · .env  [7.9K]
│   · README.md  [7.0K]
│   · … 13 more files [18.4K]
```

### Largest individual files

| Size | Path | Class |
|---|---|---|
| 96.2M | `web/node_modules/@next/swc-linux-x64-gnu/next-swc.linux-x64-gnu.node` | regenerable |
| 35.7M | `backend/.venv/.../__mypyc.cpython-312-x86_64-linux-gnu.so` | regenerable |
| 34.0M | `web/node_modules/@napi-rs/canvas-linux-x64-gnu/skia.linux-x64-gnu.node` | regenerable |
| 22.9M | `backend/.venv/bin/ruff` | regenerable |
| 17.8M | `web/node_modules/@img/sharp-libvips-linux-x64/lib/libvips-cpp.so.8.18.7` | regenerable |
| 10.9M | `output/local-release-f90fd82dfcff/build-context.tar.gz` | artifact |
| 7.8M | `backend/.mypy_cache/3.12/cache.9.db` (+ 15 more, 93.6M total) | regenerable |
| 6.8M | `output/t02-verification-20261117/backend-full.xml` | artifact |
| 6.5M | `backend/.pytest_cache/v/cache/nodeids` | regenerable |
| 6.3M | `output/ocr-slice-validation-20261117/logs/collect-clean.log` | artifact |

### File-type mix

| Ext | Count | Size | Note |
|---|---|---|---|
| png | 800 | 287.9M | almost all in `output/` |
| js | 11,334 | 137.9M | `node_modules` |
| .node | 4 | 132.9M | native binaries |
| db | 32 | 127.2M | mypy/pytest caches |
| map | 3,421 | 122.1M | source maps in `node_modules` |
| py | 8,509 | 66.6M | `.venv` + source |
| so | 260 | 66.4M | `.venv` |
| pyc | 4,451 | 51.3M | `__pycache__` |
| json | 2,474 | 44.1M | data + evidence |
| log | 590 | 18.8M | `output/` |

---

## 6. Cleanup plan (tiers)

### Tier A — regenerable, safe to delete now (~872 MB)
Nothing here is unique; all of it rebuilds from `package-lock.json` / `uv.lock` / source.

| Path | Size | Rebuild |
|---|---|---|
| `web/node_modules/` | 473.6M | `npm ci` |
| `backend/.venv/` | 222.7M | `uv sync` |
| `backend/.mypy_cache/` + `.mypy_cache/` | 127.2M | auto |
| `backend/tests/__pycache__/` + all `__pycache__/` | ~24.6M | auto |
| `output/t/` (node compile + playwright transform cache) | 13.8M | auto |
| `backend/.pytest_cache/` + `.pytest_cache/` | 6.8M | auto |
| `web/test-results/` | 2.1M | auto |
| `.hypothesis/`, `backend/.hypothesis/`, `.ruff_cache/`, `backend/.ruff_cache/` | 0.8M | auto |
| `web/tsconfig.tsbuildinfo`, `.playwright-cli/` | 0.5M | auto |

Without `node_modules`/`.venv` (no reinstall needed): **~176 MB**.

### Tier B — stale run artifacts (~339 MB after Tier A's `output/t/`)
`output/` is 352.6 MB across 36 dated run folders, mostly 2026-11-17/18 paid-cohort browser runs.
- 150 byte-identical duplicate groups (389 files, 110.9 MB); keeping one copy per group reclaims
  **64.7 MB**.
- **Not backed up anywhere.** Archive to Drive before deleting if any of it is launch evidence.

### Tier C — do NOT delete
- `build-kit/evidence/checks/` (30.3M) — referenced by tracked `docs/verification/*.json`.
- `build-kit/evidence/bench-pages/` (5.4M) — tracked, hash-addressed (`.gitattributes` marks it
  `-text -diff`).

### Tier D — back up before touching anything
The 20 local-only commits, the `/var/tmp/pb-export-f50129c` edits, and the 2 untracked test files
(§4). The `/var/tmp` worktree is the urgent one.

### Repo hygiene notes (no action needed)
- Every heavy directory is already correctly git-ignored — no risk of committing junk.
- 51 worktrees are registered; ~30 live in `/var/tmp` and `~/Workspace`, all clean except the
  ones listed in §4.
- 49 local branches have no origin counterpart, but all their commits are already on origin.

---

## 7. Security note

While inspecting rclone remotes, the `second-pc` SFTP password was printed into this session's
transcript. **Rotate that password** on host `10.0.0.9` and update `rclone config`.

---

## 8. Actions taken (2026-12-09)

### Machine-only work pushed to GitHub — done

- `/var/tmp/pb-export-f50129c`: 6 modified files committed on
  `backup/pb-export-f50129c-uncommitted-20261209` (commit `2736ce4`, 218 insertions) and pushed.
- 20 local-only commits pushed as 14 branches under `backup/` — the stash, the recovery ref, and
  13 agent checkpoint commits.
- 2 untracked test files committed to `backup/untracked-tests-20261209` (commit `9a18f76`).
- Verified afterwards: `git rev-list --count --all --not --remotes=origin` = **0**.

### Artifacts archived to Drive — done and verified

| Drive object | Bytes | MD5 | Contents |
|---|---|---|---|
| `srorapid:ParkingBreaker backups/2026-12-09/pb-output-2026-12-09.tar` | 357,550,080 | `23042cfc1d2529687ad6f6cb80a3ebf4` | all of `output/` except the `output/t` compile cache (2,677 entries) |
| `srorapid:ParkingBreaker backups/2026-12-09/pb-evidence-checks-2026-12-09.tar` | 32,296,960 | `bd9349a688abdaa6602cabdbf3d0fad4` | `build-kit/evidence/checks/` (654 entries) |

Both were verified by size and MD5 against the local originals before anything was deleted.
A first attempt uploaded ~2,500 individual files at roughly 1 MB/min because of Drive's per-object
overhead; it was cancelled, the partial folder purged, and the two archives uploaded instead.

### Deletions — done

- `output/` removed locally (352.6 MB). The Drive archive is now the only copy.
- Caches removed: `.mypy_cache` (34M), `backend/.mypy_cache` (94M), `backend/.pytest_cache` (6.8M),
  `.pytest_cache`, `.hypothesis`, `backend/.hypothesis`, `.ruff_cache`, `backend/.ruff_cache`,
  `web/test-results` (2.1M), `web/tsconfig.tsbuildinfo`, `.playwright-cli`, and 11 `__pycache__`
  directories.
- Repo went from ~1.4 GB to **840 MB**. `web/node_modules` (474M) and `backend/.venv` (200M) were
  left untouched.
- The planned dedupe was **skipped**: with `output/` deleted, removing its 239 duplicate files would
  have been redundant.

### Not touched

- `build-kit/evidence/checks/` remains local (30.3M) — tracked verification docs reference it.
- All worktrees and branches — see `WORKTREE-BRANCH-REVIEW-2026-12-09.md`.
- Local SQLite databases and `.env` files.
