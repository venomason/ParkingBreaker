# AUDIT-RULE register — intentional policy decisions

**Purpose.** A single, reviewable list of ParkingBreaker's non-obvious business, legal, launch and
money rules, so an auditor reading the code knows *why* a rule exists before calling it a bug.

**Why this is one file.** Earlier in this session the same rules were written as `# AUDIT-RULE`
comment blocks directly into the source files. That spread review surface across 20 modules,
produced truncated blocks, and touched files that already carried unrelated uncommitted work.
**All injected source comments have been removed** (verified: `grep -rn AUDIT-RULE` → 0 hits; the
four affected files are byte-identical to `HEAD`). Nothing here changes executable code.

**Status of this register: advisory.** It is not launch authority, not a test, and not a
substitute for `docs/BETA-READINESS.md` or `HANDOFF.md`.

---

## How to use this

1. Read the rule for the file you are auditing.
2. Follow the **Anchor** to the exact line. Line numbers are against the working tree at
   `f652faf` + the pre-existing uncommitted Standard-tier copy edits; re-grep the symbol if they drift.
3. If you believe the code contradicts its rule, that is a *finding* — confirm against the cited
   source before filing it.
4. If the rule itself looks wrong, it belongs in **Needs Owner Confirmation** with an owner
   decision, not a silent code change.

### Confidence legend

| Label | Meaning |
| --- | --- |
| `verified YYYY-MM-DD` | The cited repo document records this rule and that date. |
| `verified unverified` | The rule is real and readable in the code's own docstring/comment, but the **named upstream source is not in this checkout** (see note below). |

**Missing upstream sources.** Several modules cite architecture documents that are not present in
this repository: `docs/architecture-v6.md`, `docs/architecture-v7.md`. `legacy/docs/architecture-v8.md`
*is* present but is the **deployment and operations** chapter; it explicitly states the payment and
letter state machines remain defined by v6, not v8. Any payment-state citation pointing at v8 would
therefore be wrong. Those rules are marked `verified unverified` and attributed to the module
docstring, which is the actual in-repo authority.

`docs/DECIDED_RULES.md` does not exist in this repository and is not referenced anywhere here.

---

## 1. Launch allowlist and the closed pre-launch state

The public site is **deliberately unusable** by random visitors until the owner opens a named city.

#### `CLOSED-ALLOWLIST` — an empty allowlist is the launch state, not a bug
- **Anchor:** `backend/src/parkingbreaker/config.py:181` — `CLOSED_LAUNCH_ALLOWLIST`
- **Rule:** An empty allowlist rejects **every** agency, so a public intake stops with the launch
  exclusion reason before any research, card hold, capture or mailing. `None` would mean
  "nationwide"; the closed set is never `None` on the public path.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md`; `HANDOFF.md` ("Pre-launch closed state") — verified 2026-12-12
- **DO NOT FLAG** the empty `frozenset` as dead code, an unfilled config, or a missing seed.

#### `LIVE-ALLOWLIST-DOUBLE-GATE` — two independent owner gates before live intake opens
- **Anchor:** `backend/src/parkingbreaker/config.py:225` — inside `launch_allowlist_from_settings`
- **Rule:** In live mode a non-empty `PB_LAUNCH_ALLOWLIST` still refuses startup unless
  `PB_LIVE_ALLOWLIST_OVERRIDE` is exactly `"1"`. Only the exact string opens it; `0`/`false`/`no`/`off`
  must raise. An environment value alone can never widen a live path.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` ("Opening it later") — verified 2026-12-12
- **DO NOT FLAG** the override as redundant with the allowlist and delete it; it is the second gate.

#### `LIVE-START-REFUSED` — live mode refuses to start without explicit consent
- **Anchor:** `backend/src/parkingbreaker/config.py:299` — `if values.get("PB_ALLOW_LIVE") != "1":`
- **Rule:** `PB_PROVIDER_MODE=live` raises at startup unless `PB_ALLOW_LIVE=1`, and refuses mixed
  test/live keys. Error text names a variable, never its value.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md`; `HANDOFF.md` (`PB_ALLOW_LIVE=0` staged, not enabled) — verified 2026-12-12
- **DO NOT FLAG** as a leftover debug guard; it is the live-spend kill switch.

#### `NATIONWIDE-OVERRIDE-NONPROD` — nationwide intake is a non-production escape hatch only
- **Anchor:** `backend/src/parkingbreaker/config.py:215` — `NATIONWIDE_INTAKE_OVERRIDE_VARIABLE`
- **Rule:** `PB_NATIONWIDE_INTAKE_OVERRIDE=1` restores legacy nationwide intake for non-production
  runs. It is **refused in live mode**; live returns the closed set regardless.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` — verified 2026-12-12
- **DO NOT FLAG** the live-mode early return as making the override dead; it is the guard.

#### `ALLOWLIST-EXACT-HOST` — hosts are exact and lowercase, typos stop the process
- **Anchor:** `backend/src/parkingbreaker/config.py:231` — `_ALLOWLIST_HOST` validation in `launch_allowlist_from_settings`
- **Rule:** A wildcard, partial domain, URL, or empty entry raises at startup. Coverage is never
  silently widened or narrowed by a typo.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` ("Hosts are exact and lowercase") — verified 2026-12-12
- **DO NOT FLAG** the regex as over-strict.

#### `OFFLINE-MODES-NATIONWIDE` — offline modes keep nationwide intake on purpose
- **Anchor:** `backend/src/parkingbreaker/config.py:187` — `launch_allowlist_from_settings`
- **Rule:** fake/test/preview return `None` (no gate) when unset, because those modes never reach a
  real provider and their fixtures assert a served offer. Live is always closed.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md`; `docs/operations/service-mode.md` — verified 2026-12-12
- **DO NOT FLAG** the mode branch as a hole in the closed invariant; it is unreachable in live.

#### `COHORT-CAP-ZERO` — paid cohort cap is 0 in live and is not how you open the site
- **Anchor:** `backend/src/parkingbreaker/config.py:105` — `_paid_cohort_cap`
- **Rule:** Live mode defaults the cap to `0`. `PB_PAID_INTAKE_ID` requires a cap of `0` or `1` with
  an exact `case_<32 hex>` id. Raising the cap is a separate owner admission decision.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` ("Cohort cap"); `docs/plans/boston-chicago-go-live.md` §4 — verified 2026-12-12
- **DO NOT FLAG** cap `0` as a broken default or the intake-id regex as arbitrary.

#### `CLOSED-STOP-BEFORE-PROVIDER` — the closed state stops before spending anything
- **Anchor:** `backend/src/parkingbreaker/prehold.py:95` — `closed_by_allowlist and intake_closed_by_launch_allowlist(...)`
- **Rule:** With the closed allowlist the pre-hold segment returns before issuer resolution, so a
  public intake costs nothing and reaches no provider (no search, LLM, Stripe or Lob call).
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` — verified 2026-12-12
- **DO NOT FLAG** the early return as a short-circuit bug or missing validation.

