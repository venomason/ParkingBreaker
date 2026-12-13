# Owner-wall handoff — Boston + Chicago readiness (2026-12-12)

**Branch:** `exec/boston-chicago` @ `5572049` · **Worktree:** `/var/tmp/pb-boston-chicago-exec`
**Base:** `main` @ `19b209d` (4 commits ahead; main repo untouched)
**Engineering state:** Phases 0-3 complete. Phase 4 is this document.

This handoff does **not** authorize live keys, live mail, live capture, free beta or `R07`.
`docs/plans/launch-to-national-readiness.md` Phase H is the owner wall and the agent does not
cross it.

---

## 1. What changed

| Commit | Change |
| --- | --- |
| `155c86d` | Restored green `make check`; hardened the live allowlist override; documented 4 env vars; removed `towed_ticket_stop` |
| `9f5d0ca` | Chicago OCR printed-destination lane end to end |
| `a5d8bdb` | Closed pre-launch allowlist tests; policy-record comment clarified |
| `5572049` | Refreshed the launch API contract fixture |

### Phase 0 — the tree was red

`ruff format --check` failed on `backend/tests/test_pricing_http.py`, so `make check` broke at
lint before any test ran. Reformatted.

**Live allowlist override bug (security-relevant).** `launch_allowlist_from_settings` tested only
for the *presence* of `PB_LIVE_ALLOWLIST_OVERRIDE`, so `0`, `false`, `no` and `off` all **opened** a
live allowlist instead of closing it. Now requires the exact value `1`. Verified:

```
override=None   -> REFUSED      override='0'     -> REFUSED
override='1'    -> boston.gov   override='false' -> REFUSED
override='no'   -> REFUSED      override='off'   -> REFUSED
```

### Phase 1 — Chicago OCR destination lane

Chicago `SYSTEM_VERIFIED` was **unconditionally refused**: `_destination_address` passed a literal
`ocr_confidence=None` into `chicago_blocks_system_destination`, so `chicago_appeal_address_eligible`
always returned `False` and no origin — web, seed or OCR — could ever be promoted.

The lane reuses the **existing** `printed_directions` channel (`ticket_vision.py:326`), which is
additive and outside the closed 11-field `TicketField` set. `TicketFactBinding` and
`CLOSED_FIELD_VERSION` are untouched; no persisted confirmation changes on replay. A test pins
`CLOSED_FIELD_VERSION == "ticket-fact-binding-v1"` and `len(LITERAL_FIELD_ORDER) == 11`.

Producer → consumer chain, no new manual address-entry UI:

```
photo upload -> request_reading(directions=True) -> printed_direction_suggestion
  -> claim.result_json -> printed_destination guards -> persisted evidence
  -> PrintedInstructionReview (existing photo_refs + confirmation_id binding)
  -> _destination_address -> SYSTEM_VERIFIED + TICKET_PRINTED_ADDRESS
```

`printed_destination.py` requires **every** deterministic guard, because a confidence score is not
proof (`CUSTOMER-CHOICE-RULES.md`):

1. legible state only, never partial/unreadable;
2. confidence ≥ `CHICAGO_OCR_FLOOR` (0.90);
3. an explicit contest-by-mail marker in the verbatim text;
4. a complete Chicago `606xx` `IL` address, not payment lockbox `6289` / `88298`;
5. binding to the exact uploaded image digest plus the customer's confirmation.

`EvidenceKind.TICKET_PRINTED_ADDRESS` was added to `DETERMINISTIC_EVIDENCE_KINDS` so a
`DestinationDecision` can carry `SYSTEM_VERIFIED` with ticket-derived evidence.
`address_policy.py` is **not** in `guard-freeze.json`.

**Backward compatibility:** `printed_directions` items gained an *optional* per-item `confidence`.
A stored reading predating it reads as `None` and fails the floor cleanly; the copied text is still
returned, so the existing `PrintedInstructionReview` flow is unchanged. Verified:

```
legacy row (no confidence)  -> ('Contest by mail', None)   # text kept, promotion refused
confidence 0.95             -> ('Contest by mail', 0.95)
two pages, weakest governs  -> ('A\nB', 0.6)
confidence out of range     -> ('X', None)
bool confidence (rejected)  -> ('X', None)
extra unknown key           -> (None, None)                # still a refusal
```

### Phase 2

- `prehold.run_prehold(closed_by_allowlist=True)` had **zero** tests. Added four: empty allowlist
  stops before issuer resolution; a private notice still reports its own product-scope reason; a
  named allowlist is unaffected; `None` (nationwide) is not refused by the closed flag.
