# ParkingBreaker audit artifacts — how to read this folder

**Also mirrored** (for Desktop reviewers) at  
`~/Desktop/ParkingBreaker-Codebase-review/` — **beside** `consolidated-parts/`, not inside it. Prefer that folder when working with the 20-part dump; this `docs/audit/` copy stays in the live git tree.

This folder exists so expensive reviewers (Launch Lead, Grok, humans) do **not** have to load the whole repo or the 20-part dump. Use this README as the map of maps.

---

## Two different “views” of the codebase

| View | What it is | File count | When generated | Use for |
| --- | --- | ---: | --- | --- |
| **Live git repo** | What you develop in: `~/Desktop/ParkingBreaker-Codebase` | **1,202** tracked files (`git ls-files`) | Continuous | Building, testing, HANDOFF, Launch Lead brief pack |
| **Consolidated dump** | Monolith JSON → sized part files on Desktop (≤ 1 MiB each) | **1141** text files | `regenerate_consolidated_parts.py` | Pasting one file’s content into review AIs |

They are **related but not identical**. The live repo has moved on (post–Sprint 5 consolidation on `main`). The 20 parts are a **snapshot**. Prefer the **live repo** for truth; use the 20 parts only when someone needs file contents without opening the tree.

**Workstation audits (not launch authority):** [filesystem-audit-2026-12-09.md](filesystem-audit-2026-12-09.md) · [worktree-branch-review-2026-12-09.md](worktree-branch-review-2026-12-09.md)

---

## What’s on disk where

### A. Live repo (this project)

```
ParkingBreaker-Codebase/
├── HANDOFF.md                          ← current launch stop / resume
├── docs/
│   ├── BETA-READINESS.md               ← release decision (section-scoped reads)
│   ├── ROADMAP.md                      ← seven gates (section-scoped reads)
│   ├── plans/
│   │   └── dead-end-ux-copy-matrix.md  ← fail-closed UX/copy from code
│   └── audit/                          ← YOU ARE HERE
│       ├── README.md                   ← this file
│       ├── system-index.md             ← architectural map (S1–S8)
│       ├── file-manifest.tsv           ← every LIVE tracked file + classification
│       ├── consolidated-parts-index.md ← human list: which path is in which PART
│       ├── consolidated-parts-file-map.tsv  ← path → part number (machine)
│       └── _build_system_index.py      ← regenerates system-index + file-manifest
└── …
```

### B. Consolidated dump (Desktop sibling folder — not inside git as source of truth)

```
~/Desktop/ParkingBreaker-Codebase-review/
└── consolidated-parts/
    ├── part-01-of-20.md   … through …
    └── part-20-of-20.md
```

Each `part-NN-of-20.md` is **JSON** (despite `.md`): schema `parkingbreaker-review-consolidation/v1`, with a `files[]` array of `{ id, path, content, … }`.  

**Regenerate (one file → twenty):**

```bash
python3 docs/audit/regenerate_consolidated_parts.py --repo .
```

Writes `~/Desktop/ParkingBreaker-Codebase-review.consolidated.json`, then splits into `~/Desktop/ParkingBreaker-Codebase-review/consolidated-parts/` with **≤ 1 MiB** per part (`--max-part-bytes`, default 1_000_000), then refreshes the part maps. Use `--split-only` to re-chunk an existing monolith.
**Do not paste a whole part into an expensive model.** Extract one `path` at a time (or use the maps below).

---

## Document cheat sheet (what to open)

| If you need… | Open this | Do not open |
| --- | --- | --- |
| “Where am I on launch?” | `HANDOFF.md` (+ optional `/var/tmp/pb-bench-out/OWNER-HANDOFF.md`) | Full `docs/verification/` |
| Release NO-GO / gates | `BETA-READINESS` § one-order + `ROADMAP` § definition of done | Entire 88KB BETA file |
| Fail-closed / dead-end copy | `docs/plans/dead-end-ux-copy-matrix.md` | Invented UX |
| “How is the product structured?” | **`docs/audit/system-index.md`** | Guessing from folder names |
| “What system is file X in (live repo)?” | **`docs/audit/file-manifest.tsv`** | Reading all of `system-index` for one path |
| “Which of the 20 parts has file X?” | **`docs/audit/consolidated-parts-file-map.tsv`** or `consolidated-parts-index.md` | Opening all 20 parts |
| Full file text for an AI without disk | Extract from the matching `part-NN-of-20.md` by `path` | Dumping part-01…part-20 |

---

## The 20 parts — simple picture

Think of the 997-file snapshot as a book cut into 20 chapters:

