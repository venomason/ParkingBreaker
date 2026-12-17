# ParkingBreaker v9 — Engineering acceptance (post-grill)

**Grill closed:** 16 December 2026 · **Policy decisions:** 86/86 ([DECISION-GRILL.md](DECISION-GRILL.md))  
**Live business authorization:** **Not granted** until Amir approves an actual `OWNER-RELEASE.json`.

This plan implements grill outcomes; it does **not** reopen settled policy questions.

### Removed superseded documents (16 Dec 2026)

Deleted to avoid contradicting the grill: `STAGE-PREP.md`, `RESEARCH-AND-TRACKING.md`, `TWO-INSTANCE-PLAN.md`, `X-SEARCH-PROMPT.md`, `v9/.private/pre-route/composer-plan.txt`, `included-plan.txt`, `plan-output.txt`, `.cursor/plans/v9-certified.plan.md`, and `~/.cursor/plans/v9_launch_readiness_bd006d4f.plan.md`.

## 1. Policy encoding (`v9/orders/policy.py` + profile)

- [x] `INTAKE_MIN_BUSINESS_DAYS = 12` with CA business-day calendar (`orders/business_calendar.py`); enforced in live `assess()`
- [x] Per-profile initial citation and first-notice rules, conflicting dates held, conservative refusal without extensions
- [ ] Confirm deadline and mailing interpretation for each paid issuer with counsel
- [x] Dispatch SLA constants (13:00 cutoff, 17:00 next-business-day max, 4h target window) in `policy.py`
- [x] `V9-POLICY-FLOOR` — profile `policy_floor`; `live_guard()` global findings only
- [x] Refund triggers (service failure); no dismissal guarantee — terms + manifest
- [x] `active_for_sale[]` in profile; global vs issuer findings split (Pass 1 Q21)
- [x] LADOT single-tier / hold until address evidence (Pass 1 Q24–Q27, Q30); QA matrix drops `ladot:P2300`
- [x] 2h missing-acceptance escalation — profile `missing_send_confirmation_escalate_hours`: 2
- [x] Pilot limits: concurrency 2, $100 Lob aggregate, $15/order dispatch ceiling

## 2. Artifacts

- [x] `docs/v9/PRICING-MANIFEST.json` (schema + sample; digest at signing)
- [x] `docs/v9/OWNER-RELEASE.json` template (unsigned; immutable after sign-off)
- [x] Terms/home/checkout aligned with hybrid promise (no arrival guarantee) — `policy.VERSION` 2026-12-16.1
- [x] [ONE-MIND.md](ONE-MIND.md) index; HANDOFF profile PIN updated — partial body reconcile for LAUNCH/STATUS/IMPLEMENTATION-PLAN

## 3. Evidence gates (not policy)

- [x] [Private review brief](COUNSEL-REVIEW.md) and controlled print sheet prepared
- [ ] Dated California counsel memo (Pass 2.5)
- [x] Live public-source checks for Santa Monica and LASD
- [ ] Beverly Hills procedure, Pasadena form rule and LADOT box conflict before enabling the respective route
- [x] Durable `submitted_office` from Lob
- [ ] Physical harmless trials; `PB_TIMING` production values
- [ ] DATA / Gemini clearance; email required for paid
- [x] Synthetic signed events, retry, email support restrictions, status receipts and escalation
- [x] Synthetic Resend test messages accepted within included quota
- [ ] Resend production configuration, delivery and bounce evidence, inbound support and escalation rehearsal
- [x] `./ops/verify` + browser matrix on release candidate fingerprint
- [x] Git init + clean Ruff/format (Pass 1 Q65, Q67)

## 4. Tests

- [x] 12-business-day gate border cases (11, 12, 13) — `test_intake_business_day_gate` under `MODE=live`
- [x] Dispatch SLA feasibility + cutoff
- [x] Pricing band ±10% with 30% floor enforcement
- [x] Release guard reads `OWNER-RELEASE` digest + auto-pause on drift

## 5. Owner-only exit

Amir signs **`OWNER-RELEASE.json`** for a specific fingerprint → standing ops enabled in that environment. Until then: no live paid intake or customer mail.

See [current qualification](STATUS.md) for the candidate and limitations. Git is initialized without a signed commit.
