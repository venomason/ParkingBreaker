# ParkingBreaker System & File Architecture Index

**Generated:** programmatic index (AST + ripgrep-style rules). **Do not treat as runtime authority.**

| | |
|---|---|
| Git HEAD | `f29ed0f43bc46d1a8c026f18fcaf4faa4a1ffb5f` |
| Tracked files | 1222 |
| Manifest | [`file-manifest.tsv`](file-manifest.tsv) |

## Summary stats

| classification | count |
|---|---|
| CONFIG_INFRA | 65 |
| DOC_ACTIVE | 65 |
| LEGACY_DEAD_CANDIDATE | 10 |
| OPS_TOOLING | 50 |
| PROD_RUNTIME | 383 |
| TEST_SUITE | 404 |
| VERIFICATION_ARTIFACT | 245 |

| primary_system (PROD_RUNTIME only) | count |
|---|---|
| UNCLASSIFIED | 174 |
| S7_SHARED_FOUNDATION | 109 |
| S2_JURISDICTION_LEGAL | 45 |
| S6_OPS_OBSERVABILITY | 18 |
| S5_FULFILLMENT_DISPATCH | 14 |
| S3_WORKSPACE_STATE | 9 |
| S1_INTAKE_OCR | 8 |
| S4_PAYMENTS_LEDGER | 6 |

## 1. System-by-system file tree & dataflow

### S1_INTAKE_OCR
**Spine:** upload → `blob_store` → `ticket_intake_service` / `ticket_ocr` / `ticket_vision` → workspace ticket-reading APIs → `web` Step 1 / `TicketFactReview`.

**Entrypoints:** `POST /workspaces/{{id}}/photos`, `GET|POST /workspaces/{{id}}/ticket-reading`, `ticket-review`, `ticket-confirmation` ([`api/app.py`](../../backend/src/parkingbreaker/api/app.py)).

**Core files:**
- `backend/src/parkingbreaker/blob_store.py`
- `backend/src/parkingbreaker/ticket_fact_binding.py`
- `backend/src/parkingbreaker/ticket_intake_service.py`
- `backend/src/parkingbreaker/ticket_intake_store.py`
- `backend/src/parkingbreaker/ticket_ocr.py`
- `backend/src/parkingbreaker/ticket_vision.py`
- `web/components/Step1Ticket.tsx`
- `web/components/TicketFactReview.tsx`

### S2_JURISDICTION_LEGAL
**Spine:** intake → `prehold` / `research/*` / `service_policy` / `mail_timing` → `customer_checkout` pre-hold → packet `appeal/*`.

**Entrypoints:** `GET /cases/{{id}}/pre-hold`, research-driven stops via `stop_reasons.py`.

**Core files:**
- `backend/src/parkingbreaker/agencies.py`
- `backend/src/parkingbreaker/appeal/__init__.py`
- `backend/src/parkingbreaker/appeal/adoption.py`
- `backend/src/parkingbreaker/appeal/correction.py`
- `backend/src/parkingbreaker/appeal/drafting.py`
- `backend/src/parkingbreaker/appeal/fakes.py`
- `backend/src/parkingbreaker/appeal/letter.py`
- `backend/src/parkingbreaker/appeal/packet.py`
- `backend/src/parkingbreaker/appeal/proofread.py`
- `backend/src/parkingbreaker/appeal/references.py`
- `backend/src/parkingbreaker/appeal/required_copies.py`
- `backend/src/parkingbreaker/appeal/run.py`
- `backend/src/parkingbreaker/filing_answers.py`
- `backend/src/parkingbreaker/mail_timing.py`
- `backend/src/parkingbreaker/research/__init__.py`
- `backend/src/parkingbreaker/research/archive.py`
- `backend/src/parkingbreaker/research/delegation.py`
- `backend/src/parkingbreaker/research/extractor.py`
- `backend/src/parkingbreaker/research/fakes.py`
- `backend/src/parkingbreaker/research/findings.py`
- `backend/src/parkingbreaker/research/fulfilment.py`
- `backend/src/parkingbreaker/research/issuer_assessment.py`
- `backend/src/parkingbreaker/research/issuer_resolution.py`
- `backend/src/parkingbreaker/research/jurisdiction.py`
- `backend/src/parkingbreaker/research/known_sources.py`
- `backend/src/parkingbreaker/research/ladder.py`
- `backend/src/parkingbreaker/research/letter_identifiers.py`
- `backend/src/parkingbreaker/research/link_assessment.py`
- `backend/src/parkingbreaker/research/payment_effects.py`
- `backend/src/parkingbreaker/research/pdf_text.py`
- `backend/src/parkingbreaker/research/procedure.py`
- `backend/src/parkingbreaker/research/questions.py`
- `backend/src/parkingbreaker/research/resolution.py`
- `backend/src/parkingbreaker/research/route_requirements.py`
- `backend/src/parkingbreaker/research/run.py`

