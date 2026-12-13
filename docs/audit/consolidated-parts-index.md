# Consolidated parts → file map

Source: `/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review/consolidated-parts/`
Snapshot in parts: git head **`6d30ce6d9651`** (see JSON `git.head` in part 0001).
Split policy: **14 equal parts** (byte-balanced, stable file order).
Total files in consolidation: **1153** across **14** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | On-disk (bytes) | Global IDs | Files | Top areas |
| ---: | --- | ---: | --- | ---: | --- |
| 1 | `part-0001-of-0014.md` | 1,724,668 | 1–152 | 152 | backend(133), .(14), .cursor(4), .vscode(1) |
| 2 | `part-0002-of-0014.md` | 1,677,472 | 153–265 | 113 | backend(113) |
| 3 | `part-0003-of-0014.md` | 1,991,072 | 266–340 | 75 | backend(75) |
| 4 | `part-0004-of-0014.md` | 1,709,874 | 341–473 | 133 | backend(133) |
| 5 | `part-0005-of-0014.md` | 1,692,934 | 474–557 | 84 | backend(84) |
| 6 | `part-0006-of-0014.md` | 1,679,280 | 558–660 | 103 | backend(87), build-kit(16) |
| 7 | `part-0007-of-0014.md` | 1,712,694 | 661–714 | 54 | build-kit(54) |
| 8 | `part-0008-of-0014.md` | 1,666,066 | 715–761 | 47 | build-kit(47) |
| 9 | `part-0009-of-0014.md` | 1,691,661 | 762–842 | 81 | docs(40), deploy(24), build-kit(17) |
| 10 | `part-0010-of-0014.md` | 1,686,728 | 843–912 | 70 | docs(70) |
| 11 | `part-0011-of-0014.md` | 1,436,409 | 913–914 | 2 | docs(2) |
| 12 | `part-0012-of-0014.md` | 1,535,515 | 915–916 | 2 | docs(2) |
| 13 | `part-0013-of-0014.md` | 1,703,545 | 917–978 | 62 | tools(33), docs(11), legacy(10), support-system(7), scripts(1) |
| 14 | `part-0014-of-0014.md` | 2,338,110 | 979–1153 | 175 | web(155), tools(20) |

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