#### `PROVIDER-ERROR-NOT-EXCLUSION` — a provider failure is a verification stop, never a refusal
- **Anchor:** `backend/src/parkingbreaker/prehold.py:36` — `PROVIDER_ERRORS`
- **Rule:** Budget/provider/fetch/search failures before a hold become a `not_yet_verified` stop, so
  a transient outage is never reported to the customer as a business exclusion.
- **Source:** `backend/src/parkingbreaker/prehold.py` module docstring; `docs/CUSTOMER-CHOICE-RULES.md` — verified 2026-11-17
- **DO NOT FLAG** the broad exception tuple as swallowing errors.

---

## 2. City-specific guardrails

#### `BOSTON-ONLY-LAUNCH-CITY` — Boston is the only verified paid launch city
- **Anchor:** `backend/src/parkingbreaker/service_policy.py:203` — `LAUNCH_ALLOWLIST`,
  and `backend/src/parkingbreaker/launch_cities.py:9` — `BOSTON_LAUNCH_HOSTS`
- **Rule:** The in-code constant lists Boston hosts only. It exists for tests and operator pause
  wiring, and is deliberately **not** a two-city set so accidental wiring can never serve Chicago.
- **Source:** `docs/plans/boston-chicago-go-live.md` §2 "Policy tension (resolved for operators)";
  `deploy/LAUNCH-ALLOWLIST.md` — verified 2026-12-12
- **DO NOT FLAG** the single-city constant as an incomplete allowlist; merging cities is the bug.

#### `CHICAGO-NOT-VERIFIED` — Chicago is deliberately absent from every allowlist
- **Anchor:** `backend/src/parkingbreaker/launch_cities.py:45` — `CHICAGO_LAUNCH_NOT_VERIFIED`,
  `launch_cities.py:10` — `CHICAGO_LAUNCH_HOSTS`
- **Rule:** Chicago's city entry is `status: paused` with `appeal_mail_address.status: unverified`,
  and its official eHearing FAQ publishes **no** contest mailing address. Its host set exists for
  local qualification checks and the operator pause surface only; it must never reach an active
  allowlist. Chicago launch is customer-directed (`CUSTOMER_DIRECTED_UNVERIFIED`) only.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md`; `docs/plans/boston-chicago-go-live.md` §2 Chicago;
  `https://parkingtickets.chicago.gov/EHearingWeb/FrequentlyAskedQuestions` — verified 2026-12-12
- **DO NOT FLAG** Chicago's absence as a missing launch city, or `CHICAGO_LAUNCH_HOSTS` existing at
  all as a contradiction — the two are a deliberate pair.
- **Data check:** `backend/data/cities_2x/us-il-chicago.json` → `status: paused`,
  `appeal_mail_address.status: unverified`. `us-ma-boston.json` → `status: active`,
  `appeal_mail_address.status: complete`.

#### `SAUGUS-QUALIFICATION-ONLY` — Saugus is a rehearsal city, not a paid launch city
- **Anchor:** `backend/src/parkingbreaker/launch_cities.py:11` — `SAUGUS_QUALIFICATION_HOSTS`
- **Rule:** Saugus is the hosted filing-rehearsal (Gate-1) qualification city. Serving it to the
  public as a paid city is out of scope.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` ("Saugus is not on this list") — verified 2026-12-12
- **DO NOT FLAG** its presence in code as implying paid availability.

#### `CHICAGO-LOCKBOX-PAYMENT` — the two Chicago lockboxes are payment-only, never appeal addresses
- **Anchor:** `backend/src/parkingbreaker/launch_cities.py:8` — `CHICAGO_PAYMENT_LOCKBOX_NUMBERS`
- **Rule:** PO Boxes `6289` and `88298` are where the customer must send **payment**. Mailing an
  appeal there loses the appeal, so an address matching them is refused.
- **Source:** `docs/plans/boston-chicago-go-live.md` §1 ("Chicago lockbox refusal"); `§2` — verified 2026-12-12
- **DO NOT FLAG** the hard-coded pair as a magic-number list; it is a refusal guard.
- **Related anchor:** `backend/src/parkingbreaker/case_service.py:3131` — `_refuse_payment_address`.

#### `CHICAGO-OCR-FLOOR` — 0.90 confidence floor for a system-verified Chicago destination
- **Anchor:** `backend/src/parkingbreaker/launch_cities.py:12` — `CHICAGO_OCR_FLOOR`
- **Rule:** A Chicago destination read from an image is promoted to `SYSTEM_VERIFIED` only at
  confidence ≥ 0.90. Confidence is **necessary but never sufficient** — see
  `PRINTED-DESTINATION-GUARDS`.
- **Source:** `docs/plans/boston-chicago-go-live.md` §2 Chicago — verified 2026-12-12
- **DO NOT FLAG** 0.90 as arbitrary or as a duplicate of the OCR escalation ladder; they are
  different gates (escalation is a reader choice, this is a destination gate).

#### `TOW-STOP` — a towed, booted or impounded ticket stops before research, hold and capture
- **Anchor:** `backend/src/parkingbreaker/launch_cities.py:18` — `TOWED_TICKET_MARKERS`,
  `launch_cities.py:100` — `ticket_mentions_tow_or_impound`,
  `backend/src/parkingbreaker/case_service.py:1300` — call site
- **Rule:** A tow/boot/impound dispute has its own hearing route and deadline, so it is not the
  ordinary first-level mail-in appeal and is refused with **no charge**. Matching is whole-word only:
  a false positive merely refuses service, while a false negative would quote a tow dispute an
  ordinary mail-in window.
- **Source:** `docs/plans/boston-chicago-go-live.md` §2 (Boston);
  `docs/operations/counsel-launch-review-2026-12-12.md` §4 — verified 2026-12-12
  (Proof: `backend/tests/test_boston_launch_guards.py`.)
- **DO NOT FLAG** the marker list as crude keyword matching, or the whole-word helper as over-strict.

#### `PRINTED-DESTINATION-GUARDS` — every deterministic guard must pass to promote a destination
- **Anchor:** `backend/src/parkingbreaker/printed_destination.py:194` — `decide_printed_destination`
- **Rule:** Promotion to `SYSTEM_VERIFIED` requires: complete legible state; confidence ≥ the Chicago
  floor; an explicit contest-by-mail marker in the same block; a complete address with a Chicago
  `IL` `606xx` ZIP; not a payment lockbox; and image-digest plus printed-text binding. Any missing or
  ambiguous signal returns a **refusal**, never a partial address.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md`; `docs/operations/counsel-launch-review-2026-12-12.md` §1 — verified 2026-11-17
