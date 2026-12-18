# ParkingBreaker v9 · December 17, 2026

1. **Next up is the end-to-end browser and checkout rehearsal** on an isolated database and port. Exercise the current build through Chromium, Firefox and WebKit plus `qa.checkout`: upload, reader outage and retry, email verification, card refresh, approval, one dispatch and reconciliation.
2. Then collect **private Santa Monica order evidence** against the actual provider chain. Keep sales, paid intake and real mail closed until the owner approves the exact release.
3. The customer reader is **DeepSeek `deepseek-flash`** with an **8,000-token input cap**. Gemini and Vertex adapters are removed. `qa.reader_trial` is offline-only (`--offline`); the seven-case synthetic DeepSeek trial passed **7/7**, with the receipt in `v9/output/evidence/deepseek-trial-20261218T010132Z.json`.

**Baseline** · **275 tests** on the current tree. Evidence files under `v9/output/evidence/` still describe earlier builds; refresh them on the final candidate. Check existing Resend events only. [Full handoff](HANDOFF.md) · [Remaining launch checks](PILOT-ACCEPTANCE.md)
