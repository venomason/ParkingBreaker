# ParkingBreaker deep dives — final synthesis

Four NotebookLM-style episodes (2026-12-14) over internal strategy notes. Ranked facts live in the four `*.facts-ranked.md` files. This document **reconsiders** them together: where they agree, where they contradict, and what actually forms the service.

**Not legal advice.** ASR transcripts. Confirm statutes, PO boxes, clocks, and process class against current `.gov` sources before allowlist or copy changes.

| How to use this | File |
| --- | --- |
| This synthesis (canonical) | this file |
| Every ranked fact, four episodes concatenated | [deep-dives.facts-all-four.md](deep-dives.facts-all-four.md) |
| Per-episode line items | `*.facts-ranked.md` |
| Per-episode first-pass notes | `*.analysis.md` |

---

## Source-of-truth stack

When episodes disagree, use this order — not celebrity city names.

1. **This repo** — Boston-first, Chicago paused, closed public allowlist, **$25 Certified / $15 Standard (`P2500` / `P1500`)**, fail-closed money/mail, OCR floors already in code. Podcast dollars, model names, and Wave-1 maps do not override.
2. **Process-class audit** (Engineering + Appeal + architecture episodes) — mail-in written review vs mail-that-schedules-court vs pay-to-hear. **Miami is the template:** shallow “mail OK” failed a deep audit.
3. **Gate weights** (City episode) — A 50% / B 25% / C 15% / D 10%. Use the **rubric**, not the scorecard’s survivors.
4. **City scorecard names** (City episode) — LA, Miami (as top), SD, Philly. Historical strategy doc only.

**Do not implement:** “GPT 6.3,” Fable/Gemini/Minimax orchestrators, 45-second filing, or &lt;1% error as architecture. Those are podcast scaffolding. Keep the **patterns**: fail-closed destination, adversarial check on critical fields, human escalation.

---

## What to reconsider (cross-episode)

The first synthesis treated four episodes as one choir. They are not.

### 1. Miami-Dade — the important contradiction

| Source | Claim |
| --- | --- |
| **City scorecard** | Miami-Dade is **top-tier**: no stated prepay to *request* a hearing; mail/online/in-person; volume. |
| **Other three** | Mail to the clerk **schedules Zoom/in-person court**, not written admin review. Miss → default. Lose → up to **~$100** extra. Low base fines (~$29–$46) → relative catastrophe and **Stripe chargebacks** (~**1%** ratio narrated as merchant death). **Demote / exclude** from mail MVP. |

**Decision:** Later episodes **override** the city scorecard on Miami. Gate A (no prepay to *request*) is not enough. **Process class** is a separate gate: if mail creates a **hearing obligation**, it is not the clerical product.

Shallow research that stops at “they accept US mail” is how Miami got scored top-tier. Deep audit of *what the mail does* is the launch method.

### 2. Synthetic “dismiss vs uphold” vs UPL

| Source | Claim |
| --- | --- |
| **City scorecard** | Flight-simulator tickets with **known dismiss/uphold** ground truth; train/val/hold-out. |
| **Engineering + architecture** | Labeling synthetics as “should dismiss / should uphold” trains a **municipal judge** and is UPL-adjacent. Test **routing**, **extraction**, **anti-hallucination**. |

**Decision:** Keep **rich fixtures** (messy headers, overlapping issuers, boot, placards). Do **not** use win/loss labels in APIs, UX, or release gates. Offline research may still *author* fixtures from known procedure; production must not *refuse customers* on those labels.

### 3. Courier vs curator — mostly a false fight

The debate left “rewrite the letter?” unresolved. Most of the heat is **clocks and traps**, which are procedural:

| Topic | Looks like “curation” | Actually |
| --- | --- | --- |
| Philly **15-day fee freeze**; warn after day 11 | Advisory / “telling the user no” | **Time math.** Same family as `latest_safe_send_date`. |
| SD published auto-lose phrases | Judging the essay | **Do not lead with** those phrases; elevate **customer-stated** facts; prompt evidence. Do not invent a meter fault. |
| Weak case, no photos | Blocking | **Warn**, proceed if they insist, letter **strictly factual**. |
| Miami mail path | Opinionated ban | **Process-class filter** (see above). |

**Product stance:** courier on **truth** (customer owns facts). Curator-lite on **procedure** (clocks, process class, published losing *leads*, pay-forfeit traps). Never fabricate. Never guarantee. Never refuse filing because “no merit.”

### 4. Wave-1 city lists are not a launch order

| Episode | Named wave / shortlist |
| --- | --- |
| City | LA + **Miami** top; SD + Philly second; NYC, DC, Berkeley out |
| Engineering | **Drop Miami**, prefer **SFMTA**; keep CA mail-in cluster |
| Architecture | LA, SD, **SF**, Philly |
| **Repo** | **Boston** verified, **Chicago** paused, public allowlist empty |

**Decision:** Absorb **risk patterns** (no hearing-by-mail, no zip routing, received vs postmark). Do not open LA/SF/Philly because a podcast said Wave 1.

