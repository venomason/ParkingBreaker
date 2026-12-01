# ParkingBreaker

ParkingBreaker helps drivers submit their own first-stage municipal parking appeals by mail. The driver confirms the ticket facts and wording and approves the exact PDF and mailing envelope. The service checks official filing requirements, destination and timing before offering Certified Mail.

**Public preview only. Paid intake is closed.** The next private rehearsal tests one eligible Saugus order from filing through sandbox checkout and interrupted dispatch. A successful rehearsal still leaves the standing deployment, rollback, physical delivery and owner activation decisions open. [Release decision](docs/BETA-READINESS.md#one-order-release-decision)

## Taking over this repository

Start with [HANDOFF.md](HANDOFF.md) for the signed application SHA, pinned runner, approval boundary, verified results and the first read-only commands. Use the [roadmap](docs/ROADMAP.md) for the work queue. The engineering workflow applies to every coding assistant.

| Document | Authority |
| --- | --- |
| [Execution roadmap](docs/ROADMAP.md) | Remaining work, decisions, dependencies and acceptance criteria |
| [Beta readiness](docs/BETA-READINESS.md) | Current release decision and source-specific evidence |
| [Engineering workflow](AGENTS.md) | Worker selection, supervision and telemetry constraints |
| [Telemetry foundation](docs/TELEMETRY-FOUNDATION.md) | Implemented ledger schema, hooks and explicit limitations |
| [OCR routing](docs/OCR-ROUTING.md) | Provider selection, thresholds and customer confirmation |
| [Customer Choice Rules](docs/CUSTOMER-CHOICE-RULES.md) | Guarantee, causation and correction boundaries |
| [Controlled-beta operations](docs/operations/controlled-beta.md) | Target validation, sandbox rehearsal, activation and recovery |
| [Service mode](docs/operations/service-mode.md) | Durable control for new paid authorizations |
| [Support system](support-system/README.md) | Implementation, deployment prerequisites and local checks |
| [Benchmark inputs](docs/bench/README.md) | Saved filing sources, answer keys and their regression tests |
| [Historical index](legacy/README.md) | Archived plans, consolidation history, earlier session report and retired tooling |

## Development

Run from the repository root on Linux with Python 3.12, uv and Node.js 24.

~~~sh
make sync                 # Python development dependencies via uv
make check                # backend lint, format, strict types and tests
make qualification-check  # offline research/image harness self-tests
python3 -m unittest discover -s tools/tests -v
cd web && npm ci           # frontend dependencies from lockfile
npm run dev               # http://localhost:3001
~~~

Run `make web-check` from the repository root for frontend lint, types and the production build. Run it sequentially with other Next.js builds and browser rehearsals. Use [.env.example](.env.example) for local configuration and keep credentials in their intended private stores. Use `PB_PROVIDER_MODE=preview` or `fake` for local work.

On Ubuntu, make sync selects /usr/bin/python3.12 and checks Linux OFD file-lock support. Override PYTHON only with a compatible Linux interpreter. Some packaged Python builds omit F_OFD_SETLK and cannot safely run the ownership locks.

## Repository boundaries

- `backend/` and `web/` contain the application and regression tests.
- `deploy/`, `compose.yaml` and the Cloud Build manifests contain deployment inputs. Local Compose uses fake providers. Follow the [target validation runbook](docs/operations/controlled-beta.md) for deployment qualification.
- `tools/qualification/` and `build-kit/scripts/` provide qualification and browser rehearsal tooling.
- The saved benchmark captures and legacy reference contracts are test inputs. See the [benchmark inputs](docs/bench/README.md) and [historical index](legacy/README.md).
- The [receipt ledger](docs/BETA-READINESS.md#4-historical-verification-receipt-ledger) indexes dated observations tied to their original code, configuration and environment.
- The [optional DeepSeek CLI helper](tools/deepseek-delegate/README.md) is retained. See [AGENTS.md](AGENTS.md) for the current coding workflow.
- Local dependency environments, generated builds, run logs, customer data, credentials and source exports stay out of Git. Preserve user editor settings.

`python3 build-kit/scripts/kit.py doctor` checks the current checkout, required development commands and research guard hashes. `python3 build-kit/scripts/kit.py run-check kit-check` runs the tooling tests and records a local receipt. Historical governance commands (`verify`, `preflight`, `status`, `next`, `accept`) require archived state.

Local browser campaigns use synthetic providers and temporary stores:

~~~sh
PB_TICKET_READING_PREVIEW=1 python3 build-kit/scripts/synthetic_browser_matrix.py --out /tmp/pb-free-UNIQUE
python3 build-kit/scripts/synthetic_rehearsal.py --service-phase paid --out /tmp/pb-paid-UNIQUE
~~~

Use a new output path per run. These checks do not qualify physical cameras, real providers, live mail or customer charges.
