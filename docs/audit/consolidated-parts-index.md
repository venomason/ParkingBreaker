# Consolidated parts → file map

Source: `/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review/consolidated-parts/`
Snapshot in parts: git head **`f29ed0f43bc4`** (see JSON `git.head` in part 0001).
Split policy: **≤ 976 KiB** per part file on disk.
Total files in consolidation: **1141** across **27** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | On-disk (bytes) | Global IDs | Files | Top areas |
| ---: | --- | ---: | --- | ---: | --- |
| 1 | `part-0001-of-0027.md` | 985,020 | 1–118 | 118 | backend(100), .(14), .cursor(3), .vscode(1) |
| 2 | `part-0002-of-0027.md` | 985,543 | 119–176 | 58 | backend(58) |
| 3 | `part-0003-of-0027.md` | 949,390 | 177–238 | 62 | backend(62) |
| 4 | `part-0004-of-0027.md` | 910,400 | 239–277 | 39 | backend(39) |
| 5 | `part-0005-of-0027.md` | 927,645 | 278–297 | 20 | backend(20) |
| 6 | `part-0006-of-0027.md` | 965,600 | 298–352 | 55 | backend(55) |
| 7 | `part-0007-of-0027.md` | 983,402 | 353–435 | 83 | backend(83) |
| 8 | `part-0008-of-0027.md` | 976,955 | 436–499 | 64 | backend(64) |
| 9 | `part-0009-of-0027.md` | 957,711 | 500–542 | 43 | backend(43) |
| 10 | `part-0010-of-0027.md` | 980,504 | 543–611 | 69 | backend(69) |
| 11 | `part-0011-of-0027.md` | 986,283 | 612–658 | 47 | backend(29), build-kit(18) |
| 12 | `part-0012-of-0027.md` | 973,568 | 659–692 | 34 | build-kit(34) |
| 13 | `part-0013-of-0027.md` | 904,364 | 693–724 | 32 | build-kit(32) |
| 14 | `part-0014-of-0027.md` | 941,280 | 725–746 | 22 | build-kit(22) |
| 15 | `part-0015-of-0027.md` | 967,701 | 747–771 | 25 | build-kit(25) |
| 16 | `part-0016-of-0027.md` | 975,624 | 772–818 | 47 | deploy(23), docs(21), build-kit(3) |
| 17 | `part-0017-of-0027.md` | 974,506 | 819–878 | 60 | docs(60) |
| 18 | `part-0018-of-0027.md` | 950,197 | 879–901 | 23 | docs(23) |
| 19 | `part-0019-of-0027.md` | 1,421,026 | 902–902 | 1 | docs(1) |
| 20 | `part-0020-of-0027.md` | 35,145 | 903–903 | 1 | docs(1) |
| 21 | `part-0021-of-0027.md` | 993,366 | 904–904 | 1 | docs(1) |
| 22 | `part-0022-of-0027.md` | 880,712 | 905–909 | 5 | docs(5) |
| 23 | `part-0023-of-0027.md` | 967,803 | 910–936 | 27 | legacy(10), docs(7), support-system(7), tools(2), scripts(1) |
| 24 | `part-0024-of-0027.md` | 845,089 | 937–1009 | 73 | tools(51), web(22) |
| 25 | `part-0025-of-0027.md` | 904,054 | 1010–1085 | 76 | web(76) |
| 26 | `part-0026-of-0027.md` | 978,122 | 1086–1131 | 46 | web(46) |
| 27 | `part-0027-of-0027.md` | 82,481 | 1132–1141 | 10 | web(10) |

## Lookup

```bash
# Which part has HANDOFF.md?
awk -F'\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' consolidated-parts-file-map.tsv

# All paths in part 11
awk -F'\t' 'NR>1 && $2==11 {print $1}' consolidated-parts-file-map.tsv
```

Regenerate (consolidate + split): `python3 docs/audit/regenerate_consolidated_parts.py --repo <checkout>`
Re-split only: `python3 docs/audit/regenerate_consolidated_parts.py --split-only`
