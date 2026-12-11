# Dead-End UX & Copy Matrix (code-derived)

**Purpose:** Review-only reference for copy and failure-path iteration. No product behavior is defined here beyond what already exists in code.

| Field | Value |
| --- | --- |
| Repository snapshot | `8a467a49c686c70e74220efbda2b4589ff8002c2` |
| Generated | 2026-12-11 (America/Los_Angeles) |
| Status | Draft for multi-model review → ParkingBreaker Launch Lead |

## OCR → manual entry (actual architecture, not a redesign)

1. Customer uploads photos; when ticket reading is required, **POST ticket-reading (EXTRACT)** runs via `TicketIntakeCoordinator.request_reading` in [`backend/src/parkingbreaker/ticket_intake_service.py`](../../backend/src/parkingbreaker/ticket_intake_service.py).
2. `RoutedTicketReader.extract` in [`backend/src/parkingbreaker/ticket_ocr.py`](../../backend/src/parkingbreaker/ticket_ocr.py) runs a **primary** vision/OCR pass first (`OcrPolicy`: default `manual_below=0.80`, `escalate_below=0.90` in [`ticket_ocr.py`](../../backend/src/parkingbreaker/ticket_ocr.py) lines 27–29, wired in [`config.py`](../../backend/src/parkingbreaker/config.py)).
3. If any field is **borderline** (`manual_below ≤ confidence < escalate_below`), the router may run **one** secondary (Gemini) pass; disagreement or persistent low confidence demotes the field to `ReadingState.UNREADABLE` (lines 242–322).
4. UI Step 1C [`web/components/TicketFactReview.tsx`](../../web/components/TicketFactReview.tsx) shows suggestions only for fields with `shown` literals (`factDraftFromReading` in [`web/lib/intake.ts`](../../web/lib/intake.ts)); customer completes unreadable/missing fields, then **Save facts and compare** or **Use my supplied facts without an AI comparison** (`customer_supplied` in `ticket_intake_service.request_review`).

There is **no** separate “skip OCR and open manual mode” path before EXTRACT completes (except legacy Step 1 without ticket reading).

## Column legend

- **State & Code Anchor:** API `detail`, `reason_key`, or `stop_message` key stem.
- **User-Facing Copy:** Shipped string when present; *(proposed)* only noted in Gaps.
- **Charge Status:** Card hold/capture posture from code; OCR uses **intake-reading AI ledger**, not the customer card.

---

