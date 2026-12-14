#!/usr/bin/env python3
"""Rebuild the Desktop review pack from a live git checkout.

Pipeline (consolidate → split):

  1. **Consolidate** — one monolithic JSON on disk:
     `~/Desktop/ParkingBreaker-Codebase-review.consolidated.json`
     (`files[]` holds every tracked text file + full content).

  2. **Split** — load that JSON and write part files under `consolidated-parts/`:
     - **Default (`--part-count 0`)**: as many parts as needed so each chapter is
       just under **1M tokens** (approx ``len(serialized_json) / 4`` characters).
     - **`--part-count N`**: exactly N parts, file order preserved, balanced by
       source ``size_bytes`` (`split_policy.mode=equal_parts`).
     Names: `part-NNNN-of-MMMM.md` (JSON inside; global `id` values match the monolith).

  3. **Map** — `consolidated-parts-index.md` + `consolidated-parts-file-map.tsv`.

Use `--split-only` to re-chunk an existing monolith without re-reading the repo.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import gzip
import json
import subprocess
from collections import defaultdict
from pathlib import Path

SCHEMA = "parkingbreaker-review-consolidation/v1"
# Approx tokens = serialized part character length / CHARS_PER_TOKEN (no tiktoken).
CHARS_PER_TOKEN = 4
# Just under 1M tokens per part when splitting by size.
DEFAULT_MAX_PART_TOKENS = 990_000
DEFAULT_MAX_PART_BYTES = DEFAULT_MAX_PART_TOKENS * CHARS_PER_TOKEN  # legacy alias units
DEFAULT_PART_COUNT = 0  # 0 → token-budget split; N → equal_parts
PART_NAME = "part-{index:04d}-of-{total:04d}.md"

CODE_EXT = {".py", ".ts", ".tsx", ".js", ".cjs", ".mjs", ".gs", ".css", ".html", ".sh", ".typed", ".jsx"}
DOC_EXT = {".md", ".mdc", ".txt", ".rst"}
DATA_EXT = {".json", ".jsonl", ".tsv", ".csv"}
CONF_EXT = {
    ".yaml", ".yml", ".toml", ".ini", ".cfg", ".lock", ".service", ".timer",
    ".gitignore", ".dockerignore", ".gcloudignore", ".editorconfig", ".private", ".example",
}
CONF_NAMES = {
    "Makefile", "Dockerfile", "package.json", "package-lock.json", "tsconfig.json",
    "next.config.ts", "eslint.config.mjs", "playwright.config.ts", "compose.yaml",
    "cloudbuild.yaml", "cloudbuild-backend.yaml", ".env.example", "pyproject.toml",
}
DATA_DIRS = ("docs/verification", "backend/data", "tools/qualification", "backend/tests/fixtures")


def categorize(rel: str, ext: str, name: str, size: int) -> str:
    if ext in DOC_EXT:
        return "doc"
    low = rel.lower()
    if (
        "/tests/" in low
        or low.startswith("tests/")
        or "/test/" in low
        or name.startswith("test_")
        or name.endswith("_test.py")
        or ".spec." in name
        or ".test." in name
    ):
        return "test"
    if ext in DATA_EXT:
        if any(low.startswith(d) for d in DATA_DIRS) or size > 100_000:
            return "data"
        return "config"
    if ext in CONF_EXT or name in CONF_NAMES:
        return "config"
    if ext in CODE_EXT:
        return "source"
    return "other"


def git_meta(repo: Path) -> dict:
    def g(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(repo), *args],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        ).stdout.strip()

    return {
        "branch": g("rev-parse", "--abbrev-ref", "HEAD"),
        "head": g("rev-parse", "HEAD"),
        "head_subject": g("log", "-1", "--pretty=%s"),
        "commit_count": int(g("rev-list", "--count", "HEAD") or 0),
        "recent_commits": [
            {"sha": line.split(" ", 1)[0], "subject": line.split(" ", 1)[1]}
            for line in g("log", "-5", "--pretty=%h %s").splitlines()
            if line.strip()
        ],
    }


def load_files(repo: Path) -> tuple[list[dict], list[dict]]:
    rel_paths = subprocess.check_output(
        ["git", "-C", str(repo), "ls-files", "-z"],
        timeout=120,
    ).split(b"\0")
    paths = sorted(p.decode() for p in rel_paths if p)

    files: list[dict] = []
    skipped: list[dict] = []
    for rel in paths:
        full = repo / rel
        if full.is_symlink():
            skipped.append({"path": rel, "reason": "symlink", "target": str(full.readlink())})
            continue
        if not full.is_file():
            skipped.append({"path": rel, "reason": "not a regular file"})
            continue
        try:
            raw = full.read_bytes()
        except OSError as exc:
            skipped.append({"path": rel, "reason": f"unreadable: {exc}"})
            continue

        size = len(raw)
        sha = hashlib.sha256(raw).hexdigest()
        encoding, text, note = "utf-8", None, None
        if size == 0:
            text = ""
        elif rel.endswith(".gz"):
            try:
                text = gzip.decompress(raw).decode("utf-8")
                note = "content is gzip-decompressed"
            except Exception:
                skipped.append({"path": rel, "reason": "binary (gzip)", "size_bytes": size, "sha256": sha})
                continue
        else:
            try:
                text = raw.decode("utf-8")
                if "\x00" in text:
                    raise UnicodeDecodeError("utf-8", b"", 0, 1, "NUL byte")
            except Exception:
                skipped.append({"path": rel, "reason": "binary (not utf-8 text)", "size_bytes": size, "sha256": sha})
                continue

        name = Path(rel).name
        ext = Path(rel).suffix.lower()
        area = rel.split("/")[0] if "/" in rel else "."
        lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        entry: dict = {
            "path": rel,
            "name": name,
            "dir": str(Path(rel).parent) if "/" in rel else ".",
            "area": area,
            "ext": ext or "(none)",
            "category": categorize(rel, ext, name, size),
            "size_bytes": size,
            "lines": lines,
            "sha256": sha,
            "encoding": encoding,
            "content": text,
        }
        if note:
            entry["note"] = note
        files.append(entry)

    files.sort(key=lambda f: (f["area"], f["path"]))
    for i, f in enumerate(files, 1):
        f["id"] = i
    return files, skipped


def agg(items: list[dict], key: str) -> dict:
    out: dict[str, dict[str, int]] = {}
    for f in items:
        bucket = out.setdefault(f[key], {"files": 0, "size_bytes": 0, "lines": 0})
        bucket["files"] += 1
        bucket["size_bytes"] += f["size_bytes"]
        bucket["lines"] += f["lines"]
    return dict(sorted(out.items()))


def part_filename(index: int, total: int) -> str:
    return PART_NAME.format(index=index, total=total)


def build_part_document(
    doc: dict,
    index: int,
    total: int,
    chunk: list[dict],
    *,
    split_policy: dict,
    split_at: str | None = None,
) -> dict:
    return {
        "schema": doc["schema"],
        "part": {
            "index": index,
            "of": total,
            "global_id_range": [chunk[0]["id"], chunk[-1]["id"]] if chunk else [],
        },
        "split_policy": split_policy,
        "generated_at": doc["generated_at"],
        "split_at": split_at or dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "source_root": doc["source_root"],
        "source_document": doc.get("source_document"),
        "description": (
            f"Part {index} of {total} of the ParkingBreaker review consolidation. "
            "Each part is standalone JSON with the same schema; global file ids are stable across parts."
        ),
        "excluded_rules": doc["excluded_rules"],
        "git": doc["git"],
        "stats": {
            "file_count": len(chunk),
            "total_size_bytes": sum(f["size_bytes"] for f in chunk),
            "total_lines": sum(f["lines"] for f in chunk),
            "by_area": agg(chunk, "area"),
            "by_category": agg(chunk, "category"),
        },
        "index": {"paths": [f["path"] for f in chunk]},
        "files": chunk,
        "excluded": doc["excluded"],
    }


def serialized_part_size(
    doc: dict, index: int, total: int, chunk: list[dict], split_policy: dict
) -> int:
    payload = build_part_document(doc, index, total, chunk, split_policy=split_policy, split_at="")
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def split_bounds_equal_parts(files: list[dict], part_count: int) -> list[tuple[int, int]]:
    """Split files[] into exactly `part_count` chunks, preserving order, balancing size_bytes."""
    n = len(files)
    if part_count < 1:
        raise ValueError("part_count must be at least 1")
    if n == 0:
        return []
    if part_count == 1:
        return [(0, n)]
    total_bytes = sum(f["size_bytes"] for f in files)
    target = total_bytes / part_count
    bounds: list[tuple[int, int]] = []
    i = 0
    for part in range(part_count):
        if part == part_count - 1:
            bounds.append((i, n))
            break
        start = i
        chunk_bytes = 0
        while i < n:
            remaining_parts = part_count - part - 1
            remaining_files = n - i
            if remaining_files <= remaining_parts:
                break
            next_bytes = files[i]["size_bytes"]
            if chunk_bytes > 0 and chunk_bytes + next_bytes > target:
                break
            chunk_bytes += next_bytes
            i += 1
            if chunk_bytes >= target:
                break
        if i <= start:
            i = start + 1
        bounds.append((start, i))
    return bounds


def split_bounds_max_part_tokens(
    doc: dict, files: list[dict], max_tokens: int, split_policy: dict
) -> list[tuple[int, int]]:
    """Greedily pack files[] so each serialized part is ≤ max_tokens (chars÷4, best effort)."""
    bounds: list[tuple[int, int]] = []
    n = len(files)
    i = 0
    max_chars = max_tokens * CHARS_PER_TOKEN
    # Placeholder total only affects a few digits in JSON metadata during sizing.
    estimate_total = max(1, sum(f["size_bytes"] for f in files) // max(1, max_chars // 2) + 1)
    # Reserve room for split_at timestamps and final part-count metadata in filenames.
    budget_chars = max(64_000, max_chars - 20_000)
    while i < n:
        lo, hi = i + 1, n
        best = i + 1
        part_index = len(bounds) + 1
        while lo <= hi:
            mid = (lo + hi) // 2
            chunk = files[i:mid]
            # serialized_part_size returns UTF-8 byte length; for this ASCII-heavy
            # JSON it matches character length used by the chars÷4 token estimate.
            if serialized_part_size(doc, part_index, estimate_total, chunk, split_policy) <= budget_chars:
                best = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if best <= i:
            best = i + 1
        bounds.append((i, best))
        i = best
    return bounds


def split_bounds_max_part_bytes(
    doc: dict, files: list[dict], max_bytes: int, split_policy: dict
) -> list[tuple[int, int]]:
    """Legacy: treat max_bytes as a character budget, convert to token split."""
    max_tokens = max(1, max_bytes // CHARS_PER_TOKEN)
    return split_bounds_max_part_tokens(doc, files, max_tokens, split_policy)


def build_consolidated_document(repo: Path, consolidated_json: Path) -> dict:
    """Step 1: read repo → write single JSON file; return the document dict."""
    files, skipped = load_files(repo)
    generated_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    git = git_meta(repo)
    consolidated_json = consolidated_json.resolve()
    doc = {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "source_root": str(repo.resolve()),
        "source_document": str(consolidated_json),
        "description": (
            "Single-file consolidation of tracked ParkingBreaker source. "
            "Every text file is one entry in files[] with relative path and full content. "
            "Binary and untracked paths are listed in excluded[] instead."
        ),
        "excluded_rules": [
            {
                "pattern": ".git/**",
                "reason": "Git object store omitted; history summarised under git instead",
            },
            {"pattern": "untracked/**", "reason": "Only git ls-files paths are included"},
        ],
        "git": git,
        "stats": {
            "file_count": len(files),
            "total_size_bytes": sum(f["size_bytes"] for f in files),
            "total_lines": sum(f["lines"] for f in files),
            "skipped_count": len(skipped),
            "by_area": agg(files, "area"),
            "by_category": agg(files, "category"),
            "by_ext": agg(files, "ext"),
        },
        "index": {"paths_by_area": defaultdict(list)},
        "files": files,
        "excluded": skipped,
    }
    for f in files:
        doc["index"]["paths_by_area"][f["area"]].append(f["path"])
    doc["index"]["paths_by_area"] = dict(sorted(doc["index"]["paths_by_area"].items()))
    consolidated_json.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def split_consolidated_document(
    doc: dict,
    parts_dir: Path,
    *,
    part_count: int | None,
    max_part_tokens: int,
) -> list[tuple[int, list[dict], Path, int]]:
    """Step 2: load monolith JSON → part files."""
    files = doc["files"]
    if part_count is not None:
        split_policy = {"mode": "equal_parts", "part_count": part_count}
        bounds = split_bounds_equal_parts(files, part_count)
    else:
        split_policy = {
            "mode": "max_part_tokens",
            "max_tokens": max_part_tokens,
            "chars_per_token": CHARS_PER_TOKEN,
        }
        bounds = split_bounds_max_part_tokens(doc, files, max_part_tokens, split_policy)
    return write_parts(doc, files, parts_dir, bounds, split_policy, max_part_tokens)


def write_parts(
    doc: dict,
    files: list[dict],
    parts_dir: Path,
    bounds: list[tuple[int, int]],
    split_policy: dict,
    max_part_tokens: int,
) -> list[tuple[int, list[dict], Path, int]]:
    del max_part_tokens  # bound already applied; kept for call-site symmetry
    parts_dir.mkdir(parents=True, exist_ok=True)
    for old in parts_dir.iterdir():
        if old.name.startswith("part-") and old.suffix == ".md":
            old.unlink()

    total_parts = len(bounds)
    split_at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    written: list[tuple[int, list[dict], Path, int]] = []
    for k, (start, end) in enumerate(bounds, 1):
        chunk = files[start:end]
        part_doc = build_part_document(
            doc, k, total_parts, chunk, split_policy=split_policy, split_at=split_at
        )
        path = parts_dir / part_filename(k, total_parts)
        text = json.dumps(part_doc, ensure_ascii=False, indent=1)
        path.write_text(text, encoding="utf-8")
        on_disk = path.stat().st_size
        written.append((k, chunk, path, on_disk))
    return written


def write_maps(
    review_dir: Path,
    parts_dir: Path,
    written: list[tuple[int, list[dict], Path, int]],
    head: str,
    total_files: int,
    split_policy: dict,
    max_part_tokens: int,
) -> None:
    lines_tsv = ["path\tpart\tglobal_id\tsize_bytes\tlines\tcategory\tarea"]
    part_rows: list[tuple[int, str, str, int, str, int, int]] = []
    part_count = len(written)

    for part_no, chunk, path, on_disk in written:
        areas = defaultdict(int)
        for f in chunk:
            areas[f["area"]] += 1
            lines_tsv.append(
                f"{f['path']}\t{part_no}\t{f['id']}\t{f['size_bytes']}\t{f['lines']}\t{f['category']}\t{f['area']}"
            )
        top = ", ".join(f"{a}({n})" for a, n in sorted(areas.items(), key=lambda x: (-x[1], x[0]))[:6])
        gid = f"{chunk[0]['id']}–{chunk[-1]['id']}" if chunk else "—"
        approx_tokens = on_disk // CHARS_PER_TOKEN
        part_rows.append((part_no, gid, top, len(chunk), path.name, on_disk, approx_tokens))

    (review_dir / "consolidated-parts-file-map.tsv").write_text("\n".join(lines_tsv) + "\n", encoding="utf-8")

    if split_policy.get("mode") == "equal_parts":
        policy_line = f"**{split_policy['part_count']} equal parts** (byte-balanced, stable file order)."
    else:
        policy_line = (
            f"**≤ ~{max_part_tokens:,} tokens** per part "
            f"(≈ {CHARS_PER_TOKEN} characters per token)."
        )

    md = f"""# Consolidated parts → file map

