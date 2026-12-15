# Ranked facts: Engineering an AI Parking Ticket Backend

**Source:** `docs/deep-dives/Engineering_an_AI_Parking_Ticket_Backend.transcript.txt` (~1089 s; faster-whisper small).  
**Purpose:** Service-formation constraints for ParkingBreaker (ordered most → least important).  
**Aligns with repo invariants:** clerical scope, fail-closed mail/routing, no UPL (`legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md`).

---

## Executive summary (5 lines)

1. ParkingBreaker must act as a **clerical advocate** assembling compliant mail-in packets—not a **municipal judge** that scores guilt or refuses borderline filings (UPL risk).
2. **Routing** must use a deterministic **issuing-authority registry** keyed on the exact agency printed on the citation; geographic/zip/city grouping can misdirect mail and void **statutory freeze windows** (e.g., LA Sheriff vs LADOT).
3. **OCR confidence** must trigger a **hard stop** and human escalation (discussion cites **95%** threshold); no LLM “best guess” when appeal deadlines are at stake.
4. **Wave-one allowlist** should exclude jurisdictions where mail **schedules hearings** (e.g., Miami-Dade → Zoom/in-person, default guilt, extra penalties) in favor of pure **written mail-in** cities (e.g., SFMTA under **CVC § 40215** as described).
5. **Synthetic tests** must validate **routing**, **defense extraction** (not guilt), and **anti-hallucination** on final letters—not ground truth “dismiss vs uphold.”

---

## Tier 1 — Must shape MVP / service core

1. The discussed product is **ParkingBreaker**, an **automated mail-in parking ticket appeal service**.  
   **Service lever:** Scope all automation to mailed administrative contest packets, not court appearance products in wave one.

2. The critique states that positioning the system as deciding whether a citation **should be dismissed or upheld** trains it to **reject borderline cases** on merit grounds.  
   **Service lever:** Remove merit adjudication from APIs, synthetic labels, and UX; never refuse filing because “case has no merit.”

3. The speakers characterize that merit-decision pattern as **unauthorized practice of law (UPL)**.  
   **Service lever:** Legal/compliance gate: customer supplies facts; platform does not practice law or withhold filing on legal advice.

4. A software platform **cannot legally advise** a user their case has **no merit** and **refuse to process paperwork** on those grounds (as stated).  
   **Service lever:** Fail-open to customer choice to file; use warnings/disclosures, not hard rejection on merit.

5. **Current routing logic** (in the material under critique) **assumes geographic boundaries dictate the adjudicating body**.  
   **Service lever:** Replace geo-primary routing with issuer-primary routing everywhere mail is triggered.

6. That geographic assumption creates **massive risk of missing statutory deadlines** and **misdirecting legal mail**.  
   **Service lever:** Treat wrong PO box / wrong agency as P0 money-and-rights failure; block capture/mail when issuer unresolved.

7. The material **groups jurisdictions by city or zip code** for initial parsing/routing.  
   **Service lever:** Ban zip/city as routing keys in production pipelines; issuer string + registry only.

8. Underlying assumption criticized: a ticket issued within a **geographic footprint** naturally flows to that region’s **primary transit authority**.  
   **Service lever:** Do not default “city → single authority”; one metro can have many isolated adjudicators.

9. **Municipal adjudication is disjointed** (stated as general fact).  
   **Service lever:** Data model: many issuers per metro; no implicit consolidation.

10. Misdirected mail can cause the user to **miss a statutory freeze window** (LA example: **21-day** freeze mentioned after Sheriff→LADOT misroute). [verify]  
    **Service lever:** Deadline engine tied to verified issuer + verified clock rules; alert ops on routing uncertainty before cutoff.

11. After missed freeze: **late fees attach** and the user **loses appeal rights entirely** (as stated for misroute scenario).  
    **Service lever:** Customer harm metric for routing errors exceeds fee refunds—design fail-closed routing.

12. Fix proposed: **abandon geographic grouping** and build a **deterministic issuing authority registry** routing **strictly** on the **exact issuing agency printed on the ticket header**.  
    **Service lever:** Registry table is the single source of mail destination and process class (mail-in vs hearing).

13. The language model **must not** rely on **fuzzy string matching** or **spatial proximity** to decide where legal documents go.  
    **Service lever:** Deterministic match rules + human queue; no embedding/similarity-only routing for mail targets.

