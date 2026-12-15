# Deep dives — clustered facts (four episodes)

**Canonical judgment:** [`DEEP-DIVES-FINAL-SYNTHESIS.md`](DEEP-DIVES-FINAL-SYNTHESIS.md) (reconsidered Miami, synthetics, courier/curator, Wave-1 vs repo). This file is a **cluster index** only.

**Sources:** four `*.facts-ranked.md` files (285 raw → **98** clusters). Verbatim lists: [`deep-dives.facts-all-four.md`](deep-dives.facts-all-four.md). Not legal advice.

## Executive summary

1. **Allowlist:** Gate A = no prepay to open contest; Gate B = written mail-in accepted — disqualify prepay-only, portal-only, and “mail schedules court” jurisdictions until product supports them.
2. **Routing:** Issuing-authority registry from citation header; OCR sub-threshold → hard stop; overlapping PO boxes / issuers are the #1 failure mode.
3. **Scope:** Clerical processor + certified mail (Lob); no outcome guarantees; no merit gatekeeping (UPL); zero hallucinated facts on perjury attestations.
4. **Clocks & traps:** Per-city deadline semantics (received vs postmark); Philly pay-forfeit vs NYC/DC pay-to-hear framing; Miami-Dade hearing penalties; pay-early discount forfeits appeal.
5. **Quality & ops:** Synthetic gates on routing, extraction, and hallucination — not “dismiss vs uphold” labels; daily jurisdiction refresh + internal ban list; agency turnaround in weeks.

---

## Tier 1 — Must shape MVP / service core

1. **Gate A (50% weight in city model):** initial appeal must be possible **without paying the fine upfront**; prepay blocks hold-then-mail automation and is framed as a paywall on presumption of innocence.  
   *Sources: City#1–4 · Appeal#9 · Beats*  
   *Service lever:* Hard allowlist; stop intake when prepay is required to start contest.

2. **Gate B (25% weight):** jurisdiction must accept **mailed or written** appeals; **portal-only** disqualifies.  
   *Sources: City#2 · Appeal#9 · Beats*  
   *Service lever:* Closed allowlist; mail destination tied to verified written contest path.

3. **Product scope:** automated **mail-in administrative contest** packets — not court appearance / hearing scheduling in wave one.  
   *Sources: Backend#1 · Backend#23–24 · Beats#4*  
   *Service lever:* No Zoom/hearing obligations from default mail flow.

4. **UPL boundary:** no outcome guarantees; platform must not act as **municipal judge** (score guilt, refuse “no merit” cases, or train synthetics on dismiss/uphold merit labels).  
   *Sources: Backend#2–4 · Appeal#14 · Beats#2–3*  
   *Service lever:* Warnings + user choice to file; customer-supplied facts only.

5. **~73% dismissals** (cited) attributed to **officer clerical/technical errors**, not rhetorical legal wins — thesis is bureaucratic friction removal.  
   *Sources: Appeal#3 · Beats#5 · Backend (clerical advocate)*  
   *Service lever:* Invest in OCR, routing, deadlines, packet compliance. [verify statistic]

6. **Issuer-primary routing:** replace zip/city/geo grouping with **deterministic issuing-authority registry** keyed on **exact agency on citation**; LA Sheriff ≠ LADOT ≠ Beverly Hills, SD city vs county vs port PO boxes differ.  
   *Sources: Backend#5–16 · Appeal#15–17 · Beats (registry)*  
   *Service lever:* DB lookup + alias table; city field non-authoritative for mail.

7. **Routing failure harm:** misdirected mail → missed **statutory freeze** (e.g. 21-day LA framing) → late fees and lost appeal rights.  
   *Sources: Backend#6–11 · City#11*  
   *Service lever:* Fail-closed; treat wrong PO box as P0.

8. **OCR confidence halt:** structured JSON with confidence; reads below threshold (discussion: **95%**) → **programmatic stop** and human queue — **no LLM guess** on issuer or deadline when clocks run.  
   *Sources: Backend#18–22 · Beats*  
   *Service lever:* Middleware guard before hold and Lob submit. [verify threshold]

