# Consolidated parts → file map

Source: `docs/audit/consolidated-parts/`
Snapshot in parts: git head **`9d4ad6891de3`** (see JSON `git.head` in part 0001).
Split policy: **≤ ~262,144 tokens** per part (≈ 4 characters per token).
Total files in consolidation: **1162** across **25** parts.

Machine-readable: [`consolidated-parts-file-map.tsv`](consolidated-parts-file-map.tsv) (`path` → `part`).

## Part summary

| Part | File | On-disk (bytes) | ~Tokens (÷4) | Global IDs | Files | Top areas |
| ---: | --- | ---: | ---: | --- | ---: | --- |
| 1 | `part-0001-of-0025.md` | 1,018,994 | 254,748 | 1–121 | 121 | backend(102), .(14), .cursor(4), .vscode(1) |
| 2 | `part-0002-of-0025.md` | 1,019,491 | 254,872 | 122–183 | 62 | backend(62) |
| 3 | `part-0003-of-0025.md` | 1,019,833 | 254,958 | 184–242 | 59 | backend(59) |
| 4 | `part-0004-of-0025.md` | 832,707 | 208,176 | 243–279 | 37 | backend(37) |
| 5 | `part-0005-of-0025.md` | 928,020 | 232,005 | 280–299 | 20 | backend(20) |
| 6 | `part-0006-of-0025.md` | 1,028,883 | 257,220 | 300–357 | 58 | backend(58) |
| 7 | `part-0007-of-0025.md` | 1,022,998 | 255,749 | 358–449 | 92 | backend(92) |
| 8 | `part-0008-of-0025.md` | 1,003,262 | 250,815 | 450–506 | 57 | backend(57) |
| 9 | `part-0009-of-0025.md` | 1,025,956 | 256,489 | 507–557 | 51 | backend(51) |
| 10 | `part-0010-of-0025.md` | 1,029,332 | 257,333 | 558–625 | 68 | backend(68) |
| 11 | `part-0011-of-0025.md` | 1,023,424 | 255,856 | 626–668 | 43 | build-kit(24), backend(19) |
| 12 | `part-0012-of-0025.md` | 961,069 | 240,267 | 669–703 | 35 | build-kit(35) |
| 13 | `part-0013-of-0025.md` | 1,015,237 | 253,809 | 704–736 | 33 | build-kit(33) |
| 14 | `part-0014-of-0025.md` | 813,256 | 203,314 | 737–760 | 24 | build-kit(24) |
| 15 | `part-0015-of-0025.md` | 1,026,825 | 256,706 | 761–809 | 49 | deploy(24), build-kit(18), docs(7) |
| 16 | `part-0016-of-0025.md` | 1,031,928 | 257,982 | 810–848 | 39 | docs(39) |
| 17 | `part-0017-of-0025.md` | 1,028,000 | 257,000 | 849–901 | 53 | docs(53) |
| 18 | `part-0018-of-0025.md` | 665,085 | 166,271 | 902–915 | 14 | docs(14) |
| 19 | `part-0019-of-0025.md` | 1,421,104 | 355,276 | 916–916 | 1 | docs(1) |
| 20 | `part-0020-of-0025.md` | 1,008,738 | 252,184 | 917–918 | 2 | docs(2) |
| 21 | `part-0021-of-0025.md` | 880,790 | 220,197 | 919–923 | 5 | docs(5) |
| 22 | `part-0022-of-0025.md` | 1,031,431 | 257,857 | 924–954 | 31 | legacy(10), docs(7), support-system(7), tools(6), scripts(1) |
| 23 | `part-0023-of-0025.md` | 1,034,482 | 258,620 | 955–1046 | 92 | tools(47), web(45) |
| 24 | `part-0024-of-0025.md` | 822,744 | 205,686 | 1047–1110 | 64 | web(64) |
| 25 | `part-0025-of-0025.md` | 896,611 | 224,152 | 1111–1162 | 52 | web(52) |

## Lookup

```bash
# Which part has HANDOFF.md?
awk -F'\t' '$1=="HANDOFF.md" {print "part",$2,"id",$3}' consolidated-parts-file-map.tsv

# All paths in part 11
awk -F'\t' 'NR>1 && $2==11 {print $1}' consolidated-parts-file-map.tsv
```

Regenerate (token-budget parts): `python3 docs/audit/regenerate_consolidated_parts.py --repo <checkout>`
Re-split only: `python3 docs/audit/regenerate_consolidated_parts.py --split-only`
Equal parts: `--part-count 10`
Token budget: `--part-count 0 --max-part-tokens 990000`