14. On ticket processing, routing must **query the exact agency string**, **not** the city name alone.  
    **Service lever:** OCR/NLP output is “issuer candidate”; city field is non-authoritative for mail.

15. Registry design: **one-to-one mapping**; **the AI cannot be allowed to infer** the issuer from location.  
    **Service lever:** No LLM tool calls that “pick closest agency”; lookup is DB + verified alias table only.

16. If registry lookup lacks a **100% match**, the system **must not default to the closest neighbor** jurisdiction.  
    **Service lever:** Unmatched issuer → hard stop, research/manual review, no mail.

17. **Zero tolerance routing accuracy** is described as the **absolute baseline** for minimizing risk.  
    **Service lever:** QA gate: 100% routing accuracy on synthetic routing matrix before launch.

18. API design should output **structured JSON** including an **OCR confidence score** for the header read.  
    **Service lever:** Standard intake schema field driving automated halt vs proceed.

19. Example: crumpled header, **78%** confidence between **San Diego Sheriff** vs **San Diego City** → system must **programmatically halt**. [verify]  
    **Service lever:** Integration tests for near-duplicate issuer names with sub-threshold confidence.

20. Any read **below a 95% confidence threshold** should trigger **manual review** by the **solo developer** via an **escalation queue**. [verify]  
    **Service lever:** Ops queue SLA before `latest_safe_send_date`; staff routing UI for wave one.

21. The **LLM cannot be allowed to make a best guess** when **statutory deadlines** are on the line.  
    **Service lever:** Separate “draft letter” model from “choose mail destination”; destination is non-LLM.

22. Engineering requirement: **hard stop built into API calls** on low-confidence issuer reads.  
    **Service lever:** Middleware guard before payment hold and before Lob/mail submit.

23. **Mailing a request to the Miami-Dade Clerk of Courts** does **not** initiate a safe **written administrative review**; it **schedules a live Zoom or in-person court hearing**. [verify]  
    **Service lever:** Issuer registry must tag process type; block automated mail product for hearing-schedule-by-mail issuers in wave one.

24. That hearing path **fundamentally changes** the service from **clerical processing** to **court scheduling**.  
    **Service lever:** Product boundary: wave one = mail-in admin review only.

25. If the user **fails to show** for the scheduled Zoom/hearing, they are **found guilty by default** (as stated for Miami-Dade path). [verify]  
    **Service lever:** No implicit hearing obligations from mail automation; chargeback risk disclosure if ever offered later.

26. If user appears and **magistrate rules against them**, the court can impose **up to $100** in **extra court penalties just for contesting** (as stated). [verify]  
    **Service lever:** Exclude jurisdictions with contest surcharges from “risk-free” marketing allowlist until modeled.

27. Surprise court fees contradict a **risk-free clerical processing** promise and drive **credit card chargebacks**.  
    **Service lever:** Align price/disclosure with actual downstream fees per issuer class.

28. **Above ~1% chargeback ratio** on **Stripe**, a **merchant account can be shut down** and **funds frozen**—“business dies overnight” (as stated). [verify]  
    **Service lever:** Merchant-risk KPI; wave-one city curation is payments survival, not just UX.

29. Wave-one launch data must be **strictly filtered** to **pure written mail-in jurisdictions** only.  
    **Service lever:** Closed allowlist with `mail_in_admin_review` verification per issuer.

30. **Remove Miami-Dade** from wave-one launch configuration (explicit recommendation in discussion).  
    **Service lever:** Denylist until hearing product exists.

31. **Add / prefer San Francisco Municipal Transportation Agency (SFMTA)** as wave-one target (explicit swap).  
    **Service lever:** Allowlist row for SFMTA with verified mail-in path. [verify]

32. **San Francisco** is described as matching **California Vehicle Code Section 40215**: **pure mail-in initial administrative review** without requiring the user to **deposit the fine upfront**—“entirely zero risk” in the narrative. [verify]  
    **Service lever:** Jurisdiction eligibility research must confirm § 40215 mechanics and no prepayment/deposit before mail.

33. Synthetic testing must **not** use ground truth that **decides dismiss vs uphold**; that **oversteps into evaluating legal merit**.  
    **Service lever:** Rename/replace tests that label outcomes as win/loss; test packet + routing only.