- **DO NOT FLAG** a refusal as a failure to serve; refusing is the correct outcome.

#### `PRINTED-DESTINATION-FIELD-LOCK` — this lane exists so the closed 11-field set is not broken
- **Anchor:** `backend/src/parkingbreaker/printed_destination.py:1` — module docstring
- **Rule:** `TicketField` is a closed 11-field set. Adding an address field would change
  `LITERAL_FIELD_ORDER` and therefore `CLOSED_FIELD_VERSION`, invalidating every persisted
  confirmation on replay. `printed_directions` is an additive, non-`TicketField` channel.
- **Source:** `backend/src/parkingbreaker/printed_destination.py` docstring — verified unverified
  (design rationale recorded only in-repo)
- **DO NOT FLAG** the indirection as over-engineering; it is a replay-compatibility constraint.

#### `PRINTED-DESTINATION-BINDING` — evidence is bound to exact bytes
- **Anchor:** `backend/src/parkingbreaker/printed_destination.py:115` — `PrintedDestinationEvidence`
- **Rule:** `images_sha256` binds the uploaded image bytes and `printed_text_sha256` binds the exact
  transcribed text, so editing either invalidates the evidence. A stored reading with no confidence
  fails closed rather than crashing or silently promoting.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md` — verified 2026-11-17
- **DO NOT FLAG** the `CONFIDENCE_MISSING` path as dead code; it covers pre-schema rows.

---

## 3. Service basis, legal scope, and operator controls

#### `RESTRICTED-SCRIBE-BASIS` — the service is a restricted scribe, in every state
- **Anchor:** `backend/src/parkingbreaker/service_policy.py:134` — `STATE_BASIS` (CA entry and the
  47-state + DC delegation loop)
- **Rule:** ParkingBreaker organises and formats the customer's **own** facts and position. It gives
  no legal advice, strategy, merits assessment, representation or outcome promise. The owner applied
  this nationally under delegation; AZ and NV are held.
- **Source:** `owner decision` — "Owner determination 2026-10-13" (CA) and "Owner stance 2026-10-13
  applied nationally under the owner's delegation" (code comments); `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md`
  (clerical scope) — verified 2026-10-13
- **DO NOT FLAG** "no legal advice in 48 states" as an unfinished feature. It is the product's legal
  boundary, not an implementation gap.
- **Note:** the code comment cites `docs/business-strategy.md §6`. That file is **not in this
  checkout**; the rule is nonetheless real and recorded in the owner decision above.

#### `AZ-NV-LEGAL-HOLD` — Arizona and Nevada are held pending statutory review
- **Anchor:** `backend/src/parkingbreaker/service_policy.py:243` — `held_state_before_resolution`
- **Rule:** AZ and NV are excluded pending a document-preparer statutory review. However a recorded
  **federal** or **tribal** basis keeps issuer resolution available, because those apply
  independently of the violation state.
- **Source:** `owner decision` — "Owner Decision 20.21" (code comment) — verified unverified
  (the decision is cited without a date; confirm the date with the owner before relying on it)
- **DO NOT FLAG** the federal/tribal carve-out as a hole in the hold.

#### `SERVICE-CONTROL-EMPTY` — the operator control registry is empty on purpose
- **Anchor:** `backend/src/parkingbreaker/service_policy.py:192` — `SERVICE_CONTROL`
- **Rule:** No agency is currently business-excluded through the control registry. The mechanism
  exists for operator pause/testing injections.
- **Source:** `backend/src/parkingbreaker/service_policy.py` comment — verified unverified
- **DO NOT FLAG** the empty tuple as dead code or a missing configuration.

#### `MODE-GATE-CAPABILITY` — only implemented clerical operations are permitted
- **Anchor:** `backend/src/parkingbreaker/mode_gate.py:33` — `mode_permission`
- **Rule:** Any requested capability that is not implemented is refused. ParkingBreaker is a
  restricted scribe, not a legal adviser or document preparer.
- **Source:** `owner decision` (2026-10-13 basis); `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md` — verified 2026-10-13
- **DO NOT FLAG** "capability is not implemented" as an unfinished feature.

#### `UNSERVICEABLE-SEEDS-ONLY` — the unserviceable list never stops a ticket by itself
- **Anchor:** `backend/src/parkingbreaker/unserviceable.py:105` — `seed_records`
- **Rule:** An entry adds that official page as a research **starting page** only. Research still
  fetches it live through the same allowlist, scope and quote guards, so a city that starts accepting
  mail is served again next time. `IN_PERSON_ONLY` / `ONLINE_ONLY` / `NO_WRITTEN_APPEAL` tag seed URLs
  and are never a decision.
- **Source:** `backend/src/parkingbreaker/unserviceable.py` docstring (existing `# pb-margin:`
  comments record the same rule); `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md` — verified unverified
- **DO NOT FLAG** the list as a hard blocklist, or a listed city being served as a contradiction.

#### `PHASE-PAUSES-ONLY-START` — controlled-free-beta pauses only new authorizations
- **Anchor:** `backend/src/parkingbreaker/service_phase.py:23` — `CONTROLLED_FREE_BETA`
- **Rule:** `CONTROLLED_FREE_BETA` pauses only the **start** of a *new* paid authorization. Existing
  holds, linked paid cases and free-beta entitlements keep their own behaviour and recovery paths.
- **Source:** `backend/src/parkingbreaker/service_phase.py:17` docstring; `docs/operations/service-mode.md` — verified unverified
- **DO NOT FLAG** existing cases continuing to settle as a phase bug.

#### `SERVICE-PHASE-EXPLICIT` — live mode must state its phase before any adapter opens
- **Anchor:** `backend/src/parkingbreaker/config.py:321` — live-mode phase requirement in `load_settings`
- **Rule:** `PB_SERVICE_PHASE` is resolved and validated before any data directory or adapter exists,
  so a programmatic `Settings` cannot bypass the live-mode requirement to state the phase.
- **Source:** `docs/operations/service-mode.md` — verified unverified
- **DO NOT FLAG** the eager validation as duplicated with the runtime phase store.

---

## 4. Payment flow and money states

> Authority note: these rules come from the module docstring of `payment_state.py`, which cites
> *architecture v6 §8.2*. `docs/architecture-v6.md` is **not in this checkout**, and
> `legacy/docs/architecture-v8.md` is the deployment chapter and explicitly does not redefine the
> state machine. Citations are therefore `verified unverified` against the in-repo docstring.

