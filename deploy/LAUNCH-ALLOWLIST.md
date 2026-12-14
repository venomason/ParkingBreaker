# Production launch city allowlist

## Current state: deliberately CLOSED

The public/live path runs with an **empty launch allowlist**. An empty allowlist
rejects **every** agency, so a public intake stops with the launch exclusion
reason before any research, card hold, capture or mailing. This is the deliberate
pre-launch closed state: the site is unusable by random visitors, and no paid
path is open.

`backend/src/parkingbreaker/config.py` reads the allowlist through
`launch_allowlist_from_settings`, and `build_services` always passes a concrete
set to the customer API. It is never `None` (which would mean nationwide intake)
and never the Boston+Chicago constant on the public path.

**Chicago is deliberately absent from every allowlist.** Its city entry is
`paused` and its appeal mailing address is `unverified`, so it is not a verified
paid launch city. See `backend/src/parkingbreaker/launch_cities.py`
(`CHICAGO_LAUNCH_NOT_VERIFIED`) and the `launch_status_note` in
`backend/data/cities_2x/us-il-chicago.json`. Do not add it to an active
allowlist, and do not enable intake for it.

**Saugus is not on this list.** Saugus is the qualification city for the hosted
filing rehearsal (`SAUGUS_QUALIFICATION_HOSTS` in
`backend/src/parkingbreaker/launch_cities.py`), not a paid launch city.

## Opening it later

Only an explicit owner decision opens the site, and it needs two explicit
settings, so an environment value alone can never widen a live path:

| Setting | Meaning |
| --- | --- |
| `PB_LAUNCH_ALLOWLIST` | Comma-separated exact official hosts that may be served. |
| `PB_LIVE_ALLOWLIST_OVERRIDE` | `1` — required in live mode before any allowlist is honored. Without it, startup is refused. |

**Boston-only open (recommended first flip):**

```text
PB_LAUNCH_ALLOWLIST=boston.gov,www.boston.gov,cityofboston.gov
```

**Boston + Chicago open** (only after owner approves Chicago **customer-directed** launch — counsel sign-off; Chicago has no verified system mailing address on the official FAQ):

```text
PB_LAUNCH_ALLOWLIST=boston.gov,www.boston.gov,cityofboston.gov,chicago.gov,parkingtickets.chicago.gov
```

Chicago hosts only: `CHICAGO_LAUNCH_HOSTS` in `backend/src/parkingbreaker/launch_cities.py` (not for use until counsel/owner opens Chicago).

## Standard tier ($15)

The Standard (Ordinary First-Class) tier is **off by default**. It is a deliberate
**no-guarantee** option: no customer tracking, no automated resend, no delivery guarantee.
Customers who want the tracked path with resend choose Certified ($25). Standard is offered
only when the owner sets `PB_OFFER_STANDARD_MAIL=1` **and** published terms match that model
(`web/lib/legal.ts` `STANDARD_MAIL_TERMS`, `FIRST_CLASS_LIMITS`, offer UI). Until then, a
launch stays **Certified-only (`P2500`)**. Card-hold capture rules are billing only — they
do not create a Standard delivery guarantee.

```text
PB_OFFER_STANDARD_MAIL=1   # only after counsel signs off on Standard no-guarantee terms
```

## Towed, booted or impounded tickets

A ticket whose own wording signals a tow, boot or impound stops **before** research, card
hold and capture. That dispute has its own hearing route and deadline, which is not the
ordinary first-level mail-in appeal. The stop is a plain no-charge stop with no payment
taken.

Hosts are exact and lowercase. A wildcard, a partial domain, a URL or an empty
entry is refused at startup, so a typo stops the process instead of silently
widening or narrowing coverage.

`PB_NATIONWIDE_INTAKE_OVERRIDE=1` restores the legacy nationwide intake for
**non-production runs only**. It is refused in live mode.

Set these on the API container's environment; the API reads them when it starts.

If your deployment path reads the allowlist only from Python wiring, pass
`launch_allowlist=LAUNCH_ALLOWLIST` when constructing the customer API service.
Nationwide paid holds must not occur accidentally because `None` was left in
place at launch.

## Cohort cap

`PB_PAID_COHORT_CAP` stays `0` or unset in live mode. The code defaults live
mode to `0`, and `PB_PAID_INTAKE_ID` requires a cohort cap of `0` or `1` with an
exact `case_<32 hex>` intake ID. Do not raise the cap to open the site; the
single paid slot is a separate owner decision.
