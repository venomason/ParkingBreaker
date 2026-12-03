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


def explicitly_compared_dataclasses(root: Path) -> dict[str, set[str]]:
    result = {}
    for path in (root / "backend/src/parkingbreaker").rglob("*.py"):
        module = ".".join(
            path.relative_to(root / "backend/src/parkingbreaker").with_suffix("").parts
        )
        for cls in ast.parse(path.read_text()).body:
            if not isinstance(cls, ast.ClassDef) or any(
                getattr(item, "name", "") == "__eq__" for item in cls.body
            ):
                continue
            for decorator in cls.decorator_list:
                name = decorator.func if isinstance(decorator, ast.Call) else decorator
                if not isinstance(name, ast.Name) or name.id != "dataclass":
                    continue
                options = decorator.keywords if isinstance(decorator, ast.Call) else []
                if any(
                    option.arg == "eq"
                    and not (
                        isinstance(option.value, ast.Constant)
                        and option.value.value is True
                    )
                    for option in options
                ):
                    continue
                fields = set()
                for item in cls.body:
                    if not isinstance(item, ast.AnnAssign) or not isinstance(
                        item.target, ast.Name
                    ):
                        continue
                    if isinstance(item.value, ast.Call) and any(
                        option.arg == "compare"
                        and not (
                            isinstance(option.value, ast.Constant)
                            and option.value.value is True
                        )
                        for option in item.value.keywords
                    ):
                        continue
                    fields.add(item.target.id)
                result[f"{module}.{cls.name}"] = fields
    return result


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
    equality_fields = explicitly_compared_dataclasses(root)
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
            imports = {
                item.asname
                or item.name: f"{node.module.removeprefix('parkingbreaker.')}.{item.name}"
                for node in tree.body
                if isinstance(node, ast.ImportFrom)
                and node.module
                and node.module.startswith("parkingbreaker.")
                for item in node.names
            }
            for fn in tree.body:
                if not isinstance(
                    fn, (ast.FunctionDef, ast.AsyncFunctionDef)
                ) or not fn.name.startswith("test_"):
                    continue
                for stmt in ast.walk(fn):
                    if isinstance(stmt, ast.Assert):
                        # Explicit expected values in a direct dataclass equality assertion.
                        comparison = stmt.test
                        if (
                            isinstance(comparison, ast.Compare)
                            and len(comparison.ops) == 1
                            and isinstance(comparison.ops[0], ast.Eq)
                        ):
                            for value in (comparison.left, comparison.comparators[0]):
                                if not isinstance(value, ast.Call) or not isinstance(
                                    value.func, ast.Name
                                ):
                                    continue
                                cls = imports.get(value.func.id, "")
                                for arg in value.keywords:
                                    if arg.arg in equality_fields.get(
                                        cls, ()
                                    ) and arg.arg in contracts.get(cls, {}).get(
                                        "fields", {}
                                    ):
                                        members.setdefault(
                                            f"{cls}.{arg.arg}", {}
                                        ).setdefault(
                                            f"{filename}::{fn.name}", set()
                                        ).add(stmt.lineno)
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
        "scope": "The index links qualified member types to top-level pytest assertions and explicit keyword values in direct dataclass equality comparisons. The production map links the same members to if/elif, conditional expressions, while and match subjects. Line numbers refer to the audited source. These are static pointers, not branch coverage, and omit dynamic JSON/SQL and decisions made inside untraced calls.",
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