#### `CAPTURE-AFTER-LOB` — capture is requested only after Lob accepted the letter
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:210` — `PAYMENT_TRANSITIONS`
- **Rule:** `CaptureRequested` is emitted only once Lob has accepted the letter (the letter machine's
  `CAPTURE_PAYMENT` effect). Capture never precedes physical acceptance.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring (architecture v6 §8.2) — verified unverified
- **DO NOT FLAG** capture as a caller-elected step.

#### `RELEASE-ONLY-AUTHORIZED` — a mailed letter's payment can never be released
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:212` — the `(P.AUTHORIZED, ReleaseRequested)` row
- **Rule:** `ReleaseRequested` is legal **only** from `AUTHORIZED`. There is no release row from
  `CAPTURE_PENDING`, `CAPTURE_RETRYING` or `CAPTURED`.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring; `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md`
  ("Four-state money and remedies: keep `no_authorization`, `requires_capture`, `cancelled/released`
  and `captured_and_dispatched` distinct") — verified unverified
- **DO NOT FLAG** the missing release rows as an oversight. This is the core money invariant.

#### `NO-OPERATOR-WRITEOFF` — write-off is automatic, never an operator action
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:208` — `_WRITE_OFF`
- **Rule:** `WRITTEN_OFF` is reached automatically when the card definitively declines or the
  authorization lapses. It tells the customer (payment link) and logs the write-off. No manual
  write-off path exists.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring — verified unverified
- **DO NOT FLAG** `LOG_WRITE_OFF` as a manual override affordance.

#### `RECON-LOG-ONLY` — exhausted reconciliation closes collection without asserting an outcome
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:220` — `(P.CAPTURE_RETRYING, ReconciliationExhausted)`
- **Rule:** `ReconciliationExhausted` closes collection as `WRITTEN_OFF` but **logs only**, omitting
  `SEND_PAYMENT_LINK`. The original money outcome is still unknown, so requesting another payment
  could double-charge the customer.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring — verified unverified
- **DO NOT FLAG** the missing payment-link effect as an inconsistency with `_WRITE_OFF`.

#### `UNEXPECTED-CAPTURE-COMPENSATION` — an unexpected capture is recorded, then compensated
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:221` — `(P.RELEASED, UnexpectedCaptureConfirmed)`
- **Rule:** An authoritative original capture on a legitimate no-charge stop moves to `CAPTURED` and
  requests `REFUND_FULL` plus `LOG_COMPENSATION`. Only a confirmed `RefundIssued` completes that path.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring; `docs/operations/controlled-beta.md`
  § "Paid charge timing and exact-letter follow-up" — verified unverified
- **DO NOT FLAG** this as a silent reversal or a refund without evidence.

#### `RETURNED-MAIL-KEEPS-CAPTURED` — a requested refund does not assert it settled
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:225` — `(P.CAPTURED, ReturnedMailRefundRequested)`
- **Rule:** The self-transition keeps `CAPTURED`; a complete original-charge refund lookup must
  confirm the exact amount first. The single durable effect represents a **pending** refund.
- **Source:** `backend/src/parkingbreaker/payment_state.py` docstring — verified unverified
- **DO NOT FLAG** the self-transition as a no-op bug.

#### `EXPIRY-MARGIN` — a capture is never scheduled inside 30 minutes of expiry
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:252` — `EXPIRY_MARGIN`
- **Rule:** Retries are pulled in so they land at least `EXPIRY_MARGIN` before the authorization
  expires; if no such time is left the answer is `WRITE_OFF`. The margin is a hard floor, not a
  tuning knob.
- **Source:** `backend/src/parkingbreaker/payment_state.py:269` `next_capture_retry` docstring — verified unverified
- **DO NOT FLAG** the 30-minute constant as a magic number; a capture after expiry cannot succeed.

#### `RECON-GRACE-BOUND` — the 30-day grace is an accounting bound, not a Stripe guarantee
- **Anchor:** `backend/src/parkingbreaker/payment_state.py:258` — `CAPTURE_RECONCILIATION_GRACE`
- **Rule:** A conservative settlement grace after the later of recorded capture and the first durable
  uncertain call, allowing delayed original-object evidence during provider outages. A final real
  retrieve precedes log-only exhaustion, retaining the actual outcome rather than asserting Stripe
  canceled or never captured.
- **Source:** `backend/src/parkingbreaker/payment_state.py:253-257` comment — verified unverified
- **DO NOT FLAG** the grace as a claim that capture did not happen.

#### `INTENT-BEFORE-CALL` — the intent commits before the provider call
- **Anchor:** `backend/src/parkingbreaker/payment_coordinator.py:66` — `store.claim_payment(...)`, before the client call
- **Rule:** The store claims the payment operation **before** the provider call, so a worker loss
  between claim and response is recoverable and the same idempotency key is reused on replay.
- **Source:** `backend/src/parkingbreaker/payment_coordinator.py` docstring ("Intents commit before
  calls"); `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md` (persist idempotency keys) — verified unverified
- **DO NOT FLAG** the claim-then-call order as a race; it is what makes replay safe.

#### `EXCEPTION-NEVER-SUCCESS` — any provider exception becomes `uncertain`
- **Anchor:** `backend/src/parkingbreaker/payment_coordinator.py:155` — `except Exception:`
- **Rule:** A crash is never mistaken for a settled charge; the outcome is downgraded to
  `PaymentOutcome("uncertain", ...)`.
- **Source:** `backend/src/parkingbreaker/payment_coordinator.py` docstring — verified unverified
- **DO NOT FLAG** the bare `except` as swallowing errors.

#### `AMOUNT-MISMATCH-UNCERTAIN` — a different allowed price is still unverified for this case
- **Anchor:** `backend/src/parkingbreaker/payment_coordinator.py:162` — the amount check after the call
- **Rule:** If the provider amount is not the case's exact allowed price, the outcome is downgraded to
  `uncertain`. A valid provider object for a *different* allowed price does not settle this case.
- **Source:** `backend/src/parkingbreaker/payment_coordinator.py:158-159` comment; `prices.ALLOWED_PRICE_CENTS` — verified unverified
- **DO NOT FLAG** the downgrade as over-strict.

#### `CHARGE-MISMATCH-UNCERTAIN` — the original charge must be the authorised one
- **Anchor:** `backend/src/parkingbreaker/payment_coordinator.py:176` — `charge_mismatch` downgrade
- **Rule:** A contract-v3 refund/capture whose original charge reference differs from the case's is
  downgraded to `uncertain` with `classification="charge_mismatch"`.
- **Source:** `backend/src/parkingbreaker/payment_coordinator.py` comment — verified unverified
- **DO NOT FLAG** the downgrade as a lost charge; the case authorised a different object.

#### `REFUND-REPLAY-WINDOW` — a refund key is reusable only inside its replay window
- **Anchor:** `backend/src/parkingbreaker/payment_coordinator.py:139` — `refund_replay_valid`
- **Rule:** A refund retry reuses its mutation key only inside its replay window. Outside it, or for a
  disputed `NEVER_MAILED` request, the outcome is `uncertain` rather than a second refund call.
- **Source:** `backend/src/parkingbreaker/payment_coordinator.py` docstring — verified unverified
- **DO NOT FLAG** the `uncertain` outcome as a lost refund; a repeat call is worse.

#### `CAPTURE-BASIS-ONLY` — unknown capture basis keeps the hold, it is not a refund
- **Anchor:** `backend/src/parkingbreaker/paid_capture_evidence.py:125` — `CAPTURE_BASIS_SQL`
- **Rule:** The basis is only `usps_scan` or `hold_expiry_fallback`; everything else is `unknown`, and
  `unknown` keeps the hold.
- **Source:** `backend/src/parkingbreaker/paid_capture_evidence.py:123` (existing `# pb-margin:`
  comment states the same); `docs/operations/controlled-beta.md` § "Paid charge timing" — verified unverified