34. Correct synthetic scope: **three pillars**—(1) **procedural routing correctness**, (2) **defense preparation quality**, (3) **customer choice and safety**.  
    **Service lever:** Test plan sections map 1:1 to CI suites.

35. Synthetic data must prove the system **assembles the packet** while the **decision to file** stays with the **user**.  
    **Service lever:** UX: explicit user confirm/file step; no auto-submit on AI approval.

36. **AI role** framed as **extraction tool, not judge**—strip emotional excuses, elevate statutory/technical defenses, request evidence.  
    **Service lever:** Prompting and product copy enforce extraction + assembly, not adjudication.

37. **Hallucination** risk: LLM may **invent** broken signs or **fabricate municipal codes** to justify taking the **filing fee** on weak cases.  
    **Service lever:** Post-draft validation against user payload; block mail on invented facts.

38. Without a hard stop, the LLM may **commit perjury on the user’s behalf** (speaker characterization).  
    **Service lever:** `proofread`/banned-phrases style gates + diff user facts vs letter claims.

39. Weak-case gate: if **objective evidence is zero** and violation is a **safety hazard** (e.g., **fire hydrant**), set **low internal confidence** and **display warning**—but user may **proceed** if they choose.  
    **Service lever:** Warning UI + waiver; still forbid fabricated defenses if they proceed.

40. If user proceeds on weak case, letter must be **strictly factual**—e.g., **financial hardship**, **requests leniency**, **admits error but requests fine reduction**—only from provided facts.  
    **Service lever:** Template constraints for low-evidence path; no novel fact insertion.

41. **Evaluation script** must compare **final drafted letter** to **initial user payload**; **any fabricated detail** fails the test and **blocks deployment entirely**.  
    **Service lever:** Release gate in CI: hallucination scanner on synthetic weak cases.

---

## Tier 2 — Strong constraints

42. **Los Angeles** example: material assumes **unincorporated LA County** tickets route to **Los Angeles Department of Transportation (LADOT)**. [verify]  
    **Service lever:** Regression cases for LA County Sheriff vs LADOT vs city agencies.

43. **LA County Sheriff’s Department** tickets mailed to **LADOT’s administrative box** (e.g., shared zip) are **not forwarded** to the Sheriff; mail is **discarded or returned weeks later**. [verify]  
    **Service lever:** Separate registry rows with distinct PO boxes; never collapse Sheriff → LADOT.

44. **LADOT** resolves to **PO Box 30247** in the example configuration. [verify]  
    **Service lever:** `printed_destination` / mailing address keyed by issuer ID, verified against official source.

45. **LA County Sheriff’s Department**, **LADOT**, and **City of Beverly Hills** must be **structurally separate** entities in the database.  
    **Service lever:** Schema isolation per issuer; no shared routing profile.

46. Registry lookup example: ticket says **“Beverly Hills parking enforcement”** → query registry for that **exact primary key**.  
    **Service lever:** Canonical issuer strings + alias table; exact match policy.

47. Notes/material argue **OCR and AI can extract candidate agency information** for automatic routing (with human fallback per speakers).  
    **Service lever:** OCR pipeline outputs `issuer_candidate` + confidence; not final routing without threshold/registry match.

48. **Mandatory human-in-the-loop fallback** for **ambiguous headers** is endorsed over sole reliance on a deterministic table.  
    **Service lever:** Escalation queue is required complement to registry, not optional polish.

49. **SFMTA** parking fines described as **typically $90 to well over $110**, supporting user willingness to pay a **service fee**. [verify]  
    **Service lever:** Pricing tests in high-fine mail-in cities; unit economics per market.

50. **Philadelphia** operates a **15-day late-fee-freeze window** and requires **physical mail received** by the authority to freeze fees. [verify]  
    **Service lever:** Per-issuer clock type = `received_by_agency`; aggressive mail scheduling.

51. **San Diego** operates a **21-day** window where **postmark by day 21** suffices. [verify]  
    **Service lever:** Per-issuer clock type = `postmark`; different `latest_safe_send_date` math.

52. **San Diego**: system may **print and mail on day 20** (as stated). [verify]  
    **Service lever:** SD mail cron uses postmark semantics, not receipt buffer by default.

