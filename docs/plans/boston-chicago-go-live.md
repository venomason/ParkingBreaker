# Boston + Chicago paid launch — readiness playbook

**Scope:** Paid intake for **Boston, MA** and **Chicago, IL** only. **Saugus** remains Gate-1 qualification, not a launch city. **National** intake stays closed.

**Pricing:** **$25** Certified (`P2500`) — tracked path with automated resend. **$15** Standard (`P1500`) — deliberate **no-guarantee** Ordinary First-Class (no tracking, no resend, no delivery guarantee); offered only when `PB_OFFER_STANDARD_MAIL=1` after terms match [counsel-launch-review §2](../operations/counsel-launch-review-2026-12-12.md). Runtime default keeps Standard **off**.

**Today:** The live API defaults to a **closed** allowlist (no issuer is served). Opening either city is an **owner decision** with explicit env vars — see [deploy/LAUNCH-ALLOWLIST.md](../../deploy/LAUNCH-ALLOWLIST.md).

---

## 1. Engineering status (2026-12-12)

| Area | Status | Evidence |
| --- | --- | --- |
| Full backend + lint suite | Green on consolidation tip | `make check` **15,080** passed — `/var/tmp/pb-s5-make-check-post-debt.log` |
| Kit / qual / web / Playwright / offline Saugus | Green | [sprint-5-handoff.md](../verification/sprint-5-handoff.md) |
| Boston city data | `active`, P.O. Box **55800**, mail policy excerpt | `backend/data/cities_2x/us-ma-boston.json` |
| Chicago city data | `paused`, appeal address **`unverified`** | `backend/data/cities_2x/us-il-chicago.json` |
| Chicago lockbox refusal | Wired (`6289`, `88298`) | `case_service._refuse_payment_address` |
| Chicago OCR ≥ 0.90 vs customer-directed | `chicago_blocks_system_destination` on SYSTEM_VERIFIED save in `case_service._destination_address` | `test_sprint5_launch_readiness` |
| Boston tow/boot/impound | Pre-hold fail-closed stop before research, hold, capture | `test_boston_launch_guards.py` |
| Standard ($15) tier | Off by default; no-guarantee First-Class; `PB_OFFER_STANDARD_MAIL=1` enables after terms aligned | `config.standard_offered_from_settings`; counsel §2 |
| Closed pre-launch default | Empty `PB_LAUNCH_ALLOWLIST` → exclusion before research | `config.launch_allowlist_from_settings`, `prehold.run_prehold` |
| Hosted Gate-1 (Saugus) | Not run | **[EXTERNAL: Amir]** |

---

## 2. City-specific launch rules

### Boston

