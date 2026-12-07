#!/usr/bin/env python3
"""Syntax-only preflight for the sealed hosted runner's Python scripts.

Run this before any cloud provisioning. It compiles every ``*.py`` under the
sealed runner directory and reports every syntax error it finds, so a malformed
script is caught locally instead of after an allocation is requested.

Scope is deliberately narrow: syntax only. It does not import the scripts, does
not lint, does not reformat and does not touch the repository tree. Compilation
happens in memory, so the sealed runner is never modified and no ``__pycache__``
is written into it.

Usage:
    runner_syntax_preflight.py [--runner DIR] [--quiet]

``--runner`` overrides ``PB_SAUGUS_PACKET_RUNNER``.

Exit codes:
    0  every script compiled
    1  at least one script has a syntax error
    2  the runner directory is missing, unreadable or contains no scripts
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SKIP_DIRS = frozenset({"__pycache__", ".git", ".venv", "node_modules"})


def iter_scripts(runner: Path):
    """Yield each distinct script once, skipping caches and build directories.

    The sealed runner contains symlinked fixture directories, so scripts are
    de-duplicated by resolved path to keep the reported count honest.
    """
    seen: set[Path] = set()
    for path in sorted(runner.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.relative_to(runner).parts[:-1]):
            continue
        if not path.is_file():
            continue
        try:
            resolved = path.resolve()
        except OSError:
            resolved = path
        if resolved in seen:
            continue
        seen.add(resolved)
        yield path


def check(path: Path) -> str | None:
    """Return an error string, or None when the file compiles."""
    try:
        # utf-8-sig so a byte-order mark is consumed rather than reported as a
        # syntax error on an otherwise valid script.
        source = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        return f"not valid UTF-8: {exc}"
    except OSError as exc:
        return f"unreadable: {exc}"
    try:
        compile(source, str(path), "exec", dont_inherit=True)
    except SyntaxError as exc:
        where = f"line {exc.lineno}" if exc.lineno else "unknown line"
        return f"{where}: {exc.msg}"
    except ValueError as exc:
        # e.g. source containing a null byte
        return f"cannot compile: {exc}"
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runner", help="sealed runner directory")
    parser.add_argument(
        "--quiet", action="store_true", help="suppress the per-file OK lines"
    )
    args = parser.parse_args(argv)

    raw = args.runner or os.environ.get("PB_SAUGUS_PACKET_RUNNER", "")
    if not raw:
        print(
            "runner_syntax_preflight: no runner directory; pass --runner or set "
            "PB_SAUGUS_PACKET_RUNNER",
            file=sys.stderr,
        )
        return 2

    runner = Path(raw).expanduser()
    if not runner.exists():
        print(f"runner_syntax_preflight: does not exist: {runner}", file=sys.stderr)
        return 2
    if not runner.is_dir():
        print(f"runner_syntax_preflight: not a directory: {runner}", file=sys.stderr)
        return 2

    scripts = list(iter_scripts(runner))
    if not scripts:
        print(f"runner_syntax_preflight: no .py scripts under {runner}", file=sys.stderr)
        return 2

    failures: list[tuple[Path, str]] = []
    for path in scripts:
        error = check(path)
        rel = path.relative_to(runner)
        if error is None:
            if not args.quiet:
                print(f"OK    {rel}")
        else:
            failures.append((rel, error))
            print(f"FAIL  {rel}: {error}", file=sys.stderr)

    print(
        f"runner_syntax_preflight: {len(scripts) - len(failures)}/{len(scripts)} "
        f"scripts compiled under {runner}"
    )
    if failures:
        print(
            f"runner_syntax_preflight: {len(failures)} syntax error(s); "
            "fix before requesting an allocation",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