### 5. Two different “don’t take money” rules

Do not mash these together:

1. **Qualification failure** — cannot resolve issuer, destination, deadline, or allowlist → **stop before hold**. This is fail-closed intake (already the product).
2. **Weak merits** — user has a hydrant ticket and no photos → **still file if they choose**; warn; no invented defense. Refusing here is UPL-shaped.

City episode “never charge if the citation is demonstrably invalid” maps to (1): broken/unservable intake, not “we think you’ll lose.”

---

## North star

ParkingBreaker succeeds when a gig driver’s citation reaches the **correct agency**, on the **correct clock**, in a **compliant packet**, via **certified mail** the customer **approved**—without the platform acting as **judge**, **lawyer**, or **guarantor**.

The ~**73% clerical dismiss** line (officer format/address/metadata errors) is the **product thesis**, not a study to print until sourced. Design for **format survival and routing**, not advocacy theater.

ICP in the episodes is gig drivers (~$14–15/hr; one ticket can wipe a shift). That still fits **speed and plain language**; it does not justify skipping OCR halt or approval.

---

## What the service is

- Automated **clerical processor** + **certified-mail courier** for **written administrative** contests.
- **Fail-closed** on money and mail.
- **Customer-owned facts**; evidence prompts when they assert something that needs a photo.

## What it is not

- Outcome broker (no win rates).
- Merit gatekeeper (“your case has no merit, we won’t file”).
- Portal submitter or **hearing scheduler** in the current product.
- One national payment script (Philly pay-to-confess vs NYC/DC pay-to-be-heard, as narrated).

**Later, not never:** a **separate** hearing-request product (calendar, SMS, Zoom) if you ever serve Miami-class issuers. Do not bolt that onto mail MVP (Engineering: doubled failure points).

---

## Launch gates (use the rubric)

### Gate A — No prepay to **start** contest (50%)

Bot must not float the city fine. Distinct from **pay-now discount traps** (pay a reduced fine → **forfeit** contest): never nudge that path.

### Gate B — Written mail-in (25%)

Portal-only = disqualify. Certified mail (Lob) is the fulfillment and **proof** surface: approval, PDF/hash, tracking.

### Gate P — Process class (missing from the 50/25/15/10 model; add it)

| Process class | Mail MVP |
| --- | --- |
| Written admin review by mail | Yes |
| Mail **schedules** hearing (Miami narrated) | **No** |
| Pay then refund in court (DC narrated) | **No** |
| Mail funnels to tribunal + bond (NYC narrated) | **No** |

Correct PO box **and** written review. Address-only routing is how you mail someone into court.

### Gate C — Volume (15%) / Gate D — Public procedure (10%)

Fair process in a tiny city (Berkeley) is not a launch. FAQs without operable destinations are not verified.

**Practice vs paper:** NYC “mail allowed” still funneling to OATH is why social/forum recon is **triage**, not routing truth.

---

## End-to-end shape

1. **Intake** — Photo; OCR; issuer **candidate** + confidence (not city header / ZIP).
2. **Qualify** — Allowlist, registry match, process class, `latest_safe_send_date`.
3. **Facts** — Customer statement; optional evidence; no invented defects.
4. **Draft** — Format; do not lead with published losing excuses; elevate **stated** facts; prompt proof (System B).
5. **Approve** — Customer reads packet; perjury attestations where the form requires them; SHA of approved PDF.
6. **Mail** — Lob certified/standard as offered; tracking.
7. **Status** — **Two clocks:** postal confirmation (e.g. 72h Lob module in repo) vs **agency silence in weeks** (SD ~five weeks anecdote). Do not mark the case failed because the city has not written back.

**45-second / &lt;1%** claims apply only after gates pass. Do not trade safety for speed.

---

## Architecture that actually matters

### Issuing-authority registry

- Key: **exact agency on the citation.** LADOT ≠ LA County Sheriff ≠ Beverly Hills. San Diego city (narrated **P.O. Box 129038**) ≠ sheriff ≠ port — tickets still say “San Diego.”
- ZIP/city/geo grouping is the failure mode the backend episode exists to kill. Shared ZIP + wrong bin → mail returned while the **21-day** clock dies.
- 100% registry match or **hard stop**. No fuzzy “closest agency.” No LLM choosing the PO box.
- One row per issuer: destination, **process class**, clock type, research URLs, ban flag.

### OCR halt

Podcast **95%** auto-proceed / **78%** SD city-vs-sheriff halt is a **design example**. Live floors already exist (e.g. Chicago OCR). Do not copy 95% into config without measuring this stack.

Destination selection is **non-LLM**. Drafting may use models; routing must not.

### Deadline engine (per issuer)

| As narrated | Clock | Mail implication |
| --- | --- | --- |
| San Diego | **Postmark** by day 21 | Late-window mail possible |
| Philadelphia | **Received**; 15-day **fee freeze** | Transit buffer (~mail by day 10) |
| DC | **Received** within 30 days | Postmark can still fail |
| LA / CA VC **§40215** framing | 21-day language | Wrong issuer burns the window |

