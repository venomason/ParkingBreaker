"""Locate explicit single-table test reads and provider fixture keys for the ticket audit."""

import argparse
import ast
import csv
import json
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/verification/ticket-scenarios"
# Joins, dynamic SQL and SELECT * need manual attribution to an individual field.
SELECT = re.compile(
    r"^\s*SELECT\s+([\w\s,.]+?)\s+FROM\s+(pb_\w+)\b", re.IGNORECASE | re.DOTALL
)


def references(inventory):
    sql = defaultdict(set)
    wire = defaultdict(set)
    for path in sorted((ROOT / "backend/tests").glob("test_*.py")):
        tree = ast.parse(path.read_text())
        relative = path.relative_to(ROOT)
        modules = {
            item.module.rsplit(".", 1)[-1]
            for item in ast.walk(tree)
            if isinstance(item, ast.ImportFrom) and item.module
        }
        containing_class = {
            child: parent.name
            for parent in ast.walk(tree)
            if isinstance(parent, ast.ClassDef)
            for child in parent.body
        }
        for test in ast.walk(tree):
            if not isinstance(
                test, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) or not test.name.startswith("test_"):
                continue
            prefix = containing_class[test] + "::" if test in containing_class else ""
            node = f"{relative}::{prefix}{test.name}"
            for expr in ast.walk(test):
                if (
                    isinstance(expr, ast.Call)
                    and isinstance(expr.func, ast.Attribute)
                    and expr.func.attr == "execute"
                    and expr.args
                    and isinstance(expr.args[0], ast.Constant)
                    and isinstance(expr.args[0].value, str)
                ):
                    query = expr.args[0].value
                    match = SELECT.match(query)
                    if (
                        match
                        and "JOIN" not in query.upper()
                        and " AS " not in query.upper()
                    ):
                        columns, table = match.groups()
                        for name in columns.split(","):
                            name = name.strip()
                            if name in inventory["tables"].get(table, {}).get(
                                "columns", {}
                            ):
                                sql[(table, name)].add(f"{node}:{expr.lineno}")
                if isinstance(expr, ast.Dict):
                    keys = {
                        key.value
                        for key in expr.keys
                        if isinstance(key, ast.Constant) and isinstance(key.value, str)
                    }
                    for adapter, fields in inventory[
                        "provider_and_model_fields"
                    ].items():
                        if Path(adapter).stem in modules:
                            for key in keys.intersection(
                                fields["dictionary_keys_read"]
                            ):
                                wire[(adapter, key)].add(f"{node}:{expr.lineno}")
    return sql, wire


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    inventory = json.loads((EVIDENCE / "durable-and-provider-fields.json").read_text())
    sql, wire = references(inventory)
    with args.out.open("w", newline="") as output:
        rows = csv.writer(output, delimiter="\t", lineterminator="\n")
        rows.writerow(
            [
                "layer",
                "table_or_adapter",
                "field",
                "family",
                "evidence_status",
                "test_locator_and_line",
                "what_this_establishes",
            ]
        )
        for layer, groups, key, refs in [
            ("durable", inventory["tables"], "columns", sql),
            (
                "wire",
                inventory["provider_and_model_fields"],
                "dictionary_keys_read",
                wire,
            ),
        ]:
            for group, info in sorted(groups.items()):
                for field in sorted(info[key]):
                    locations = sorted(refs.get((group, field), set()))
                    status = (
                        "partially covered"
                        if locations and layer == "durable"
                        else "unproven"
                    )
                    if layer == "durable":
                        limit = (
                            "An explicit named test reads this column."
                            if locations
                            else "Only column declaration verified by this scan."
                        )
                    else:
                        limit = (
                            "Fixture key occurs in a test module importing the adapter. Inspect its assertion before crediting behavior."
                            if locations
                            else "Production reader verified. No direct fixture-key match identified."
                        )
                    rows.writerow(
                        [
                            layer,
                            group,
                            field,
                            info["decision_family"],
                            status,
                            " | ".join(locations),
                            limit,
                        ]
                    )


if __name__ == "__main__":
    main()