## 1. Photo & OCR / ticket-reading

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `photo_type_not_supported` · `web/app/page.tsx` `plainError` ~83 | Client `checkPhotoUpload` or server `blob_store.validate_photo`: not JPEG/PNG | That file was not uploaded. This beta accepts JPEG or PNG only… | Export or photograph the paper ticket as JPEG/PNG and upload again. | No OCR run on rejected file; **no card** (`authorize` not reached). |
| `photo_size_invalid` · `plainError` ~84; `blob_store.py` ~35–44 | Empty or &gt;10 MB after strip | Choose a non-empty JPEG or PNG up to 10 MB… | Compress or re-export without hiding printed details; re-upload. | Same as above. |
| `photo_not_readable` · `plainError` ~82; `fileToBase64` / PIL decode fail | File unreadable at client or server | That file could not be read and was not saved… | Take a new clear photo of the paper original. | Same. |
| `ticket_photo_required` · `ticket_intake_service._attachments`; `plainError` ~122 | EXTRACT requested with no front photo ref | Add a front photo of your ticket before reading it. | Upload front photo in Step 1A. | No card. |
| `ticket_photo_not_found` · `_attachments`; `plainError` ~123 | Stored blob missing for ref | Your saved ticket photo is unavailable. Add it again. | Re-upload front photo. | No card. |
| `ticket_photo_not_supported` · `_media_type`; `plainError` ~125 | Bytes not identifiable as JPEG/PNG | That file is not a readable JPEG or PNG photo. | Replace with valid photo file. | No card. |
| `ticket_photo_reading_limit` · `UnboundableRequestError` on extract; `plainError` ~124 | Image exceeds token/budget ceiling for automatic read | These photos exceed the automatic reading limit. **Enter the ticket facts yourself below.** | **Manual handoff:** complete Step 1C fact fields; save/compare/confirm. | Provider attempt may bill **AI ledger** (`DEFAULT_EXTRACTION_CEILING_CENTS`); **no Stripe hold**. Copy does not mention card. |
| `ticket_reading_provider_unavailable` · `ticket_intake_service.request_reading` except path ~686; `plainError` ~136 | Provider/network failure after claim finished `REFUSED`/`UNKNOWN` | The reading service is unavailable right now… | Retry **Read my ticket photos** or enter facts manually if EXTRACT already completed with unreadable fields. | No successful hold; AI claim may be partial. **No card.** |
| `ticket_reading_budget_exhausted` · `LlmBudgetExceeded` on extract; `plainError` ~138 | Intake-reading budget cap | The reading limit for this appeal is reached… continue with the saved facts. | Use saved facts / manual entry; do not expect new auto-read. | **No new** extract attempted; **no card.** |
| `ticket_reading_disabled` · `case_service._ticket_intake`; `plainError` ~120 | Ticket intake coordinator absent | Ticket reading is not available for this appeal. | Legacy five-field Step 1 (`visionMode === "legacy"`). | No card. |
| **Whole reading `refused`** · `parse_reading` None / `reading.refused` · UI `page.tsx` read path ~905–907; `Step1Ticket.tsx` reading state | Model JSON invalid / refused | Reading could not be completed from your photos (UI state text). | **Manual handoff:** `literalFromSnapshot` all-null → full Step 1C entry; **Save facts and compare** or customer-supplied. | EXTRACT may consume AI ledger; **no card.** |
| **Per-field `unreadable`** · `ticket_ocr.py` demotion ~306–322; vision prompt `ticket_vision.py` | Confidence &lt; `manual_below`, disagreement after escalation, or model marks obscured | Field list shows “Unreadable”; date hint in `TicketFactReview.tsx` ~58 | Type the fact manually; optional clearer photo + **Read my ticket photos** again (invalidates confirmation). | After completed EXTRACT: manual entry only; **no card** before checkout gates. |
| **Borderline escalation** · `borderline` set ~242–248; UI `escalation === "completed"` banner | `0.80 ≤ conf &lt; 0.90` triggers secondary pass | Banner: secondary reading completed (`TicketFactReview.tsx` ~167–170) | Review remaining unreadable fields manually. | Extra AI ledger spend possible; **no card.** |
| **All-null successful EXTRACT** · `literalFromReading` empty; auto `customer_supplied` when `not review_fields` · `ticket_intake_service.py` ~856 | No `shown` string literals to compare | Inline: reading did not provide enough visible text (`page.tsx` ~903–904) | **Manual:** complete all facts → **Use my supplied facts without an AI comparison**. | **No card.** |
| `ticket_reading_required` · `_require_completed_reading`; `plainError` ~118 | Submit/review without EXTRACT for current photo hash | Read your current ticket photos before saving or confirming the facts. | Run EXTRACT on current photos. | Submit blocked; **no card.** |
| `ticket_reading_not_completed` · pending EXTRACT claim; `plainError` ~119 | EXTRACT claim `PENDING` | The reading… has not finished. Check its saved status before continuing. | Wait or poll **Check reading status**. | **No card.** |
| `ticket_facts_required` · `request_review` binding; `plainError` ~126 | Review without saved binding | Confirm your ticket facts before comparing or continuing. | Save facts in Step 1C first. | **No card.** |
| `ticket_review_provider_unavailable` · review except; `plainError` ~137 | REVIEW provider failure | The comparison service is unavailable… | Use **Use my supplied facts without an AI comparison**. | **No card.** |
| `ticket_review_budget_exhausted` · `plainError` ~139 | REVIEW budget cap | The comparison limit… reached. | Customer-supplied review path. | **No card.** |
| `ticket_review_not_found` / `ticket_review_not_completed` · `plainError` ~133–134 | Missing or incomplete REVIEW claim | No saved comparison / comparison did not finish. | Save facts and compare again. | **No card.** |
| `ticket_review_binding_mismatch` · `plainError` ~135 | Facts/photos changed vs review | Saved comparison no longer matches… | Compare and confirm again. | **No card.** |
| `ticket_confirmation_required` · `confirm`; backend raises | Submit without current confirmation | Confirm your ticket facts before submitting. | Complete Step 1D checkbox + confirm. | **No card.** *(UI string exists; not in `plainError` map — see Gaps.)* |
| `ticket_confirmation_stale` · `plainError` ~129 | Photos/facts changed after confirm | Your ticket facts or photos changed. Compare and confirm them again… | Re-run compare + confirm. | **No card.** |
| `discrepancy_resolution_required` / `_invalid` / `_unexpected` · `plainError` ~142–144 | Model comparison unresolved | Choose your resolution for every difference… | Fix per-field discrepancy selects in Step 1D. | **No card.** |
| `workspace_changed_reload_required` · revision mismatch; `plainError` ~140 | Concurrent tab edit | This appeal was changed in another tab. Reload… | Reload page. | **No card.** |
| `intake_already_submitted` · `_reserve`; `plainError` ~145 | Case already submitted | This appeal was already submitted… | Use saved URL for status only. | **No card.** |
| `request_id_reused_for_another_claim` · `plainError` ~141 | Photos changed mid-request | Your ticket photos changed since that request. Start a new reading… | New EXTRACT for current photos. | **No card.** |

