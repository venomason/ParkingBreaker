# Ticket decision and fallback rehearsal

The hosted Saugus ticket explicitly had no separate deadline or notice date. Its governing source said the appeal must be received within 21 days of the ticket date. The guard retained no verified answer about a separate fixed deadline. The real owner stopped before checkout. The hosted evidence ends there. [Original ticket, excerpts and receipts](saugus-origin.json)

Start with the [coverage audit](audit.md) and [field decision table](field-decisions.tsv). The [schema index](fields.json) links fields to authorities, interactions, outcomes, evidence and individual coverage limits. The [durable and provider index](durable-and-provider-fields.json) includes hidden columns and wire keys. The [inherited evidence](inherited-evidence.json) records named tests, fixture arguments and original assertions on signed `ba9653655bfbc68b44c17c3a0299033c97ef9231`. Retrospective reconstruction uses saved official pages and the normalized report. An injected research answer proves only how the application treats that answer.

| Executable table | Questions it answers |
| --- | --- |
| [Checkout decisions](matrix.json) | Do the saved research, source scope, printed date, standing, freshness and restart result in the correct offer or specific refusal? Each refused customer attempts checkout. SQLite and both provider seams are inspected. |
| [Full local journeys](journeys.json) | Ten inputs vary across captured-source discovery, ticket and contact facts, saved terms, packet inspection and interrupted dispatch. Each owner must reach exactly one test capture and one test letter at the verified office. |
| [Other interactions and boundaries](interactions.json) | Explicit versus imputed notice dates, old approvals, source priority, unknown mandatory items, exact source age, loss of provider response and lookup after expiry. Each row points to an executable pytest ID. |
| [Browser fixture](browser-fixtures.json) | Three real backend stop responses captured from local tests. Chromium renders the saved-case page, including its exact message, issuer link, edit button, lack of a card field and its behavior after reload. This layer routes saved API replies. |

## Replay

From the checkout root on Linux with the project dependencies installed, run the following offline. The test doubles own every model, Stripe and Lob call.

```sh
UV_OFFLINE=1 make sync
backend/.venv/bin/python tools/qualification/ticket_field_inventory.py --check
backend/.venv/bin/python tools/qualification/ticket_scenarios.py --out /var/tmp/pb-ticket-scenarios.json
UV_OFFLINE=1 make check qualification-check
python3 build-kit/scripts/kit.py doctor
```

The focused runner checks the two pairwise design denominators and rejects missing, extra or duplicate scenario IDs. The report gives the Git revision, working-tree status, individual outcomes and captured observations. Full regression counts are a separate engineering check.

For the three local Chromium cases, use a production build of the signed frontend. Its content security policy applies during the test. In one terminal, from the root with the repository's web dependencies installed:

```sh
NEXT_PUBLIC_LIVE_API=1 PB_PROVIDER_MODE=preview NEXT_TELEMETRY_DISABLED=1 make web-check
cd web && npm run start -- --hostname 127.0.0.1 --port 31763
```

In a second terminal run:

```sh
cd web && SYNTHETIC_BASE_URL=http://127.0.0.1:31763 npx --no-install playwright test tests/ticket-field-stops.spec.ts
```

If Chromium is installed separately, set `PLAYWRIGHT_CHROME_PATH` to its executable. Stop the local web server after the check. These commands do not exercise a hosted service or genuine provider credentials.
