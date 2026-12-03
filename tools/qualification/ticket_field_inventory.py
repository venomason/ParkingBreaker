"""Export structural schema and provider-field evidence without opening a customer store."""

from __future__ import annotations

import argparse
import ast
import json
import tempfile
from pathlib import Path

from parkingbreaker.transaction_store import SqliteTransactionStore

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "backend/src/parkingbreaker"
EVIDENCE = ROOT / "docs/verification/ticket-scenarios"

TABLES = {
    "session": "access_email_calls identity_accounts identity_links identity_sessions intake_owners notification_access_links workspace_history workspace_lineage workspaces",
    "reading": "ticket_intake_confirmations ticket_intake_operation_aliases ticket_intake_operations ticket_intake_reservations ticket_ocr_observations ticket_review_observations ticket_review_sessions",
    "route": "address_consents address_decisions address_locks address_revisions mail_destination_bindings mail_route_bindings municipal_route_checks municipal_route_commands municipal_route_revisions",
    "packet": "approval_manifests draft_attempts draft_runs draft_slots intake_drafts",
    "hold": "capture_fallback_evidence intake_authorization_attempts original_capture_basis payment_cursor payment_operations",
    "mail": "mail_attempts original_mail_findings original_mail_rechecks submission_cursors submission_operations",
    "callback": "tracking_email_mark tracking_emails webhook_backlog webhook_final_events webhook_unmatched webhooks",
    "terms": "beta_batches beta_campaigns beta_candidates beta_entitlements beta_feedback_notices beta_jurisdiction_aliases price_credentials price_scopes price_visitors runtime_intake_pause runtime_service_phase setting_changes setting_proposal_expiries setting_proposal_outcomes setting_proposals",
    "source": "ai_calls ai_journal ai_spend intake_research trick_sightings",
    "remedy": "outcome_follow_up_events return_remedies",
    "recovery": "case_history case_hold_busy case_hold_commands case_holds case_ops_ids cases intake_records pending_effects review_resolution_expiries review_resolutions store_versions sweep_runs",
    "copies": "required_copies",
    "operational evidence": "coverage_counters journey_capture journey_event_context journey_events journey_links overseer_key_versions support_codes support_confirmation_emails support_messages",
}

WIRE = {
    "stripe_payment.py": "hold",
    "payment_coordinator.py": "hold",
    "paid_capture_evidence.py": "hold",
    "lob_client.py": "mail",
    "lob_webhook.py": "callback",
    "email_client.py": "session",
    "ticket_vision.py": "reading",
    "research/extractor.py": "source",
}


def provider_fields() -> dict[str, object]:
    output = {}
    for relative, family in WIRE.items():
        module = ast.parse((SRC / relative).read_text())
        fields: dict[str, set[int]] = {}
        for node in ast.walk(module):
            key = None
            if isinstance(node, ast.Subscript):
                key = node.slice
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and node.args
            ):
                key = node.args[0]
            if isinstance(key, ast.Constant) and isinstance(key.value, str):
                fields.setdefault(key.value, set()).add(node.lineno)
        output[relative] = {
            "decision_family": family,
            "dictionary_keys_read": {
                name: sorted(lines) for name, lines in sorted(fields.items())
            },
        }
    return output


def inventory() -> dict[str, object]:
    import sqlite3

    categories = {
        "pb_" + name: key for key, values in TABLES.items() for name in values.split()
    }
    tables = {}
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / "empty.sqlite"
        with SqliteTransactionStore(path):
            pass
        with sqlite3.connect(path) as db:
            names = db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            for (name,) in names:
                if name == "sqlite_sequence":
                    continue
                if name not in categories:
                    raise ValueError(f"unclassified durable table {name}")
                columns = db.execute(
                    "SELECT name, type FROM pragma_table_info(?)", (name,)
                )
                tables[name] = {
                    "decision_family": categories[name],
                    "columns": dict(columns),
                }
    return {
        "scope": "Column names and types from an empty database created by this checkout. Wire key locations are literal lookups, not proof a provider returned that key. Audit/status timestamps and operator telemetry are not independent payment authorities.",
        "tables": tables,
        "provider_and_model_fields": provider_fields(),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    target = EVIDENCE / "durable-and-provider-fields.json"
    encoded = json.dumps(inventory(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if encoded != target.read_text():
            raise SystemExit("durable or provider field inventory differs")
    else:
        target.write_text(encoded)


if __name__ == "__main__":
    main()