---

## 2. Intake policy stops (pre-hold, before card authorization)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `stop.*.too_old` · `intake_customer_stop` → `intake_stop_view` · `service_policy.intake_customer_stop` / `is_ticket_age_serviceable` | Issue date beyond 10-day default or beyond `latest_safe_send_date` when city rules seeded | ParkingBreaker accepts tickets up to 10 days old… (`stop_reasons.py` ~200–203) | Check agency official instructions (`_OFFICIAL_NEXT`). | `Stop` default `no_charge: true`; no `case_token`; **No card hold was placed** implicit via `_REASSURANCE`. |
| `stop.business_exclusion.rental_paid` · `IntakeStop.RENTAL_PAID` | `rental_company_paid is True` | Rental company already paid… (`stop_reasons.py` ~205–208) | Contact rental company. | **Nothing was charged. Your work is saved.** |
| `stop.not_yet_verified.*.rental_payment_unknown` · `IntakeStop.RENTAL_PAYMENT_UNKNOWN` | Rental payment not answered | We need to confirm whether the rental company has already paid… | Contact rental company, return with answer. | Same reassurance. |
| `printed_instruction_review_required` · `_pre_hold_view` ~1444–1454; submit `ServiceConflict` ~1245–1246; `plainError` ~87 | Ticket reading required and `printed_instructions` missing | Check the filing instructions on your current ticket and notice photos… / legacy saved-appeal message with **No card hold was placed.** | Add notice photos / instruction check; or start new appeal with full photos. | **No card hold was placed.** |
| `customer_statement_not_printable` · `_intake_printability_error` ~727–730; `plainError` ~85 | Non-printable statement / page break | Check the statement for characters the letter cannot print… | Edit statement; save again. | Pre-hold `Stop` message suffix **No card hold was placed.** (~1462) |
| `customer_contact_not_printable` · ~738–741; `plainError` ~86 | Non-printable contact fields | Check your name, email and mailing address… or file directly with the issuer. | Fix contact fields. | Same. |
| `ticket_identifiers_not_printable` · ~745–748; `plainError` ~88 | Non-printable citation/plate | Check the citation and plate… follow the issuer’s filing instructions. | Fix identifiers. | Same. |
| `printed_deadline_passed` · `_pre_hold_view` ~1464–1474 | `ticket.printed_deadline < today` | The deadline printed on this ticket has passed… Check with the issuer about your review options. | Contact issuer; check official options (in-person/online if any). | **No card hold was placed.** |
| `paid_cohort_full` · `_pre_hold_view` ~1476–1498; `intake_store.begin_authorization_attempt` ~856–860 | Paid cap full or slot reserved for another intake | Paid checkout is currently reserved… **or** The paid beta is full. Your work is saved. Check your ticket for the issuer's filing instructions and deadline. | Follow issuer instructions offline; retry later if cap opens. | `no_charge: true`; `ServiceConflict` on authorize; **no hold**. |
| `appeal_office_needs_verification` · `_intake_route_available` false ~1500–1508 | Route monitor / office path not verified | We need to confirm where this office receives mailed appeals… contact the issuer directly… | Contact issuer; link `official_url` when agency domain known (~1512–1514). | **No card hold** (pre-hold stop). |

