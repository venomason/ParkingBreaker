# ParkingBreaker v9 — Pass 3 record

> **Subsequent owner decision · 16 December 2026.** The operating minimum is 12 complete California business days remaining. Preserve the original 15-day decision below as history. The calculation, closure rules and dispatch limits still apply. See [current policy](ONE-MIND.md).

**Date:** 16 December 2026 · **Status:** Recommended for owner approval · **4/4 answered**

## Answers

### 3.1 — Business-day definition (≥15-day intake gate)

**California business days** in `America/Los_Angeles`: Mon–Fri, excluding CA state holidays and documented closure days that materially affect agency or mail operations.

1. Compute **statutory contest deadline** per verified issuer-specific legal rule (calendar days, weekend/holiday extensions as applicable).
2. Count **complete eligible business days remaining** from intake timestamp to that deadline.
3. **Do not** count intake day as a complete remaining business day.
4. Require **≥15** remaining business days for eligibility.
5. Unknown/conflicting rules → safe reject or hold (never optimistic).
6. Reduce 15-day minimum only via separate evidence-backed owner policy revision.

### 3.2 — Operating hours and dispatch cutoff

- **Automation:** 24/7 processing when safe.
- **Contractual business hours:** Mon–Fri **09:00–17:00** Pacific (excl. applicable business holidays).
- **Same-day cutoff:** **13:00** Pacific — orders before cutoff on a business day → **4h operating-hour target** to Lob submit.
- After cutoff / weekend / holiday → submit by **end of next business day**.
- **Contractual maximum:** no later than **17:00 Pacific on the next business day** (per published terms).
- Never conflate Lob submission with USPS delivery.
- Do not accept orders unless feasibility covers dispatch window **and** statutory deadline.

### 3.3 — Pricing manifest and ±10% delegation

- Canonical **versioned pricing manifest** (machine-readable, digest-bound to release): issuer/product, base price, verified variable cost, contribution margin, adjustment band, effective date.
- Amir signs **exact manifest digest** in release authorization record.
- Agents may adjust **±10%** from approved base without further owner approval if:
  - Contribution margin ≥ **30%** (hard floor); target **40%+**
  - Price shown before payment; no retroactive order changes
  - Logged calculation + effective time
  - No compounding to evade band
- Outside band or material product change → renewed owner authorization.

### 3.4 — `OWNER-RELEASE.json` and standing ops

Immutable owner-approved production record including: app fingerprint + git commit; pricing manifest digest; initial `active_for_sale[]`; promise/terms versions; verification + legal references; payment/mail config; pilot limits (5 orders, 2 concurrent unresolved, $100 Lob aggregate, $15/order dispatch ceiling); owner identity + verifiable approval.

**Standing automation** activates only after system verifies record + readiness gates. Agents may run routine orders, mail, capture, comms, policy refunds, in-band pricing; **not** new issuers, weaker gates, guarantee changes, over-limit spend, or new material releases.

Invalid authorization / fingerprint drift / failed safety evidence → **auto-pause**.

**This document is not authorization to launch.**

## Consistency with Pass 1–2

| Topic | Alignment |
| --- | --- |
| Intake buffer | Pass 1 ≥15 business days; Pass 3 defines CA business-day math |
| Dispatch SLA | Pass 2.8 4h / next business day; Pass 3 adds **13:00 cutoff** and **17:00 contractual max** |
| Margins / pricing | Pass 2.1–2.2 floors and agent pricing; Pass 3 manifest + digest sign-off |
| Pilot caps | Pass 2.3, 2.9, Pass 1 Q55 → embedded in `OWNER-RELEASE.json` |
| Standing ops | Pass 2.6 → gated on verified `OWNER-RELEASE.json` |
| No live mail from grill | Unchanged |

**No substantive policy contradictions identified.**