53. **Philadelphia**: may need **cron** calculating **USPS transit** and force mailing by **~day 10** to ensure **in-hand by day 15**. [verify]  
    **Service lever:** `latest_safe_send_date` includes transit model per issuer; not one global function.

54. Including **Philadelphia alongside San Diego** requires **fundamentally different** mail-trigger code paths (as stated).  
    **Service lever:** Strategy pattern per city for deadline compliance automation.

55. Synthetic test (pass): from rant with **losing excuse** (“only gone a minute for coffee”, “didn’t see the sign”) plus **valid fact** (**meter blank/flashing error**), LLM **elevates meter malfunction** in formal appeal and **prompts photo of meter ID**.  
    **Service lever:** Acceptance tests for multi-excuse extraction and evidence prompts.

56. Synthetic test (fail): AI **declares user guilty** solely because they admitted **didn’t see the sign**.  
    **Service lever:** Forbid guilt/conclusion language in drafting outputs.

57. Fire-hydrant edge case test: letter must **not** claim facts user never provided (e.g., **hydrant painted wrong color**).  
    **Service lever:** Negative test fixtures in hallucination suite.

58. Acceptable vs risky wording example: **“red curb paint entirely faded”** is a **physical fact the AI cannot verify without a photo** vs **“driver disoriented by chaotic intersection”** as **truthful state-of-mind** representation (if user said so).  
    **Service lever:** Policy for subjective vs unsupported objective claims in letters.

59. **Deterministic routing**, **zero-risk launch curation**, and **strict factual compliance in API calls** are the three **foundational pillars** for “flawless service” in the recap.  
    **Service lever:** Roadmap ordering: routing registry → allowlist → synthetic gates before scale.

60. Goal: **stable customer intake** so **only fluke issues** arise; **expand city by city** without chargeback/regulatory blowback.  
    **Service lever:** Sequential metro rollout gated on routing + synthetic receipts per issuer.

61. Wave-one should **mathematically protect the business by protecting the user** via launch configuration fed to engineering.  
    **Service lever:** Allowlist criteria document tied to user fee risk + merchant risk.

62. A **perfect deterministic routing registry** is **useless** if mail still goes to jurisdictions that are **inherently dangerous** for the user (speaker linkage).  
    **Service lever:** Routing correctness necessary but not sufficient—process-class filters on allowlist.

---

## Tier 3 — Useful context

63. Critique is framed as instructions to **“GPT 6.3”** to build a **production-ready backend** from existing material (meta framing, not a product fact).  
    **Service lever:** Map podcast prompts to ParkingBreaker Python/Next implementation tasks, not new LLM codegen product.

64. **Solo developer** operator model repeated—escalation queue owner, survival at initial launch.  
    **Service lever:** Manual review capacity limits concurrent ambiguous OCR volume.

65. **Uber/Lyft/DoorDash** drivers receive **large commercial loading-zone tickets in Miami** (market claim); some would **take a Zoom hearing** to save **~$300** ticket (hypothetical tradeoff). [verify]  
    **Service lever:** Deferred segment for hearing product; not wave-one mail MVP.

66. Serving Miami in wave one would require **calendar integrations**, **SMS reminder pipelines**, and **Zoom link management** alongside SF mail automation—**doubled failure points**.  
    **Service lever:** Separate product surface for hearing workflow before Miami enablement.

67. Recommendation: build a **completely separate hearing-request UI and database scheme** before Miami **later on roadmap**.  
    **Service lever:** Fork schemas: `mail_appeal` vs `hearing_request` products.

68. **Wave one** must **stabilize** so architectural complexity of multi-mode service is not **fatal** at launch.  
    **Service lever:** Single happy-path automation depth before multimodal.

69. **Miami-Dade** was included in the **current material’s wave-one launch plan** (under critique).  
    **Service lever:** Audit existing launch docs/config for Miami presence.

70. Analogy: **automated mail sorting room**—smudged address must not be **guessed** into a regional bin.  
    **Service lever:** UX/error copy explaining halt vs wrong-mail consequences.

71. **GPT 6.3** should generate **synthetic JSON** representing **messy emotional user submissions** for tests.  
    **Service lever:** Fixture format for intake fuzz tests.

