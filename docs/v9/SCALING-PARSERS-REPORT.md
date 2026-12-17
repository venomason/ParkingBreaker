# Scaling office parsers and deadline rules — engineering problem statement

**Audience:** Advanced AI engineer designing a system for ParkingBreaker v9.  
**Date:** 16 December 2026.  
**Authority:** Closed [DECISION-GRILL.md](DECISION-GRILL.md) and [ONE-MIND.md](ONE-MIND.md). This document states **problem and constraints only**; it does not propose an architecture or implementation.

---

## 1. What “parser” means in v9 today

v9 separates **ticket reading** (customer citation images → structured fields, policy in `orders/reader.py`, production path gated on Gemini/clearance) from **office verification parsers**:

| Layer | Modules | Purpose |
| --- | --- | --- |
| Fetch + extract | `v9/orders/sources.py` | HTTPS GET of pinned public URLs (HTML or PDF); size/time limits; HTML visible-text or PDF page extract; document digest |
| Verify + cache | `v9/orders/offices.py` | Compare extracted sections to pinned SHA-256 digests; issuer-specific anchors/quotes; `OfficeCheck` row; LA-day + 24h freshness; forced refresh before irreversible send |
| Consumer | `orders/service.py`, `orders/worker.py`, `readiness` | `intake()` / `validate()` / `before_effect()`; live worker periodically refreshes checks |

Only issuers in `offices.REVIEWED` can produce `kind: "official"` evidence in live mode. Demo/test use `kind: "sample"` stubs and **do not** exercise live fetches in the Django suite.

**Naming:** “Office parser” here means **deterministic verification of public contest-instruction sources and quoted mail-to address**, not OCR of customer tickets.

---

## 2. Current scope and inventory (repo facts)

### 2.1 Issuers and geography

- **Market:** Los Angeles Metro (`jurisdiction` in [build-kit/issuers.la-metro.json](build-kit/issuers.la-metro.json)).
- **Five active issuers in engineering/profile:** LASD, Beverly Hills (`beverly_hills`), Santa Monica (`santa_monica`), Pasadena (`pasadena`), LADOT (`ladot`).
- **Hard exclusion:** Torrance (`torrance_outside_written_review_service`); default refusal for `issuer_not_in_allowlist`.
- **Build kit:** one market, five issuers; **no nationwide lookup** ([build-kit/README.md](build-kit/README.md)). V8 lineage: **no automatic geographic expansion**.

### 2.2 Parser implementation status

| Issuer | In `REVIEWED`? | Pinned sources (profile `review_sources`) | Observed status in repo/docs |
| --- | --- | --- | --- |
| Santa Monica | Yes (web + form PDF digests) | review.htm + initial_review.pdf | HANDOFF: **one** manual live check **matched both** documents. Worker **auto-refreshes only Santa Monica** in live mode (`management/commands/work.py`). |
| LASD | Yes (single PDF digest) | Sheriff parking PDF page 2 | HANDOFF: **one** LASD check **stopped on mismatch** (PDF address wording vs profile bureau line; code comments forbid inventing the extra line). **Not** on worker auto-refresh loop. |
| Beverly Hills | No | initial_review.pdf + city pages | HANDOFF: form **404**; **no approved live parser** |
| Pasadena | No | city parking FAQs / pay-contest URLs | HANDOFF: machine fetch **403**; letter vs form unresolved; **no approved live parser** |
| LADOT | No | LADOT adjudication + etims PDF/HTML | 30247 vs 30420 conflict; `sale_hold`; open finding **LA**; **no approved live parser** |

**Quantitative effectiveness:** **None** in repo (no accuracy %, success rates on sample citations, or scorecards). `qa/matrix.py` (18 synthetic issuer×tier×window cases) and `ops/verify` bind journey/matrix/TLS/readiness — **not** office-fetch metrics.

**Test coverage:** **Zero** dedicated tests for `offices.py` or `sources.py` in `orders.tests`. HANDOFF track 1 lists office scenarios (midnight, DST, 24h, failed refresh, timeouts, address change) as **acceptance targets**, not completed measured runs.

**Release gates:** [DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md) — office parsers **unchecked**. [OWNER-RELEASE.json](OWNER-RELEASE.json) — `"office_parsers_ready": false`.

### 2.3 Contest deadline rules (separate from office parsers)

- **Profile clock** documents 21 calendar days from issue and 14 from first delinquent notice mail date.
- **`orders/policy.py` `assess()`** still implements that shared 21/14 path plus live-only ≥15 **California business days** intake gate (`orders/business_calendar.py`).
- **Grill Q41 answer N:** contest windows are **issuer/stage-specific statutory rules**, not a single universal 21/14 formula.
- **Pass 3.1:** statutory deadline **first**; ≥15 business days remaining; intake day not counted.
- **Implementation checklist:** per-issuer statutory path — **not done** ([DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md)).

