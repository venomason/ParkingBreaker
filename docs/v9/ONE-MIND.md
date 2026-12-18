# ParkingBreaker v9 — one mind index

**16 December 2026** · Single policy authority after the closed [DECISION-GRILL](DECISION-GRILL.md) (86/86).

Use this page when anything disagrees elsewhere: **the grill + this index win**. Deleted superseded plans are listed in [DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md).

## Authority stack

| Layer | Source | Notes |
| --- | --- | --- |
| Business policy | [DECISION-GRILL.md](DECISION-GRILL.md), Pass 1–3 records | Closed; do not reopen without owner |
| Engineering acceptance | [DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md) | Checklist; evidence gates remain |
| Machine profile | [build-kit/issuers.la-metro.json](build-kit/issuers.la-metro.json) | PIN `3d430c4dd479b5c8fb8e87958c152e01b3b805c2b1da166c9939030af87d7b8f` |
| Pricing manifest | [PRICING-MANIFEST.json](PRICING-MANIFEST.json) | Must match profile tiers + terms |
| Live authorization | [OWNER-RELEASE.json](OWNER-RELEASE.json) | **Unsigned template only** until Amir signs |
| Runtime | `v9/orders/policy.py` + `pb.settings` | Encodes intake gate, sale flags, SLA constants |
| Customer legal | `v9/templates/terms.html` · `policy.VERSION` **2026-12-16.1** | Hybrid fulfillment; no arrival/dismissal guarantee |
| Operational path | [LAUNCH-PATH.md](LAUNCH-PATH.md) | Current ordered steps to the supervised Santa Monica pilot; single sequencing authority |
| Operations | [LAUNCH.md](LAUNCH.md), [HANDOFF.md](HANDOFF.md), [STATUS.md](STATUS.md) | Runbook, handoff and evidence detail; reconcile narrative to grill |

## Grill outcomes the codebase must reflect

- **Intake:** ≥12 California business days before contest deadline at intake (intake day excluded). **Live only** in `assess()`; demo/test exercise the gate in unit tests under `MODE=live`.
- **Promise:** Dispatch/fulfillment + defined refunds — **not** arrival-by-deadline or dismissal until counsel evidence says otherwise.
- **Sales:** `active_for_sale[]` per issuer; global `open_findings.all` blocks live boot only.
- **LADOT:** Lob **P3000 certified** only; `sale_hold` until address evidence; matrix QA excludes `ladot:P2300`.
- **Dispatch SLA (encoded constants):** 13:00 cutoff, next-business-day 17:00 max, 4h target — wire schedules via `PB_TIMING` for non-demo.
- **Escalation:** `missing_send_confirmation_escalate_hours`: **2** in profile.
- **Paid intake:** Email required when `PB_MODE` is not `demo`.
- **Mailed piece (`V9-NO-OPERATOR-ADDRESS-ON-MAIL`, `V9-MAIL-NO-REJECTION-GROUNDS`):** the user is sending their own appeal through the service; the mail piece is the customer's submission, not ParkingBreaker's or Neural Draft's. No Neural Draft LLC or other operator/business address, name, letterhead or footer anywhere on the physical mail piece; the envelope sender and letter reply address use the per-order customer address, and no operator `PB_RETURN_ADDRESS` exists (setting it fails readiness). Build for replicability and defensibility with no procedural rejection grounds: plain black-and-white, standard font/normal margins, plain white paper appearance, no bulk-mail indicia, commercial cover/address page, color or corporate template, Lob/ParkingBreaker branding or third-party fulfillment marks. Provider-level marks (Lob address/barcode box, 2D barcode/serial, Certified carrier cover/tracking label, envelope USPS indicia) are flagged, never described as absent.

## What still requires owner or evidence (not “one mind” blockers for code)

See the [current evidence and limits](STATUS.md) and [pilot worksheet](PILOT-ACCEPTANCE.md). The signed service map must exactly match the enabled issuer list and the selected tiers. Both are empty in this build. Paid release requires a signed revision and owner record, California counsel review, approved data handling, verified rates and timing, controlled physical trials, business bank confirmation and an operational Resend and escalation rehearsal. Beverly Hills, Pasadena and LADOT remain closed individually. Only Santa Monica and LASD have repeatable review-office checks.

## Quick verify (developers)

```bash
cd v9 && export DJANGO_SETTINGS_MODULE=pb.settings PB_MODE=demo
.venv/bin/python manage.py test orders qa --noinput
```

The 16 December build passed 162 tests. Use `./ops/verify` to bind print, database, queue and application evidence to the current build.