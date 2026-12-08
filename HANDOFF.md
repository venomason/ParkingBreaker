# ParkingBreaker launch handoff

**Public preview only. Paid intake is closed. Zero of the seven first-order gates are met. National paid coverage is 0% of Census cities.**

**Operator sequence:** [docs/plans/launch-to-national-readiness.md](docs/plans/launch-to-national-readiness.md)

[Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Seven gates](docs/ROADMAP.md#definition-of-done-for-the-first-paid-order) · [Filing pin](docs/plans/gate-01-filing.md) · [Jurisdiction harness](docs/plans/jurisdiction-test-harness.md)

## Meaning of launch ready

National **fail-closed** (verified offer **or** a specific official stop). First **paid** slot is still one eligible Saugus order. Pipeline misfires on a known city are defects; official no-mail routes are exclusions.

**72-hour Lob hold-and-escalate.** If Lob has not confirmed the approved letter as **sent** within 72 hours: timeout email and hold. **No automatic re-mail, refund, or cancel** on a missing confirmation. Refunds only for rare lawful/just **anomalies** after a valid capture — never because the ticket was too late or the jurisdiction cannot be served (in-person / online-only); those cases stop **before** a hold so they are never charged. Ideal is **zero refunds**. `automatic_remail_allowed: false` matches this. [Task 12e](docs/plans/launch-to-national-readiness.md#12e--72-hour-hold-and-escalate-lob-send-confirmation).

## Where you are

| | |
| --- | --- |
| **Next step** | Unified plan **Step 0–4** (clean tree, pin `f50129c`, doctor, **offline fake bench + harness**) then **Step 6** hosted Filing |
| **Pin** | `f50129c7647237180075c07a91af25f6c75a058a` |
| Local qual | **`f50129c` passed** [receipt](docs/verification/launch-local-qualification-f50129c-2026-12-08.json) |
| Hosted Filing | Open: C1 owner offer, C2 non-owner stop, $0. Spend approved ≤ $5 |
| Model spend | Cents per case; caps **$1 smoke / $5 live keyed** — not $25 |
| `main` | `034e447` on origin; coverage-loop files may be uncommitted (Step 0 BLOCKED until clean) |

## Workstation

Disk-backed `TMPDIR` (e.g. `/var/tmp/pb-qual-tmp`). After each step: `STEP n PASS|FAIL|BLOCKED | HEAD sha | numbers | paths`.

## Reference

- [Controlled-beta](docs/operations/controlled-beta.md#december-5-shipping-rehearsal) · [Last hosted filing](docs/verification/saugus-hosted-destination-2026-12-05.json)
