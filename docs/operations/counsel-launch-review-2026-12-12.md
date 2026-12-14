# Counsel / owner launch review — Boston first, Chicago gated

**Audience:** Counsel and Amir (single review turn).  
**Engineering scope:** Two-city product; **recommended flip order:** Boston-only allowlist first, Chicago after customer-directed sign-off.

---

## 1. Chicago customer-directed mailing (`CUSTOMER_DIRECTED_UNVERIFIED`)

**Facts**

- Chicago’s official eHearing FAQ describes correspondence / in-person / virtual contests and **7-day** vs **21-day** windows. It does **not** publish a contest **mailing address** ([FAQ](https://parkingtickets.chicago.gov/EHearingWeb/FrequentlyAskedQuestions)).
- City registry: `backend/data/cities_2x/us-il-chicago.json` — `status: paused`, `appeal_mail_address.status: unverified` (documentation; see §2).
- Production path blocks **auto `SYSTEM_VERIFIED`** destination for Chicago agencies; customer must use the destination flow below.

**In-app disclosure (exact text, hash-bound)**

Version `v1`, SHA256 `DISCLOSURE_SHA256` in `backend/src/parkingbreaker/address_disclosure.py`:

> We could not confirm the official appeal mailing address from the agency's official sources.
>
> You can enter the mailing address yourself, and we will mail your approved appeal to that exact address. Make sure you enter the agency's contest or appeal address, not the payment address.
>
> Because we could not verify this address, we cannot confirm that it is the agency's current appeal office, that USPS can deliver to it, or that the agency will accept mail there.
>
> How refunds work for an address you supply: if your letter is undeliverable, returned, or not accepted solely because the address you entered is wrong, our normal refund for an address error does not apply. Every other mistake of ours remains our responsibility, including mailing to any address other than the exact one you approved, leaving out required contents, charging you twice, or any failure of our service. Nothing here limits your rights under applicable law.
>
> Prefer not to take that risk? You can decline right now. Your card will not be charged, the hold will be released, and your work will stay saved.

**Policy cross-reference:** `docs/CUSTOMER-CHOICE-RULES.md` states retired **new** unverified-address consent; Chicago launch relies on the **explicit** T30 disclosure + consent path above, not a bypass of fulfillment gates.

**Questions for counsel**

1. Approve disclosure `v1` for Chicago (and any other customer-directed launch city)?
2. Approve refund exclusion language for **sole** customer-address fault vs. system-verified wrong-address full refund?
3. Confirm checkout/_terms surfaces reference customer-directed rules consistently with `web/lib/legal.ts` and in-app terms?

---

## 2. Standard tier — $15 (`P1500`) / Ordinary First-Class Mail

**Authoritative product model (Amir, 2026-12-13):**

| | **Certified — $25 (`P2500`)** | **Standard — $15 (`P1500`)** |
| --- | --- | --- |
| What it is | Guaranteed path: USPS tracking + automated resend where the Certified path provides it | Deliberate **cheaper, no-guarantee** tier |
| Tracking | Available USPS tracking updates | **No** customer tracking |
| Resend / remail | Automated resend on the Certified path | **No** automated resend |
| Delivery guarantee | Tracking + resend make the guarantee **real** | **None** — best-effort First-Class only |
| How the customer learns arrival | Tracking / postal updates | Only if/when a **second agency notice** arrives (or does not) |
| Why offer it | Customers who want proof and recovery | Customers who prioritize **speed and price** and accept the risk |

Standard is **not** a “weaker Certified.” It is Ordinary First-Class: pay $15, get the appeal submitted quickly, and accept that ParkingBreaker does **not** promise delivery, tracking, or a free resend. Capture timing for charging the card (USPS scan / near-expiry hold rules in `PAID_CAPTURE_TERMS`) is a **billing** rule, not a delivery guarantee. Do **not** treat Standard as “capture on Lob submit confirmed” as a substitute for clear no-guarantee terms.

**Published terms (must stay aligned)**

- `web/lib/legal.ts` — `PAID_CAPTURE_TERMS` (when the fee is charged) + `STANDARD_MAIL_TERMS` (no tracking / no resend / no delivery guarantee).
- `web/lib/fulfillment.ts` — `FIRST_CLASS_LIMITS` (checkout / fulfillment surfaces).
- Offer UI (`Step4Offer.tsx`) must state the tradeoff at selection time.

**Owner gate (engineering unchanged)**

- `PB_OFFER_STANDARD_MAIL` remains **off by default**. Flip to `1` only after counsel/owner accept the Standard no-guarantee copy above.
- Until then, launch stays **Certified-only (`P2500`)**.

**Questions for counsel**

1. Approve offering **$15 Standard** as a deliberate no-guarantee tier (tracking, resend, and delivery all disclaimed)?
2. Approve `STANDARD_MAIL_TERMS` / `FIRST_CLASS_LIMITS` / checkout wording as sufficient disclosure?
3. Confirm privacy + terms pages state the same Standard limitations?
4. Approve enabling `PB_OFFER_STANDARD_MAIL=1` on Boston (or defer Certified-only until that sign-off)?

---

## 3. Boston Certified launch (verified mail path)

**Verified destination:** City of Boston, P.O. Box **55800**, Boston, MA **02205** — matches live [boston.gov appeal page](https://www.boston.gov/departments/parking-clerk/how-appeal-parking-ticket) ([receipt](../verification/boston-gov-appeal-refresh-2026-12-12.json)).

**Pricing:** Default offer includes Certified **$25** with hold + capture per `PAID_CAPTURE_TERMS`. Standard remains off until §2 sign-off.

**Open ops evidence:** Boston **towed / impound** window — fresh `.gov` capture still required per post–Sprint 5 plan (see engineering §4).

---

## 4. Engineering notes for counsel (non-legal)

| Topic | Behavior on `main` |
| --- | --- |
| Chicago `paused` JSON | Does **not** block intake after host allowlist; `paused` ∈ `USABLE_STATUSES` for research **seed URLs** only. `appeal_mail_address.unverified` is **not** read as a runtime gate. Gating is **allowlist** + **no SYSTEM_VERIFIED** + customer-directed flow. |
| Flip Chicago | Add hosts to `PB_LAUNCH_ALLOWLIST`; optional JSON `status: active` for operator clarity — **not** required by code. |
| Boston towed | A ticket whose own wording names a tow, boot or impound stops **before** research, hold and capture (`IntakeStop.TOWED_OR_IMPOUNDED`; `launch_cities.ticket_mentions_tow_or_impound`). Proof: `backend/tests/test_boston_launch_guards.py`. The `.gov` tow evidence refresh is still open as an ops row, but a towed ticket can no longer be quoted the ordinary mail-in window. |

---

## 5. Sign-off block (owner)

| Item | Counsel | Amir | Date |
| --- | --- | --- | --- |
| Chicago disclosure `v1` | | | |
| Chicago customer-directed refund boundary | | | |
| Standard `P1500` offered as no-guarantee tier | | | |
| Standard public terms (no tracking / resend / delivery) | | | |
| Boston Certified-only acceptable interim | | | |
| Boston towed/impound guard acceptable risk / defer | | | |

---

**Attachments to provide counsel:** This doc, `docs/CUSTOMER-CHOICE-RULES.md`, `web/lib/legal.ts`, `address_disclosure.py`, [boston-gov-appeal-refresh-2026-12-12.json](../verification/boston-gov-appeal-refresh-2026-12-12.json).