### S3_WORKSPACE_STATE
**Spine:** `transaction_store` + `intake_store` SQLite → `case_service` state machine → `CaseStatus` API.

**Entrypoints:** workspaces CRUD, `POST /workspaces/{{id}}/intake`, `GET /cases/{{id}}/status`.

**Core files:**
- `backend/src/parkingbreaker/beta_store.py`
- `backend/src/parkingbreaker/case_hold_store.py`
- `backend/src/parkingbreaker/case_service.py`
- `backend/src/parkingbreaker/case_state.py`
- `backend/src/parkingbreaker/case_trace.py`
- `backend/src/parkingbreaker/intake_store.py`
- `backend/src/parkingbreaker/payment_state.py`
- `backend/src/parkingbreaker/transaction_store.py`
- `backend/src/parkingbreaker/workspace.py`

### S4_PAYMENTS_LEDGER
**Spine:** `begin_authorization_attempt` → `stripe_payment` → webhooks → `payment_state` / `payment_coordinator`.

**Entrypoints:** `POST /cases/{{id}}/authorization`, `POST /webhooks/stripe`.

**Core files:**
- `backend/src/parkingbreaker/paid_capture_evidence.py`
- `backend/src/parkingbreaker/payment_coordinator.py`
- `backend/src/parkingbreaker/payment_fakes.py`
- `backend/src/parkingbreaker/payment_records.py`
- `backend/src/parkingbreaker/stripe_payment.py`
- `web/components/CardField.tsx`

### S5_FULFILLMENT_DISPATCH
**Spine:** approval → `submission_coordinator` / `lob_submission` / `effect_dispatch` → Lob webhook → tracking.

**Entrypoints:** `POST /cases/{{id}}/approval`, `POST /webhooks/lob`, `GET /cases/{{id}}/tracking`.

**Core files:**
- `backend/src/parkingbreaker/effect_dispatch.py`
- `backend/src/parkingbreaker/lob_client.py`
- `backend/src/parkingbreaker/lob_fakes.py`
- `backend/src/parkingbreaker/lob_run.py`
- `backend/src/parkingbreaker/lob_send_confirmation_timeout.py`
- `backend/src/parkingbreaker/lob_send_confirmation_timeout_store.py`
- `backend/src/parkingbreaker/lob_submission.py`
- `backend/src/parkingbreaker/lob_webhook.py`
- `backend/src/parkingbreaker/returned_mail.py`
- `backend/src/parkingbreaker/submission_coordinator.py`
- `backend/src/parkingbreaker/submission_records.py`
- `backend/src/parkingbreaker/tracking_email.py`
- `backend/src/parkingbreaker/tracking_email_store.py`
- `web/lib/fulfillment.ts`

### S6_OPS_OBSERVABILITY
**Spine:** `health_service`, `bench/`, `tools/qualification/*`, internal `/internal/*` routes (fake/dev gated).

**Core files:**
- `backend/src/parkingbreaker/bench/__init__.py`
- `backend/src/parkingbreaker/bench/__main__.py`
- `backend/src/parkingbreaker/bench/adjudicate.py`
- `backend/src/parkingbreaker/bench/cases.py`
- `backend/src/parkingbreaker/bench/cli.py`
- `backend/src/parkingbreaker/bench/codex_dev.py`
- `backend/src/parkingbreaker/bench/engineering_disposition.py`
- `backend/src/parkingbreaker/bench/fakes.py`
- `backend/src/parkingbreaker/bench/key_review.py`
- `backend/src/parkingbreaker/bench/report.py`
- `backend/src/parkingbreaker/bench/runner.py`
- `backend/src/parkingbreaker/bench/sample.py`
- `backend/src/parkingbreaker/bench/score.py`
- `backend/src/parkingbreaker/bench/worker.py`
- `backend/src/parkingbreaker/health_cli.py`
- `backend/src/parkingbreaker/health_service.py`
- `backend/src/parkingbreaker/overseer_feed.py`
- `backend/src/parkingbreaker/overseer_telemetry_adapter.py`

