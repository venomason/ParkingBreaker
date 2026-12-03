"""Index typed contract members occurring in ordinary pytest assertions.

Mypy supplies the receiver type. An assertion occurrence is a pointer to inspect,
not a claim that every boundary or all branches in a test ran.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
from pathlib import Path

from mypy.build import build
from mypy.main import process_options
from mypy.nodes import MemberExpr
from mypy.server.subexpr import get_subexpressions
from mypy.types import CallableType, Instance, TypeType, get_proper_type


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    root = Path.cwd()
    contracts = json.loads(
        (root / "docs/verification/ticket-scenarios/fields.json").read_text()
    )["contracts"]
    extra = json.loads(
        (
            root / "docs/verification/ticket-scenarios/additional-contracts.json"
        ).read_text()
    )["contracts"]
    for cls, contract in extra.items():
        if cls in contracts:
            contracts[cls]["fields"].update(contract["fields"])
        else:
            contracts[cls] = contract
    os.chdir(root / "backend")
    inputs, options = process_options(
        ["--config-file", "pyproject.toml", "src", "tests"]
    )
    options.incremental = False
    options.export_types = True
    options.preserve_asts = True
    snapshot = build(sources=inputs, options=options)
    if snapshot.errors:
        raise ValueError(snapshot.errors[:3])
    members: dict[str, dict[str, set[int]]] = {}
    decisions: dict[str, dict[str, set[int]]] = {}
    for state in snapshot.graph.values():
        path = Path(state.path)
        if state.tree is None or not path.is_file() or path.suffix != ".py":
            continue
        path = path.resolve()
        is_test = path.parent == root / "backend/tests" and path.name.startswith(
            "test_"
        )
        if not is_test and not path.is_relative_to(root / "backend/src/parkingbreaker"):
            continue
        tree = ast.parse(path.read_text())
        filename = path.relative_to(root).as_posix()
        spans = {}
        if is_test:
            for fn in tree.body:
                if not isinstance(
                    fn, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) or not fn.name.startswith("test_"):
                    continue
                for stmt in ast.walk(fn):
                    if isinstance(stmt, ast.Assert):
                        for attr in ast.walk(stmt.test):
                            if isinstance(attr, ast.Attribute):
                                spans[(attr.lineno, attr.col_offset, attr.attr)] = (
                                    f"{filename}::{fn.name}",
                                    stmt.lineno,
                                )
        else:
            for stmt in ast.walk(tree):
                if isinstance(stmt, (ast.If, ast.IfExp, ast.While)):
                    test = stmt.test
                elif isinstance(stmt, ast.Match):
                    test = stmt.subject
                else:
                    continue
                for attr in ast.walk(test):
                    if isinstance(attr, ast.Attribute):
                        spans[(attr.lineno, attr.col_offset, attr.attr)] = (
                            filename,
                            stmt.lineno,
                        )
        for expr in get_subexpressions(state.tree):
            if not isinstance(expr, MemberExpr):
                continue
            assertion = spans.get((expr.line, expr.column, expr.name))
            if assertion is None:
                continue
            receiver = get_proper_type(snapshot.types.get(expr.expr))
            if isinstance(receiver, CallableType) and receiver.is_type_obj():
                receiver = get_proper_type(receiver.ret_type)
            elif isinstance(receiver, TypeType):
                receiver = get_proper_type(receiver.item)
            if not isinstance(
                receiver, Instance
            ) or not receiver.type.fullname.startswith("parkingbreaker."):
                continue
            cls = receiver.type.fullname.removeprefix("parkingbreaker.")
            if cls not in contracts or expr.name not in contracts[cls]["fields"]:
                continue
            where, line = assertion
            key = f"{cls}.{expr.name}"
            dest = members if is_test else decisions
            dest.setdefault(key, {}).setdefault(where, set()).add(line)
    data = {
        "scope": "The index links qualified member types to top-level pytest assertions. The production map links the same members to if/elif, conditional expressions, while and match subjects. Line numbers refer to the audited source. These are static pointers, not branch coverage, and omit dynamic JSON/SQL and decisions made inside untraced calls.",
        "production_decisions": {
            field: {file: sorted(lines) for file, lines in sorted(refs.items())}
            for field, refs in sorted(decisions.items())
        },
        "index": {
            field: {
                selector: sorted(lines)
                for selector, lines in sorted(assertions.items())
            }
            for field, assertions in sorted(members.items())
        },
    }
    out.write_text(json.dumps(data, indent=2) + "\n")
    print(len(members), "distinct typed members in test assertions")


if __name__ == "__main__":
    main()
