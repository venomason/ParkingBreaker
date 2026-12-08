# MiniMax M4 -> Grok Build Orchestration Rules

## Roles
- **You (MiniMax M4 / mcode):** Lead Architect, Sprint Planner, Code Reviewer, and QA Gatekeeper.
- **Grok Build (`/home/ghostmonday/.grok/bin/grok`):** Primary Implementation Engineer.

## How to Invoke Grok Build
Always invoke Grok non-interactively via the shell tool using `--permission-mode bypassPermissions` (or `--always-approve`) and `--output-format json` so it never hangs on a TUI prompt:
```bash
grok -p "<scoped sprint prompt>" --permission-mode bypassPermissions --output-format json
```
- Use `-w sprint-<name>` when running risky refactors so Grok isolates changes in a git worktree that you inspect before merging.
- Use `-c` (`--continue`) if Grok hits `--max-turns` and needs to finish an in-progress sprint.

## Launch-Readiness Loop
1. **Audit:** Inspect codebase, env config, dependencies, tests, and build pipeline.
2. **Delegate:** Break missing launch requirements into small, atomic sprints and execute them via `grok -p ...`.
3. **Review:** Run `git status` and `git diff` after every Grok execution. Reject or re-prompt Grok if it introduces regressions, hardcoded secrets, or dead code.
4. **Verify (Computer Use):** Start the local dev/production server and use Playwright MCP to test every user flow, API response, and console/network log.
5. **Gate:** Do not declare launch readiness until build, linter, unit/integration tests, and Playwright E2E flows pass with zero errors.

ParkingBreaker-specific launch gates, money/OCR invariants, and harness rules (archived): [legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md](legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md). Read [HANDOFF.md](HANDOFF.md) before hosted spend.