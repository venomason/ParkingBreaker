# Analysis: Engineering_an_AI_Parking_Ticket_Backend

**Source transcript:** `docs/deep-dives/Engineering_an_AI_Parking_Ticket_Backend.transcript.txt` (~18 min).  
**Format:** “How to instruct GPT 6.3” backend hardening critique.

---

## Central thesis

ParkingBreaker must be a **clerical advocate** assembling compliant packets — not a **municipal judge** deciding dismiss vs uphold. Backend success = **deterministic routing** + **zero-risk wave-one cities** + **synthetic tests** on procedure, extraction, and anti-hallucination — not merit scoring.

---

## Pillar 1: Deterministic issuing-authority registry

**Problem:** Geographic / zip / “Los Angeles” grouping routes Sheriff tickets to LADOT (or similar) → returned mail → **21-day freeze lost** → late fees.

**Required behavior:**

- Registry keyed by **exact issuing agency string** on citation (LADOT PO Box 30247 vs LA County Sheriff vs Beverly Hills — separate entities).
- OCR returns **confidence**; below threshold (podcast: **95%**) → **halt**, escalation queue, **no LLM guess**.
- Output structured JSON including match confidence for API hard stops.

**Repo mapping:** `printed_destination`, OCR floor, Chicago/Boston guards, `destination_policy` — same class of bug as wrong PO box / wrong portal.

---

## Pillar 2: Wave-one city curation (user + merchant risk)

**Miami-Dade:** Mail to clerk **schedules Zoom/in-person hearing**, not written admin review → default if no-show, **+ up to ~$100** court penalties → **chargebacks** kill Stripe merchant account.

**Podcast wave-one swap:** Remove Miami; add **SFMTA** — high fines ($90–$110+), **CVC 40215** mail-in, no upfront deposit (as described).

**Philadelphia vs San Diego clocks:**

| City | Freeze / appeal window (as stated) | Mailing implication |
| --- | --- | --- |
| Philadelphia | **15-day** late-fee freeze if dispute timely; mail must be **received** | May need mail by ~day 10 given USPS transit |
| San Diego | **21-day** window; **postmark** suffices | Can mail as late as day 20 |

→ Different cron/trigger logic per city; not one “mail before deadline” function.

**Repo mapping:** Boston-first / Chicago paused allowlist is a **narrower** wave-one than SF/LA/SD/Philly — absorb the **risk pattern** (no hearing-schedule-by-mail surprises), not the SF-first city list.

---

## Pillar 3: Synthetic testing (three pillars, not guilt labels)

**Wrong:** Ground truth = “should dismiss / should uphold” → UPL, blocks user’s right to file.

**Right:**

1. **Procedural routing** — messy headers, partial OCR, overlapping names; 100% routing accuracy gate.
2. **Defense preparation quality** — strip losing excuses; elevate statutory fact (e.g. blank meter); **prompt for meter ID photo**; fail if AI declares guilt from “didn’t see sign.”
3. **Customer choice & safety** — weak case (e.g. fire hydrant, no evidence): **warn**, low confidence; if user proceeds, letter must be **strictly factual** (hardship, leniency request) — **zero fabricated facts**; deployment blocked if hallucination detected in draft vs user payload.

**Repo mapping:** `ticket-scenarios`, jurisdiction harness, Gate-1 synthetic paths — align tests to **packet + routing**, not judge outcomes.

---

## Engineering / launch checklist (from podcast)

- [ ] Issuer-primary routing with fail-closed low OCR confidence  
- [ ] No wave-one city where mail **schedules court** without explicit product support  
- [ ] Per-city deadline semantics (received vs postmark) in mail-timing  
- [ ] Synthetic: routing matrix, extraction, hallucination scanner on final letter  
- [ ] Solo-dev survival: minimize chargeback surfaces (surprise court fees)

---

## Caveats

- Framed as prompts to “GPT 6.3” — implementation is ParkingBreaker’s existing Python/Next stack, not a greenfield LLM codegen.
- Dollar amounts and city lists may not match `main` allowlist; use as architecture review themes.