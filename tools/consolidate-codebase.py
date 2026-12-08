#!/usr/bin/env python3
"""Generate a single Markdown file containing the project's source code.

The generated file is a reading and archival artifact: every included file is
inlined verbatim in a fenced block, preceded by its path, size, line count and
SHA-256 so a reader can verify the copy against the repository.

Files are selected from ``git ls-files`` so only repository content is captured.
Untracked but non-ignored source files are also included, so freshly written
code is present in the artifact; the output file itself is always excluded to
keep the document from containing its own previous copy. Exclusions are
explicit and reported in the artifact itself, never silently dropped. Binary
assets, generated verification artifacts, lockfiles and the historical
``legacy/`` tree are listed in the manifest by path and digest instead of
being inlined.

Usage:
    python3 tools/consolidate-codebase.py [--out PATH] [--repo PATH]
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

# Extension -> fenced-block language tag.
LANGUAGE_BY_SUFFIX = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".gs": "javascript",
    ".sh": "bash",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".html": "html",
    ".css": "css",
    ".toml": "toml",
    ".sql": "sql",
    ".md": "markdown",
    ".txt": "text",
    ".json": "json",
    ".jsonl": "json",
}

# Tracked files with no suffix that are still source.
SUFFIXLESS_SOURCE = {"Makefile", "Dockerfile"}

# Path prefixes excluded from inlining, with the reason shown in the artifact.
EXCLUDED_PREFIXES: tuple[tuple[str, str], ...] = (
    ("legacy/", "historical pre-consolidation tree, retained for recovery only"),
    ("output/", "generated local output, not a publication input"),
)

# Exact tracked paths excluded from inlining, with reasons.
EXCLUDED_EXACT: dict[str, str] = {
    "web/package-lock.json": "generated dependency lockfile",
    "backend/uv.lock": "generated dependency lockfile",
}

# Maximum size for an inlineable file. Every text file in the repository is
# inlined regardless of kind; the cap only guards against runaway artifacts.
MAX_DATA_BYTES = 8_000_000

# Maximum size for an inlineable source file. Source is inlined regardless of
# size; large modules are common in this codebase.
MAX_SOURCE_BYTES = 8_000_000

# Ignored-but-present files the owner asked to be represented in the artifact.
# They are not tracked, so they never reach a clone; they are included here
# because the consolidation is a local archive of the working tree.
EXTRA_LOCAL_FILES: tuple[str, ...] = (".env",)

SOURCE_SUFFIXES = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".mjs",
    ".cjs",
    ".gs",
    ".sh",
    ".yaml",
    ".yml",
    ".html",
    ".css",
    ".toml",
    ".sql",
}
SIDECAR_SUFFIXES = {".json", ".jsonl", ".txt", ".md"}

# Files with no suffix that are known to hold code or configuration.
SUFFIXLESS_TEXT_NAMES = {
    "Makefile",
    "Dockerfile",
    "Procfile",
    "CODEOWNERS",
    "LICENSE",
    "NOTICE",
    ".gitignore",
    ".gitattributes",
    ".dockerignore",
    ".gcloudignore",
    ".editorconfig",
    ".env",
    ".env.example",
}


def is_text(data: bytes) -> bool:
    """True when the payload decodes as UTF-8 text without NUL bytes."""
    if b"\x00" in data[:8192]:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def run_git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return result.stdout


def sha256_of(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_source(path: str) -> bool:
    suffix = Path(path).suffix.lower()
    if suffix in SOURCE_SUFFIXES:
        return True
    return Path(path).name in SUFFIXLESS_SOURCE


def is_sidecar(path: str) -> bool:
    return Path(path).suffix.lower() in SIDECAR_SUFFIXES


def language_of(path: str, text: str) -> str:
    suffix = Path(path).suffix.lower()
    if suffix in LANGUAGE_BY_SUFFIX:
        return LANGUAGE_BY_SUFFIX[suffix]
    name = Path(path).name
    if name in SUFFIXLESS_SOURCE:
        return "text"
    head = text.lstrip()[:512].lower()
    if head.startswith("<!doctype html") or head.startswith("<html"):
        return "html"
    if head.startswith("<?xml"):
        return "xml"
    if head.startswith("{") or head.startswith("["):
        return "json"
    return "text"


def fence_for(text: str) -> str:
    """Return a fence long enough to contain the longest backtick run in text."""
    longest = 0
    run = 0
    for char in text:
        if char == "`":
            run += 1
            longest = max(longest, run)
        else:
            run = 0
    return "`" * max(3, longest + 1)


def area_of(path: str) -> str:
    if path.startswith("backend/src/"):
        return "Backend application source"
    if path.startswith("backend/tests/"):
        return "Backend tests"
    if path.startswith("backend/"):
        return "Backend configuration"
    if path.startswith("web/app/"):
        return "Web application routes and pages"
    if path.startswith("web/components/"):
        return "Web components"
    if path.startswith("web/lib/"):
        return "Web libraries"
    if path.startswith("web/tests/"):
        return "Web tests"
    if path.startswith("web/"):
        return "Web configuration"
    if path.startswith("tools/"):
        return "Operational and qualification tooling"
    if path.startswith("support-system/"):
        return "Support system (Apps Script)"
    if path.startswith("build-kit/scripts/"):
        return "Build kit scripts"
    if path.startswith("build-kit/"):
        return "Build kit evidence and fixtures"
    if path.startswith("deploy/"):
        return "Deployment configuration"
    if path.startswith("docs/verification/"):
        return "Verification data"
    if path.startswith("docs/"):
        return "Documentation"
    return "Repository root"


AREA_ORDER = [
    "Backend application source",
    "Backend tests",
    "Backend configuration",
    "Web application routes and pages",
    "Web components",
    "Web libraries",
    "Web tests",
    "Web configuration",
    "Operational and qualification tooling",
    "Support system (Apps Script)",
    "Build kit scripts",
    "Build kit evidence and fixtures",
    "Deployment configuration",
    "Documentation",
    "Verification data",
    "Repository root",
]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", type=Path)
    parser.add_argument("--out", default="docs/CODEBASE-CONSOLIDATION.md", type=Path)
    args = parser.parse_args()

    repo: Path = args.repo.resolve()
    out: Path = args.out if args.out.is_absolute() else repo / args.out

    head = run_git(repo, "rev-parse", "HEAD").strip()
    tracked = [p for p in run_git(repo, "ls-files").splitlines() if p.strip()]
    untracked = [
        p
        for p in run_git(repo, "ls-files", "--others", "--exclude-standard").splitlines()
        if p.strip()
    ]
    # The output document must never inline a previous copy of itself.
    out_rel = out.resolve().relative_to(repo).as_posix() if out.is_relative_to(repo) else ""
    candidates = sorted(set(tracked) | set(untracked))
    # Locally present but git-ignored files the owner asked to be represented.
    candidates.extend(
        name for name in EXTRA_LOCAL_FILES if name not in candidates and (repo / name).is_file()
    )
    candidates = sorted(set(candidates))

    included: list[str] = []
    excluded: list[tuple[str, str]] = []
    binary: list[tuple[str, str, int]] = []

    for path in candidates:
        if path == out_rel:
            excluded.append((path, "this consolidation document, regenerated by this run"))
            continue
        if path in EXCLUDED_EXACT:
            excluded.append((path, EXCLUDED_EXACT[path]))
            continue
        reason = next((why for prefix, why in EXCLUDED_PREFIXES if path.startswith(prefix)), None)
        if reason is not None:
            excluded.append((path, reason))
            continue
        file_path = repo / path
        if not file_path.is_file():
            excluded.append((path, "not present as a file in the working tree"))
            continue
        size = file_path.stat().st_size
        data = file_path.read_bytes()
        if not is_text(data):
            binary.append((path, sha256_of(data), size))
            continue
        cap = MAX_SOURCE_BYTES if is_source(path) else MAX_DATA_BYTES
        if size > cap:
            excluded.append((path, f"text file exceeds {cap // 1024} KB"))
            continue
        included.append(path)

    groups: dict[str, list[str]] = defaultdict(list)
    for path in included:
        groups[area_of(path)].append(path)

    suffix_counts: Counter[str] = Counter()
    total_bytes = 0
    total_lines = 0
    for path in included:
        suffix_counts[Path(path).suffix.lower() or "(none)"] += 1
        data = (repo / path).read_bytes()
        total_bytes += len(data)
        total_lines += data.decode("utf-8", errors="replace").count("\n") + 1

    now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []
    add = lines.append

    add("# ParkingBreaker — Codebase Consolidation")
    add("")
    add("Every tracked source file in this repository, inlined verbatim in one document.")
    add("")
    add("- **Repository:** `ParkingBreaker` (`https://github.com/venomason/ParkingBreaker`)")
    add(f"- **Commit:** `{head}`")
    add(f"- **Generated:** {now}")
    add("- **Generator:** `tools/consolidate-codebase.py`")
    add(f"- **Files inlined:** {len(included)}")
    add(f"- **Lines inlined:** {total_lines:,}")
    add(f"- **Bytes inlined:** {total_bytes / 1024 / 1024:.2f} MB")
    add("")
    add(
        "Each file below is preceded by its path, byte size, line count and SHA-256 so a reader can"
    )
    add("verify the copy against the repository at the commit above.")
    add("")
    add("## Contents")
    add("")
    add("- [Scope and exclusions](#scope-and-exclusions)")
    add("- [Directory summary](#directory-summary)")
    add("- [File manifest](#file-manifest)")
    for area in AREA_ORDER:
        if area in groups:
            anchor = area.lower().replace(" ", "-").replace("(", "").replace(")", "")
            add(f"- [{area}](#{anchor})")
    add("")

    add("## Scope and exclusions")
    add("")
    add("Selection is driven by `git ls-files`, so repository content is captured in full.")
    add("Untracked")
    add(
        "but non-ignored files are included as well, so newly written code appears here. Every file"
    )
    add("that decodes as UTF-8 text is inlined verbatim regardless of extension, which includes")
    add("captured evidence pages, verification payloads and raw fixtures. Locally present but")
    add(
        "git-ignored files the owner asked to represent (`.env`) are inlined too. Binary assets are"
    )
    add(
        "listed in the [File manifest](#file-manifest) by path and digest instead of being inlined."
    )
    add("The output document itself is always excluded, and the `legacy/` archive is excluded")
    add("because")
    add("it holds superseded material rather than current code.")
    add("")
    add("| Excluded | Files | Reason |")
    add("| --- | ---: | --- |")
    for prefix, why in EXCLUDED_PREFIXES:
        count = sum(1 for p, _ in excluded if p.startswith(prefix))
        add(f"| `{prefix}` | {count} | {why} |")
    for path, why in sorted(EXCLUDED_EXACT.items()):
        add(f"| `{path}` | 1 | {why} |")
    add(f"| binary assets | {len(binary)} | not representable as text; listed by digest |")
    add("")
    add(f"Excluded text files total {len(excluded)}; binary assets total {len(binary)}.")
    add("")

    add("## Directory summary")
    add("")
    add("| Area | Files | Bytes |")
    add("| --- | ---: | ---: |")
    for area in AREA_ORDER:
        if area not in groups:
            continue
        size = sum((repo / p).stat().st_size for p in groups[area])
        add(f"| {area} | {len(groups[area])} | {size / 1024 / 1024:.2f} MB |")
    add(f"| **Total** | **{len(included)}** | **{total_bytes / 1024 / 1024:.2f} MB** |")
    add("")
    add("| Extension | Files |")
    add("| --- | ---: |")
    for suffix, count in sorted(suffix_counts.items(), key=lambda kv: (-kv[1], kv[0])):
        add(f"| `{suffix}` | {count} |")
    add("")

    add("## File manifest")
    add("")
    add("Every repository file considered, including those excluded from inlining.")
    add("")
    add("| Path | Status | Bytes | SHA-256 |")
    add("| --- | --- | ---: | --- |")
    excluded_map = dict(excluded)
    binary_map = {path: digest for path, digest, _ in binary}
    for path in candidates:
        file_path = repo / path
        if path in excluded_map:
            status = f"excluded — {excluded_map[path]}"
        elif path in binary_map:
            status = "excluded — binary asset"
        elif path in included:
            status = "inlined"
        else:
            status = "not present in working tree"
        size = file_path.stat().st_size if file_path.is_file() else 0
        digest = sha256_of(file_path.read_bytes()) if file_path.is_file() else ""
        add(f"| `{path}` | {status} | {size} | `{digest}` |")
    add("")

    add("---")
    add("")

    for area in AREA_ORDER:
        if area not in groups:
            continue
        add(f"## {area}")
        add("")
        for path in groups[area]:
            data = (repo / path).read_bytes()
            text = data.decode("utf-8", errors="replace")
            digest = sha256_of(data)
            line_count = text.count("\n") + (0 if text.endswith("\n") else 1)
            language = language_of(path, text)
            fence = fence_for(text)
            add(f"### `{path}`")
            add("")
            add(f"`{len(data):,} bytes · {line_count:,} lines · sha256 {digest}`")
            add("")
            add(f"{fence}{language}")
            add(text.rstrip("\n"))
            add(fence)
            add("")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(
        f"inlined {len(included)} files, {total_lines:,} lines, {total_bytes / 1024 / 1024:.2f} MB"
    )
    print(f"excluded {len(excluded)} text files and {len(binary)} binary assets")
    print(f"wrote {out} ({out.stat().st_size / 1024 / 1024:.2f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
