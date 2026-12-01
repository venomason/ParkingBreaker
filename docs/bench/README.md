# Filing benchmark inputs

These files preserve the expected results and official-source captures used in local qualification. Use the [launch roadmap](../ROADMAP.md) and [dated readiness receipts](../BETA-READINESS.md#4-historical-verification-receipt-ledger) for release decisions.

| Input | Use |
| --- | --- |
| [Jurisdiction answer key](answer-key.jsonl) and [San Francisco answer key](sf-answer-key.jsonl) | Expected benchmark results. The [answer-key tests](../../backend/tests/test_bench_key_review.py) check their evidence handling. |
| [October 27 city dossiers](deep-city-dossiers-2026-10-27.md) | Dated research used by the [trick-case tests](../../backend/tests/test_tricks_hunter.py) and [unserviceable-case tests](../../backend/tests/test_unserviceable.py). |
| [Saved pages](../../build-kit/evidence/bench-pages/) | Hash-addressed source captures and extracted text. A source file and a same-hash text companion serve different purposes. |
| [Saved source-gap examples](../../build-kit/evidence/benchmark-source-gaps-2026-11-14/) | Official pages and PDF text used by the [source-gap regressions](../../backend/tests/test_bench_source_gaps.py). |

Keep paths and contents stable when reorganizing the repository. For a change to an expectation or capture, verify the issuer and filing stage, then update the relevant fixture and run its regression tests together.
