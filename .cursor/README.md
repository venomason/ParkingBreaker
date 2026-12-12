# Cursor workspace

Policy: [AGENTS.md](../AGENTS.md) (workflow, models, invariants).

Rules in `.cursor/rules/` mirror AGENTS for always-on hooks. Local usage log `.cursor/model-usage.jsonl` is gitignored (machine-only).

**Bugbot:** [BUGBOT.md](BUGBOT.md) — PR review focus (bugs / security / dead code; suppress style nits). Base-branch filter (`main` only) and Autofix/vuln draft-PR settings live in the [Cursor Bugbot dashboard](https://cursor.com/dashboard?tab=bugbot); this file cannot enforce them alone.

Architecture onboarding: [docs/CURSOR-AGENT-ONBOARDING.md](../docs/CURSOR-AGENT-ONBOARDING.md).