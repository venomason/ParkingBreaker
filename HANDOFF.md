# ParkingBreaker engineering handoff · December 1, 2026

**Decision for the next operator:** keep signed application candidate `8f0fa8c`. The public site is a preview. Paid intake is closed. The owner has requested a repository transition. The next proposed spend is a separate private Saugus sandbox rehearsal, pending approval. A passing rehearsal would establish hosted checkout for this candidate. Public activation has further requirements. [Release decision](docs/BETA-READINESS.md#one-order-release-decision)

## Start here

1. Work from the local branch `handoff/2026-12-01`. On the original workstation its clean checkout is `~/Workspace/parkingbreaker-handoff-20261201`. The Desktop operational checkout has prior working changes and local rehearsal helpers. Some operator scripts reference that absolute Desktop path. Keep it available.
2. Read [AGENTS.md](AGENTS.md), then [the first roadmap section](docs/ROADMAP.md#now--prove-checkout-and-fulfillment-after-the-google-hosted-filing-decision) and the [one-order decision](docs/BETA-READINESS.md#one-order-release-decision). The roadmap owns remaining work. This handoff points to the evidence needed to resume.
3. Resolve the Git objects and the private runner independently. The handoff branch includes later evidence and repository housekeeping. Use the full application SHA below wherever a build revision is required. The private runner and receipts are workstation artifacts. A source-only clone can run offline checks. On a new machine, the private operator artifacts and provider access must be provisioned separately before a hosted rehearsal.

| Item | Identifier |
| --- | --- |
| Signed application | `8f0fa8c0d8f4b81c1ef95b12d01354c6dd776381` on `qualification/saugus-filing-review-20261130` |
| Parent on the Desktop qualification branch | `462a46cfe0b46a01c308cf454dbb509b4a2f3433` |
| Sealed checkout runner manifest | `a315649f4d7e106c4af2b327eb498e12b6410f8e647c271ad0abd720d761994e` |
| Pinned signed source archive | `724fc6740eab6d88a2fa39e8240a97319eb1285d3c37a70f6213be3648ad63ff` |

The candidate includes both the single-slot admission and packet-character fixes. Before transition, the Desktop tracked application, tests and qualification tools matched the signed child. Four later release records were brought forward from that checkout. The handoff removes one unused import from the offline vision qualification tool. The signed candidate has its own ref even if its temporary worktree expires.

## What the evidence establishes

| Environment | Result | Remaining question |
| --- | --- | --- |
| Hosted private sandbox, November 30 | With admission closed, the registered owner had a saved $19.99 Certified Mail offer. The non-owner received the official permission-letter refusal. Both were uncharged. The original case and price survived the API and worker restart. | The runner closed the owner browser during the 10.6-second startup. There were zero authorization, payment or mail attempts. That 90-minute approval was consumed and teardown verified. |
| Local HTTPS browser and signed API | The original login survived restart. The browser approved the exact PDF and envelope. After the fake mail service accepted the letter, the worker was interrupted. Recovery found that original letter and captured once on the original authorization. The dispatched bytes matched the approval. | The card SDK and providers were simulated. Real sandbox capture and test-letter recovery on the same order remain open. |
| Returning non-owner, local | The initial filing response explained the missing permission letter. After the slot was bound to the owner, reopening showed the generic reserved-checkout message. Authorization still returned HTTP 409. | Track the lost explanation on return. The original hosted filing outcome remains valid. |

The [Saugus ledger](docs/verification/saugus-filing-output-2026-11-28.json) contains the named records `november_30_8f0fa8c_hosted_rehearsal`, `november_30_8f0fa8c_checkout_runner_preparation` and `november_30_8f0fa8c_local_browser_checkout_and_interrupted_recovery`. Each links the underlying evidence and explains its scope. Carbon’s follow-up review timed out. No independent sign-off resulted from that attempt.

## Resume the private rehearsal

Before spending, recover any recorded decision from Amir for this exact candidate, runner, time and budget. The prepared scope is **one private window, at most 90 minutes, $1.82 total incremental spend, at most one sandbox capture and one test letter, with public capacity zero**. The previous run recorded $0.20 estimated model use. Aggregate invoices and the older $0.24 and $0.48 reservations were unresolved. Recheck budget and window state at execution time. [Approval and run procedure](docs/operations/controlled-beta.md#deployed-two-photo-filing-rehearsal)

These checks read local state on the original workstation. Run them from the repository before operating the private runner.

```sh
candidate=8f0fa8c0d8f4b81c1ef95b12d01354c6dd776381
runner="$HOME/Vault/Ops/runs/pb-saugus-component-124f4e5-retry1/linked-form-component1/hosted-runner-8f0fa8c-checkout2"
git status -sb
TMPDIR=/var/tmp git verify-commit "$candidate"
( cd "$runner" && printf '%s  preflight-evidence.sha256\n' a315649f4d7e106c4af2b327eb498e12b6410f8e647c271ad0abd720d761994e | sha256sum -c - && sha256sum --strict --quiet -c preflight-evidence.sha256 && sha256sum --strict --quiet -c local-verification.sha256 )
```

- Check `~/Vault/Ops/STOP`, previously submitted builds, the window, expiry timer and any partial run receipts. Reconcile an existing attempt before starting work. The archived runner beside this one contains the prior completed run. The local browser evidence is in `~/Vault/Ops/runs/pb-saugus-local-browser-20261130.kitB6I`.
- After authorization, refresh the dated fictional photo fixtures and target/budget checks. Follow the paired runner and the operating procedure. Keep admission closed until both cases pass. Stop at the first wrong filing result and preserve its evidence.
- Bind the single slot to the original owner intake. Keep the browser through the API and worker restart. Verify the signed test-mode health response, case, price and both zero-charge controls before card entry. Inspect the actual PDF and envelope. Recover any uncertain create by looking up the original object. Reconcile one capture and one test letter, then verify teardown and record actual or unknown costs.

## What still stands between this rehearsal and a paid order

The release record has six groups. The rehearsal directly addresses the first two. (1) Finish release-matched filing/refusal coverage. (2) Verify hosted checkout and recovery. (3) Qualify the standing deployment, backup schedules and monitoring. (4) Demonstrate rollback or recovery on upgraded data. (5) Check physical Certified Mail, real phones, delivered email and human alert response. (6) Reconcile billing and reserves, verify live callbacks, and obtain Amir’s decisions on pricing, disclosures, retention/privacy, support and a funded one-order activation window. [Acceptance criteria and owners](docs/BETA-READINESS.md#one-order-release-decision)

For future status reports, name the milestone that passed, the environment it passed in, what remains before the first paid order, and any newly discovered defect. The first paid order under consideration is one eligible registered-owner Saugus first-stage contest.

## Checks a successor can rely on

The signed candidate and this handoff checkout produced the same application fingerprint, `465c35ae8ce3e80deea2458558b2940e842def39ec0ac7a931ed80a8b84f160c`. The earlier qualification recorded 14,415 backend tests and 427 simulated browser checks passing. The first cleanup passed both offline qualification self-tests, six kit tests, four contract regressions, four source-export tests and the frozen-guard doctor. The follow-up audit passed 30 filing-fixture regressions and seven support intake tests. The package source, web application and deployment files match the signed candidate. [Qualification record](docs/BETA-READINESS.md)

## Recovering this transition

On the original workstation the private transition folder is `~/Vault/Ops/runs/pb-transition-20261201.bOQvqh/`. It contains the pre-cleanup Desktop patch, archive inventories and verification receipts. The private Git bundle `parkingbreaker-handoff-audit2.bundle` carries both branches and their Git history. A successor with authorized access can restore them with these commands.

```sh
git clone -b handoff/2026-12-01 /path/to/parkingbreaker-handoff-audit2.bundle parkingbreaker-handoff
cd parkingbreaker-handoff
git status -sb
git rev-parse origin/qualification/saugus-filing-review-20261130
```

Use the [historical index](legacy/README.md) to find the moved documents and retired journal tool. Thirty inactive generated output directories were moved to the private archive under `~/Archive/ParkingBreaker-legacy/pb-transition-20261201.bOQvqh/`. In the transition folder, `generated-archive.json`, `generated-archive-audit2.json` and `generated-archive-build.json` record original locations, checksums and restoration instructions. Tracked evidence stays at the paths referenced by the [receipt ledger](docs/BETA-READINESS.md#4-historical-verification-receipt-ledger) and [benchmark tests](docs/bench/README.md).
