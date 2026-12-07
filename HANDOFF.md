# ParkingBreaker launch handoff

**Public preview only. Paid intake is closed. Zero of the seven launch gates are met.**

[Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Gate definitions](docs/ROADMAP.md#definition-of-done-for-the-first-paid-order) · [Previous handoff](HANDOFFlegacy.md)

This file is the current-state handoff. Gate evidence lives in `docs/BETA-READINESS.md`; remaining work lives in `docs/ROADMAP.md`. Do not restate either here.

## Where the build stands

| | |
| --- | --- |
| Rehearsal pin | `94de89ffa2ecb2d11f58ebf8b8c3d6d926caa3cf`, tree `eafc03c5ecdec6f82c0a9bc6010382480ca73fb3` |
| Pinned runner | `pb-saugus-layout-fix-20261205.IDOQ8Y9X/checkout9-execution/qualified-runner` |
| Sealed candidate and manifest | `00913b093791b2e5ff48c402b4dd923e583681cb`, `af9bd170c0803c70be26380cb0d0d4bb14ab583705e39e00a2aad789e6e1ee1f` |
| Installed private operator | `64b7d7c50b06096a162affcd1ffff84c9c578cce` |
| Signed fallback | `5bf26287dcabfbd9b68b17a240fc344de43771c7` |
| Last hosted run | `7392bcf774ca6aec36013ed3dec43214ade4b395` — stopped the registered owner before checkout |
| Signed development candidate | `3e9995d` — four-profile browser check still open |
| `main` | `ec91ddf` — ahead of the pin and **not** a signed candidate |

## Open decision — the rehearsal pin

`2967712` is not an ancestor of `94de89f`. The pinned build therefore does **not** carry the printed-ticket and prior-payment fixes that `3e9995d` merged into `main`.

- **`94de89f`** is the only candidate with a sealed runner and a local receipt (`make_check` 15,018 tests, 0 failures). It is ready to rehearse now, and it will not exercise those two fixes.
- **`3e9995d`** carries both `94de89f`'s Saugus layout verification and the `2967712` fixes, but no sealed runner exists for it and its four-profile browser check is open.

Results from one revision are not proof for another. The pin has not been changed. **Amir decides which application the next private rehearsal uses.**

## Known defect in the pinned runner

The sealed `94de89f` runner still carries the unguarded `saugus-teardown.py`. `vm-stage.sh` line 60 invokes it **without** `--api-never-created` whenever the API container existed, so an absent database aborts teardown. `set -euo pipefail` keeps this fail-safe — `.teardown-evidence.partial` is not promoted to `teardown-evidence.json`, and the stopped API and its logs are retained — but the rehearsal teardown cannot complete, and an apport crash report is written on the host.

The fix is on `main` as `f50129c`: an absent or unreadable database now exits 3 with a message on stderr and no stdout, instead of raising an unhandled `sqlite3.OperationalError`. A runner built for `3e9995d` would carry it.

## What is on `main` that is not signed

`f50129c` (teardown refusal plus `tools/qualification/runner_syntax_preflight.py`), `2880168` (preflight hardening) and `ec91ddf` (handoff record). These are tooling and documentation commits. They are **not** signed candidates, and they moved `main` past the `94de89f` rehearsal pin.

## Local gates on `main`

`/tmp` on this workstation is a 6 GB tmpfs and the suite writes roughly 4.4 GB into it, producing `sqlite3.OperationalError: disk I/O error` on `PRAGMA journal_mode=WAL` across unrelated files. **No gate result from this host is evidence unless it was run with a disk-backed `TMPDIR`.**

With `TMPDIR` on a disk-backed path, all three local gates are green on `main` at `dbb2b88`:

| Gate | Result |
| --- | --- |
| `make check` | 15,033 passed, 1 warning, exit 0 — lint, strict mypy and the full suite |
| `make web-check` | exit 0 — eslint `--max-warnings=0`, TypeScript, production build |
| `make qualification-check` | exit 0 — routing self-test passed, vision self-test passed, `provider_called: false` |
| `runner_syntax_preflight.py` | 49/49 on the pinned sealed runner; exit 1 on a deliberately malformed copy |

These cover `main`, which is **not** a signed candidate. They are not evidence for `94de89f` or `3e9995d` and do not satisfy any launch gate.

## Next steps, in order

1. Decide the rehearsal pin above. Nothing below is safe to start first.
2. If `94de89f` is kept, accept that the rehearsal will not cover the printed-ticket or prior-payment fixes, and decide whether the runner's unguarded teardown is acceptable for a paid rehearsal.
3. If `3e9995d` is chosen, build and seal a new runner, re-run local qualification, and close the four-profile browser check before requesting a fresh allocation.
4. Run the local gates with a disk-backed `TMPDIR` before treating any result as evidence.
5. Keep paid intake closed. Production cutover requires a signed `R07`.

## Reference

- [Repository map](README.md) · [Legacy archive](legacy/README.md)
- [Saugus local qualification](docs/verification/saugus-destination-layout-2026-12-05.json) · [Last hosted filing decision](docs/verification/saugus-hosted-destination-2026-12-05.json)
- [Controlled-beta procedure](docs/operations/controlled-beta.md)