9. **Synthetic routing gate:** ~**200** deliberately confusing tickets; **zero tolerance** on wrong agency (System A).  
   *Sources: Appeal#15 · Backend#17 · Beats · City#14*  
   *Service lever:* Release gate before new allowlist entries.

10. **Synthetic anti-judge:** tests for **procedural routing**, **defense extraction** (strip losing excuses, prompt evidence), and **anti-hallucination** on final letter — **not** ground truth “should dismiss/uphold” as production labels.  
    *Sources: Backend (pillars) · Appeal#31–35 · Beats (Systems B/C) · City#14–15*  
    *Service lever:* Harness asserts packet safety and routing, not guilt.

11. **Physical certified mail** as primary fulfillment; portals described as black boxes (limits, crashes, no timely-proof).  
    *Sources: City#5–6 · Beats (Lob, certified)*  
    *Service lever:* Approval before mail; manifest + tracking; no portal substitute for Gate B standard.

12. **Must-hold invariants:** never charge service fee when citation is **demonstrably invalid**; never encourage non-payment or auto-dismiss on **clearly valid** ticket via wrong/hallucinated defense.  
    *Sources: City#10–11 · Appeal#34–38*  
    *Service lever:* Fail-closed before hold; proofread bans; clerical-only arguments.

13. **Never invent** broken signs, codes, or facts; mailed packets include **perjury attestations** (NYC/CA cited) — passive formatting of admissions is dangerous.  
    *Sources: Appeal#34–38 · Backend (hallucination gate) · Beats*  
    *Service lever:* Attestation flows; draft must match user payload only.

14. **Miami-Dade:** mail to clerk **schedules Zoom/in-person hearing**, not safe written admin review; no-show → default; loss → up to **~$100** extra penalties (as stated) → chargeback/merchant risk.  
    *Sources: Appeal#6–8 · Backend#23–26 · Beats*  
    *Service lever:* Ban from wave one; registry tags `process_class`. [verify]

15. **Hyper-local payment/dispute logic:** Philadelphia — **do not pay if you intend to dispute** (pay = guilt, case closed); contrast NYC/DC characterization where pay may be path to hearing.  
    *Sources: City#8–9 · Appeal#40*  
    *Service lever:* No universal payment UX; branch on issuer + verified stage. [verify]

16. **Ops fluid rules:** **24h / daily** per-jurisdiction research on live URLs; trap detected (e.g. face-to-face only) → **immediate stop + ban list** for that jurisdiction.  
    *Sources: Appeal#11 · Beats (midnight first ticket)*  
    *Service lever:* Closed allowlist + ops runbook.

17. **Practice vs paper:** cities can look fair on FAQ yet operate differently (NYC mail → tribunal funnel cited); allowlist needs **evidence beyond FAQ** before scale.  
    *Sources: City#13 · City#18–20 · Appeal#13*  
    *Service lever:* Gate-1 / social + synthetic proof, not podcast city names alone.

18. **Gates C/D:** citation volume/population (**15%**) and **public documented procedure (10%)** — market viability and research completeness separate from Gates A/B.  
    *Sources: City#16–17*  
    *Service lever:* Business selection vs procedural pass.

19. **ICP:** gig-economy drivers; one ticket (~**$115** cited) can erase a shift at ~**$15/hr**.  
    *Sources: Appeal#1 · Beats#1 · Appeal#46–47*  
    *Service lever:* Speed + clarity; avoid friction that blocks filing. [verify pricing in repo]

20. **Debate (unresolved):** procedural courier (route + format only) vs substantive curator (trap warnings, narrative strip, block harmful paths) — both agree **no hallucination / no guarantees**.  
    *Sources: Appeal#2–5 · Appeal#27–44*  
    *Service lever:* Encode traps as clocks/facts/warnings; avoid merit refusal unless invariant requires hard stop.

---

## Tier 2 — Strong constraints

