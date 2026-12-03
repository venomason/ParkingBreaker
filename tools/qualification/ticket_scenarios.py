"""Replay the field audit gaps offline against the selected checkout."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/verification/ticket-scenarios"
SUITES = [
    "backend/tests/test_ticket_field_matrix.py",
    "backend/tests/test_ticket_fact_binding.py::test_combined_edits_never_reuse_confirmation",
    "backend/tests/test_ticket_rule_priority.py",
    "backend/tests/test_ticket_unfamiliar_requirements.py",
    "backend/tests/test_ticket_packet_retry.py",
    "backend/tests/test_saugus_and_prehold_checkout.py::test_saugus_variations_through_dispatch",
    "backend/tests/test_ticket_replay_boundaries.py",
    "backend/tests/test_t21_trigger_scenarios.py::test_j14_explicit_intake_dates_and_earlier_printed_date_are_durable",
]


def check_pairs(matrix: dict) -> int:
    axes = matrix["factors"]
    expected = {
        (a, x, b, y)
        for a, b in itertools.combinations(axes, 2)
        for x in axes[a]
        for y in axes[b]
    }
    defaults = {"stage": "Initial appeal", "stale": False}
    seen = set()
    for case in matrix["cases"]:
        given = {**defaults, **case["fixture"]}
        for name in axes:
            if given[name] not in axes[name]:
                raise ValueError(f"{case['id']} has an unknown {name}")
        seen.update(
            (a, given[a], b, given[b]) for a, b in itertools.combinations(axes, 2)
        )
    if seen != expected or len(expected) != matrix["pair_obligations"]:
        raise ValueError(f"checkout input pairs missing: {expected - seen}")
    return len(expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out", required=True, type=Path, help="output JSON report path"
    )
    args = parser.parse_args()
    initial_revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    matrix = json.loads((EVIDENCE / "matrix.json").read_text())
    pairs = check_pairs(matrix)
    journeys = json.loads((EVIDENCE / "journeys.json").read_text())
    journey_pairs = check_pairs(journeys)
    inventory = json.loads((EVIDENCE / "interactions.json").read_text())
    additional = {row["test"].split("::")[-1]: row["id"] for row in inventory}
    with tempfile.TemporaryDirectory(prefix="pb-fields-") as tmp:
        xml = Path(tmp) / "observed.xml"
        cmd = [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "--tb=short",
            "-o",
            "junit_family=xunit1",
            "--basetemp",
            str(Path(tmp) / "t"),
            "--junitxml",
            str(xml),
            *SUITES,
        ]
        outcome = subprocess.run(
            cmd,
            check=False,
            cwd=ROOT,
            env={**os.environ, "PB_PROVIDER_MODE": "preview"},
        )
        if not xml.exists():
            raise SystemExit(outcome.returncode or "pytest did not return a report")
        results = []
        for node in ET.parse(xml).iter("testcase"):
            name = node.attrib["name"]
            if name.startswith(
                ("test_saugus_checkout[", "test_saugus_variations_through_dispatch[")
            ):
                ident = name.split("[", 1)[1][:-1]
            else:
                ident = additional[name]
            observed = node.find("properties/property[@name='observed']")
            status = next(
                (
                    tag
                    for tag in ("failure", "error", "skipped")
                    if node.find(tag) is not None
                ),
                "passed",
            )
            results.append(
                {
                    "id": ident,
                    "test": name,
                    "result": status,
                    "observed": json.loads(observed.attrib["value"])
                    if observed is not None
                    else None,
                }
            )
    required = {r["id"] for r in matrix["cases"] + journeys["cases"]} | set(
        additional.values()
    )
    actual = [row["id"] for row in results]
    if len(actual) != len(set(actual)) or set(actual) != required:
        raise ValueError(
            f"scenario index differs from execution: {required.symmetric_difference(actual)}"
        )
    revision = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
    ).strip()
    if revision != initial_revision:
        raise ValueError("Revision changed during rehearsal")
    missing_observations = [
        row["id"]
        for row in results
        if row["result"] == "passed" and row["observed"] is None
    ]
    if missing_observations:
        raise ValueError(
            f"Passing scenarios without recorded observations: {missing_observations}"
        )
    dirty = subprocess.check_output(
        ["git", "status", "--porcelain", "--", "backend", "web", "tools/qualification"],
        cwd=ROOT,
        text=True,
    ).strip()
    report = {
        "revision": revision,
        "code_or_tests_modified_since_revision": bool(dirty),
        "environment": "local, synthetic providers, archived sources, no new model calls",
        "checkout_input_pairs": pairs,
        "journey_input_pairs": journey_pairs,
        "scenarios": results,
    }
    args.out.parent.mkdir(exist_ok=True, parents=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    raise SystemExit(outcome.returncode)


if __name__ == "__main__":
    main()
