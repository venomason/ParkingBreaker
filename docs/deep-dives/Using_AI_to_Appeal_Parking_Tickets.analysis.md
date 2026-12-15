# Analysis: Using_AI_to_Appeal_Parking_Tickets

**Source transcript:** `docs/deep-dives/Using_AI_to_Appeal_Parking_Tickets.transcript.txt` (~16.5 min).  
**Format:** Debate — “procedural courier” vs “substantive curator.”

---

## What this deep dive is

A stylized argument about whether ParkingBreaker should **only route** appeals (destination, deadlines, formatting) or also **curate** narrative (strip losing excuses, warn on traps, block harmful pathways). Both sides assume: **~73% dismissals are clerical/technical**, not rhetorical legal wins; gig drivers need speed and low price; cities use **opacity + exhaustion**.

---

## Launch / product implications for the web app

### Procedural core (both sides agree)

- **OCR + issuing authority**, not city header or zip — overlapping PO boxes (San Diego city vs county vs port) kill appeals.
- **Statutory deadlines** (e.g. CA VC 40215, 21-day framing) must be computed from violation/citation structure, not geography alone.
- **Gate synthetic routing** (~200 confusing tickets) as launch gate; overlapping jurisdiction = #1 failure mode.
- **Multi-model consensus** (orchestrator + adversarial checkers) for zip, rules, deadlines — disagree → safe fail.
- **24h per-jurisdiction research reset**; ban list if mail-in path becomes non-deterministic (e.g. face-to-face only).
- **Miami-Dade demoted** — mail can schedule **Zoom court**, default + up to ~$100 extra; blind routing is a “time bomb.”

### Substantive curation (debate outcome: unresolved but product-relevant)

| Topic | “Courier” view | “Curator” view | ParkingBreaker today (repo direction) |
| --- | --- | --- | --- |
| Philly **15-day fee freeze** vs mail on day 25 | Deadline math is still “procedural” | Warn after day 11 — substantive advisory | Deadline/feasibility fail-closed before hold; city-specific copy TBD |
| San Diego **published losing excuses** | Don’t judge merits | Strip rant, elevate meter fault, prompt meter photo | Customer facts vs reading; no invented defenses |
| Weak / no-evidence cases | User owns truth; ship it | Low-odds warning; no perjury-by-formatting; proceed if user insists | Fail-closed stops before charge; attestation flows |
| Miami mail path | Ban when procedure unknown | Opinionated filter required | Chicago/Boston pins — no Miami in current allowlist |

### Economics / UX tension (may be stale vs repo)

- Debate cites **$19.99–$29.99** flat, **45-second** filing, gig-driver ICP. Current launch pricing/docs use **$25 Certified / $15 Standard (`P2500`/`P1500`)** — treat podcast dollars as narrative, not config truth.

### UPL / guardrails (strong alignment with invariants)

- Never invent broken signs or codes to “win.”
- Never guarantee outcomes; not an AI lawyer.
- Truthfulness / perjury attestations on mailed packets — passive formatting of admissions is dangerous.
- **City tricks playbook**: upfront-pay discounts that forfeit appeal rights; hidden appeal addresses.

---

## Concrete web-app takeaways

1. **Intake UI** must separate **routing confidence** (issuer match, deadline) from **customer narrative** — and never auto-upgrade weak stories into strong ones.
2. **Warnings** (late-fee zones, low evidence, risky jurisdiction) are product features, not “merit gatekeeping,” if framed as factual clocks and documented traps.
3. **Speed vs friction**: full automation at scale conflicts with evidence prompts — align with existing “stop before hold” rather than race to mail in 45s.
4. **Research refresh** UX: internal ban list when procedure shifts — matches closed allowlist / no nationwide guess.

---

## Caveats

- ASR errors (model names, city names, “Fable” etc.).
- Debate is conceptual; verify every trap against current city JSON and counsel docs before copy or allowlist changes.