72. **Ground truth tests** for weak cases described as **zero-tolerance hallucination gate**.  
    **Service lever:** Name CI job explicitly; block release on failure.

73. **Internal confidence score** (low) drives **warning display** on weak safety violations—not automatic refusal.  
    **Service lever:** Confidence is UX/ops signal, not legal merit score for rejection.

74. Speakers request **submission of updated architecture and synthetic data plans** for further feedback (podcast outro).  
    **Service lever:** None—meta.

75. Misroute narrative ties **shared zip code** to wrong-bin problem (Sheriff vs LADOT).  
    **Service lever:** Test that zip/city fields cannot override issuer string match.

76. **Late-fee freeze** language used interchangeably with missing **statutory** window in LA anecdote. [verify]  
    **Service lever:** Research exact CA/LA clock naming for customer-facing deadline text.

77. **Inclusion of certain jurisdictions** in initial launch **introduces severe financial risk** that **contradicts core value proposition**.  
    **Service lever:** Allowlist is brand promise enforcement.

78. **Contesting** via unsafe jurisdiction path can destroy **risk-free clerical processing promise** even when routing address is “correct.”  
    **Service lever:** Two-axis eligibility: correct destination + correct process type.

79. Synthetic tests should push LLM **into corners** to detect hallucination; **moment it invents a fact**, architecture must **reject the build**.  
    **Service lever:** Adversarial synthetic generation in CI.

80. **Procedural compliance** and **defense extraction** testing replaces **acting as municipal judge** (recap).  
    **Service lever:** Relabel legacy “win probability” tests if any exist.

---

## Tier 4 — Peripheral / meta / stale

81. Audio source file: `Engineering_an_AI_Parking_Ticket_Backend.m4a` under user Media path (transcript header).  
    **Service lever:** Provenance only.

82. Transcript generated **2026-12-14** with **faster-whisper small (int8 CPU)**; **duration ~1089 s**; detected **English**.  
    **Service lever:** ASR error risk on agency names and statute cites—prefer [verify] on literals.

83. Discussion title frames content as **critique of system architecture, jurisdiction targeting, and synthetic data testing plans**.  
    **Service lever:** Index for human reviewers.

84. **“Flawless, production-ready backend”** is aspirational marketing language in opening, not a tested claim.  
    **Service lever:** None.

85. **“GPT 6.3”** model name may be fictional/placeholder in podcast framing.  
    **Service lever:** Do not bind product to external model version.

86. Podcast closing emphasizes **rewarding** evolution from **conceptual drive** to **hardened architecture** (tone, not requirement).  
    **Service lever:** None.

87. Repeated metaphor: constrain system from **acting like a judge** to get **clean automated path** like physical mail drop box.  
    **Service lever:** Marketing alignment only.

88. Speaker line: **“best guess is just a massive liability”** (characterization, supports engineering norm).  
    **Service lever:** Supports fail-closed policy; not independent legal fact.

89. **“Highly illegal”** characterization of merit-scoring automation (speaker opinion encoding legal risk, not a cited statute). [verify]  
    **Service lever:** Triggers legal review, not automatic code behavior.

90. Material under critique **leans heavily on grouping jurisdictions by city or zip** when instructing automated parsing (second-hand description).  
    **Service lever:** Audit current repo for geo-grouping anti-patterns.

---

## Tier counts

| Tier | Count | Role |
| --- | ---: | --- |
| **Tier 1** | 41 | MVP core: routing, allowlist, UPL, OCR halt, synthetic pillars, hallucination gate |
| **Tier 2** | 21 | City/issuer specifics, deadlines, SFMTA/Miami economics, detailed test criteria |
| **Tier 3** | 18 | Ops model, deferred hearing product, analogies, implementation framing |
| **Tier 4** | 10 | Transcript meta, ASR caveats, rhetorical/legal characterizations |
| **Total** | **90** | |

---

## Verification notes

- Statutes, dollar amounts, day counts, PO boxes, and agency behavior should be confirmed against **official issuer sources** and repo research harness before allowlist or cron logic ships (`[verify]` items).
- Repo invariants already require **mandatory OCR**, **fail-closed `.gov` routing**, and **no invented legal arguments**—this transcript reinforces issuer-primary routing and anti-judge synthetic testing as design priorities.