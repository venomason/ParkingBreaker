"""Audit independently parametrized pytest inputs against recorded test outcomes."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class TableAudit:
    def __init__(self, outcomes: dict[str, str]) -> None:
        self.outcomes = outcomes
        self.tables: dict[str, dict] = {}

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        for item in session.items:
            callspec = getattr(item, "callspec", None)
            if callspec is None:
                continue
            axes = {}
            indices = {}
            for mark in item.iter_markers("parametrize"):
                names = mark.args[0]
                if (
                    not isinstance(names, str)
                    or "," in names
                    or names in {"expected", "outcome_expected"}
                ):
                    continue
                levels = mark.args[1]
                if not hasattr(levels, "__len__"):
                    continue
                if len(levels) > 1:
                    axes[names] = len(levels)
                    # Pytest may give a function-scoped parameter its row-wide
                    # index. Resolve the original declared value for this axis.
                    values = [
                        v.values[0] if isinstance(v, type(pytest.param(0))) else v
                        for v in levels
                    ]
                    actual = callspec.params[names]
                    index = next((i for i, v in enumerate(values) if v is actual), None)
                    if index is None:
                        index = values.index(actual)
                    indices[names] = index
            if len(axes) < 2:
                continue
            ident = item.nodeid.split("[", 1)[0]
            table = self.tables.setdefault(
                ident, {"axes": axes, "seen": set(), "outcomes": Counter()}
            )
            status = self.outcomes.get(item.nodeid, "missing")
            table["outcomes"][status] += 1
            if status == "passed":
                for a, b in itertools.combinations(sorted(axes), 2):
                    table["seen"].add((a, indices[a], b, indices[b]))


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "--junit",
        required=True,
        nargs="+",
        type=Path,
        help="Local pytest reports in order, later reruns supersede the same exact node.",
    )
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    target = args.out.resolve()
    outcomes = {}
    for file in args.junit:
        for case in ET.parse(file).iter("testcase"):
            # Both xunit1 and xunit2 include the module and class in classname.
            parts = case.get("classname", "").split(".")
            module = next(
                (i for i, part in enumerate(parts) if part.startswith("test_")), None
            )
            if module is None:
                continue
            name = "::".join(
                [parts[module] + ".py", *parts[module + 1 :], case.attrib["name"]]
            )
            outcomes["tests/" + name] = next(
                (
                    tag
                    for tag in ("failure", "error", "skipped")
                    if case.find(tag) is not None
                ),
                "passed",
            )
    audit = TableAudit(outcomes)
    os.chdir(ROOT / "backend")
    if (
        pytest.main(["--collect-only", "-q", "-p", "no:cacheprovider"], plugins=[audit])
        != 0
    ):
        raise SystemExit("Unable to collect the present test definitions")
    rows = []
    for ident, row in sorted(audit.tables.items()):
        axes = row["axes"]
        wanted = sum(axes[a] * axes[b] for a, b in itertools.combinations(axes, 2))
        if len(row["seen"]) > wanted:
            raise ValueError(f"Observed more pairs than declared in {ident}")
        rows.append(
            {
                "test": "backend/" + ident,
                "input_levels": axes,
                "pair_obligations": wanted,
                "pairs_in_passing_rows": len(row["seen"]),
                "row_results": dict(row["outcomes"]),
            }
        )
    summary = {
        "scope": "Independent stacked pytest parameters with sized levels and at least two input axes. Prejoined tuple tables and output oracles named expected are excluded. Each denominator belongs to its test and its stated effects. A passing parametrization does not imply every conditional assertion ran or establish arbitrary pairs across different tests.",
        "tables": rows,
    }
    target.write_text(json.dumps(summary, indent=2) + "\n")
    if any(r["row_results"].get("missing") for r in rows):
        raise SystemExit("Some table rows have no supplied execution evidence")


if __name__ == "__main__":
    main()
