# Consolidated parts → file map

Source: `/home/ghostmonday/Desktop/ParkingBreaker-Codebase-review/consolidated-parts/`
Snapshot in parts: git head **`f29ed0f43bc4`** (see JSON `git.head` in part-01).
Total files in consolidation: **1141** across **20** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | Global IDs | Files | Top areas |
| ---: | --- | --- | ---: | --- |
| 1 | `part-01-of-20.md` | 1–121 | 121 | backend(103), .(14), .cursor(3), .vscode(1) |
| 2 | `part-02-of-20.md` | 122–215 | 94 | backend(94) |
| 3 | `part-03-of-20.md` | 216–271 | 56 | backend(56) |
| 4 | `part-04-of-20.md` | 272–318 | 47 | backend(47) |
| 5 | `part-05-of-20.md` | 319–400 | 82 | backend(82) |
| 6 | `part-06-of-20.md` | 401–492 | 92 | backend(92) |
| 7 | `part-07-of-20.md` | 493–545 | 53 | backend(53) |
| 8 | `part-08-of-20.md` | 546–628 | 83 | backend(83) |
| 9 | `part-09-of-20.md` | 629–678 | 50 | build-kit(38), backend(12) |
| 10 | `part-10-of-20.md` | 679–715 | 37 | build-kit(37) |
| 11 | `part-11-of-20.md` | 716–747 | 32 | build-kit(32) |
| 12 | `part-12-of-20.md` | 748–807 | 60 | build-kit(27), deploy(23), docs(10) |
| 13 | `part-13-of-20.md` | 808–862 | 55 | docs(55) |
| 14 | `part-14-of-20.md` | 863–899 | 37 | docs(37) |
| 15 | `part-15-of-20.md` | 900–902 | 3 | docs(3) |
| 16 | `part-16-of-20.md` | 903–904 | 2 | docs(2) |
| 17 | `part-17-of-20.md` | 905–909 | 5 | docs(5) |
| 18 | `part-18-of-20.md` | 910–961 | 52 | tools(27), legacy(10), docs(7), support-system(7), scripts(1) |
| 19 | `part-19-of-20.md` | 962–1080 | 119 | web(93), tools(26) |
| 20 | `part-20-of-20.md` | 1081–1141 | 61 | web(61) |

## Lookup

```bash
# Which part has HANDOFF.md?
awk -F'\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' consolidated-parts-file-map.tsv

# All paths in part 11
awk -F'\t' 'NR>1 && $2==11 {print $1}' consolidated-parts-file-map.tsv
```

Regenerate: `python3 docs/audit/regenerate_consolidated_parts.py` from the live repo (see `--help`).