### S7_SHARED_FOUNDATION
**Spine:** [`api/app.py`](../../backend/src/parkingbreaker/api/app.py), [`schemas.py`](../../backend/src/parkingbreaker/api/schemas.py), [`web/lib/api.ts`](../../web/lib/api.ts), [`openapi.json`](../../web/lib/openapi.json), `config.py`.

**Core files:**
- `backend/src/parkingbreaker/api/__init__.py`
- `backend/src/parkingbreaker/api/app.py`
- `backend/src/parkingbreaker/api/auth.py`
- `backend/src/parkingbreaker/api/customer_auth.py`
- `backend/src/parkingbreaker/api/fakes.py`
- `backend/src/parkingbreaker/api/schemas.py`
- `backend/src/parkingbreaker/api/service.py`
- `backend/src/parkingbreaker/auth_config.py`
- `backend/src/parkingbreaker/config.py`
- `backend/src/parkingbreaker/http_fetcher.py`
- `backend/src/parkingbreaker/llm_anthropic.py`
- `backend/src/parkingbreaker/llm_config.py`
- `backend/src/parkingbreaker/llm_deepseek.py`
- `backend/src/parkingbreaker/llm_gateway.py`
- `backend/src/parkingbreaker/llm_gemini.py`
- `backend/src/parkingbreaker/llm_input_budget.py`
- `backend/src/parkingbreaker/llm_mimo.py`
- `backend/src/parkingbreaker/llm_models.py`
- `backend/src/parkingbreaker/llm_openai.py`
- `backend/src/parkingbreaker/mail_config.py`
- `web/app/access/layout.tsx`
- `web/app/access/page.tsx`
- `web/app/brand-logo.css`
- `web/app/design-preview/intake/page.tsx`
- `web/app/design-preview/layout.tsx`
- `web/app/design-preview/logo-lab/page.tsx`
- `web/app/design-preview/page.tsx`
- `web/app/design-preview/rules/page.tsx`
- `web/app/dev-worker/[caseId]/[step]/route.ts`
- `web/app/favicon.ico`
- `web/app/fonts.css`
- `web/app/globals.css`
- `web/app/journey.css`
- `web/app/layout.tsx`
- `web/app/motion-preview/layout.tsx`

## 2. State machine & persistence map

**SQLite tables (from CREATE TABLE / DDL strings across backend):**
`base`, `kv`, `measured`, `pb_access_email_calls`, `pb_address_consents`, `pb_address_decisions`, `pb_address_locks`, `pb_address_revisions`, `pb_ai_calls`, `pb_ai_journal`, `pb_ai_spend`, `pb_approval_manifests`, `pb_beta_batches`, `pb_beta_campaigns`, `pb_beta_candidates`, `pb_beta_contact_commands`, `pb_beta_contact_evidence`, `pb_beta_contact_replies`, `pb_beta_contact_targets`, `pb_beta_entitlements`, `pb_beta_feedback_notices`, `pb_beta_jurisdiction_aliases`, `pb_beta_notice_triage`, `pb_capture_fallback_evidence`, `pb_case_history`, `pb_case_hold_busy`, `pb_case_hold_commands`, `pb_case_holds`, `pb_case_ops_ids`, `pb_cases`, `pb_coverage_counters`, `pb_draft_attempts`, `pb_draft_runs`, `pb_draft_slots`, `pb_existing`, `pb_identity_accounts`, `pb_identity_extra`, `pb_identity_links`, `pb_identity_sessions`, `pb_incidents`, … (+79 more)

**Case / payment enums:** `case_state.py` (`CaseState`, `StopReason`, `StopFamily`), `payment_state.py`.

