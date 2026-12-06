# ParkingBreaker launch handoff

**Public preview only. Paid intake is closed.** The December 5 hosted run on `7392bcf` stopped the registered owner before checkout because two layouts of the same Saugus mailing address appeared to conflict. Signed `94de89f` passed the local filing checks for those layouts and is the candidate for the next private rehearsal. [Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Hosted result](docs/verification/saugus-hosted-destination-2026-12-05.json) · [Local qualification](docs/verification/saugus-destination-layout-2026-12-05.json)

| Closed checkout5 rehearsal input | Value |
| --- | --- |
| Signed application | `00913b093791b2e5ff48c402b4dd923e583681cb` |
| Runner manifest SHA-256 | `af9bd170c0803c70be26380cb0d0d4bb14ab583705e39e00a2aad789e6e1ee1f` |
| Installed private operator | `64b7d7c50b06096a162affcd1ffff84c9c578cce` |
| Target and limits | `pb-qual-backend-01`, $1.82, 90 minutes, one Stripe test capture, one Lob test letter, zero public paid slots |

1. Obtain a fresh private allocation for signed `94de89f`. Verify the running revision, privacy document and test mode before uploading either synthetic ticket. Confirm the registered owner sees the Certified Mail offer and the non-owner without permission sees the specific refusal before a card hold. [Private rehearsal procedure](docs/operations/controlled-beta.md#december-5-shipping-rehearsal)
2. On the eligible order, verify the approved PDF and envelope. Interrupt dispatch, recover the original order and verify one test letter, one capture with its recorded basis, both signed callbacks and teardown. [Local recovery evidence and remaining hosted checks](docs/verification/saugus-destination-layout-2026-12-05.json)
3. For the first live slot, qualify the distinct standing target, off-host restore, actual phone and email access, physical mail, live callbacks and timed human acknowledgment. The project had zero Cloud Monitoring checks, policies or channels on the last readback. Production cutover requires signed `R07`, including the owner’s funding and activation decision. [Standing and activation procedure](docs/operations/controlled-beta.md#live-activation-through-the-same-command)

Signed fallback `5bf2628` preserved the original records in the local recovery check. Keep paid intake closed on rollback. The ticket-reading and prior-payment fixes from `2967712` are on the development line. The next private rehearsal remains pinned to `94de89f`. [Rollback evidence](docs/verification/saugus-destination-layout-2026-12-05.json) · [Ticket-reading and payment checks](docs/verification/saugus-comparison-2026-12-03.json)

GitHub `main` carries the maintained source, operator and handoff. The `qualification/saugus-00913b0` tag identifies the sealed rehearsal application. The December 4 runner and allocation are closed. The roadmap directs follow-up work to the first open gate and sends unrelated findings to the post-launch list. [Repository map](README.md) · [Legacy archive](legacy/README.md)

**December 6 development verification.** Signed integration `3e9995d` passed 15,031 backend tests, both offline qualification checks, the production web build and both simulated paid checkout campaigns. Chromium passed the controlled-free-beta journey at both viewport sizes. Firefox mobile passed on rerun. The Firefox desktop suite timed out at different steps in the same customer journey. That journey passed three consecutive isolated runs on both `3e9995d` and the preceding GitHub revision `127219a`. The full four-profile browser check remains open. [Release decision](docs/BETA-READINESS.md#one-order-release-decision)

The cleanup revision `cab82d4` passed `make check qualification-check` with 15,003 backend tests and both offline self-tests. `make web-check` passed. The main integration retained the tested application and build inputs and passed 167 operator tests. The sealed private launcher passed its offline preflight.
