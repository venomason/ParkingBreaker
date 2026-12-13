# Boston-only staging dry run — environment checklist

Use on the **qualification / staging** host with **test providers** unless Amir explicitly approves live keys. Paid traffic should stay **closed nationwide** except Boston hosts.

## Required (allowlist gate)

| Variable | Staging value |
| --- | --- |
| `PB_LIVE_ALLOWLIST_OVERRIDE` | `1` (required if `PB_PROVIDER_MODE=live`; omit or use `test` for sandbox) |
| `PB_LAUNCH_ALLOWLIST` | `boston.gov,www.boston.gov,cityofboston.gov` |
| `PB_PROVIDER_MODE` | `test` (recommended for dry run) |
| `PB_PAID_COHORT_CAP` | `0` (no admitted paid orders) **or** unset |

Do **not** set `PB_NATIONWIDE_INTAKE_OVERRIDE` in live mode (startup refused).

## Chicago must stay off (until counsel + owner)

Omit `chicago.gov` and `parkingtickets.chicago.gov` from `PB_LAUNCH_ALLOWLIST` for this checklist.

## Standard tier ($15 / P1500) — Boston-only option

The Standard tier is **off by default** and offered only when the owner sets:

| Variable | Value |
| --- | --- |
| `PB_OFFER_STANDARD_MAIL` | `1` to offer Standard; **omit** for a Certified-only launch |

Boston launches Certified-only (`P2500`) until counsel approves the Standard capture copy
in `web/lib/legal.ts`.

## Safety defaults (keep closed)

| Variable | Staging |
| --- | --- |
| `PB_ALLOW_LIVE` | `0` unless testing live webhook drill |
| `PB_PAID_INTAKE_ID` | unset |
| `PB_NEW_INTAKE` | default (not `paused` unless testing intake stop) |

## Frontend pricing UI

| Variable | Notes |
| --- | --- |
| `NEXT_PUBLIC_LIVE_API` | `1` at **build** time if exercising production pricing shell (Sprint 5 VF-pw note) |

## Smoke expectations (Boston allowlist only)

1. **Boston** issuer → prehold **supported** → offer with at least **Certified $25** (`P2500`).
2. **Chicago** or **Saugus** → `BUSINESS_EXCLUSION` / launch exclusion **before** card hold (with Boston-only list).
3. **Random city** (e.g. NYC) → same exclusion.
4. Empty or missing allowlist on a fresh deploy → **every** issuer excluded pre-research (closed default).

## Health

After restart: `GET /api/health` — confirm `git.head`, `mode`, and revision match the staged build.

## References

- [deploy/LAUNCH-ALLOWLIST.md](../../deploy/LAUNCH-ALLOWLIST.md)
- [docs/plans/boston-chicago-go-live.md](../plans/boston-chicago-go-live.md)