- **DO NOT FLAG** the `ELSE 'unknown'` branch as a missing case.

#### `FALLBACK-EXACT-LETTER` — hold-expiry capture requires decision-time exact-letter evidence
- **Anchor:** `backend/src/parkingbreaker/paid_capture_evidence.py:34` — `record_fallback_lookup`
- **Rule:** The fallback requires a decision-time lookup proving the rendered PDF, the scheduled
  processing time passed, no failure/deletion/cancellation, and **no** qualifying scan. A missing Lob
  confirmation is neither capture nor refund.
- **Source:** `docs/operations/controlled-beta.md` § "Paid charge timing and exact-letter follow-up";
  `web/lib/legal.ts` `PAID_CAPTURE_TERMS` — verified 2026-11-16
- **DO NOT FLAG** the long conjunct as paranoid; each clause is a published term.

#### `PRINTER-HANDOFF-BLOCKS-REFUND` — a printer handoff blocks an automatic refund
- **Anchor:** `backend/src/parkingbreaker/paid_capture_evidence.py:218` — `automatic_nonmailing_refund_supported`
- **Rule:** An automatic non-mailing refund requires `never_mailed` **and** facts disjoint from
  `usps_scan`, `city_receipt`, `printer_handoff` and `legacy_production`. Non-receipt, absent scan, a
  missing lookup, or a USPS return are **not** non-mailing.
- **Source:** `backend/src/parkingbreaker/paid_capture_evidence.py:219` (`# pb-margin:`) — verified unverified
- **DO NOT FLAG** the narrow test as blocking legitimate refunds.

#### `RAW-LOOKUP-RETENTION` — raw bytes expire at 90 days; digest and decision are retained
- **Anchor:** `backend/src/parkingbreaker/paid_capture_evidence.py:13` — `RAW_LOOKUP_RETENTION`
- **Rule:** Expired response bytes are nulled (`secure_delete=ON`) while the sha256 digest, dates and
  the exact decision are retained. Expiry is skipped while a retention hold is active.
- **Source:** `backend/src/parkingbreaker/paid_capture_evidence.py:96` docstring — verified unverified
- **DO NOT FLAG** `raw_body=NULL` as data loss.

#### `AUTH-CLOSED-UNTIL-VERIFIED` — no card hold before the destination and deadline are verified
- **Anchor:** `backend/src/parkingbreaker/customer_checkout.py:259` — `# pb-margin: Keep authorization closed...`
- **Rule:** Authorization stays closed until the mailing address exists, the deadline is verified, no
  notice conflict exists, and `deadline_feasible(latest_safe_send_date)` passes. Late or
  process-incompatible cases stop **before** a hold, so they are never charged and need no refund.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md`; `docs/BETA-READINESS.md` § one-order — verified 2026-11-17
- **DO NOT FLAG** a stop without a refund as a missing remedy; there was never a charge.

#### `SANDBOX-FILING-QUALIFICATION` — a closed sandbox slot still permits filing qualification
- **Anchor:** `backend/src/parkingbreaker/customer_checkout.py:128` — `_filing_view`
- **Rule:** The cap check is bypassed for sandbox filing so Gate-1 can prove filing on a closed slot.
  The customer still sees the cohort refusal after eligibility is verified, and authorization stays
  closed.
- **Source:** `docs/operations/controlled-beta.md`; `docs/BETA-READINESS.md` — verified unverified
- **DO NOT FLAG** the bypass as opening a paid path; `sandbox_filing_with_closed_cap` requires fake or
  test mode plus cap 0 and no intake id.

---

## 5. Deadlines and mail timing

#### `NO-ROLL-FORWARD` — deadlines are not rolled forward off weekends or holidays
- **Anchor:** `backend/src/parkingbreaker/mail_timing.py:133` — calendar branch of `deadline_date`
- **Rule:** A calendar deadline landing on a weekend/holiday is **not** moved. Agencies differ on
  rolling, and not rolling is the safe side.
- **Source:** `backend/src/parkingbreaker/mail_timing.py:1-30` docstring ("Definitions") — verified unverified
- **DO NOT FLAG** the missing roll-forward as an off-by-one.

#### `BUSINESS-DAY-BUFFER` — business-day deadlines are pulled one day earlier
- **Anchor:** `backend/src/parkingbreaker/mail_timing.py:131` — `previous_business_day(add_business_days(...))`
- **Rule:** Local and agency holidays are not modelled, and an unmodelled closure would put the
  computed date **after** the real deadline. The one-business-day buffer keeps us early.
- **Source:** `mail_timing.py:129-130` comment; `mail_timing.py` docstring — verified unverified
- **DO NOT FLAG** `previous_business_day` as double-counting.

#### `CUTOFF-PREVIOUS-BUSINESS-DAY` — a stated cutoff moves the deadline a full business day earlier
- **Anchor:** `backend/src/parkingbreaker/mail_timing.py:136` — `deadline = previous_business_day(deadline)`
- **Rule:** When the official quote states a time-of-day cutoff, the item must arrive by the **end of
  the previous business day**, so the deadline moves to the closest business day strictly before. This
  is conservative and independent of time zone.
- **Source:** `mail_timing.py` docstring (time-of-day cutoff bullet) — verified unverified
- **DO NOT FLAG** the second `previous_business_day` call as a duplicate of the buffer above.

#### `BUSINESS-UNIT-NEVER-INFERRED` — business-day units are never inferred from absence
- **Anchor:** `backend/src/parkingbreaker/research/support.py:275` — `PeriodUnit.BUSINESS` handling
- **Rule:** `BUSINESS` is used only when the verbatim quote says "business days" or "working days".
  An unqualified "day" is always a calendar day.
- **Source:** `mail_timing.py` docstring; `research/support.py:258` docstring — verified unverified
- **DO NOT FLAG** the strict unit matching as brittle.

#### `LATEST-SAFE-SEND-CEILING` — one conservative send ceiling gates research, checkout and dispatch
- **Anchor:** `backend/src/parkingbreaker/mail_timing.py:170` — `latest_safe_send_date`
- **Rule:** Research (`deadline_feasible`), checkout and dispatch each compare the send date to this
  ceiling. Production after it fails closed: do not authorize and do not mail.
- **Source:** `mail_timing.py:176-178` (existing `# pb-margin:` comments) — verified unverified
- **DO NOT FLAG** the backward walk as an unbounded loop; it is bounded by production + transit days.