### Prehold policy (`intake_support_check` → `prehold_view`)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `stop.business_exclusion.business_exclusion` + policy · `service_policy.py` ~349–354 | `IssuerKind.PRIVATE` | This request is outside our current service scope. Service policy: Private parking notices are excluded by product scope. (`stop_reasons` + `prehold_view` ~669–675) | Check agency's official instructions (`_OFFICIAL_NEXT`). | Pre-hold; **Nothing was charged…** |
| Same + `LAUNCH_EXCLUSION_DETAIL` · ~369–373 | Operator `launch_allowlist` set and agency not on list | …Service policy: ParkingBreaker is not yet available for this issuer. We will let you know when it is. | Wait for product availability; use issuer channels. | Same. *(Not default nationwide gate — `launch_allowlist=None` default ~337–338.)* |
| Same + control `entry.detail` · ~361–367 | `service_control_entry` match | BUSINESS_EXCLUSION + recorded control detail | Per control detail; official next step line. | Same. |
| `stop.not_yet_verified.*.s4` · notice future ~340–345 | `notice_date > today` | We couldn't confirm the applicable deadline… (`stop_message` NOT_YET_VERIFIED S4) | Correct notice date in intake. | Same. |
| `stop.not_yet_verified.*.s4` · printed deadline in policy ~377–383 | `printed_deadline < today` at prehold | Same S4 family via `stop_message` | Verify stage/deadline with issuer. | Same. |
| `stop.not_yet_verified.*.s6` · `unrecorded_basis_stop` / AZ-NV held · ~375–376, `held_state_before_resolution` | No recorded state basis | Service basis is not yet recorded. / S6 unverified template | Cannot proceed via mail service; check issuer. | Same. |
| `stop.not_yet_verified.*` + issuer unresolved · ~355–359 | `agency is None` | Issuer assessment / S2 default `stop_message` | Retry after fixing issuer hint or wait for verification. | Same. |

---