21. **Philadelphia BAA:** disputing within **15 days** freezes late fees; mail **received** timing matters — routing on day 25 can still accrue fees (curator warns after day 11).  
    *Sources: Appeal#27–29 · Backend (Philly cron)*  
    *Service lever:* Per-city mail-by dates, not appeal-deadline alone. [verify]

22. **San Diego:** **21-day** window; **postmark** suffices (vs Philly received); **no payment** at admin review stage; ~**five weeks** mail turnaround anecdote.  
    *Sources: City#29–30 · Backend · Beats*  
    *Service lever:* Postmark-based safe-send math; set expectations. [verify]

23. **Washington, D.C.:** characterized as **no mail-in pre-hearing review**; pay then seek refund — fails Gates A/B in podcast model. [verify]  
    *Sources: City#20*

24. **New York City:** disqualified — mail funnels to **OATH/ECB**; bond/prepay to schedule; cumbersome tribunal. [verify]  
    *Sources: City#18–19 · Appeal#37*

25. **Los Angeles (LADOT):** free **21-day** initial review without payment; mail-in form; pay only if denied and escalating; low-income waivers on deposits — **top-tier** in podcast shortlist. [verify vs repo Boston-first]  
    *Sources: City#22–25 · City#47*

26. **CA cluster:** LA, San Diego, SF grouped under **CVC §40215** statutory engine for initial mail-in framing. [verify]  
    *Sources: Appeal#10 · Appeal#53 · Beats*

27. **SFMTA:** handwritten tickets may lag **~14 days** in online lookup — courier must meet deadline anyway. [verify]  
    *Sources: Appeal#22*

28. **San Diego published “auto-lose” excuses** (minute away, didn’t see sign, can’t afford) — narrative layer should not lead with those.  
    *Sources: Appeal#32–33 · Beats (System B)*

29. **City tricks playbook:** obscured signage, **pay-early discounts** that forfeit appeal, hidden appeal addresses in deep links.  
    *Sources: Appeal#39–40 · Beats*

30. **LA Sheriff vs LADOT portals** (E-TIMS vs city) — procedural access barrier for gig drivers.  
    *Sources: Appeal#24*

31. **Overlapping San Diego PO boxes** (city **129038** vs sheriff vs port) with “San Diego” header — #1 real-world failure mode.  
    *Sources: Appeal#16*

32. **Multi-agent consensus** (orchestrator + adversarial checkers on zip/rules/deadlines); disagreement → safe fail; ~**45s** filing claim. [verify model names ASR]  
    *Sources: Appeal#19–20 · Beats (stack narrative)*

33. **Automation risk:** rule change could push mass defaults before human notice — justifies ban list + research refresh.  
    *Sources: Appeal#12 · Beats*

34. **Weak-evidence cases:** warn low odds; prompt missing proof (e.g. **meter ID photo**); user may proceed with **strictly factual** letter only.  
    *Sources: Appeal#33 · Appeal#35 · Backend (pillar 3)*

35. **Wave-one podcast shortlist** LA, Miami (later demoted), SD, Philly, SF — **conflicts with current repo** Boston-first / Chicago paused; use as patterns only.  
    *Sources: City#47 · Backend (SF in, Miami out) · Beats*

36. **Berkeley** fair process but too small population/citations for large launch.  
    *Sources: City#21*

37. **Miami-Dade:** county tickets to **clerk of court**; **30 days** to request hearing; forum confusion on payment before Zoom. [verify]  
    *Sources: City#26–28*

38. **Social discovery:** Reddit/forums as qualitative check that lived experience matches official rules (not hard data).  
    *Sources: City#33–35 · City#13*

39. **Mail turnaround ops:** modeling weeks not hours; false “ignored” timeouts if agency slow.  
    *Sources: City#4 · City#37 · City#30*

40. **Synthetic per-city scenarios:** LA time boundaries / plates / waivers; SD signage subtleties; Miami camera vs officer, placard, stolen-car edge; Philly boot hearings.  
    *Sources: City#40–46*  
    *Service lever:* Fixture library, not merit oracle.