**Files with state/payment mutation signals (regex scan):**
- `backend/src/parkingbreaker/api/fakes.py`
- `backend/src/parkingbreaker/case_service.py`
- `backend/src/parkingbreaker/customer_checkout.py`
- `backend/src/parkingbreaker/effect_dispatch.py`
- `backend/src/parkingbreaker/intake_store.py`
- `backend/src/parkingbreaker/outcome_follow_up_store.py`
- `backend/src/parkingbreaker/overseer_feed.py`
- `backend/src/parkingbreaker/price_funnel.py`
- `backend/src/parkingbreaker/recovery_cli.py`
- `backend/src/parkingbreaker/support_projection.py`
- `backend/src/parkingbreaker/ticket_intake_service.py`
- `backend/src/parkingbreaker/ticket_intake_store.py`
- `backend/src/parkingbreaker/transaction_store.py`

**Background / sweep:** `effect_dispatch.py` (pending effects), qualification timers in user systemd (outside repo runtime), `health_service.py` case holds.

## 3. API & wire contract map

| Method | Path | Backend source |
|---|---|---|
| GET | `/auth/appeal` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/auth/appeals` | `backend/src/parkingbreaker/api/customer_auth.py` |
| GET | `/auth/confirm` | `backend/src/parkingbreaker/api/customer_auth.py` |
| POST | `/auth/confirm` | `backend/src/parkingbreaker/api/customer_auth.py` |
| POST | `/auth/link` | `backend/src/parkingbreaker/api/customer_auth.py` |
| POST | `/auth/logout` | `backend/src/parkingbreaker/api/customer_auth.py` |
| POST | `/auth/pricing` | `backend/src/parkingbreaker/api/customer_auth.py` |
| GET | `/auth/session` | `backend/src/parkingbreaker/api/customer_auth.py` |
| POST | `/cases/{case_id}/adoption` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/answers` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/approval` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/authorization` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/authorization/recovery` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/beta-acceptance` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/beta-offer` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/destination/address` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/destination/consent` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/destination/decline` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/destination/disclosure` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/draft` | `backend/src/parkingbreaker/api/app.py` |
| PUT | `/cases/{case_id}/draft` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/mailing-record` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/notices` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/notices` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/notices/{notice_id}/pages/{page_number}` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/packet-preview` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/pilot-feedback` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/cases/{case_id}/pilot-feedback` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/pre-hold` | `backend/src/parkingbreaker/api/app.py` |
| PUT | `/cases/{case_id}/required-copies` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/required-copies/{requirement_id}/pages/{page_number}` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/status` | `backend/src/parkingbreaker/api/app.py` |
| PUT | `/cases/{case_id}/tier` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/cases/{case_id}/tracking` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/health` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/internal/cases/{case_id}/step` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/internal/dispatch` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/internal/follow-ups` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/internal/overseer/feed` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/internal/support/intake` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/outcomes/opt-out` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/outcomes/pilot-feedback` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/outcomes/pilot-feedback/status` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/outcomes/report` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/webhooks/lob` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/webhooks/stripe` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/workspaces/{workspace_id}` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/intake` | `backend/src/parkingbreaker/api/app.py` |
| PUT | `/workspaces/{workspace_id}/intake-form` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/photos` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/ticket-confirmation` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/workspaces/{workspace_id}/ticket-observability` | `backend/src/parkingbreaker/api/app.py` |
| GET | `/workspaces/{workspace_id}/ticket-reading` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/ticket-reading` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/ticket-review` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/ticket-review-sessions` | `backend/src/parkingbreaker/api/app.py` |
| POST | `/workspaces/{workspace_id}/ticket-review-sessions/{session_id}/observations` | `backend/src/parkingbreaker/api/app.py` |

**OpenAPI paths:** 42 · **Backend decorated paths (normalized):** 53 · **Frontend `api.ts` paths:** 42

**Backend routes missing from OpenAPI (normalized):**
- `/auth/appeals`
- `/auth/confirm`
- `/auth/link`
- `/auth/logout`
- `/auth/pricing`
- `/auth/session`
- `/internal/follow-ups`
- `/internal/overseer/feed`
- `/internal/support/intake`
- `/outcomes/opt-out`
- `/outcomes/report`

**Backend routes missing from `web/lib/api.ts` (customer client):**
- `/cases/{param}/notices/{param}/pages/{param}`
- `/cases/{param}/required-copies/{param}/pages/{param}`
- `/internal/cases/{param}/step`
- `/internal/dispatch`
- `/internal/follow-ups`
- `/internal/overseer/feed`
- `/internal/support/intake`
- `/outcomes/report`
- `/webhooks/lob`
- `/webhooks/stripe`
- `/workspaces/{param}/ticket-observability`

**Frontend-only paths (may be internal/observability):**
- *(none)*

## 4. External dependency & failure-boundary inventory

| Boundary | Primary modules |
|---|---|
| STRIPE | `stripe_payment.py`, `test_stripe_payment.py` |
| LOB | `lob_client.py`, `lob_submission.py`, `test_lob_client.py`, `test_lob_submission.py` |
| LLM_GEMINI | `llm_gemini.py`, `ticket_ocr.py`, `ticket_vision.py`, `test_llm_gemini.py`, `test_ticket_ocr.py`, `test_ticket_vision.py` |
| LLM_ANTHROPIC | `llm_anthropic.py`, `extractor.py`, `test_llm_anthropic.py` |
| HTTP_FETCH | `http_fetcher.py`, `sources.py`, `test_http_fetcher.py` |
| RESEND | `tracking_email.py` |

**Idempotency / retry hotspots:** `intake_store.begin_authorization_attempt`, `submission_coordinator`, `effect_dispatch`, Stripe/Lob webhook handlers in `api/app.py`, LLM `llm_gateway` budgets in `ticket_intake_service`.

## 5. Orphan, duplicate & legacy candidates

**Zero inbound `parkingbreaker.*` import (backend prod modules, heuristic):**
- `backend/src/parkingbreaker/appeal/fakes.py`
- `backend/src/parkingbreaker/bench/__main__.py`
- `backend/src/parkingbreaker/bench/engineering_disposition.py`
- `backend/src/parkingbreaker/bench/sample.py`
- `backend/src/parkingbreaker/bench/worker.py`
- `backend/src/parkingbreaker/beta_campaign_cli.py`
- `backend/src/parkingbreaker/beta_notice_triage.py`
- `backend/src/parkingbreaker/case_trace.py`
- `backend/src/parkingbreaker/deployment_policy.py`
- `backend/src/parkingbreaker/health_cli.py`
- `backend/src/parkingbreaker/overseer_telemetry_adapter.py`
- `backend/src/parkingbreaker/paid_beta_report.py`
- `backend/src/parkingbreaker/price_funnel.py`
- `backend/src/parkingbreaker/price_report.py`
- `backend/src/parkingbreaker/recovery_cli.py`
- `backend/src/parkingbreaker/research/trap_catalog.py`
- `backend/src/parkingbreaker/retention_inventory.py`
- `backend/src/parkingbreaker/retention_plan.py`
- `backend/src/parkingbreaker/retention_purge.py`
- `backend/src/parkingbreaker/route_monitor.py`
- `backend/src/parkingbreaker/service_phase_cli.py`
- `backend/src/parkingbreaker/serviceability.py`
- `backend/src/parkingbreaker/synthetic_verifier.py`
- `backend/src/parkingbreaker/verify_city_mail.py`

**`legacy/` tree:** classified `LEGACY_DEAD_CANDIDATE` in manifest — do not wire into v1 spine without explicit audit.

**Saugus-only / launch pin coupling (manual audit flags):** `customer_checkout.py` prior-appeal branches, `tools/qualification/saugus_*`, `build-kit/` receipts — see manifest `primary_system` + `docs/plans/gate-01-filing.md`.

## 6. Test coverage gap signal

**PROD_RUNTIME backend/web files with no detected `test_counterparts` (first 80):**
- `backend/src/parkingbreaker/access_email_store.py`
- `backend/src/parkingbreaker/address_disclosure.py`
- `backend/src/parkingbreaker/ai_journal_store.py`
- `backend/src/parkingbreaker/ai_spend_store.py`
- `backend/src/parkingbreaker/api/fakes.py`
- `backend/src/parkingbreaker/api/schemas.py`
- `backend/src/parkingbreaker/appeal/adoption.py`
- `backend/src/parkingbreaker/appeal/fakes.py`
- `backend/src/parkingbreaker/appeal/references.py`
- `backend/src/parkingbreaker/auth_config.py`
- `backend/src/parkingbreaker/bench/__main__.py`
- `backend/src/parkingbreaker/bench/fakes.py`
- `backend/src/parkingbreaker/bench/worker.py`
- `backend/src/parkingbreaker/beta_campaign_cli.py`
- `backend/src/parkingbreaker/beta_store.py`
- `backend/src/parkingbreaker/case_hold_store.py`
- `backend/src/parkingbreaker/config_fakes.py`
- `backend/src/parkingbreaker/customer_checkout.py`
- `backend/src/parkingbreaker/deployment_policy.py`
- `backend/src/parkingbreaker/draft_ownership_store.py`
- `backend/src/parkingbreaker/filing_answers.py`
- `backend/src/parkingbreaker/health_service.py`
- `backend/src/parkingbreaker/intake_pause_store.py`
- `backend/src/parkingbreaker/json_types.py`
- `backend/src/parkingbreaker/launch_cities.py`
- `backend/src/parkingbreaker/llm_config.py`
- `backend/src/parkingbreaker/lob_fakes.py`
- `backend/src/parkingbreaker/lob_send_confirmation_timeout_store.py`
- `backend/src/parkingbreaker/mail_pages.py`
- `backend/src/parkingbreaker/minimax_search.py`
- `backend/src/parkingbreaker/oplog/appeal_events.py`
- `backend/src/parkingbreaker/paid_capture_evidence.py`
- `backend/src/parkingbreaker/payment_fakes.py`
- `backend/src/parkingbreaker/photo_privacy.py`
- `backend/src/parkingbreaker/price_funnel.py`
- `backend/src/parkingbreaker/provider_credentials.py`
- `backend/src/parkingbreaker/py.typed`
- `backend/src/parkingbreaker/recovery_cli.py`
- `backend/src/parkingbreaker/recovery_policy.py`
- `backend/src/parkingbreaker/research/fakes.py`
- `backend/src/parkingbreaker/research/payment_effects.py`
- `backend/src/parkingbreaker/research/route_requirements.py`
- `backend/src/parkingbreaker/review_store.py`
- `backend/src/parkingbreaker/route_checks.py`
- `backend/src/parkingbreaker/service_phase_cli.py`
- `backend/src/parkingbreaker/service_phase_store.py`
- `backend/src/parkingbreaker/settings_store.py`
- `backend/src/parkingbreaker/submission_records.py`
- `backend/src/parkingbreaker/support_projection.py`
- `backend/src/parkingbreaker/support_store.py`
- `backend/src/parkingbreaker/sweep_run_store.py`
- `backend/src/parkingbreaker/tracking_email.py`
- `backend/src/parkingbreaker/tracking_email_store.py`
- `backend/src/parkingbreaker/transaction_records.py`
- `backend/src/parkingbreaker/trick_store.py`
- `backend/src/parkingbreaker/verify_city_mail.py`
- `backend/src/parkingbreaker/webhook_backlog_store.py`
- `web/.gitignore`
- `web/app/access/layout.tsx`
- `web/app/access/page.tsx`
- `web/app/brand-logo.css`
- `web/app/design-preview/intake/page.tsx`
- `web/app/design-preview/layout.tsx`
- `web/app/design-preview/logo-lab/page.tsx`
- `web/app/design-preview/page.tsx`
- `web/app/design-preview/rules/page.tsx`
- `web/app/dev-worker/[caseId]/[step]/route.ts`
- `web/app/favicon.ico`
- `web/app/fonts.css`
- `web/app/globals.css`
- `web/app/journey.css`
- `web/app/layout.tsx`
- `web/app/motion-preview/layout.tsx`
- `web/app/motion-preview/page.tsx`
- `web/app/motion-preview/rules/page.tsx`
- `web/app/outcomes/opt-out/page.tsx`
- `web/app/outcomes/pilot/page.tsx`
- `web/app/page.tsx`
- `web/app/privacy/page.tsx`
- `web/app/refund-policy/page.tsx`

---

*Regenerate: `python3 docs/audit/_build_system_index.py` from repo root.*
