# Bugbot review rules — ParkingBreaker

## Scope (intent)

Bugbot should review **pull requests into `main` only**. PRs whose base is a feature branch are out of scope for this product; keep dashboard base-branch filter on **`main`**.

## Goal

Find **real defects** with high confidence. Prefer fewer, actionable comments over thoroughness.

## Always report

- Correctness bugs, broken edge cases, race conditions, wrong control flow
- Security: authz/authn gaps, injection, secret leakage, unsafe deserialization, SSRF, CSRF gaps
- Dead or unreachable code that can mask bugs or leave insecure paths
- API/contract mismatches between `backend/` (Python) and `web/` (TypeScript)
- Money, OCR, mailing, webhook, and permission regressions (fail-closed launch invariants)
- Dependency / vulnerability findings that affect runtime in `backend/` or `web/`

## Never report (suppress)

- Style, formatting, naming nits, import order, “prefer const”, comment tone
- Refactors or “could be cleaner” without a concrete bug
- Test-coverage nagging unless a change clearly breaks an invariant
- Documentation-only suggestions
- Speculative improvements and optional micro-optimizations

## Confidence

If unsure it is a real bug, security issue, or dead code, **do not comment**.  
One finding per distinct issue; no stacked nits on the same lines.

## Autofix / vulnerability remediation (dashboard)

- Scan **Python backend** (`backend/`, `pyproject.toml` / uv lock) and **TypeScript frontend** (`web/`, `package-lock.json`).
- Open remediation PRs as **draft** only.
- **Do not** auto-merge.