| Parts | Rough contents |
| ---: | --- |
| **01** | Repo root + start of `backend` (includes `HANDOFF.md`, `AGENTS.md`) |
| **02–10** | More `backend` |
| **11** | `deploy` + beginning of `docs` |
| **12–16** | `docs` (plans, verification receipts — some parts are huge single files) |
| **17** | More `docs` + `legacy/` |
| **18** | `tools/` (qualification) + some support/`web` |
| **19–20** | Rest of `web` |

**Lookup:**

```bash
# Which part contains HANDOFF.md?
awk -F'\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' docs/audit/consolidated-parts-file-map.tsv

# List every path in part 11
awk -F'\t' 'NR>1 && $2==11 {print $1}' docs/audit/consolidated-parts-file-map.tsv
```

Full path lists: [`consolidated-parts-index.md`](consolidated-parts-index.md).

---

## Live system index (S1–S8) — simple picture

[`system-index.md`](system-index.md) groups **live** prod files into spines for audit:

| ID | Name | Meaning (short) |
| --- | --- | --- |
| S1 | Intake / OCR | Photos, vision/OCR, ticket facts, Step 1 |
| S2 | Jurisdiction / legal | Research, deadlines, stops, packets |
| S3 | Workspace / state | SQLite, case/workspace stores, state machine |
| S4 | Payments | Stripe hold/capture, webhooks |
| S5 | Fulfillment | Lob mail, dispatch, tracking |
| S6 | Ops | Health, bench, qualification tooling |
| S7 | Shared foundation | API, OpenAPI, `api.ts`, config |
| S8 | Verification / tests | Pytest, Playwright, receipts |

Companion: [`file-manifest.tsv`](file-manifest.tsv) — **one row per live tracked file** with columns:

`path | loc | classification | primary_system | runtime_role | exports_or_entrypoints | external_io | test_counterparts`

Regenerate after big tree changes:

```bash
python3 docs/audit/_build_system_index.py
```

**Caveat:** System assignment is **heuristic**. Some important files may show as `UNCLASSIFIED` until rules are tightened. Prefer `system-index.md` section lists for the known spines; use the TSV for search.

---

## How this fits Launch Lead (Grok bot)

**Launch Lead** is a mission-control Grok bot. She should **not** load the 20 parts or the full audit folder by default.

Her minimal brief pack remains:

1. `HANDOFF.md`
2. `/var/tmp/pb-bench-out/OWNER-HANDOFF.md` (when needed)
3. `BETA-READINESS` — one-order section only
4. `ROADMAP` — seven-gates section only

She may **on demand** open:

- `docs/plans/dead-end-ux-copy-matrix.md` (customer dead-ends / copy)
- `docs/audit/system-index.md` (architecture for a spine audit)
- One row from a TSV / one path from one consolidated part

---

## Common confusions (resolved)

| Confusion | Clarification |
| --- | --- |
| “997 vs 1202 files?” | 997 = consolidated snapshot. 1202 = current `git ls-files`. |
| “Are the 20 parts the system index?” | **No.** Parts = file content dump. System index = architecture map of the **live** repo. |
| “Is `system-index.md` inside the 20 parts?” | **No.** It was generated later into `docs/audit/` on the live repo. |
| “Should I feed part-01…part-20 to Launch Lead?” | **No.** Token sink. Use path maps + extract single files. |
| “Which HEAD is authoritative?” | Live git HEAD for code; HANDOFF for launch status; consolidated dump only as frozen reading pack. |
| “e430ccf vs 8a467a4?” | Dump frozen near handoff tip `e430ccf`. Live repo may be newer (`8a467a4` when the system index was built). |

---

## Suggested reading order for a new human / auditor

1. This README  
2. `HANDOFF.md` (5 minutes)  
3. `docs/audit/system-index.md` § Summary + §1 spines you care about  
4. Either `dead-end-ux-copy-matrix.md` (product fail-closed) **or** a single S* deep dive  
5. Only if needed: `consolidated-parts-index.md` → open **one** part → extract **one** path  

---

## Regeneration / maintenance

| Artifact | Command / source |
| --- | --- |
| `system-index.md` + `file-manifest.tsv` | `python3 docs/audit/_build_system_index.py` |
| consolidated part maps | Re-run the part-mapping script when the Desktop dump is regenerated (paths under `ParkingBreaker-Codebase-review/consolidated-parts/`) |
| Dead-end matrix | Manual / planned doc under `docs/plans/` (code-derived; not auto) |

---

*Last clarified: 2026-12-11. If anything here conflicts with `HANDOFF.md`, trust HANDOFF for launch status and update this README.*
