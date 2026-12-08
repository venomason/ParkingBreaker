# Jurisdiction test harness

**Goal:** Respectable national coverage with an honest split between “we do not mail here” and “the pipeline must improve.”

**Where it sits:** [Unified launch plan](launch-to-national-readiness.md) **Steps 3–4** (offline, $0), **8–10** (live keyed), **11** (holdout). Not a substitute for hosted Filing or the seven ROADMAP gates.

## What already exists

| Piece | Role |
| --- | --- |
| [`docs/bench/answer-key.jsonl`](../bench/answer-key.jsonl) | Owner-reviewed truth per place (evidence, expected family, safe_set) |
| [`parkingbreaker.bench`](../backend/src/parkingbreaker/bench/) | Production-path replay (`--fake` = zero provider spend) |
| [`bench/score.py`](../backend/src/parkingbreaker/bench/score.py) | Verdicts: `correct`, `wrong SERVICEABLE`, `wrong PI`, `untraceable`, `excluded` |
| [`unserviceable_jurisdictions.json`](../backend/data/unserviceable_jurisdictions.json) | Official quotes for in-person / online-only / no written appeal (seeds only; live research still required) |
| [Nationwide register receipt](../verification/nationwide-service-readiness-2026-11-26.json) | Census places vs evidence tiers |
| [`deep-city-dossiers`](../bench/deep-city-dossiers-2026-10-27.md) | Tricks checklist per jurisdiction |

## Three buckets (engineering disposition)

1. **Verified serviceable** — Bench agrees on `SERVICEABLE`; promote to register after owner signs the key row.
2. **Intentional unserviceable** — Correct `PROCESS_INCOMPATIBLE`, `BUSINESS_EXCLUSION`, or documented official exclusion; add to unserviceable list or register as “documented route exclusion.” **Not** a sprint on parser/AI unless sources change.
3. **Pipeline defect** — `wrong SERVICEABLE`, `wrong PI`, or `untraceable`; veto codes and `critical_problems` name the fix. This is the coding backlog until traps pass.
4. **Evidence debt** — Key `uncertain` / unsigned / `NOT_YET_VERIFIED` expected; adjudicate sources (`bench.adjudicate`) before blaming the pipeline.
5. **Excluded** — Unscored rows; do not move national percentages.

Pure classifier: [`engineering_disposition.py`](../backend/src/parkingbreaker/bench/engineering_disposition.py).

## Harness workflow

```bash
# 1) Offline production-path bench (17 national rows + SF key separately)
PYTHONPATH=backend/src python3 -m parkingbreaker.bench run \
  --preset gpt-6-luna --cases docs/bench/answer-key.jsonl \
  --repeat 1 --out /var/tmp/pb-jurisdiction --cap-usd 75 --fake

# 2) Summarize → receipt with pipeline_backlog vs exclusions
python3 tools/qualification/jurisdiction_harness.py summarize \
  --cases docs/bench/answer-key.jsonl \
  --runs-dir /var/tmp/pb-jurisdiction \
  --receipt docs/verification/jurisdiction-harness-$(date -u +%Y-%m-%d).json
```

Paid expansion (owner cap): reuse [`research_campaign.py`](../../tools/qualification/research_campaign.py) for the signed 23-row combined key; same disposition layer applies to scored runs.

## When to mark unserviceable vs fix code

| Signal | Treatment |
| --- | --- |
| Official page: online-only / in-person / no mail route | `unserviceable_jurisdictions.json` + register exclusion |
| `PROCESS_INCOMPATIBLE` with saved official quote; key agrees | Product boundary (e.g. hearing election, wet signature) |
| `wrong SERVICEABLE` on a trap case (B01–B13, B17) | **Pipeline** — stop-the-line until fixed |
| `NO_PAGES` but seeds or directory matched issuer | **Pipeline** — fetch/routing |
| `QUOTE_NOT_ON_PAGE`, `PURPOSE_NOT_CONTEST`, parser vetoes | **Pipeline** — extractor/guards |
| Key `uncertain` or conflicting PO boxes | **Evidence** — adjudicate key first |
| Census place with no key row | **Evidence** — source lead, not a defect |

## National coverage metric (honest)

Reuse register tiers from [nationwide-service-readiness](../verification/nationwide-service-readiness-2026-11-26.json):

- **Credit serviceable** only for owner-signed keys with `correct` + `SERVICEABLE` (or production qualification receipt).
- **Credit documented exclusion** for intentional unserviceable with official artifact SHA-256.
- **Do not credit** evidence debt or pipeline defect rows toward “% served.”
- Target trajectory: shrink `pipeline_defect` on trap set to zero; grow named places with signed keys; periodic refresh of exclusions when `.gov` pages change.

## Next increments

1. Wire harness receipt into CI (fake bench + summarize; fail on new `pipeline_defect` on traps).
2. Adjudication CLI helper: propose `unserviceable` JSON entry from a correct PI run.
3. Stratified sampler over Census + DotGov snapshot for **source leads** (evidence debt), not random provider spend.
4. Merge SF answer key (`docs/bench/sf-answer-key.jsonl`) into the same summarize command with `--suite national|sf|all`.