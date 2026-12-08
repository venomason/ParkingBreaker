# ParkingBreaker launch handoff

**Public preview only. Paid intake is closed. Zero of the seven launch gates are met.**

[Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Gate definitions](docs/ROADMAP.md#definition-of-done-for-the-first-paid-order) · [Gate 1 Filing plan](docs/plans/gate-01-filing.md)

## Active work — Gate 1 Filing

| | |
| --- | --- |
| **Filing gate pin** | `f50129c7647237180075c07a91af25f6c75a058a` |
| Plan | [docs/plans/gate-01-filing.md](docs/plans/gate-01-filing.md) |
| Execution tracker | [gate-01-filing-execution-2026-12-08.json](docs/verification/gate-01-filing-execution-2026-12-08.json) |
| Owner packet | [owner-pin-packet-2026-12-08.json](docs/verification/owner-pin-packet-2026-12-08.json) — SHA recorded; **spend approved ≤ $5** (2026-12-08) for Gate 1 private window |
| Prior local qual | `3e9995d` [receipt](docs/verification/launch-local-qualification-3e9995d-2026-12-08.json); **`f50129c` passed** [receipt](docs/verification/launch-local-qualification-f50129c-2026-12-08.json) (disk `TMPDIR`) |
| Last hosted owner | `7392bcf` — S2 before offer |

**Hosted proof still open:** one private window — C1 owner to Certified Mail offer, C2 non-owner permission stop, zero money on both. No checkout in this gate.

## Build references

| | |
| --- | --- |
| `main` | `c07d9d9` on origin (legacy archive commit); local WIP uncommitted |
| Prior sealed runner | `94de89f` — `pb-saugus-layout-fix-20261205.IDOQ8Y9X/checkout9-execution/qualified-runner` |
| Private operator | `64b7d7c50b06096a162affcd1ffff84c9c578cce` |
| Signed fallback | `5bf26287dcabfbd9b68b17a240fc344de43771c7` |

## Workstation

Use disk-backed `TMPDIR` (e.g. `/var/tmp/pb-qual-tmp`), not 6 GB `/tmp` tmpfs.

## Next steps (Filing gate only)

1. **Amir:** ratify pin + approve one private Google allocation (test, cap 0, full registry).
2. **Engineering:** finish local gates on `f50129c`; Cloud Build + seal runner; `runner_syntax_preflight.py`; `pb-saugus-post-login run`.
3. **Receipt:** `docs/verification/saugus-hosted-filing-pair-YYYY-MM-DD.json` → then ROADMAP Filing **Yes**.

Do not start Payments until Filing is Yes.

## Reference

- [Agent workflow](AGENTS.md) · [Controlled-beta](docs/operations/controlled-beta.md#december-5-shipping-rehearsal)
- [Saugus layout local](docs/verification/saugus-destination-layout-2026-12-05.json) · [Last hosted filing](docs/verification/saugus-hosted-destination-2026-12-05.json)