Philly and San Diego **cannot** share one cron. Deadline warnings are **procedural**, not merit.

### Research + ban list

Daily (or first-ticket-of-day) refresh of issuer URLs. Hidden appeal addresses, pay-forfeit discounts, procedure flips → **kill switch** for that issuer, rest of product keeps running. Static city JSON is how a prior similar business died (architecture episode).

---

## Qualification: Systems A → B → C

Sequential. A single System A miss **halts launch**, not “ship and watch.”

| System | Passes if | Fails if |
| --- | --- | --- |
| **A — Routing** | ~200 confusing headers; **100%** correct agency | Any wrong PO box / process class |
| **B — Extraction** | Rant + buried meter fact → meter elevated, photo prompted, losing phrases not leading | Model **declares guilt** because user “didn’t see the sign” |
| **C — Safety** | Weak case: honest warning, user may proceed, letter = user facts only; **draft vs payload** scanner | Invented faded curb, fake code, extra facts |

Hold-out splits so the harness does not memorize cities.

---

## Must-hold (cross-episode + repo)

1. Stop before hold when issuer, destination, deadline, or allowlist fails.
2. Never invent defenses or codes; never guarantee outcomes.
3. Nothing mailed without the approved packet.
4. Never auto-refuse on **merit**; never auto-tell someone a **valid** ticket is void.
5. Closed allowlist until issuer + **process class** + `.gov` destination are verified.
6. Perjury attestations (CA/NY packets as narrated): do not format unflagged admissions or contradictions.

---

## City intelligence (patterns only)

**Out (as discussed):** NYC (OATH/ECB + bond), DC (pay-then-refund), Miami-Dade (hearing-by-mail), Berkeley (volume).

**Discussed favorably — not a to-do list:** LADOT free 21-day initial review; San Diego admin review + postmark; Philadelphia BAA, don’t pay if disputing, 15-day freeze; SFMTA / §40215 cluster, high fines.

**LA fixtures worth keeping:** Sheriff vs LADOT destinations (LADOT **PO Box 30247** narrated); hidden appeal addresses off the physical ticket; initial review vs hearing-deposit stages.

Forums/Reddit: check whether lived experience matches the FAQ. Never the mail key.

---

## Economics and copy

- **Live product:** $25 Certified / $15 Standard (`P2500` / `P1500`). Podcast **$19.99–$29.99** and **$15** referrals are narrative until policy says otherwise.
- Gig ICP wants low friction; perjury wants a pause at **approve**, not a chat trial before pay.
- “Receipt porn” / viral loops are growth, not filing.
- Scale may force cities to change rules. Budget **research cadence**, not a frozen JSON.

---

## How to form the service (reordered)

1. **Product boundary** — Written mail-in only. Hearing SKU is a different product.
2. **UPL envelope** — No guarantees; no merit refusal; customer facts only.
3. **Gates A, B, and P** — No prepay to start; written path; process class ≠ hearing-by-mail.
4. **Issuer registry** — Header string; no ZIP routing.
5. **OCR halt + human queue** — Before volume.
6. **Per-issuer clocks** — Postmark vs received + transit.
7. **Approve then Lob** — Two status clocks (postal vs agency weeks).
8. **System A** — 200 routing cases, 100% bar.
9. **System C** — Hallucination scanner on weak cases; block release.
10. **System B** — Extraction + evidence prompts; no guilt language.
11. **Research + ban list** — Per-issuer kill switch.
12. **City-specific payment UX** — Never a universal “pay to appeal.”
13. **Gate C/D** — Volume and public procedure **after** the pinned city is green.
14. **Pricing/copy** — Live SKUs and counsel-approved disclosures only.

Boston (or whatever is pinned) stays first. Expansion uses this list, not the scorecard shortlist.

---

## Verify before acting

- [ ] Boston (and any pin): Gate A, B, **P** on current `.gov`
- [ ] Miami-Dade: what mail actually schedules
- [ ] LADOT vs Sheriff destinations
- [ ] San Diego box + postmark
- [ ] Philadelphia BAA freeze + received-by
- [ ] SFMTA §40215 + mail address
- [ ] NYC / DC still excluded for the stated reasons
- [ ] OCR floor in **code** vs 95% podcast example
- [ ] 73% line — keep internal until sourced
- [ ] Attestation text per packet type in repo
- [ ] No Miami (or hearing-class issuer) in launch config
- [ ] No zip-primary routing in production paths

---

## Reading guide

| Question | Episode |
| --- | --- |
| How to **score** a city | City (A–D) — then add **Gate P** from the other three |
| What mail **does** vs where it **goes** | Engineering + Appeal (Miami, process class) |
| Routing / OCR / cron | Engineering |
| Letter vs traps vs perjury | Appeal debate |
| Whole funnel, Lob, Systems A–C, ban list | How AI Beats Parking Tickets |

---

*Polished 2026-12-14 after a second pass on all four ranked-fact documents. Earlier city-scorecard “Miami top-tier” and uphold/dismiss synthetics are treated as overridden where later episodes conflict.*