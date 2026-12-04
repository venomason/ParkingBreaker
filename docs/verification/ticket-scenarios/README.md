# Ticket decision and fallback rehearsal

For the current signed candidate `95eafc5`, read the [release evidence](../saugus-launch-continuation-2026-12-03.json) and the [53 newly attributed family pairs and 103 open sweeps](launch-pair-evidence.json). The [coverage report](coverage.md) explains the tested states and the remaining hosted and device limits.

For predecessor `10818ff`, start with the [printed-direction matrix and provider status](../saugus-printed-instructions-2026-12-03.json). Each of the 30 rows has an executable test ID, chosen inputs, expected result, observed customer message and database counts. Eleven new declared fields are classified in the updated indexes. The inherited typed-assertion index and trial counts retain the revisions that produced them.

```sh
(cd backend && PB_PROVIDER_MODE=preview uv run pytest -q tests/test_printed_instruction_intake.py)
python3 build-kit/scripts/synthetic_rehearsal.py --ticket-reading-preview --service-phase paid --out /tmp/pb-new-desktop
(set -e
for check in printed-refusal packet-approval text-fidelity; do
  python3 tools/qualification/printed_instructions_android.py --case "$check" \
    --desktop-receipt /tmp/pb-new-desktop/rehearsal.json --out "/tmp/pb-phone-$check"
done
)
```

Use a fresh output directory for each run. On the verification branch the phone runner supports all three cases. It expects an authorized USB Android device running Chrome. The case results distinguish customer refusal, simulated dispatch and draft text fidelity.

The hosted Saugus ticket explicitly had no separate deadline or notice date. Its governing source said the appeal must be received within 21 days of the ticket date. The guard retained no verified answer about a separate fixed deadline. The real owner stopped before checkout. The hosted evidence ends there. [Original ticket, excerpts and receipts](saugus-origin.json)

Start with the [measured results and remaining risks](coverage.md). The [per-field classification](field-status.tsv), [typed assertion index](field-assertions.json), [additional declared fields](additional-contracts.json) and [SQL and provider evidence](hidden-field-status.tsv) extend the original contract map. The [family interaction ledger](family-interactions.json) and [existing parameter tables](existing-tables.json) identify which pairs actually ran.

The [coverage audit](audit.md) and [field decision table](field-decisions.tsv) record the initial investigation. The [schema index](fields.json) links fields to authorities, interactions, outcomes, evidence and individual coverage limits. The [durable and provider index](durable-and-provider-fields.json) includes hidden columns and wire keys. The [inherited evidence](inherited-evidence.json) records named tests, fixture arguments and original assertions on signed `ba9653655bfbc68b44c17c3a0299033c97ef9231`. Retrospective reconstruction uses saved official pages and the normalized report. An injected research answer proves only how the application treats that answer.

| Executable table | Questions it answers |
| --- | --- |
| [Checkout decisions](matrix.json) | Do the saved research, source scope, printed date, standing, freshness and restart result in the correct offer or specific refusal? Each refused customer attempts checkout. SQLite and both provider seams are inspected. |
| [Full local journeys](journeys.json) | Ten inputs vary across captured-source discovery, ticket and contact facts, saved terms, packet inspection and interrupted dispatch. Each owner must reach exactly one test capture and one test letter at the verified office. |
| [Other interactions and boundaries](interactions.json) | Explicit versus imputed notice dates, old approvals, source priority, unknown mandatory items, exact source age, loss of provider response and lookup after expiry. Each row points to an executable pytest ID. |
| [Browser fixture](browser-fixtures.json) | Six local stop fixtures cover three filing refusals, a charge pending refund, its confirmed full refund, and a saved historical charge with insufficient refund evidence. Chromium renders the saved-case page, including its exact message, issuer link, edit button, lack of a card field and its behavior after reload. This layer routes saved API replies. |

## Replay

From the checkout root on Linux with the project dependencies installed, run the following offline. The test doubles own every model, Stripe and Lob call.

