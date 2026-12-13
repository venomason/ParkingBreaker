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

**Product intent (Sprint 3):** Offer **$25 Certified** (`P2500`) and **$15 Standard** (`P1500`). Standard described as First-Class without delivery guarantee (`STANDARD_OFFER` in `case_service.py`; UI copy in `web/lib/fulfillment.ts`).

**Capture timing — current published terms**

`web/lib/legal.ts` — `PAID_CAPTURE_TERMS` (also terms page):

> We usually charge the agreed fee after the first USPS scan showing your letter is in the mail. If the card hold is close to expiring and we have no such scan, we charge the same fee only if a fresh check with our mailing provider shows that the PDF for your exact approved letter was prepared, its scheduled processing time has passed, and the letter shows no failure, deletion or cancellation.

**Sprint plan note:** Standard may use capture on Lob **submit confirmed** (no scan-based delivery guarantee). **Counsel should confirm** whether live Standard must follow scan/near-expiry rules like Certified, or a distinct capture trigger — and whether public terms must be updated **before** any Boston live traffic on `P1500`.

**Boston-only mitigation (engineering)**

- `PB_OFFER_STANDARD_MAIL` is **off by default**. Boston launches **Certified-only (`P2500`)** until counsel approves the Standard capture copy and timing.
- Flip it with `PB_OFFER_STANDARD_MAIL=1` once counsel signs off.

**Questions for counsel**

1. Approve offering **$15 Standard** on Boston at launch, or defer Certified-only?
2. If Standard is offered, approve capture trigger and required checkout/terms wording (including `FIRST_CLASS_LIMITS` string).
3. Align `CUSTOMER-CHOICE-RULES.md` / terms with any Standard-specific capture rule.

---

## 3. Boston Certified launch (verified mail path)

**Verified destination:** City of Boston, P.O. Box **55800**, Boston, MA **02205** — matches live [boston.gov appeal page](https://www.boston.gov/departments/parking-clerk/how-appeal-parking-ticket) ([receipt](../verification/boston-gov-appeal-refresh-2026-12-12.json)).

**Pricing:** Default offer includes Certified **$25** with hold + capture per `PAID_CAPTURE_TERMS`.

**Open ops evidence:** Boston **towed / impound** window — fresh `.gov` capture still required per post–Sprint 5 plan (see engineering §4).

---

## 4. Engineering notes for counsel (non-legal)

| Topic | Behavior on `main` (uncommitted allowlist work) |
| --- | --- |
| Chicago `paused` JSON | Does **not** block intake after host allowlist; `paused` ∈ `USABLE_STATUSES` for research **seed URLs** only. `appeal_mail_address.unverified` is **not** read as a runtime gate. Gating is **allowlist** + **no SYSTEM_VERIFIED** + customer-directed flow. |
| Flip Chicago | Add hosts to `PB_LAUNCH_ALLOWLIST`; optional JSON `status: active` for operator clarity — **not** required by code. |
| Boston towed | **Fixed on `main` (uncommitted):** a ticket whose own wording names a tow, boot or impound stops **before** research, hold and capture (`IntakeStop.TOWED_OR_IMPOUNDED`; `launch_cities.ticket_mentions_tow_or_impound`). Proof: `backend/tests/test_boston_launch_guards.py`. The `.gov` tow evidence refresh is still open as an ops row, but a towed ticket can no longer be quoted the ordinary mail-in window. |

---

## 5. Sign-off block (owner)

| Item | Counsel | Amir | Date |
| --- | --- | --- | --- |
| Chicago disclosure `v1` | | | |
| Chicago customer-directed refund boundary | | | |
| Standard `P1500` offered at Boston launch | | | |
| Standard capture timing + public terms | | | |
| Boston Certified-only acceptable interim | | | |
| Boston towed/impound guard acceptable risk / defer | | | |

---

**Attachments to provide counsel:** This doc, `docs/CUSTOMER-CHOICE-RULES.md`, `web/lib/legal.ts`, `address_disclosure.py`, [boston-gov-appeal-refresh-2026-12-12.json](../verification/boston-gov-appeal-refresh-2026-12-12.json).