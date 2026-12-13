# Consolidated parts → file map

Source: `/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review/consolidated-parts/`
Snapshot in parts: git head **`d640e4a22fde`** (see JSON `git.head` in part 0001).
Split policy: **10 equal parts** (byte-balanced, stable file order).
Total files in consolidation: **1144** across **10** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | On-disk (bytes) | Global IDs | Files | Top areas |
| ---: | --- | ---: | --- | ---: | --- |
| 1 | `part-0001-of-0010.md` | 2,364,202 | 1–215 | 215 | backend(196), .(14), .cursor(4), .vscode(1) |
| 2 | `part-0002-of-0010.md` | 2,655,185 | 216–314 | 99 | backend(99) |
| 3 | `part-0003-of-0010.md` | 2,377,065 | 315–491 | 177 | backend(177) |
| 4 | `part-0004-of-0010.md` | 2,345,487 | 492–623 | 132 | backend(132) |
| 5 | `part-0005-of-0010.md` | 2,361,153 | 624–712 | 89 | build-kit(71), backend(18) |
| 6 | `part-0006-of-0010.md` | 2,356,148 | 713–804 | 92 | build-kit(63), deploy(24), docs(5) |
| 7 | `part-0007-of-0010.md` | 2,193,207 | 805–897 | 93 | docs(93) |
| 8 | `part-0008-of-0010.md` | 1,881,745 | 898–906 | 9 | docs(9) |
| 9 | `part-0009-of-0010.md` | 2,332,196 | 907–914 | 8 | docs(8) |
| 10 | `part-0010-of-0010.md` | 3,219,274 | 915–1144 | 230 | web(154), tools(53), legacy(10), support-system(7), docs(5), scripts(1) |

## Lookup

```bash
# Which part has HANDOFF.md?
awk -F'\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' consolidated-parts-file-map.tsv

# All paths in part 11
awk -F'\t' 'NR>1 && $2==11 {print $1}' consolidated-parts-file-map.tsv
```

Regenerate (consolidate + 10 parts): `python3 docs/audit/regenerate_consolidated_parts.py --repo <checkout>`
Re-split only: `python3 docs/audit/regenerate_consolidated_parts.py --split-only`
Legacy size cap: `--part-count 0 --max-part-bytes 1000000`