```sh
UV_OFFLINE=1 make sync
backend/.venv/bin/python tools/qualification/ticket_field_inventory.py --check
backend/.venv/bin/python tools/qualification/ticket_scenarios.py --out /var/tmp/pb-ticket-scenarios.json
UV_OFFLINE=1 make check qualification-check
python3 build-kit/scripts/kit.py doctor
```

The measured [per-case results](observations.json), [browser results](ui-observations.json) and [signed-revision evidence](run-evidence.json) accompany the tables.

The focused runner checks the two pairwise design denominators and rejects missing, extra or duplicate scenario IDs. The report gives the Git revision, working-tree status, individual outcomes and captured observations. Full regression counts are a separate engineering check.

For the six local Chromium cases, use a production build of the signed frontend. Its content security policy applies during the test. In one terminal, from the root with the repository's web dependencies installed:

```sh
NEXT_PUBLIC_LIVE_API=1 PB_PROVIDER_MODE=preview NEXT_TELEMETRY_DISABLED=1 make web-check
cd web && npm run start -- --hostname 127.0.0.1 --port 31763
```

In a second terminal run:

```sh
cd web && SYNTHETIC_BASE_URL=http://127.0.0.1:31763 npx --no-install playwright test tests/ticket-field-stops.spec.ts
```

If Chromium is installed separately, set `PLAYWRIGHT_CHROME_PATH` to its executable. Stop the local web server after the check. These commands do not exercise a hosted service or genuine provider credentials.


### Regenerate the field and pair indexes

The first command verifies the supplemental contract index. The remaining commands write fresh reports to the specified files.

```sh
backend/.venv/bin/python tools/qualification/ticket_contract_inventory.py --check
backend/.venv/bin/python tools/qualification/ticket_assertion_inventory.py --out /var/tmp/pb-typed-fields.json
python3 tools/qualification/ticket_hidden_fields.py --out /var/tmp/pb-hidden-fields.tsv
python3 tools/qualification/ticket_field_status.py --out /var/tmp/pb-field-status.tsv
```

To reproduce the existing pytest table totals with fresh local results, collect the backend suite into a JUnit report and run the pair index. Supply multiple JUnit paths in time order to apply a targeted rerun to an earlier result.

```sh
(cd backend && .venv/bin/python -m pytest tests --junitxml=/var/tmp/pb-coverage.xml)
backend/.venv/bin/python tools/qualification/ticket_existing_tables.py --junit /var/tmp/pb-coverage.xml --out /var/tmp/pb-existing-tables.json
```

### Replay the photo and date regressions

From the root, use a fresh output directory for the complete local HTTPS, SQLite and fake-provider flow. This operation starts and stops its own local services. It covers replacing an actual file, saving the form, reload, and a new synthetic reading.

```sh
python3 build-kit/scripts/synthetic_rehearsal.py --ticket-reading-preview --service-phase paid --out /tmp/pb-paper-replay
(cd web && npx --no-install playwright test tests/ticket-paper-dates.spec.ts tests/launch1.spec.ts)
```

For an authorized Android device with Chrome already open, the following local USB check renders the paper-date screen. It opens and closes its own test tab. To replay the three saved filing stops too, start the local frontend as above and reverse its port to the device.

```sh
(
  set -eu
  port=$(adb forward tcp:0 localabstract:chrome_devtools_remote)
  trap 'adb forward --remove "tcp:$port"' EXIT
  cd web
  PB_ANDROID_CDP="http://127.0.0.1:$port" npx --no-install playwright test tests/launch1.spec.ts -g PAPER-DISPLAY
)
```

For the three-stop run use `adb reverse --no-rebind tcp:31763 tcp:31763` only if this port is free on the phone. Use the same local `PB_ANDROID_CDP`, set `SYNTHETIC_BASE_URL=http://127.0.0.1:31763`, and select `tests/ticket-field-stops.spec.ts`. Remove the owned reverse mapping with `adb reverse --remove tcp:31763` on exit. No provider or customer credentials are used.