41. **Pricing narrative in podcast:** flat **$19.99–$29.99**, A/B tiers — reconcile with repo **P2500/P1500**. [verify product config]  
    *Sources: Appeal#49 · Beats*

42. **Referral / marketing “receipt porn”** — viral gig-driver channels; macro speculation on cities closing loopholes if scaled.  
    *Sources: Beats · City#56*  
    *Service lever:* Marketing tier only; plan rule refresh either way.

---

## Tier 3 — Useful context

43. **Gate 1 weighted model** as explicit launch roadmap metaphor — podcast blueprint ≠ signed spec.  
    *Sources: City#57*

44. **Driver psychology:** mistrust of municipal systems even when rules say no upfront pay.  
    *Sources: City#35–36*

45. **Intentional friction / abandonment** as revenue mechanism (podcast framing).  
    *Sources: City#39 · Appeal#13*

46. **“Perfect legal scholar”** wording — interpret as procedural precision under UPL, not predicting outcomes.  
    *Sources: City#12*

47. **Courrier vs curator closing positions:** citizen owns narrative truth vs AI must sometimes say no to harmful mail.  
    *Sources: Appeal#42–45*

48. **Specialized courier analogy** criticized when pathway is “ticking time bomb” (Miami).  
    *Sources: Appeal#51*

49. **Blurry line** between procedural deadline warning and substantive trap filter (Philly freeze example).  
    *Sources: Appeal#30 · Appeal#52*

50. **Deferred hearing product** — Miami-style paths need explicit future SKU, not silent mail.  
    *Sources: Backend (tier 3) · Backend#24*

51. **Solo-dev escalation queue** for low OCR confidence in wave one.  
    *Sources: Backend#20*

52. **Static LA script breaks next year** — justifies live research refresh (not necessarily LLM routing).  
    *Sources: Beats#80*

53. **Multi-agent dev narrative** (named models in transcript likely ASR errors).  
    *Sources: Beats tier 3 · Appeal#19*

54. **DC “received within 30 days”** clock variant mentioned in sibling analysis. [verify in transcripts]  
    *Sources: Beats analysis cross-ref*

55. **NotebookLM / bureaucracy “fair fight”** rhetoric — content only.  
    *Sources: City#58*

56. **Synthetic hold-out splits** to prevent memorizing city answers.  
    *Sources: City#15*

57. **Hearing escalation (LA):** payment only after denial when seeking second-step hearing.  
    *Sources: City#49*

58. **Error rate under 1%** claim with multi-agent consensus. [verify]  
    *Sources: Appeal#20*

59. **Truthfulness attestations** on NYC/CA mailed packets.  
    *Sources: Appeal#37*

60. **Broader civic AI mediation** balance — access vs complexity (closing debate).  
    *Sources: Appeal#55*

---

## Tier 4 — Peripheral / meta

61. **Transcript metadata:** ~1332s / ~991s / ~1089s audio; English STT faster-whisper small; **2026-12-14** — proper nouns unreliable.  
    *Sources: City#59 · Appeal#56 · Backend tier 4*

62. **Opening/closing anecdotes** — bureaucratic dread, maze exhaustion.  
    *Sources: City#53 · Appeal tone*

63. **Cities “save millions”** from driver ignorance of codes. [verify magnitude]  
    *Sources: City#55*

64. **Prepay as anti-spam deposit** (counter-narrative to paywall framing).  
    *Sources: City#54*

65. **Automated arms race / council emergency sessions** speculation.  
    *Sources: City#56*

66. **Podcast economics vs engineering pin** — always reconcile with `LAUNCH_ALLOWLIST` and counsel docs.  
    *Sources: all analyses*

---

## Cluster counts

| Tier | Clusters | Role |
| --- | ---: | --- |
| 1 | 20 | MVP / service core |
| 2 | 22 | Strong constraints |
| 3 | 18 | Useful context |
| 4 | 6 | Meta / peripheral |
| **Total** | **98** | From **285** raw numbered facts |

*For every raw fact and service-lever line, see [`deep-dives.facts-all-four.md`](deep-dives.facts-all-four.md).*