## 3. Filing / deadline dead-ends (before payment)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| **`filing_evidence_unverified`** · `customer_checkout.pre_hold` ~465–506 when `_filing_verified_for_reservation` false · guards `_prehold_question` / `_filing_verified_for_reservation` ~243–301 require `deadline_feasible(production_date, CERTIFIED)` | Mailing address, deadline, notice conflicts, open questions, **`deadline_feasible` false** (latest safe send passed — **too late to mail in time**), or incomplete research | Default: *We could not verify on-time filing at the correct office. Check your ticket for the issuer's filing instructions.* Variants: conflicting deadlines (~478–481), notice date gaps (~482–496), payment unknowns via `_unverified_payment_message` (~497–498). | Check ticket/issuer; update details if `NEEDS_CUSTOMER` questions open; if issuer offers **online/in-person** appeal, use those channels (no in-app deep link unless `official_url` set). | Comments ~258–262: authorization closed until mailing address, verified deadline, **deadline_feasible** pass. **No card hold was placed** on payment-question variants (~124). |
| `appeal_already_filed` · `pre_hold` ~418–439 · `PriorAppeal.FILED` + Saugus first appeal | Customer said appeal already filed | You said you already submitted an appeal. Saugus considers the first appeal it receives. Contact the town to check your filing. | Contact town; open `official_url=SAUGUS_FILING_FAQ` when present. | **No card hold was placed.** |
| `prior_filing_uncertain` · `PriorAppeal.UNSURE` | Unsure if appeal filed | You are unsure whether an appeal was submitted… Contact the town… | Same. | **No card hold was placed.** |
| `printed_instructions_unreadable` · ~441–455 · `printed_instruction_check == "UNREADABLE"` | Cannot read printed instructions on ticket | We could not read the filing instructions. Start a new appeal with a clearer photo, or ask the issuer for a copy. | New appeal + clearer photo **or** ask issuer. | **No card hold was placed.** |
| `printed_instructions_unverified` · ~456–460 | Instructions not verified for stage | We could not verify every printed filing instruction… Check the wording… or ask the issuer which directions apply. | Fix wording / ask issuer. | **No card hold was placed.** |
| `stop.process_incompatible.process_incompatible.{s1-s7}` · `_incompatible_filing_stop` · `resolution_event` → `Stopped(PROCESS_INCOMPATIBLE)` e.g. mail-in not accepted, online-only, permission letter | Research proves mailed letter cannot meet official requirement | Template: *The agency requires…* + **verbatim** `official_quote` (`stop_reasons.py` ~175–178) | Read official quote; use method agency requires; **Open the issuer's official site** when `official_url` on stop (`Step8Stop.tsx` ~73–77). | `customer_checkout` ~412–413: **never Offer or card hold** for PROCESS_INCOMPATIBLE. **Nothing was charged…** |
| `filing_evidence_unverified` · `intake_store.begin_authorization_attempt` ~861–862 | Authorize while `filing_verified=False` | Same family as pre-hold (often already shown as `Stop`); 409 detail without dedicated `plainError` string | Complete filing verification / answer questions. | **No new hold** (`filing_evidence_unverified` conflict). |

### `stop_message` research templates (Step 8 / latched stops)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `stop.not_yet_verified.not_yet_verified.s1` … `s7` · `stop_reasons._UNVERIFIED` ~26–34 | `NOT_YET_VERIFIED` + `HardStop` S1–S7 | We couldn't confirm {route / address / procedural reqs / deadline&timing / mailing reqs / service reqs / official info} yet. | You can review your saved details and try again. | Default suffix: **Nothing was charged. Your work is saved.** |
| `stop.process_incompatible.process_incompatible.s1` … `s7` · `_PROCESS` ~36–46 | PROCESS_INCOMPATIBLE + S1–S7 without separate quote path | Agency requires submission method/channel/condition mailing cannot provide (S1–S7 templates). | You can check the agency's official instructions for other ways to proceed. | Same reassurance unless captured (below). |
| `stop.*.*.{veto_code}` · `_VETO` map ~49–85 | `NOT_YET_VERIFIED` + `VetoCode` on issuer assessment | Base S-tier message + *We couldn't confirm {veto phrase} yet.* | Retry after fixing facts/photos; official site if URL present. | **Nothing was charged…** (pre-hold). |
| `stop.business_exclusion.business_exclusion` · `StopReason.BUSINESS_EXCLUSION` ~91–94 | Recorded policy exclusion | This request is outside our current service scope. + `Service policy: {policy_reason}` | Official instructions line. | Same. |

---

