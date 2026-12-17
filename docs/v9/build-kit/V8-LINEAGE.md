# Which earlier decisions still apply

**Scope of this record** · 14 December 2026. This comparison uses only the policy
descriptions already present in the incoming v9 kit. No older source was inspected for that original comparison.
No earlier module, test result or deployment is accepted as evidence for v9.

| Earlier policy named in v9 | Disposition in the [register](AUDIT-RULE-REGISTER.md) |
| --- | --- |
| City-specific launches, closed list and payment-lockbox rules | Replace geographic rules with five explicit LA metro profiles. Retain the distinction between contest and payment addresses. No automatic geographic expansion. |
| Printed destination guards and model research | Adapt to printed issuer selection, a fixed mailing profile and a stop for conflicting evidence. Gemini can extract facts but cannot establish authority. |
| Business-day assumptions and latest safe send | Use LA calendar dates for the statutory windows. Apply separate internal processing and transit margins. Never advertise a last-safe-mail date. |
| Restricted scribe and evidence integrity | Preserve the customer's facts, bind the actual approved packet, require appropriate signatures and invalidate changed approvals. |
| Disabled Standard tier | Superseded. Preserve $23 and $30. Both LADOT services use Lob Certified (electronic return receipt). The value difference remains an open product decision. |
| Stop before provider cost | Apply checks as soon as the needed facts exist. Permit the one authorized OCR step for unknown photo contents. Never spend on a known refusal. |
| Authorization, acceptance, capture, release, intent and recovery | Keep the financial protections in section 5. Explicitly handle expiry before dispatch, ambiguity after dispatch and a confirmed wrongful capture. No copied payment implementation is presumed correct. |
| Return, missing confirmation and live gates | Retain one possible re-mail, investigation at 72 hours, earlier escalation for deadline risk and separate live permissions. |
| Prior interface-specific instructions | Retire them. Keep price integrity, deliberate approval and accessible interaction. The lead owns a new design. |

## Optional Composer scouting

Use only for a concrete question whose answer could materially reduce risk or work.
Confirm Cursor Composer 2.5 is actually selected first. Give the scout narrow read-only
access to relevant older modules and their tests, excluding credentials, real case files
and unrelated material. No broad ingestion, edits, dependency installation or execution.

Return a compact list of candidate paths, behavior, test coverage, dependencies,
conflicts with current rules and a reuse or rebuild recommendation. Do not return source
dumps. The lead can judge fit from that report. Get Amir's clearance before any direct
older-source inspection by the lead or another model. A candidate still needs v9 proof
and approval in the plan before adoption. No earlier UI constrains the frontend.

**Access checked 14 December 2026** · Cursor CLI authenticated successfully.
`cursor-agent models` listed `composer-2.5` and `composer-2.5-fast`. Use
`composer-2.5` for the agreed work. No inference or scouting ran during this check.

## Bounded implementation lookup · 14 December 2026

After Amir requested a look at complex prior work, Composer 2.5 inspected six
files read-only. The scope was `payment_state.py`, `payment_coordinator.py`,
`returned_mail.py`, `lob_send_confirmation_timeout.py`, `test_payment_state.py`
and `test_journey_capture_recovery.py`. No earlier application was run or edited.
The lead received a behavioral summary. No old code was copied into v9.

The v9 implementation rechecks provider amounts and timing, distinguishes an
unknown send from a confirmed failure, reconciles uncertain captures using
existing references, escalates missing confirmation and limits corrected returns
to one freshly approved replacement. The new implementation and tests live under
`v9/orders/`. See the [qualification record](../STATUS.md) for test scope and limits.

## Direct provider lookup · 15 December 2026

After Amir authorized looking at the complex integrations, the lead checked
the Stripe payment and Lob client, submission, webhook, smoke test and case
service paths and related deployment notes. The lookup informed the separation
of authorization, remote acceptance, reconciliation and capture. The older
application was neither executed nor modified. The v9 code and provider
trials are independent. The previous interface has no design authority here.
