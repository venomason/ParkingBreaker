# GPT-6.3 resume · billing auto-refill design review

> **Addendum 2026-12-17.** The Gemini and Vertex adapters were removed when the pipeline swapped to DeepSeek. Current billing code (`v9/orders/billing/`) watches **Lob** and **DeepSeek** (`deepseek-flash`) wallets with a `StripeFundingSource` stub; the $25 increment and provider references to Gemini/Vertex in the original review below are historical and should be read as DeepSeek equivalents. The original review text is preserved unchanged.

**For:** Amir · **When:** Next session with **GPT-6.3** (not a coding task yet)  
**Context:** Fail-visible billing refill landed in `v9/orders/billing/` + `manage.py billing_refill` (dry-run default). Amir wants **GPT-6.3’s judgment** on whether the failure taxonomy and mitigations are optimal, and whether more advanced approaches exist.

---

## What to read first

| Artifact | Purpose |
| --- | --- |
| `v9/orders/billing/refill.py` | Orchestration: pre-flight, margin gate, circuit breaker, queue |
| `v9/orders/billing/adapters.py` | Thin wallets + `FundingSource` (Stripe stub → bank later) |
| `v9/orders/billing/config.py` | Default floors, **$50 Lob / $25 Gemini** increments, monthly caps |
| `v9/orders/management/commands/billing_refill.py` | CLI: dry-run default, `--execute`, `--status` |
| `docs/v9/PRICING-MANIFEST.json` | Margin inputs for `pilot.economics` gate |
| Verbal question list | Prior grill on triggers/caps/mid-batch (chat 16 Dec 2026) |

---

## Design decisions already made (challenge these)

1. **Dry-run default** until explicit `--execute` and `PB_BILLING_REFILL` not `off`.
2. **Pre-flight balance read** immediately before any transfer; second read can noop if balance recovered.
3. **Shortfall → queue** (`billing-refill:queued:*` Limit) + **exit 1** from command; no blind retry loops.
4. **Exponential backoff** (cap 1h) + **circuit breaker** after **3 consecutive failures** (1h open, alert via `queue_report` / exit 2 on security).
5. **401/403 → security event**: latch `billing-refill:security:*`, log rotation guidance, **never auto-retry**.
6. **Margin gate**: pooled `PilotReservation.economics.contribution` must cover increment; unit economics must stay positive.
7. **Fixed increments** ($50 Lob, $25 Gemini dev snapshot) and **6h/12h cadence** policy fields (enforced via backoff/circuit, not cron yet).
8. **Funding**: `StripeFundingSource` interface only; live transfer returns “not wired” and queues — **no silent card charges**.

---

## Four-family failure handling (review for optimality)

Amir asked GPT-6.3 to evaluate whether this **four-family taxonomy** and mitigations are right, or over/under-scoped.

| Family | Examples | Current mitigation |
| --- | --- | --- |
| **A · Security** | Lob/Gemini 401/403, gcloud billing auth denied | Latch, loud log, rotation hint, exit 2, `queue_report` billing_refill flag |
| **B · Balance / policy shortfall** | Below floor, monthly cap, margin gate, unknown balance snapshot | Queue Limit, operator top-up, no transfer |
| **C · Transient / execution** | Funding stub not executed, network blip | Exponential backoff, consecutive-failure counter, circuit open |
| **D · Operational pause** | `~/Vault/Ops/STOP`, `PB_BILLING_REFILL=off`, reader billing pause (separate) | Skip cycle / no refill |

**Questions for GPT-6.3:**

- Should **B and C** be merged or split further (e.g. separate **“funding rail unavailable”** from **“provider balance unknown”**)?
- Is **pooled contribution** the right margin signal vs **rolling 7-day realized margin** or **per-order reserve**?
- Should **mid-batch Lob zero** tie into refill (worker holds) or stay only in `collection_shortfall` order alerts?
- Are **Limit table keys** acceptable durable state vs a single `billing_refill_state.json` with migrations?
- Should **Vertex welcome credit** use **alert-only** (no “refill” verb) while Lob uses transfer queue?

---

## Advanced approaches to consider (propose if better)

- **Double-entry operator ledger** (balance snapshot + transfer intent + settlement) for audit.
- **Per-provider SLO**: max time below floor before paging.
- **Harmonize with** `queue_report --fail-on-alert` and `PB_ALERT_TO` email for queued/security states.
- **Idempotent funding** keys (Stripe Idempotency-Key / bank reference) before any live execute.
- **Separation of duties**: refill execute requires second env flag or signed `OWNER-RELEASE` fingerprint.
- **Simulation mode** feeding historical capture rates from DB for floors without live wallet APIs.

---

## Deliverable expected from GPT-6.3

1. **Verdict:** Is the four-family model sound? What would you add/remove?
2. **Risk rank:** Top 3 failure modes we still handle badly.
3. **Minimal change** recommendations (if any) before Amir enables `--execute`.
4. **Optional:** One-page state diagram (check → pre-flight → margin → transfer → log).

**Do not implement** unless Amir explicitly asks after this review. This file is a **reminder and review brief** only.