## 4. Coverage / “unsupported city” (no dedicated city string)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| **No `unsupported_city` code** · nationwide default `launch_allowlist=None` · [`service_policy.py`](../../backend/src/parkingbreaker/service_policy.py) ~337–338 | Customer stops use issuer research outcomes, not a city denylist | *(No product string named “unsupported city”.)* | Treat as rows in §2–3 (BUSINESS_EXCLUSION / NOT_YET_VERIFIED / PROCESS_INCOMPATIBLE). | Pre-hold stops: **no charge**. |
| `unserviceable_jurisdictions.json` seed · [`unserviceable.py`](../../backend/src/parkingbreaker/unserviceable.py) ~104–105 | Seeds candidate URLs only | Not a runtime customer stop by itself | N/A | N/A |
| `intentional_unserviceable` · [`bench/engineering_disposition.py`](../../backend/src/parkingbreaker/bench/engineering_disposition.py) | Bench harness taxonomy | **Not customer-facing** | N/A | N/A |

---

## 5. Payment / authorization errors

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `card_not_authorized` · Stripe not `requires_capture`; `plainError` ~91 | Decline or failed authorization | The card wasn't authorized. **Nothing was charged.** Try another card. | Use different card. | Attempt `declined`; **no case_token** link. |
| `authorization_outcome_unresolved` · pending/uncertain prior attempt · `intake_store` ~840–841; `plainError` ~89 | Ambiguous prior hold | We couldn't confirm this card hold yet… | Wait / use recovery flow before new card. | **No new hold** until resolved. |
| `authorization_decline_limit` · decline count in 24h · `plainError` ~92 | Too many declines | Card attempts are temporarily paused… **No new hold was placed.** If deadline sooner, follow agency's official appeal instructions. | Wait 24h or file with agency directly. | Verified in copy. |
| `authorization_terms_changed` · terms mismatch · `plainError` ~90 | Terms version bump | Refresh… **This request placed no new card hold.** | Refresh and re-read terms. | **No new hold.** |
| `paid_orders_paused` · `begin_authorization_attempt` ~854–855; `plainError` ~117 | Runtime phase not `PAID` | Server refused a new paid authorization… **No new card was charged**… | Use free-beta path or wait. | **No new charge.** |
| `paid_cohort_full` | See §2 | (Server `Stop.message`, not `plainError`) | See §2 | **No hold.** |
| `filing_evidence_unverified` on authorize | See §3 | Generic fallback if stop not rendered | Complete filing verification | **No hold.** |
| `choose_tier_first` · `plainError` ~93 | Tier not selected | Choose how your letter should be mailed first. | Select mail tier. | No auth attempted. |
| `card_form_unavailable` · `plainError` ~94 | Stripe Elements unavailable | Secure card form unavailable. **No authorization was requested.** | Retry later. | **No authorization requested.** |
| `beta_no_payment_required` · beta entitlement path | Free beta acceptance | N/A (not an error) | Continue without card. | `payment_state` `NO_CHARGE`. |

### Post-hold payment states (not always dead-ends)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `payment_state` `AUTHORIZED` · `fulfillment.ts` `paymentCopy` | Hold active pre-capture | Card hold authorized… | Complete packet approval / mailing. | Hold exists; not a zero-charge dead-end. |
| `AUTHORIZATION_EXPIRED` · `stop_reasons` ~105–107; dispatch | Hold expired before mail | Your payment hold expired before mailing. | Retry authorization if case allows (`_RETRY`). | **RELEASE_HOLD** effect; **Nothing was charged** if never captured. |
| Captured stop variants · `stop_message` ~216–232 | Stop after `PaymentState.CAPTURED` / `REFUNDED` | Your card was charged. Refund pending / issued / contact support… | Support email or await refund UI. | **Not zero-charge** — explicit charged copy. |

---

## 6. Post-hold / mailing fail-closed (Step 8 live stop)

