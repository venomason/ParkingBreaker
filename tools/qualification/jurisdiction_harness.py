#!/usr/bin/env python3
"""Summarize bench runs into engineering buckets for nationwide jurisdiction coverage.

Offline by default: reads ``runs.jsonl`` from a bench output directory, scores against
the answer key, and writes a receipt that separates pipeline work from intentional
non-coverage.

Usage:
  python3 tools/qualification/jurisdiction_harness.py summarize \\
    --cases docs/bench/answer-key.jsonl \\
    --runs-dir /path/to/bench/out \\
    --receipt docs/verification/jurisdiction-harness-YYYY-MM-DD.json

Run the bench first (no provider spend):
  python3 -m parkingbreaker.bench run --preset gpt-6-luna --cases docs/bench/answer-key.jsonl \\
    --repeat 1 --out /tmp/pb-jurisdiction --cap-usd 75 --fake
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
BACKEND_SRC = REPO / "backend" / "src"


def _ensure_backend_path() -> None:
    src = str(BACKEND_SRC)
    if src not in sys.path:
        sys.path.insert(0, src)


def summarize(*, cases: Path, runs_dir: Path, receipt: Path, commit: str) -> dict:
    _ensure_backend_path()
    from parkingbreaker.bench.cases import parse_answer_key
    from parkingbreaker.bench.engineering_disposition import (
        classify_engineering_disposition,
        summarize_buckets,
    )
    from parkingbreaker.bench.runner import CaseRun
    from parkingbreaker.bench.score import score_run

    rows = {row.case_id: row for row in parse_answer_key(cases.read_text())}
    runs_path = runs_dir / "runs.jsonl"
    if not runs_path.is_file():
        raise SystemExit(f"Missing {runs_path}; run the fake bench first.")

    lines = [line for line in runs_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    items: list[dict] = []
    backlog: list[dict] = []
    classified: list[tuple] = []
    for line in lines:
        case_run = CaseRun.from_json(line)
        row = rows.get(case_run.case_id)
        if row is None:
            continue
        scored = score_run(case_run, row)
        disposition = classify_engineering_disposition(row, scored)
        classified.append((row, scored, disposition))
        entry = {
            "case_id": case_run.case_id,
            "place": f"{row.notice.customer_city}, {row.notice.customer_state}",
            "verdict": scored.verdict,
            "bucket": disposition.bucket.value,
            "register_disposition": disposition.register_disposition,
            "action": disposition.action,
            "signals": list(disposition.signals),
            "veto_codes": list(scored.stopping_veto_codes),
            "research_reasons": list(scored.research_reasons),
        }
        items.append(entry)
        if disposition.bucket.value == "pipeline_defect":
            backlog.append(entry)

    payload = {
        "recorded_at_utc": datetime.now(UTC).isoformat(),
        "commit": commit,
        "cases_path": str(cases.relative_to(REPO) if cases.is_relative_to(REPO) else cases),
        "runs_dir": str(runs_dir),
        "bucket_counts": summarize_buckets(tuple(classified)),
        "places": items,
        "pipeline_backlog": backlog,
        "notes": (
            "pipeline_defect rows need code changes; intentional_unserviceable rows feed "
            "unserviceable_jurisdictions.json or register exclusions; evidence_debt rows need "
            "answer-key adjudication before scoring."
        ),
    }

    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return payload


def git_head() -> str:
    result = subprocess.run(
        ["git", "-C", str(REPO), "rev-parse", "HEAD"],
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    summarize_parser = sub.add_parser("summarize", help="Score bench runs and write receipt")
    summarize_parser.add_argument("--cases", type=Path, required=True)
    summarize_parser.add_argument("--runs-dir", type=Path, required=True)
    summarize_parser.add_argument("--receipt", type=Path, required=True)
    summarize_parser.add_argument("--commit", default=None)

    args = parser.parse_args()
    if args.command == "summarize":
        commit = args.commit or git_head()
        payload = summarize(
            cases=args.cases, runs_dir=args.runs_dir, receipt=args.receipt, commit=commit
        )
        print(
            json.dumps(
                {
                    "receipt": str(args.receipt),
                    "places": len(payload["places"]),
                    "bucket_counts": payload["bucket_counts"],
                    "pipeline_backlog": len(payload["pipeline_backlog"]),
                }
            )
        )


if __name__ == "__main__":
    main()