Source: `{parts_dir}/`
Snapshot in parts: git head **`{head[:12]}`** (see JSON `git.head` in part 0001).
Split policy: {policy_line}
Total files in consolidation: **{total_files}** across **{part_count}** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | On-disk (bytes) | ~Tokens (÷{CHARS_PER_TOKEN}) | Global IDs | Files | Top areas |
| ---: | --- | ---: | ---: | --- | ---: | --- |
"""
    for part_no, gid, top, count, fname, on_disk, approx_tokens in part_rows:
        md += (
            f"| {part_no} | `{fname}` | {on_disk:,} | {approx_tokens:,} | "
            f"{gid} | {count} | {top} |\n"
        )

    md += """
## Lookup

```bash
# Which part has HANDOFF.md?
awk -F'\\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' consolidated-parts-file-map.tsv

# All paths in part 11
awk -F'\\t' 'NR>1 && $2==11 {print $1}' consolidated-parts-file-map.tsv
```

Regenerate (token-budget parts): `python3 docs/audit/regenerate_consolidated_parts.py --repo <checkout>`
Re-split only: `python3 docs/audit/regenerate_consolidated_parts.py --split-only`
Equal parts: `--part-count 10`
Token budget: `--part-count 0 --max-part-tokens 990000`
"""
    (review_dir / "consolidated-parts-index.md").write_text(md, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path("/home/ghostmonday/Desktop/ParkingBreaker-Codebase"),
        help="Git checkout to snapshot (uses git ls-files)",
    )
    parser.add_argument(
        "--review-dir",
        type=Path,
        default=Path("/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review"),
        help="Desktop review pack (index + maps; consolidated-parts/ subdirectory)",
    )
    parser.add_argument(
        "--consolidated-json",
        type=Path,
        default=Path("/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review.consolidated.json"),
        help="Monolithic consolidation output (step 1) and split input (step 2)",
    )
    parser.add_argument(
        "--part-count",
        type=int,
        default=DEFAULT_PART_COUNT,
        help=(
            f"Split into this many byte-balanced parts. "
            f"0 (default) uses --max-part-tokens instead of a fixed count."
        ),
    )
    parser.add_argument(
        "--max-part-tokens",
        type=int,
        default=DEFAULT_MAX_PART_TOKENS,
        help=(
            f"Max approx tokens per part when --part-count is 0 "
            f"(chars÷{CHARS_PER_TOKEN}; default: {DEFAULT_MAX_PART_TOKENS})"
        ),
    )
    parser.add_argument(
        "--max-part-bytes",
        type=int,
        default=None,
        help=(
            "Legacy: character budget when --part-count is 0. "
            f"Converted as tokens = bytes//{CHARS_PER_TOKEN}. "
            "Prefer --max-part-tokens."
        ),
    )
    parser.add_argument(
        "--split-only",
        action="store_true",
        help="Skip step 1; load --consolidated-json from disk and re-split into sized parts",
    )
    parser.add_argument(
        "--consolidate-only",
        action="store_true",
        help="Run step 1 only; do not split",
    )
    args = parser.parse_args()
    review_dir = args.review_dir.resolve()
    parts_dir = review_dir / "consolidated-parts"
    consolidated_json = args.consolidated_json.resolve()

    if args.split_only:
        doc = json.loads(consolidated_json.read_text(encoding="utf-8"))
        print(f"loaded: {consolidated_json} ({consolidated_json.stat().st_size // 1024} KiB)")
    else:
        repo = args.repo.resolve()
        doc = build_consolidated_document(repo, consolidated_json)
        head = doc["git"]["head"]
        print(f"step 1 consolidate: {repo} @ {head[:12]}")
        print(f"  files: {doc['stats']['file_count']} skipped: {doc['stats']['skipped_count']}")
        print(f"  wrote: {consolidated_json} ({consolidated_json.stat().st_size // 1024} KiB)")
        if args.consolidate_only:
            return

    part_count = None if args.part_count == 0 else args.part_count
    if args.max_part_bytes is not None:
        max_tokens = max(1, args.max_part_bytes // CHARS_PER_TOKEN)
    else:
        max_tokens = args.max_part_tokens
    split_policy_for_maps = (
        {"mode": "equal_parts", "part_count": part_count}
        if part_count is not None
        else {
            "mode": "max_part_tokens",
            "max_tokens": max_tokens,
            "chars_per_token": CHARS_PER_TOKEN,
        }
    )
    written = split_consolidated_document(
        doc, parts_dir, part_count=part_count, max_part_tokens=max_tokens
    )
    head = doc["git"]["head"]
    write_maps(
        review_dir, parts_dir, written, head, len(doc["files"]), split_policy_for_maps, max_tokens
    )

    max_chars = max_tokens * CHARS_PER_TOKEN
    over = (
        []
        if part_count is not None
        else [(p.name, sz, sz // CHARS_PER_TOKEN) for _, _, p, sz in written if sz > max_chars]
    )
    if part_count is not None:
        print(f"step 2 split: {parts_dir}/ ({len(written)} parts, --part-count {part_count})")
    else:
        print(
            f"step 2 split: {parts_dir}/ ({len(written)} part files, "
            f"max ~{max_tokens:,} tokens each, {CHARS_PER_TOKEN} chars/token)"
        )
    for _, _, path, on_disk in written:
        print(f"  {path.name}: {on_disk:,} bytes (~{on_disk // CHARS_PER_TOKEN:,} tokens)")
    if over:
        print(f"  warning: {len(over)} part(s) exceed token cap (single source file too large):")
        for name, sz, tok in over:
            print(f"    {name}: {sz:,} bytes (~{tok:,} tokens)")
    print(f"step 3 maps: {review_dir}/consolidated-parts-index.md")
    print(f"             {review_dir}/consolidated-parts-file-map.tsv")


if __name__ == "__main__":
    main()