| State & Code Anchor | Trigger Condition | User-Facing Copy (Plain English) | Exact Next Best Step | Charge Status (Verified Zero-Charge) |
| --- | --- | --- | --- | --- |
| `stop.process_incompatible.not_feasible` · `NOT_FEASIBLE` · `_resolve` deadline ~2721–2724; `TimingRefused` / `LOCAL_TIMING_REFUSED` | `deadline_feasible` false at mail time | This saved attempt stopped because the mailing timing could not be met. | Check agency instructions (`_OFFICIAL_NEXT`); update details / restart if allowed. | Post-auth: `no_charge` unless **CAPTURED** (refund messaging). |
| `stop.transaction_failure.destination_not_confirmed` · `ADDRESS_MAILING_GATE_REFUSED` · `address_policy.mailing_gate` → `DestinationRefused` | Mailing address failed gate (non-system-verified) | We stopped before mailing because the mailing address could not be confirmed for this letter. | Fix address or verify with agency; **destination_verification_required** on API (~103). | Hold typically released on terminal stop. |
| `stop.transaction_failure.letter_not_submittable` | Local packet integrity / confirmation guard | We stopped before mailing because this letter could not be prepared for mailing. | Fix packet issues (`packet_not_ready`, etc.). | Same. |
| `stop.transaction_failure.authorization_expired` | See §5 | See §5 | See §5 | Hold released if not captured. |
| `stop.transaction_failure.window_expired` | Session window ended | This session ended before mailing was submitted. | Restart / contact support if needed. | **Nothing was charged** if not captured. |
| `stop.transaction_failure.lob_rejected` | Lob submit rejected | The mailing provider did not accept this letter… | Retry after fixing address/content. | May have captured per policy — check `payment_state`. |
| `stop.transaction_failure.not_sent` | Confirmed not sent | We confirmed that this letter was not sent. | Retry mailing path if available. | Usually **no capture** for not sent. |
| `stop.transaction_failure.address_undeliverable` | Undeliverable address | The mailing address could not be verified for delivery. | Check address against agency instructions. | Varies. |
| `deadline_not_feasible` · API `ServiceConflict`; `plainError` ~102 | Mailing attempted when timing fails | The verified deadline cannot be met by this mailing… | Check saved status; pursue non-mail channels with issuer. | Blocks mail; not necessarily Step 8 stop. |
| `destination_verification_required` · `plainError` ~103 | Destination not system-verified | Mailing is paused until the agency's appeal address is verified… | Wait for verification / fix address. | **No new mailing**; hold may still exist until stop. |

**Step 8 chrome:** `Step8Stop.tsx` ~62–65 — eyebrow **Safe stop · No charge** when `liveStop.noCharge`; headline *We need to stop here. Nothing was charged.* Message body is server `Stop.message`.

---

## 7. Packet / approval blockers (fail-closed before mail; usually post-hold)

These are `ServiceConflict` / `plainError` gates on the approval path (`web/app/page.tsx` ~95–110). They preserve work and block mailing until resolved.

| State & Code Anchor | Trigger Condition | User-Facing Copy (summary) | Exact Next Best Step | Charge Status |
| --- | --- | --- | --- | --- |
| `packet_preview_mismatch` | Preview stale vs packet | Preview and inspect current packet | Re-preview after fixes | Hold may exist; **no new capture** until mail succeeds |
| `letter_does_not_fit` | &gt;2 printable pages | Shorten letter / remove blank lines | Edit and adopt text | Same |
| `packet_not_ready` | Missing required item | Check saved details and signature | Complete packet | Same |
| `research_not_ready` | Agency check incomplete | Review agency requirements and deadline | Complete research step | Same |
| `required_form_not_ready` / `required_copies_not_ready` | Missing form/copy | Complete required sections | Same | Same |
| `declaration_unaffirmed` | Declarations unchecked | Confirm every required declaration | Affirm in preview | Same |
| `approval_refused` | Packet fails verified requirements | Packet does not meet verified mailing requirements | Fix details | Same |
| `citation_photo_required` / `citation_back_photo_required` / `evidence_photo_required` | Missing photos | Add photos before preview | Upload | Same |
| `adopt_current_text_first` | Letter changed | Review and adopt current exact text | Adopt wording | Same |