#### `SLOW-END-TIMING` — transit and production days are the slow end of each quoted range
- **Anchor:** `backend/src/parkingbreaker/mail_config.py:26` — `MAIL_TIMING`
- **Rule:** 2 production days (from "1-2 business days"), 7 transit days Certified (from "3-7
  business days"), 5 transit days First-Class (1-5 day standard). Erring long is the safe direction
  because these values decide whether a deadline is still reachable.
- **Source:** `mail_config.py:1-6` docstring citing `39 CFR § 121.1` and `USPS DMM 503.3.0` — verified unverified
- **DO NOT FLAG** the values as stale or arbitrary.

#### `LOB-CANCELLATION-WINDOW` — 4 hours is the Lob account default, not a tuned constant
- **Anchor:** `backend/src/parkingbreaker/mail_config.py:67` — `LOB_CANCELLATION_WINDOW`
- **Rule:** Lob holds each new letter for the account's cancellation window before releasing it to
  production. New accounts default to 4 hours; the real window must be set once the Lob account exists.
- **Source:** `https://help.lob.com` (mail settings, read 2026-10-29, recorded in the code comment) — verified 2026-10-29
- **DO NOT FLAG** the value as final; it is explicitly pending T26.

---

## 6. Pricing and the policy fingerprint

#### `PRICE-ARMS` — two launch arms, chosen at authorization
- **Anchor:** `backend/src/parkingbreaker/prices.py:5` — `PRICE_ARMS`
- **Rule:** `P2500` ($25 Certified) and `P1500` ($15 Standard). `assigned_price` returns the default
  Certified price before an explicit tier choice; it is not a randomizer.
- **Source:** `docs/plans/boston-chicago-go-live.md` (§ Pricing); `HANDOFF.md` ("Engineering stack
  2026-12-11": "$25 Certified / $15 Standard") — verified 2026-12-11
- **DO NOT FLAG** the two-arm set as the older three-arm test. **`docs/BETA-READINESS.md` still
  records the superseded $19.99/$24.99/$29.99 baseline** — do not cite it for price.

#### `POLICY-FINGERPRINT` — changing an owner rule changes the pinned fingerprint
- **Anchor:** `backend/src/parkingbreaker/policy_record.py:69` — `RECORDED_POLICY_FINGERPRINT`
- **Rule:** Price arms, price split, certified-only, ticket-age cutoff, held states, nationwide
  baseline and charge-trigger label are read into one fingerprinted record. Any change alters the
  fingerprint and fails the policy test until a **new** owner decision is recorded.
- **Source:** `backend/src/parkingbreaker/policy_record.py` docstring and the owner-decision comment
  (2026-10-27/28/30) — verified 2026-10-30
- **DO NOT FLAG** the pinned SHA-256 as a stale hardcode or a test workaround.

#### `NATIONWIDE-RECORDED-BASELINE` — the recorded baseline is not the live behaviour
- **Anchor:** `backend/src/parkingbreaker/policy_record.py:56` — `nationwide_intake=True`
- **Rule:** This is the **recorded** policy baseline. A deployment narrows paid intake through
  `PB_LAUNCH_ALLOWLIST`, and live is closed unless the owner names hosts with
  `PB_LIVE_ALLOWLIST_OVERRIDE`.
- **Source:** `policy_record.py:53-55` comment; `deploy/LAUNCH-ALLOWLIST.md` — verified 2026-12-12
- **DO NOT FLAG** `nationwide_intake=True` as contradicting the closed allowlist.

#### `STANDARD-TIER-OFF` — the $15 tier is hidden until counsel approves its copy
- **Anchor:** `backend/src/parkingbreaker/config.py:171` — `STANDARD_OFFERED_VARIABLE`;
  `service_policy.py:215` — `LAUNCH_STANDARD_OFFERED`
- **Rule:** Standard is offered only when the owner sets `PB_OFFER_STANDARD_MAIL=1`. Its capture
  trigger differs from Certified, so published terms must match before it is offered; until then a
  launch stays Certified-only (`P2500`). A ticket Certified cannot serve is a plain no-charge stop,
  never a downgrade.
- **Source:** `deploy/LAUNCH-ALLOWLIST.md` ("Standard tier ($15)");
  `docs/operations/counsel-launch-review-2026-12-12.md` §2 — verified 2026-12-12
- **DO NOT FLAG** the off-by-default flag as a broken upsell.
- **See also:** `LAUNCH_STANDARD_OFFERED = True` contradicts its own comment — flagged in
  **Needs Owner Confirmation**.

---

## 7. Destination provenance and responsibility

#### `APPROVAL-NOT-PROVENANCE` — customer approval never upgrades provenance
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:434` — `decide_destination`
- **Rule:** There are exactly two provenance kinds. A customer's approval never turns
  `CUSTOMER_DIRECTED_UNVERIFIED` into `SYSTEM_VERIFIED`, and never moves responsibility for a
  system-verified destination onto the customer.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md` ("Admission and choice") — verified 2026-11-17
- **DO NOT FLAG** a customer-supplied address remaining unverified as a bug.

#### `LLM-NOT-EVIDENCE` — a model summary is not verification
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:55` — `DETERMINISTIC_EVIDENCE_KINDS`
- **Rule:** System verification requires deterministic evidence (official source quote, resolution
  check, or the ticket's own printed address). An `LLM_SUMMARY` claim is rejected with
  `AI_ONLY_VERIFICATION_REJECTED`.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md` ("A model's confidence score ... is not independent
  evidence") — verified 2026-11-17
- **DO NOT FLAG** the rejection as over-strict; it is the product's verification claim.

#### `NARROW-ADDRESS-EXCLUSION` — the customer-address exclusion needs sole-cause proof
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:~660` — sole-cause branch of `classify_address_failure`
- **Rule:** The exclusion needs a customer-directed record, valid matching consent, proof we mailed
  **exactly** that address, non-empty finding evidence, and a return cause still `UNKNOWN`. The choice
  alone is insufficient; an unknown cause stays unknown.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md` ("Narrow guarantee exclusion") — verified 2026-11-17
- **DO NOT FLAG** the multi-condition guard as unreachable; every clause is a documented requirement.

#### `SYSTEM-VERIFIED-UNCONDITIONAL-REFUND` — a wrong system-verified destination is always refunded
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:~650` — `SYSTEM_VERIFIED_DESTINATION_WRONG`
- **Rule:** An unconditional full refund, even when another of our faults also appears. An earlier
  branch may stand in for the wrong-destination finding, but never drops the refund for a re-mail.
- **Source:** `docs/CUSTOMER-CHOICE-RULES.md` — verified 2026-11-17
- **DO NOT FLAG** the overlap as double-refund risk; the refund is idempotent per case.

#### `HISTORICAL-CONSENT-NO-NEW-CREATE` — old consent no longer authorizes a new physical create
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:541` — `# Owner override 2026-11-14`
- **Rule:** Historical consent is preserved and decodable but is **not** authorization for a new
  physical create. Prior intents reconcile through the coordinator's lookup path; the gate never
  rewrites the saved decision. `mailing_gate` therefore refuses a `CUSTOMER_DIRECTED_UNVERIFIED`
  decision outright.
- **Source:** `owner decision` — "Owner override 2026-11-14" (code comment) — verified 2026-11-14
- **DO NOT FLAG** this as a bug that blocks customer-directed mail. It is a deliberate override.

#### `PAYMENT-ADDRESS-REFUSE-ONLY` — the payment-address check only ever refuses a mistake
- **Anchor:** `backend/src/parkingbreaker/address_policy.py:753` — `payment_addresses_in_text` (rationale block at 704-709)
- **Rule:** Addresses are read mechanically from saved official source text; an address that the same
  text also offers for contests or appeals is **never** treated as a payment address. The check can
  only refuse a mistake, never a legitimate choice.
- **Source:** `address_policy.py:705-708` comment; `docs/CUSTOMER-CHOICE-RULES.md` — verified 2026-11-17
- **DO NOT FLAG** the cue-based heuristic as unreliable; mixed or cue-less addresses are not marked,
  so the failure mode is "allow", not "wrongly refuse".

---

## 8. Returned mail and remedies

#### `UNKNOWN-NOT-CUSTOMER-FAULT` — an unclassified return is never the customer's fault
- **Anchor:** `backend/src/parkingbreaker/returned_mail.py:143` — `decide_remedy`
- **Rule:** `OUR_ERROR` → free re-mail if feasible, else full refund. `AGENCY_SIDE` → proof packet,
  never a refund. `UNKNOWN` → free re-mail if feasible, else refund of price minus mailing cost.
- **Source:** `returned_mail.py:1-12` docstring (architecture v6 §8.3) — verified unverified
- **DO NOT FLAG** the partial refund as charging the customer for our failure; it is the documented
  third branch and the loss is the postage we already spent.

#### `AGENCY-SIDE-NEVER-REFUND` — the agency refusing the letter is not a refund trigger
- **Anchor:** `backend/src/parkingbreaker/returned_mail.py:49` — `AGENCY_SIDE_REASONS` (`REFUSED`, `UNCLAIMED`)
- **Rule:** An agency-side refusal produces a proof-of-timely-mailing packet and, at most, a free
  re-mail to another verified official address.
- **Source:** `returned_mail.py` docstring — verified unverified
- **DO NOT FLAG** the absent refund path as an oversight.

#### `ONE-REMAIL-CAP` — at most one re-mail ever exists per case
- **Anchor:** `backend/src/parkingbreaker/returned_mail.py:29` — `MAX_REMAILS = 1`
- **Rule:** Once a re-mail has been used, no remedy re-mails again. A free re-mail follows only a
  **confirmed USPS return**, with customer approval. A 72-hour Lob silence does not classify a return
  or authorize a re-mail.
- **Source:** `returned_mail.py:16-18` (existing `# pb-margin:` comment) — verified unverified
- **DO NOT FLAG** the one-re-mail cap as a missing retry.

#### `72H-HOLD-NOT-REFUND` — a missing send confirmation holds the order; it is not a refund
- **Anchor:** `backend/src/parkingbreaker/lob_send_confirmation_timeout.py:17` — `timeout_message`
- **Rule:** If Lob has not confirmed the approved letter as sent within 72 hours, the customer gets a
  timeout notice and the order is **held** for investigation. It is not a refund, not a cancellation,
  and not a request to mail again. The message says so explicitly.
- **Source:** `HANDOFF.md:53` ("72-hour Lob hold-and-escalate");
  `docs/plans/launch-to-national-readiness.md:311` (task 12e) — verified unverified
- **DO NOT FLAG** the no-refund wording as evasive; the money outcome is still unknown.

---

## 9. Genuine bugs, stale comments, and unclear branches — **Needs Owner Confirmation**

These were **not** annotated, because they are real defects or contradictions rather than
intentional decisions. Each needs an owner call before any code changes.

### N1. `LAUNCH_STANDARD_OFFERED = True` contradicts its own comment
- **Where:** `backend/src/parkingbreaker/service_policy.py:213-215`
- **What:** The comment says "The current offer is certified only; the standard tier stays hidden."
  The value is `True`, which *offers* the Standard tier.
- **History:** introduced as `False` in `1304277`, flipped to `True` in `7194d71` ("Sprint 3:
  Boston/Chicago launch pricing...") **without updating the comment**.
- **Why it matters:** `LAUNCH_STANDARD_OFFERED` is the default for `standard_offered`, which decides
  whether `STANDARD_OFFER` is appended to the offer. It also feeds
  `policy_record.current_policy().certified_only`, which is currently **`False`**.
- **Conflict:** `deploy/LAUNCH-ALLOWLIST.md` and
  `docs/operations/counsel-launch-review-2026-12-12.md` §2 both require a launch to stay
  **Certified-only until counsel approves the Standard copy**. If the code default is `True`, a
  deployment that forgets `PB_OFFER_STANDARD_MAIL` is unset still offers Standard.
- **Owner decision needed:** is the default meant to be `False` (comment + docs correct) or `True`
  (comment stale)? If `True`, the docs and `certified_only` need reconciling.

### N2. `policy_record.py` stale owner-decision comment and price description
- **Where:** `backend/src/parkingbreaker/policy_record.py:66-68`
- **What:** The comment still describes "a $19.99/$24.99/$29.99 certified price test split evenly per
  customer", but `PRICE_ARMS` is now `{"P2500": 2500, "P1500": 1500}` and `price_split` is
  `"customer_tier_at_authorization"`. `7194d71` changed the fingerprint **without** rewriting the
  comment.
- **Why it matters:** The comment is the audit trail for the pinned fingerprint. As written it
  documents three rules that no longer exist, and omits the two-tier rule that does.
- **Owner decision needed:** record the actual owner decision that moved $19.99/$24.99/$29.99 →
  $25/$15 so the fingerprint comment is truthful.

### N3. `_ASSIGNMENT_SALT` is defined and never used
- **Where:** `backend/src/parkingbreaker/prices.py:8`
- **What:** `_ASSIGNMENT_SALT = PRICE_EXPERIMENT_ID` is dead. The repo-wide grep finds exactly one
  occurrence — the definition.
- **Why it matters:** Dead code with a leading underscore may once have seeded assignment hashing.
  Either it should be used or removed; leaving it implies price assignment still hashes on it.
- **Owner decision needed:** remove, or restore the assignment path that used it.

### N4. `payment_state.ReauthorizationNeeded` is unreachable by design — TODO(F4)
- **Where:** `backend/src/parkingbreaker/payment_state.py:183`
- **What:** The docstring says the card hold lapses (about 7 days) before the letter is sent and that
  re-authorization must happen **before** sending, never after. It is not in `PAYMENT_TRANSITIONS`, so
  it raises `IllegalTransition` in every state.
- **Why it matters:** This is the one open gap in the money machine. A slow case can reach dispatch
  with an expired hold and no defined transition.
- **Owner decision needed:** confirm F4 is still deferred, and keep it in `ROADMAP` rather than
  silently annotating it as intentional.

### N5. `TODO(R03)` — worker loss between capture and local finish is unexercised
- **Where:** `backend/src/parkingbreaker/payment_coordinator.py:178`
- **What:** Stripe may already have captured while the local intent is unfinished; recovery against
  the same PaymentIntent is not yet exercised in the sandbox.
- **Owner decision needed:** schedule the R03 sandbox drill; do not close it by comment.

### N6. Stale docstring references to documents not in this checkout
- **Where / what:**
  - `backend/src/parkingbreaker/address_policy.py:3` — cites `build-kit/ADDRESS-RESPONSIBILITY.md`
    as its contract. **Not present.** `build-kit/` contains only `evidence/`, `fixtures/`,
    `scripts/`, `state/`.
  - `backend/src/parkingbreaker/service_policy.py:120` — cites `docs/business-strategy.md §6`.
    **Not present.**
  - `backend/src/parkingbreaker/case_service.py:1592` — cites `docs/specs/lane-c-core-jobs.md`.
    **Not present.**
  - `backend/src/parkingbreaker/appeal/packet.py:1`, `case_state.py:3`, `research/ladder.py:1`,
    `research/__init__.py:1`, `oplog/scrubber.py:4`, `oplog/__init__.py:1`, `appeal/adoption.py:1`,
    `appeal/__init__.py:1` — all cite `docs/architecture-v6.md`. **Not present** (`architecture-v8.md`
    is, and is a different chapter).
- **Why it matters:** Every payment/letter state-machine rule's stated authority is a document an
  auditor cannot open. That is why the money rules in §4 are marked `verified unverified`.
- **Owner decision needed:** either restore the v6 / address-responsibility documents to the repo, or
  re-point these docstrings at the documents that now hold authority.

### N7. `LAUNCH_ALLOWLIST` in `service_policy.py` vs the live config path
- **Where:** `backend/src/parkingbreaker/service_policy.py:203` and `config.py:187`
- **What:** Two different allowlist sources exist: the in-code `LAUNCH_ALLOWLIST` constant (Boston
  hosts) and `launch_allowlist_from_settings` (env-driven, closed by default).
- **Why it matters:** The comment says the constant "is not a default gate", but an auditor will
  reasonably ask which one wins. Only the config path is wired into `CaseServiceDeps`
  (`config.py` `build_services(... launch_allowlist=launch_allowlist_from_settings(...))`).
- **Owner decision needed:** confirm the constant is test/operator-only and can never be wired as a
  production default.

---

## 10. Citation ledger

Every source used above, with the date attached.

| Source | Kind | Verified |
| --- | --- | --- |
| `deploy/LAUNCH-ALLOWLIST.md` | repo doc | 2026-12-12 |
| `HANDOFF.md` | repo doc | 2026-12-12 |
| `docs/plans/boston-chicago-go-live.md` | repo doc | 2026-12-12 |
| `docs/operations/counsel-launch-review-2026-12-12.md` | repo doc | 2026-12-12 |
| `docs/operations/controlled-beta.md` | repo doc | 2026-11-16 |
| `docs/operations/service-mode.md` | repo doc | unverified |
| `docs/CUSTOMER-CHOICE-RULES.md` | repo doc | 2026-11-17 |
| `docs/BETA-READINESS.md` | repo doc | 2026-11-16 *(price baseline only — superseded, do not cite for price)* |
| `docs/plans/launch-to-national-readiness.md` | repo doc | unverified |
| `legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md` | repo doc | unverified |
| `legacy/docs/architecture-v8.md` | repo doc | **not used as payment authority** (deployment chapter only) |
| `https://boston.gov/.../how-appeal-parking-ticket` | official URL | 2026-12-12 (via `.gov` refresh receipt) |
| `https://parkingtickets.chicago.gov/EHearingWeb/FrequentlyAskedQuestions` | official URL | 2026-12-12 (repo doc quotes it) |
| `https://help.lob.com` (mail settings / cancellation window) | official URL | 2026-10-29 |
| `39 CFR § 121.1`; `USPS DMM 503.3.0` | regulation / standard | unverified (cited by `mail_config.py` docstring) |
| `owner decision` — 2026-10-13 restricted-scribe determination and national delegation | owner | 2026-10-13 |
| `owner decision` — 2026-10-27 ticket-age cutoff | owner | 2026-10-27 |
| `owner decision` — 2026-10-27/28/30 price/cutoff/hold record | owner | 2026-10-30 |
| `owner decision` — 20.21 AZ/NV hold | owner | unverified (no date in code) |
| `owner decision` — 2026-11-14 historical-consent override | owner | 2026-11-14 |
| `backend/src/parkingbreaker/payment_state.py` docstring (arch v6 §8.2) | in-repo docstring | unverified |
| `backend/src/parkingbreaker/returned_mail.py` docstring (arch v6 §8.3) | in-repo docstring | unverified |

---

## 11. Session record — what was changed and reverted

For transparency, since this session touched the working tree:

| Action | Result |
| --- | --- |
| Injected 24 `AUDIT-RULE` comment blocks into 4 files | **Removed.** All 4 files are byte-identical to `HEAD`. |
| `launch_cities.py` | restored to `HEAD` (15 lines removed) |
| `mail_timing.py` | restored to `HEAD` (15 lines removed) |
| `payment_coordinator.py` | restored to `HEAD` (22 lines removed) |
| `payment_state.py` | restored to `HEAD` (27 lines removed, plus 1 pre-existing comment a worker had deleted was put back) |
| `api/fakes.py`, `case_service.py`, `config.py` | **Never touched by this session.** Their diffs are pre-existing Standard-tier copy edits and survive intact. |
| `HANDOFF.md`, all `docs/`, `web/`, `deploy/` diffs | Pre-existing, untouched |
| Verification | `grep -rn "AUDIT-RULE"` across `backend/ web/ docs/ deploy/` → **0 hits** |

No executable code, value, import, or behaviour was changed by this session.

---

*Register compiled 2026-12-13. Update the relevant row when an owner decision changes a rule; do not
add a second copy elsewhere.*
