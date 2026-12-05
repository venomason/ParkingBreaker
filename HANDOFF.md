# ParkingBreaker launch handoff

**Public preview only. Paid intake is closed.** Google sign-in succeeded. The December 4 private run built both images, stopped at the integrated HTTPS health check, and completed cleanup before ticket upload. The next gate is a separately scoped private staging check. [Release decision](docs/BETA-READINESS.md#one-order-release-decision) · [Staging receipt](docs/verification/saugus-private-health-2026-12-04.json)

| Rehearsal input | Value |
| --- | --- |
| Signed application | `00913b093791b2e5ff48c402b4dd923e583681cb` |
| Runner manifest SHA-256 | `af9bd170c0803c70be26380cb0d0d4bb14ab583705e39e00a2aad789e6e1ee1f` |
| Installed private operator | `64b7d7c50b06096a162affcd1ffff84c9c578cce` |
| Target and limits | `pb-qual-backend-01`, $1.82, 90 minutes, one Stripe test capture, one Lob test letter, zero public paid slots |

1. Preserve the consumed run. Qualify the private API, frontend and HTTPS gateway using the signed diagnostic change `0b2a771` in a fresh allocation. Pass requires test mode and the exact application commit through HTTPS, plus a reachable privacy page. [Private run procedure](docs/operations/controlled-beta.md#december-3-post-login-command)
2. Verify the approved PDF and envelope, original-order interruption recovery, one test capture, one test letter and teardown. The December 3 hosted run completed OCR and stopped at ticket comparison before authorization. The saved filing reply and exact packet passed local checks. The Android checkout result used a physical phone with local simulated services. [Hosted and local evidence](docs/verification/saugus-comparison-2026-12-03.json)
3. For the first live slot, qualify the distinct standing target, off-host restore, actual phone and email access, physical mail, live callbacks and timed human acknowledgment. The project had zero Cloud Monitoring checks, policies or channels on the last readback. Production cutover requires signed `R07`, including the owner’s funding and activation decision. [Standing and activation procedure](docs/operations/controlled-beta.md#live-activation-through-the-same-command)

Shipping follow-up `7392bcf` includes the Saugus prior-filing check introduced in `5bda892` and the corrected test fixtures. Signed fallback `5bf2628` preserves the saved answer. The private rehearsal above uses its own pinned source. The shipping revision still needs verification on its target before it can serve a paid order. [Shipping checks](docs/verification/saugus-prior-filing-2026-12-04.json)

GitHub `main` carries the maintained source, operator and handoff. The `qualification/saugus-00913b0` tag identifies the sealed rehearsal application. The December 4 runner and allocation are closed. The roadmap directs follow-up work to the first open gate and sends unrelated findings to the post-launch list. [Repository map](README.md) · [Legacy archive](legacy/README.md)

The cleanup revision `cab82d4` passed `make check qualification-check` with 15,003 backend tests and both offline self-tests. `make web-check` passed. The main integration retained the tested application and build inputs and passed 167 operator tests. The sealed private launcher passed its offline preflight.