---

## Gaps & Review Notes

1. **Backend codes without `plainError` entries** (`web/app/page.tsx` ~77–147): `ticket_reading_provenance_mismatch`, `ticket_accuracy_confirmation_required`, `ticket_form_invalid`, `ticket_confirmation_required` (partial: string exists in UI flow but falls through generic on some API errors). Reviewers should add mapped copy or document intentional generic fallback.

2. **`filing_evidence_unverified` bundles “too late to mail”** with other verification failures (`customer_checkout.py` ~465–506; `deadline_feasible` in ~287–301). There is **no distinct customer-facing key** for “deadline too tight to generate and charge for mailed appeal.” Copy reviewers may want a dedicated S4 message while keeping one guard.

3. **No “unsupported city” string** — coverage failures appear as issuer-scoped BUSINESS_EXCLUSION / NOT_YET_VERIFIED / PROCESS_INCOMPATIBLE (§4). Launch Lead should not invent city-level messaging without a new code.

4. **OCR AI spend vs card messaging:** Automatic reading debits the **intake-reading AI ledger** (`ticket_intake_service.py` module docstring / ceilings); customer-facing strings say **Nothing was charged** for **card** stops but rarely distinguish AI attempt limits. Risk of user confusion on `ticket_reading_budget_exhausted`.

5. **`official_url` optional:** Many stops append only “check the agency's official instructions” (`stop_reasons._OFFICIAL_NEXT`). Next step is weaker when `official_url` is null — flag rows in §3 for copy/link enrichment.

6. **`paid_cohort_full`:** Message is on `Stop` JSON, not `plainError` — UI may show less consistently than mapped errors; verify front-end handling on 409.

7. **Post-capture stops:** `stop_message` switches to charged/refund copy (`stop_reasons.py` ~216–232). Matrix reviewers must not use zero-charge reassurance for those rows.

8. **Proposed copy only:** Any Plain English in this doc marked as synthesizing multiple variants should be checked against live `Stop.message` before shipping; prefer verbatim strings from `stop_reasons.py` and `plainError` when updating product.

---

## Source index (primary)

| Area | Path |
| --- | --- |
| Stop copy & charge suffix | [`backend/src/parkingbreaker/stop_reasons.py`](../../backend/src/parkingbreaker/stop_reasons.py) |
| Pre-hold / Step 8 stop assembly | [`backend/src/parkingbreaker/case_service.py`](../../backend/src/parkingbreaker/case_service.py) (`prehold_view`, `_pre_hold_view`, `_case_stop`) |
| Filing-before-pay | [`backend/src/parkingbreaker/customer_checkout.py`](../../backend/src/parkingbreaker/customer_checkout.py) |
| Intake policy | [`backend/src/parkingbreaker/service_policy.py`](../../backend/src/parkingbreaker/service_policy.py) |
| Authorize gates | [`backend/src/parkingbreaker/intake_store.py`](../../backend/src/parkingbreaker/intake_store.py) |
| OCR routing | [`backend/src/parkingbreaker/ticket_ocr.py`](../../backend/src/parkingbreaker/ticket_ocr.py) |
| Ticket reading coordinator | [`backend/src/parkingbreaker/ticket_intake_service.py`](../../backend/src/parkingbreaker/ticket_intake_service.py) |
| Deadline math | [`backend/src/parkingbreaker/mail_timing.py`](../../backend/src/parkingbreaker/mail_timing.py), `deadline_feasible` on research resolution |
| UI error map | [`web/app/page.tsx`](../../web/app/page.tsx) `plainError` |
| Live stop UI | [`web/components/Step8Stop.tsx`](../../web/components/Step8Stop.tsx) |
| Payment status copy | [`web/lib/fulfillment.ts`](../../web/lib/fulfillment.ts) |