# ParkingBreaker agent workflow (Cursor orchestration, pre–Grok Build merge)

Archived 2026-12-08 when [AGENTS.md](../../AGENTS.md) gained MiniMax M4 → Grok Build orchestration while keeping product invariants below.

## Cursor (primary IDE for this repo)

In Cursor, the **chat agent orchestrates**: plan, delegate, review. It does not own large implementation passes when delegation is available, unless Amir directs the active session to implement directly to save quality or tokens.

- **Default implementer:** Composer 2.5 (Cursor Task subagent), with bounded scope and explicit verification commands.
- **Composer 2.5 Fast:** only when Amir explicitly asks.
- **MiniMax M3.1 Flash Preview:** terminal `mm` only when Amir explicitly asks.
- **Usage:** append one JSON line per delegated job to [.cursor/model-usage.jsonl](../../.cursor/model-usage.jsonl).
- **Do not** take over, restart, or redo a job already running on a worker.
- AlwaysApply hooks: [.cursor/rules/orchestrator-only.mdc](../../.cursor/rules/orchestrator-only.mdc), [.cursor/rules/model-usage.mdc](../../.cursor/rules/model-usage.mdc).

## Other agents and review (`agy`, Claude Code, Gemini CLI)

- Implementing agents **must obey** the product and verification sections in current AGENTS.md regardless of host.
- **Gemini 4 Carbon** via `agy` (`gemini-4-carbon-high`): **read-only** review at **launch phase boundaries**—not every edit.