Office parsers verify **where** to mail; deadline logic decides **whether** intake/dispatch is still safe. Both must align per issuer but are implemented in different places today.

---

## 3. Business and policy constraints (closed grill)

These bound any scaling design. They are **requirements**, not recommendations.

| Constraint | Source |
| --- | --- |
| No automatic geographic expansion | Build kit / V8-LINEAGE; grill framed as **five LA metro issuers** + evidence-driven activation |
| Allowlist-only issuers | Profile `active[]`; `hard_exclusions`; unidentified agencies → refusal |
| Paid intake per issuer only when qualified | `active_for_sale[]`; Q11 **C** (five in engineering; activate per verified issuer); Q16 **C** (no fixed rollout order) |
| Verified routing before paid intake **for that issuer** | Q39 **A** |
| Global release controls + per-issuer sale list | Q21 **C**; `open_findings` (global + per-issuer) |
| Scope-specific owner authorization | Q17 **C**; immutable signed **`OWNER-RELEASE.json`** (Pass 3.4); no standing live ops from grill text alone |
| No nationwide lookup in product scope | Build kit README |
| Hybrid promise | Fulfillment + defined refunds; **no** arrival-by-deadline or dismissal guarantee unless later evidence + counsel |
| Production timing | Q44 **Y** — `PB_TIMING` per active issuer×tier route before live |
| Durable mailed destination | Q47 **Y** — `submitted_office` from provider, not profile reconstruction |
| Agency inquiries where ambiguous | Pass 2.10 (LADOT, BH, Pasadena; SM/LASD if still ambiguous) |
| Policy floor tighten-only | `V9-POLICY-FLOOR` / profile `policy_floor` |

**Implied tension for “scale”:** The product must grow **only** by adding **evidence-qualified, allowlisted issuers** with **owner-signed scope** — not by silently broadening geography or turning on parsers without activation gates. The engineering problem below is how to **operate many such issuers** without matching today’s apparent **per-issuer manual anchoring** cost, **within** those gates.

---

## 4. Engineering problem (statement)

**Goal shape (not prescriptive):** Enable ParkingBreaker to **build, verify, maintain, and activate** office instruction parsers and **issuer-accurate contest deadline rules** across **many jurisdictions** (potentially unbounded over time), while:

1. **Staying inside** allowlist + `active_for_sale[]` + `OWNER-RELEASE` + verified-routing grill rules (no automatic geographic expansion, no nationwide lookup in v9’s current product definition).
2. **Avoiding** a operating model where each new city requires the same bespoke manual work evident today (pinned digests, hand-written anchors, one-off HANDOFF notes, single SM worker refresh).
3. **Preserving** deterministic, auditable gates: mis-quoted office address or wrong deadline path must **stop** mail/charge paths (`Stop("source")`, `Stop("dead_ticket")`, readiness blockers).
4. **Supporting** ongoing **portal drift** (URL moves, PDF revisions, CMS changes, payment-vendor path changes) without silent acceptance of stale routes.
5. **Producing** evidence suitable for **implementation checklist** and **owner release** (`office_parsers_ready`, findings clearance, digest-bound artifacts).

**Core technical gaps today:**

- **Coverage:** 2/5 issuers have `REVIEWED` parsers; 3/5 blocked at fetch or lack approved logic; LASD logic exists but live behavior is mismatch-stopped and not worker-refreshed.
- **Measurement:** No live-accuracy or regression harness for office parsers; synthetic matrix does not substitute.
- **Deadline coupling:** Shared 21/14 in code vs grill requirement for issuer-specific statutory rules — unverified for expansion.
- **Activation pipeline:** No documented machine path from “parser verified” → `active_for_sale[]` → signed release scope — only policy requirements.
- **Operational asymmetry:** Only Santa Monica on automated live refresh; freshness rules apply to all issuers in readiness.

**Scale stress (problem framing):** If each issuer requires manual digest pinning, ad hoc anchors, manual HTTP probes, and owner review **per city**, the cost grows linearly with jurisdictions and with **vendor portal churn** (multiple LA agencies already use Conduent/etims-style hosts). The system must eventually answer: how does the org add issuer *N* **without** proportional manual engineering time, while still satisfying **no activation without verified routing** and **scope-specific signed release**?

---

## 5. Failure modes and external realities (observed or coded)

Facts engineers must design against:

- **HTTP denial:** 404 (BH form URL), 403 (Pasadena), non-200, wrong `Content-Type`, redirects not followed (`follow_redirects=False`), encoding not identity, 14s/5MB limits (`sources.py`).
- **Content drift:** Section digest mismatch → `Stop("source")`; SM requires unique anchor strings; LASD quote must match profile lines exactly.
- **Semantic conflict:** SM postmark vs receipt wording (HANDOFF); LASD bureau line in profile vs PDF; LADOT 30247 vs 30420; Pasadena letter vs form.
- **Stale cache:** `fresh()` tied to LA calendar day and 24h; `retry_after` 15 minutes on failure; invalidates evidence on conflict.
- **Mode split:** Live uses real fetch; demo/test bypass — **test suite green does not prove parser correctness live**.
- **Readiness:** Expects current `OfficeCheck` for **all** profile `active` issuers when run in configurations that use DB rows — parsers incomplete ⇒ systemic blockers.