- `policy_record` comment clarified; the fingerprint `02d91b2a…` is unchanged.

---

## 2. Verification evidence

| Gate | Result |
| --- | --- |
| `ruff check` | clean, 559 files |
| `ruff format --check` | clean, 559 files |
| `mypy` | clean, 559 files |
| `pytest` | **15,139 passed, 0 failed** (`/var/tmp/pb-exec-fullsuite2.log`) |
| `research_campaign.py --self-test` | `routing_self_test_passed: true`, `provider_called: false` |
| `vision_campaign.py --self-test` | `passed: true`, `provider_called: false` |
| `kit.py doctor` | `workspace_ready: true` |
| Freeze hashes | unchanged before and after every phase |

Pass count verified by counting progress characters against collected tests (15,139 dots, zero
`F`/`E`/`s`/`x`), because pytest's summary line was lost to buffering.

Freeze files unchanged throughout:

```
09555187…  research/support.py            98feed0b…  research/findings.py
abb1f902…  research/procedure.py          c5a1b3a0…  research/route_requirements.py
```

**Not run:** `make web-check` (deferred for `web/` isolation), Playwright matrix, hosted gates.

---

## 3. Owner decisions and blockers

### 3.1 Refund liability changed — counsel decision required

Promoting an OCR-printed address to `SYSTEM_VERIFIED` moves liability **onto us**. Under
`address_policy`, a `SYSTEM_VERIFIED` destination that proves wrong carries an **unconditional full
refund** (`unconditional_full_refund`, `Responsibility.OUR_ERROR_FULL_REFUND`) — it survives even
when another fault of ours also appears. A `CUSTOMER_DIRECTED_UNVERIFIED` address carried
`CUSTOMER_DIRECTED_ADDRESS_EXCLUSION` instead.

A wrong address read from the customer's own ticket now costs a full refund rather than being
excluded. This is the intended trade — Chicago can actually launch — but it is a money-semantics
change, not an engineering detail. **Counsel should confirm.**

### 3.2 Boston still has no hosted filing pair

Every ROADMAP gate is qualified against **Saugus**. `boston-chicago-go-live.md` §5 states the Saugus
pair is not a substitute for Boston smoke. Boston needs its **own** hosted filing pair — a second
Gate-1, not a reuse. Boston city data is `active` with a `complete` address (P.O. Box 55800, Boston,
MA 02205).

### 3.3 Chicago city address is still `unverified`

The OCR lane covers only a destination **printed on the customer's own ticket back / Notice of
Violation / contest envelope**. `backend/data/cities_2x/us-il-chicago.json` remains `status: paused`
with `appeal_mail_address.status: unverified`. A web/seed-derived Chicago address is still refused
by design.

### 3.4 `make check` must be run after merging

The venv is an editable install pointing at the **main repo**, so `uv run pytest` resolves there, not
to this worktree. Everything reported here was run with an explicit `PYTHONPATH` override against
this branch. Run `make check` after merging to get a literal green.

### 3.5 Deferred for `web/` isolation

- `web/lib/ticketFieldCopy.ts`: `TICKET_LITERAL_LABELS_PLAIN` is `Record<string, string>`, so a
  typo'd key compiles clean and yields `undefined` at runtime (confirmed with `tsc --strict`).
  Should become `Record<TicketLiteralFieldName, string>`. Assigned to the UI agent.
- `formatAppealStepForDisplay` is exported and never imported.
- `web/lib/api-types.ts` is now stale: `TicketReadingSnapshot` gained an optional nullable field.
  Web never reads `printed_direction_*`, so nothing breaks, but run `npm run api-types`.

### 3.6 Unchanged external blockers

Hosted window + spend; live keys and `PB_ALLOW_LIVE=1`; physical Android + iPhone; real Resend
delivery and expiry; named responder acknowledgement within five minutes; verified off-host backup
and isolated restore; counsel sign-off; signed `R07` activation.

---

## 4. What is still required before Boston or Chicago can open

1. Counsel decision on §3.1.
2. Boston hosted filing pair (§3.2).
3. Merge `exec/boston-chicago` and run `make check` + `make web-check` (§3.4, §3.5).
4. Regenerate `web/lib/api-types.ts` (§3.5).
5. All ROADMAP gates, unchanged by this work (§3.6).

The seven ROADMAP gates remain **open**. This work makes Chicago reachable in principle; it does
not open either city.
