# ParkingBreaker engineering handoff · December 1, 2026

**Next release gate.** Keep signed candidate `8f0fa8c` and verify checkout and recovery on one Saugus order in the private sandbox. The recorded rehearsal proposal still awaits Amir’s approval. Both hosted filing decisions already passed. Public paid intake is closed. [Release decision](docs/BETA-READINESS.md#one-order-release-decision)

## Start here

1. Use branch `handoff/2026-12-01` to continue the work. Its checkout on the original workstation is `~/Workspace/parkingbreaker-handoff-20261201`. The Desktop checkout contains earlier working changes and is still the path used by local rehearsal tools.
2. Use the workflow for repository changes and the roadmap for task order. [Engineering workflow](AGENTS.md) · [Active roadmap task](docs/ROADMAP.md#now--prove-checkout-and-fulfillment-after-the-google-hosted-filing-decision)
3. Use the full application SHA below for rehearsal builds. Check Amir’s approval for this exact candidate, runner, window and cap before starting a hosted run. The private runner and provider access are separate from the Git checkout.

| Item | Identifier |
| --- | --- |
| Signed application | `8f0fa8c0d8f4b81c1ef95b12d01354c6dd776381` on `qualification/saugus-filing-review-20261130` |
| Parent on the Desktop qualification branch | `462a46cfe0b46a01c308cf454dbb509b4a2f3433` |
| Sealed checkout runner manifest | `a315649f4d7e106c4af2b327eb498e12b6410f8e647c271ad0abd720d761994e` |
| Pinned signed source archive | `724fc6740eab6d88a2fa39e8240a97319eb1285d3c37a70f6213be3648ad63ff` |

The candidate includes the single-slot admission and packet-character fixes. The handoff branch adds the later release records, archived documents and an unused-import cleanup in the offline vision tool. Its application fingerprint matches the candidate.

## What the evidence establishes

| Environment | Result | Open item |
| --- | --- | --- |
| Workstation & local runner telemetry, December 1 | Reclaimed 3,127 MiB in `/tmp` (`80%` to `29%` used) and re-verified GPG signatures, `kit.py doctor`, and all 60 runner + 25 local hashes. Forced local private-access failures on pinned `browser-with-registry.cjs` proved distinct receipts for HTTP 503 (`code: request_unavailable`), network failure (`network_failed` / `aborted`), and 30s no-response timeout (`ticket_uploaded: false`) with zero credential leakage (`~/Vault/Ops/runs/pb-six-gates-20261201.s5EZ5a/gate1-forced-private-access-failures/`). | Complete physical Foxx A56 (`A56H202408049221`) fictional-ticket smoke test, isolated upgraded-data rollback verification, and payment/mail/callback reconciliation in `~/Vault/Ops/runs/pb-six-gates-20261201.s5EZ5a/`; refresh `gcloud auth login` for `amir@srorapid.com` before VM SSH readback or hosted run. |
| Hosted private sandbox, November 30 | With admission closed, the owner received a saved \$19.99 Certified Mail offer and the non-owner received the permission-letter refusal. The original case and price survived the API and worker restart. | The readiness probes ended the original browser session before checkout resumed. The API took about 10.6 seconds to start. There were zero authorization, payment or mail attempts. Teardown was verified and the approval was consumed. |
| Local HTTPS browser and signed API | The original login survived restart. After exact PDF and envelope approval, the fake mail provider accepted the letter and the worker was interrupted. Recovery found the original letter and captured the original authorization once. The dispatched bytes matched the approval. | Verify the same flow with payment and mail sandbox providers. |
| Returning non-owner, local | The initial filing response explained the missing permission letter. After slot binding, the reopened case showed the generic reserved-checkout message. Authorization returned HTTP 409. | Preserve the specific filing explanation when the customer returns. |

The [Saugus ledger](docs/verification/saugus-filing-output-2026-11-28.json) contains the named records `november_30_8f0fa8c_hosted_rehearsal`, `november_30_8f0fa8c_checkout_runner_preparation` and `november_30_8f0fa8c_local_browser_checkout_and_interrupted_recovery`. Each links the underlying evidence and explains its scope. Carbon’s follow-up review timed out. No independent sign-off resulted from that attempt.

## Resume the private rehearsal

Before spending, recover any recorded decision from Amir for this exact candidate, runner, time and budget. The prepared scope is **one private window, at most 90 minutes, $1.82 total incremental spend, at most one sandbox capture and one test letter, with public capacity zero**. The previous run recorded $0.20 estimated model use. Aggregate invoices and the older $0.24 and $0.48 reservations were unresolved. Recheck budget and window state at execution time. [Approval and run procedure](docs/operations/controlled-beta.md#deployed-two-photo-filing-rehearsal)

Check `~/Vault/Ops/STOP` first. Run these read-only checks from the handoff checkout on the original workstation. They verify the signed candidate object and runner files. Verify the actual running revision and test mode separately through the runbook before uploading either ticket.

```sh
(
  set -eu
  test ! -e "$HOME/Vault/Ops/STOP"
  candidate=8f0fa8c0d8f4b81c1ef95b12d01354c6dd776381
  runner="$HOME/Vault/Ops/runs/pb-saugus-component-124f4e5-retry1/linked-form-component1/hosted-runner-8f0fa8c-checkout2"
  manifest=a315649f4d7e106c4af2b327eb498e12b6410f8e647c271ad0abd720d761994e
  git status -sb
  TMPDIR=/var/tmp git verify-commit "$candidate"
  cd "$runner"
  printf '%s  preflight-evidence.sha256\n' "$manifest" | sha256sum --strict -c -
  sha256sum --strict --quiet -c preflight-evidence.sha256
  sha256sum --strict --quiet -c local-verification.sha256
)
```

1. Check previous builds, window and expiry state, and any partial receipts. Reconcile an existing attempt before starting another. Refresh interactive `gcloud auth login` for `amir@srorapid.com` if expired so read-only IAP checks and staging succeed. The previous hosted evidence is beside the sealed runner. The local browser evidence is in `~/Vault/Ops/runs/pb-saugus-local-browser-20261130.kitB6I`, and the December 1 six-gate evidence is in `~/Vault/Ops/runs/pb-six-gates-20261201.s5EZ5a`.
2. After approval, refresh the fictional photo fixtures and confirm the target and budget. Start with cap `0` and no selected intake. Bring both isolated browsers to the verified `8f0fa8c` test-mode upload screen (`#ticketVision`) before either uploads. Check both filing decisions and verify zero authorization, payment and mail attempts. Do not proceed to Stripe or Lob unless the non-owner is refused specifically for the missing permission letter (`S3`, `STOPPED_NO_CHARGE`) before any card hold. Stop and record the first incorrect result. [Saugus fixture generator](tools/qualification/saugus_ticket.py)
3. After both controls pass, bind cap `1` to the original owner intake and restart the API and worker while keeping the original browser open. Verify test-mode health, the signed revision, the same case and price, and zero attempts before card entry.
4. Inspect and approve the exact PDF and envelope before releasing dispatch. Interrupt and recover that same sandbox order across the uncertain mail-create boundary, looking up the original letter and proving at most one sandbox capture and one test letter with zero duplicates. Verify teardown and record costs with unknown amounts marked.

## What still stands between this rehearsal and a paid order

The private rehearsal addresses the first two gates. The launch decision for one eligible registered-owner Saugus order covers all six. [Acceptance criteria and owners](docs/BETA-READINESS.md#one-order-release-decision)

1. Finish filing and refusal coverage on the release build.
2. Verify hosted checkout, dispatch and same-order recovery.
3. Qualify the standing deployment, backup schedules and monitoring.
4. Demonstrate rollback or recovery on upgraded data.
5. Check physical Certified Mail, real phones, delivered email and human alert response.
6. Reconcile billing and reserves, verify live callbacks, and obtain Amir’s decisions on price, disclosures, privacy and retention, support and the funded activation window.

## Checks a successor can rely on

The signed candidate and this handoff checkout produced the same application fingerprint, `465c35ae8ce3e80deea2458558b2940e842def39ec0ac7a931ed80a8b84f160c`. The earlier qualification recorded 14,415 backend tests and 427 simulated browser checks passing. The first cleanup passed both offline qualification self-tests, six kit tests, four contract regressions, four source-export tests and the frozen-guard doctor. The follow-up audit passed 30 filing-fixture regressions and seven support intake tests. The package source, web application and deployment files match the signed candidate. [Qualification record](docs/BETA-READINESS.md)

## Recovering this transition

The private transition folder is `~/Vault/Ops/runs/pb-transition-20261201.bOQvqh/`. The bundle carries the handoff and qualification branches with their Git history. Run the commands from the directory where you want the restored checkout. On another workstation, point `transition` to the directory containing the bundle and its checksum file.

```sh
(
  set -eu
  transition="$HOME/Vault/Ops/runs/pb-transition-20261201.bOQvqh"
  bundle=parkingbreaker-handoff-polished.bundle
  (cd "$transition" && sha256sum -c "$bundle.sha256")
  git clone -b handoff/2026-12-01 "$transition/$bundle" parkingbreaker-handoff
  cd parkingbreaker-handoff
  candidate=8f0fa8c0d8f4b81c1ef95b12d01354c6dd776381
  test "$(git rev-parse origin/qualification/saugus-filing-review-20261130)" = "$candidate"
  TMPDIR=/var/tmp git verify-commit HEAD "$candidate"
  git fsck --full --no-dangling
  test -z "$(git status --porcelain)"
)
```

Restore the private runner, pre-cleanup Desktop patch and archived outputs separately if needed. The transition folder contains `desktop-before.patch` and three inventories, `generated-archive.json`, `generated-archive-audit2.json` and `generated-archive-build.json`. The inventories cover 30 output directories under `~/Archive/ParkingBreaker-legacy/pb-transition-20261201.bOQvqh/` and give their original paths, checksums and restoration instructions.

Find moved tracked documents and the retired journal tool in the [historical index](legacy/README.md). [Receipt ledger](docs/BETA-READINESS.md#4-historical-verification-receipt-ledger) · [Benchmark inputs](docs/bench/README.md)