**Not documented in repo as solved:** CAPTCHA, bot blocking, login walls, geo-blocked IPs, PDF encryption, scanned-image-only PDFs, JavaScript-rendered pages, rate limits beyond fixed timeouts.

---

## 6. Related systems (boundary)

| System | Relation to scaling parsers |
| --- | --- |
| `orders/reader.py` + Gemini | Reads **customer** ticket; separate clearance (`PB_OCR_PERMITTED`); not office parser |
| `orders/policy.py` `identify()` / `assess()` | Issuer ID from printed agency; deadline gate; must stay consistent with per-issuer rules when implemented |
| `PB_TIMING` JSON | Dispatch feasibility per issuer×tier; Q44 requires production values per active route |
| Lob / `submitted_office` | Verifies **provider-accepted** destination after send; does not replace pre-send office-source verification |
| `qa/matrix.py` | End-to-end **synthetic** packets; 18 keys; excludes `ladot:P2300` |
| `ops/verify` | Release rehearsal; matrix observation count **18**; no office-parser SLA |

---

## 7. Open questions (for design phase)

Do **not** assume answers; grill and repo leave them explicit.

### 7.1 Parser architecture

- How to represent an issuer’s **verified routing evidence** (URLs, excerpts, digests, quotes) so it remains **tighten-only** and bindable to profile PIN / `OWNER-RELEASE` digest?
- How to separate **machine-proposed** extraction from **owner-approved** pins (grill: manual official-source verification Q34 **A** vs automation goals Pass 1)?
- Whether one parser **family** per vendor platform (etims, city CMS) is admissible within **per-issuer** activation and Q39 **A** (“every **active** issuer”).
- How LASD-style **profile vs source wording** conflicts get resolved without inventing lines (current code refuses).

### 7.2 Portal drift detection

- What signal constitutes “same instruction, new bytes” vs “material route change” for block + re-approval (Q49 **A**: block + reapproval on destination change)?
- Cadence: LA midnight + 24h + pre-send force refresh — sufficient at scale?
- Whether worker refresh policy should be **issuer-equal** or remain SM-only while others are stale.

### 7.3 CAPTCHA / access handling

- Repo has **no** policy or code for 403/404 recovery, alternate mirrors, or human-in-the-loop fetch.
- Whether blocked fetches permanently exclude an issuer until manual inquiry (Pass 2.10) or temporary `sale_hold`.

### 7.4 Deadline-rule verification

- Source of truth for **issuer/stage-specific** statutory deadlines (Q41 **N**, Pass 3.1) vs profile `clock` vs code `assess()`.
- How to test deadline logic (border cases, holidays, notice paths) **per issuer** without live customer data.
- Interaction of deadline engine with ≥15 business-day intake gate and `PB_TIMING` feasibility.

### 7.5 Live-accuracy test harness

- What fixtures are allowed (frozen HTML/PDF snapshots vs live network in CI)?
- Metrics owner will accept for `office_parsers_ready` and findings clearance (none defined numerically today).
- Whether matrix/journey tests should incorporate **official** office evidence or remain synthetic-only.

### 7.6 Activation pipeline → `OWNER-RELEASE`

- Minimal evidence bundle per issuer to add to `active_for_sale[]` (Pass 2.7: evidence-only; Amir signs list).
- Mapping parser/deadline verification → clearing `open_findings` (LA, BH, ROUTE, TIME, DATA).
- How scope-specific release (Q17 **C**) lists issuers/routes without contradicting global `open_findings.all` behavior for live boot.

---

## 8. References

| Document | Path |
| --- | --- |
| Closed grill + Q41 | [DECISION-GRILL.md](DECISION-GRILL.md) |
| Engineering checklist | [DECISION-GRILL-IMPLEMENTATION.md](DECISION-GRILL-IMPLEMENTATION.md) |
| Index | [ONE-MIND.md](ONE-MIND.md) |
| Local facts / manual checks | [HANDOFF.md](HANDOFF.md) |
| Machine profile | [build-kit/issuers.la-metro.json](build-kit/issuers.la-metro.json) |
| Office parser code | `v9/orders/offices.py`, `v9/orders/sources.py` |
| Release template | [OWNER-RELEASE.json](OWNER-RELEASE.json) |

---

## 9. Explicit non-goals of this document

- No recommended architecture, vendor choice, or ML pipeline.
- No change to closed grill policy.
- No claim that v9 is authorized for live paid intake or geographic expansion beyond allowlist + owner release.

---

*End of problem statement.*