- **Official mail:** City of Boston, **P.O. Box 55800**, Boston, MA **02205** (by-mail appeal on [boston.gov](https://www.boston.gov/departments/parking-clerk/how-appeal-parking-ticket)).
- **Engineering:** Fail-closed filing research; city record + tests (`test_known_sources`, `test_research_jurisdiction`). A towed/booted/impounded ticket stops before any hold (`IntakeStop.TOWED_OR_IMPOUNDED`).
- **External before flip:** Archive a fresh `.gov` capture for deadline/towed wording — [boston-gov-appeal-refresh-2026-12-12.json](../verification/boston-gov-appeal-refresh-2026-12-12.json) (2026-12-12 fetch).

### Chicago

- **Official eHearing FAQ** describes correspondence / in-person / virtual contests and **7-day** (ticket) vs **21-day** (NOV) windows. It does **not** publish a mailing address for correspondence appeals ([FAQ](https://parkingtickets.chicago.gov/EHearingWeb/FrequentlyAskedQuestions)).
- **Launch mode:** Expect **customer-directed** destination (`CUSTOMER_DIRECTED_UNVERIFIED`) with disclosure/consent — not system-verified city JSON address (still `unverified`).
- **Engineering:** OCR floor **0.90** for any **system** destination from ticket/research; lockboxes refused; 10-digit ticket on PDF pages per sprint spec (verify in filing/packet tests).
- **External before flip:** Counsel/Amir sign-off on Chicago consent copy and on Standard as a deliberate no-guarantee tier (not “capture-on-submit” ambiguity) — [counsel-launch-review](../operations/counsel-launch-review-2026-12-12.md) §1–§2; [post-sprint-5-plan.md](post-sprint-5-plan.md) §5.

**Policy tension (resolved for operators):**

- Code constant `LAUNCH_ALLOWLIST` in `service_policy.py` lists **Boston hosts only** so tests and accidental wiring never serve Chicago without a deliberate env allowlist.
- **Production two-city open** uses `PB_LAUNCH_ALLOWLIST` including Chicago hosts **only after** owner approves Chicago customer-directed launch.

---

## 3. Remaining engineering before go-live

### 3.1 Re-verify on current `main` (after allowlist/closing commits)

```bash
export TMPDIR=/var/tmp/pb-qual-tmp && mkdir -p "$TMPDIR"
cd /home/ghostmonday/Desktop/ParkingBreaker-Codebase
python3 build-kit/scripts/kit.py doctor
make qualification-check
make web-check   # never concurrent with another Next build
cd backend && uv run pytest tests/test_sprint5_launch_readiness.py tests/test_launch_allowlist.py tests/test_config.py -q
```

Re-run full `make check` if any production code changed since `/var/tmp/pb-s5-make-check-post-debt.log`.

### 3.2 Optional: ticket OCR confidence on Chicago SYSTEM_VERIFIED

Today the save path passes `ocr_confidence=None`, so Chicago never auto-saves SYSTEM_VERIFIED until ticket-reading supplies a ≥0.90 floor (future wire from intake observability).

### 3.3 Deploy composition

Document in runbooks:

- `NEXT_PUBLIC_LIVE_API=1` at **build** time for production pricing UI (VF-pw note).
- `PB_PROVIDER_MODE=live`, `PB_ALLOW_LIVE=1`, live Stripe/Lob secrets, webhook secrets on standing host.
- Caddy private routes + SupportComms if using `PB_SUPPORT_INTAKE_SECRET`.

---

## 4. Owner flip sequence (two cities)

**Do not** raise `PB_PAID_COHORT_CAP` to “open the site.” Cap `0` or `1` is a separate admission decision ([LAUNCH-ALLOWLIST.md](../../deploy/LAUNCH-ALLOWLIST.md)).

1. **Sign-offs:** Boston `.gov` refresh filed; Chicago consent/capture policy; standing host alert + restore drills; live keys and Chase settlement (R07 packet).
2. **Set API env (example):**

```bash
PB_LIVE_ALLOWLIST_OVERRIDE=1
PB_LAUNCH_ALLOWLIST=boston.gov,www.boston.gov,cityofboston.gov,chicago.gov,parkingtickets.chicago.gov
# Standard ($15) stays OFF until counsel approves no-guarantee terms (tracking/resend/delivery disclaimed):
# PB_OFFER_STANDARD_MAIL=1
# Optional first cohort: PB_PAID_COHORT_CAP=1 and PB_PAID_INTAKE_ID=case_<32hex>
```

3. **Boston-only soft open (optional):** Omit `chicago.gov,parkingtickets.chicago.gov` until counsel approves Chicago.
4. Restart API; confirm `/api/health` shows intended revision and `mode=test|live` as planned.
5. Smoke: Boston ticket → verified mail offer; Chicago ticket → research/city rules → customer-directed disclosure path; Saugus and NYC still excluded.
6. Monitor: 72h Lob hold-and-escalate, webhook backlog, empty allowlist **not** regressing on redeploy.

---

## 5. Explicit non-goals for this launch

- Nationwide allowlist (`PB_NATIONWIDE_INTAKE_OVERRIDE` is **refused** in live mode).
- Saugus paid traffic (qualification hosts only).
- Hosted Saugus filing pair as a substitute for Boston/Chicago smoke (still required for [ROADMAP](../ROADMAP.md) seven gates / Gate-1 evidence).

---

## References

- [deploy/LAUNCH-ALLOWLIST.md](../../deploy/LAUNCH-ALLOWLIST.md)
- [five-sprint-build-plan.md](five-sprint-build-plan.md) §3.2
- [post-sprint-5-plan.md](post-sprint-5-plan.md)
- [HANDOFF.md](../../HANDOFF.md)
- [BETA-READINESS.md](../BETA-READINESS.md)