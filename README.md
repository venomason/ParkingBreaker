# ParkingBreaker

**ParkingBreaker helps drivers prepare a mailed parking-ticket appeal when the issuing agency’s filing rules can be verified.** The driver confirms the ticket facts, writes their own statement, and reviews the exact packet before it goes to print.

**Status · Launch engineering stack (Dec 2026).** Two-city paid launch (**Boston + Chicago**) is implemented in source with **$25 Certified / $15 Standard** tiers, 72h Lob hold-and-escalate, webhook backlog on contention, and deploy hardening. **Public preview** remains closed to nationwide paid intake until owner gates pass. Engineering verification on the consolidation branch: **`make check` 15,080 tests**; VF-doctor, VF-qual, VF-web, VF-pw, and VF-offline green (hosted Gate-1 is **[EXTERNAL: Amir]**). [Sprint 5 handoff](docs/verification/sprint-5-handoff.md) · [Post–Sprint 5 plan](docs/plans/post-sprint-5-plan.md) · [Unified launch plan](docs/plans/launch-to-national-readiness.md) · [Seven gates](docs/ROADMAP.md#definition-of-done-for-the-first-paid-order)

## How an appeal moves through the system

```mermaid
flowchart TD
    Photos["Driver uploads both sides of the ticket"] --> Review["Driver reviews and confirms ticket facts in Next.js"]
    Review --> Verify["FastAPI verifies the issuer, stage, deadline, and mail instructions"]
    Verify --> Eligible{"Verified and feasible for mail?"}
    Eligible -->|No| Stop["Save the appeal and show the next step before a card hold"]
    Eligible -->|Yes| Hold["Authorize a card hold with Stripe"]
    Hold --> Approve["Driver approves the exact PDF and envelope"]
    Approve --> Mail["Worker submits the approved packet to Lob"]
    Mail --> Reconcile["Reconcile the original letter and payment using provider evidence"]
    Reconcile --> Track["Private status, tracking, and payment updates"]
    Verify -.-> Store[("Durable SQLite authority")]
    Approve -.-> Store
    Reconcile -.-> Store
```

- **Verified filing.** Official sources establish the address, mail eligibility, required enclosures, and safe send date for the exact issuer and stage. Missing permission or unresolved instructions stop checkout before a hold.
- **Exact approval.** The saved approval identifies the precise PDF and envelope the driver reviewed. A change requires a fresh approval.
- **Recovery.** The worker keeps durable records of the original authorization and print request. After a timeout or restart it reconciles those operations, using the same case and provider references. [Payment, recovery, and incident procedures](docs/operations/controlled-beta.md)

## Start here

| Document | Authority |
| --- | --- |
| [Handoff](HANDOFF.md) | Resume launch work with the correct signed build, approvals and evidence |
| [Sprint 5 verification](docs/verification/sprint-5-handoff.md) | Latest local VF gate evidence and consolidation risks |
| [Execution roadmap](docs/ROADMAP.md) | Remaining work, decisions, dependencies and acceptance criteria |
| [Beta readiness](docs/BETA-READINESS.md) | Current release decision and source-specific evidence |
| [Agent workflow](AGENTS.md) | Orchestration rules; invariants in [legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md](legacy/docs/AGENTS-2026-12-parkingbreaker-invariants.md) |
| [Agent architecture](docs/CURSOR-AGENT-ONBOARDING.md) | Subsystem map and launch read order for coding agents |
| [Grade-S sprint plan](docs/plans/five-sprint-build-plan.md) | S1–S5 execution spec (historical + completion state) |
| [Telemetry foundation](docs/TELEMETRY-FOUNDATION.md) | Implemented ledger schema, hooks and explicit limitations |
| [OCR routing](docs/OCR-ROUTING.md) | Provider selection, thresholds and customer confirmation |
| [Customer Choice Rules](docs/CUSTOMER-CHOICE-RULES.md) | Guarantee, causation and correction boundaries |
| [Controlled-beta operations](docs/operations/controlled-beta.md) / [service mode](docs/operations/service-mode.md) | Activation, stop and recovery procedures |
| [Consolidation record](docs/CONSOLIDATION.md) | Historical provenance and recovery paths; not a current task queue |
| [Repo audit map](docs/audit/README.md) | File manifest, system index, workstation audits |

## Development

~~~sh
make sync                 # Python development dependencies via uv
make check                # backend lint, format, strict types and tests
make qualification-check  # offline research/image harness self-tests
make web-check            # frontend lint, types, production build
python3 -m unittest discover -s tools/tests -v
cd web && npm ci           # frontend dependencies from lockfile
npm run dev               # http://localhost:3001
~~~

Configure local environment from `.env.example`; never commit credentials. `PB_PROVIDER_MODE=preview` or `fake` keeps development separate from live providers. Production launch requires an explicit allowlist (`deploy/LAUNCH-ALLOWLIST.md`).

**Playwright (live pricing specs).** Build and serve with `NEXT_PUBLIC_LIVE_API=1` on port 3001 before `pricing-assignment` and related live-gate specs.

**Synthetic ticket-reading rehearsal.**

~~~sh
PB_TICKET_READING_PREVIEW=1 python3 build-kit/scripts/synthetic_rehearsal.py --ticket-reading-preview --out /tmp/pb-vision-UNIQUE
~~~

### Separate MiniMax Flash pay-as-you-go key

A separate MiniMax pay-as-you-go key for MiniMax-M3.1-Flash can be stored apart from the
existing `MINIMAX_API_KEY` (M Plan key). The key is never written to source, commits or logs.

~~~sh
scripts/flash-key.sh set          # hidden prompt; stores in the OS keychain (if usable)
                                  # and always in gitignored .env.flash.local (mode 0600)
scripts/flash-key.sh verify       # one minimal Flash call (max_tokens 16); prints only
                                  # "Flash key OK" or "Flash key FAILED: <status/reason>"
scripts/flash-key.sh run <cmd>    # runs <cmd> with the stored Flash key loaded and the
                                  # opt-in switch PB_USE_FLASH_KEY=1 set
~~~

The switch is `PB_USE_FLASH_KEY`. Only when it is exactly `1` and a Flash key is available do
`minimax-m3.1` calls use `MINIMAX_FLASH_API_KEY`. With the switch off, every MiniMax call keeps
using `MINIMAX_API_KEY` as before, even if a Flash key is stored. The backend reads
`.env.flash.local` at startup, so `run` is only needed to turn the switch on.

On Ubuntu, `make sync` selects `/usr/bin/python3.12` and checks Linux OFD file-lock support. Override `PYTHON` only with a compatible Linux interpreter. Some packaged Python builds omit `F_OFD_SETLK` and cannot safely run the ownership locks.

## Repository boundaries

- `backend/` and `web/` contain the application and regression tests.
- `deploy/`, `compose.yaml`, and the Cloud Build manifests contain deployment/build inputs. Local compose uses fake providers; build manifests are not a complete production qualification.
- `tools/qualification/` and `build-kit/scripts/` provide qualification and browser rehearsal tooling.
- Hash-addressed `build-kit/evidence/bench-pages` captures and legacy reference contracts are test inputs.
- [Legacy archives](legacy/README.md) index preserved historical material and its original paths. Keep active evidence where its replays and citations expect it.
- `docs/verification/` contains immutable historical evidence. It must not be presented as a fresh test of modified source.
- `tools/deepseek-delegate/` is a retained optional helper, not the default Cursor coding path. See [AGENTS.md](AGENTS.md) for orchestration and models.
- Local dependency environments, generated builds, run logs, customer data, credentials, SQLite stores, and source exports stay out of Git. Preserve user editor settings; do not commit `.cursor/model-usage.jsonl`.

`python3 build-kit/scripts/kit.py doctor` checks the current checkout, required development commands and research guard hashes. `python3 build-kit/scripts/kit.py run-check kit-check` runs the tooling tests and records a local receipt. Historical governance commands (`verify`, `preflight`, `status`, `next`, `accept`) require archived state.

Local browser campaigns use synthetic providers and temporary stores:

~~~sh
PB_TICKET_READING_PREVIEW=1 python3 build-kit/scripts/synthetic_browser_matrix.py --out /tmp/pb-free-UNIQUE
python3 build-kit/scripts/synthetic_rehearsal.py --service-phase paid --out /tmp/pb-paid-UNIQUE
~~~

Use a new output path per run. These checks do not qualify physical cameras, real providers, live mail or customer charges.