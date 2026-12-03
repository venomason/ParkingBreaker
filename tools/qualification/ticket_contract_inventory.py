"""Enumerate declared production fields outside the original decision-family audit."""

from __future__ import annotations

import argparse
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / "docs/verification/ticket-scenarios"
SOURCE = ROOT / "backend/src/parkingbreaker"

GROUPS = {
    "configuration": "config health mode_gate settings_store service_phase_store case_service llm_models policy_record",
    "terms": "intake_pause_store beta_store price_report",
    "privacy": "retention_plan retention_inventory retention_purge retention_state oplog.scrubber",
    "observability": "journey_events journey_context journey_timeline overseer_feed ticket_observability oplog.digest oplog.cohort_report oplog.appeal_events oplog.counters oplog.ai_journal",
    "support": "support_projection support_comms beta_feedback_store beta_contact_store support_store beta_notice_triage",
    "source": "llm llm_openai llm_anthropic brave_search http_fetcher tricks research.archive research.extractor research.trap_catalog research.veto_codes research.delegation",
    "route": "route_monitor",
    "identity": "research.letter_identifiers research.issuer_resolution",
    "reading": "ticket_intake_service ticket_intake_store",
    "session": "email_client identity_store api.auth access_email_store",
    "customer": "draft_ownership_store appeal.correction appeal.adoption appeal.references appeal.run",
    "packet": "appeal.letter",
    "copies": "appeal.required_copies",
    "mail": "submission_coordinator",
    "callback": "tracking_email_store",
    "recovery": "effect_dispatch state_table transaction_store sweep_run_store api.service case_status",
    "scope": "unserviceable stop_reasons",
}

PRINTED_REVIEW_CONTRACTS = {
    "api.schemas.PrintedInstructionDraft",
    "api.schemas.PrintedInstructionReview",
}
PRINTED_REVIEW_MEMBERS = {
    "api.schemas.IntakeForm.printed_instruction_draft": "reading",
    "api.schemas.SubmitIntake.printed_instructions": "reading",
    "research.resolution.ResearchAnswers.printed_instruction_check": "scope",
    "research.resolution.ResearchResolution.printed_instructions_unverified": "scope",
}

EXTRA_FAMILIES = {
    "configuration": "Operator-selected mode, credentials presence, caps, health or feature selection. A configured dependency or positive health read is not evidence of a successful customer operation.",
    "privacy": "Retention gate, case closure, purge or preserved evidence. An unverified identity, hold, inventory or digest must block deletion. A retained row is not proof of a charge.",
    "observability": "Durable telemetry, aggregate counts and display projections. Diagnostic evidence is never an independent authority to create a payment or mailpiece.",
    "support": "Customer and operator follow-up, display, ownership, triage and acknowledgement. A queued action is distinct from delivery, receipt or human acknowledgement.",
}


def run() -> dict:
    prior = json.loads((BASE / "fields.json").read_text())["contracts"]
    groups = {
        module: family for family, words in GROUPS.items() for module in words.split()
    }
    index = {}
    exclusions = {}
    for file in sorted(SOURCE.rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        module = ".".join(file.relative_to(SOURCE).with_suffix("").parts)
        fixture = (
            module.startswith("bench.")
            or file.stem.endswith("fakes")
            or file.stem == "synthetic_verifier"
        )
        for cls in ast.parse(file.read_text()).body:
            if not isinstance(cls, ast.ClassDef):
                continue
            name = f"{module}.{cls.name}"
            is_enum = any("Enum" in ast.unparse(base) for base in cls.bases)
            fields = {}
            for decl in cls.body:
                if isinstance(decl, ast.AnnAssign) and isinstance(
                    decl.target, ast.Name
                ):
                    member, spelling = decl.target.id, ast.unparse(decl.annotation)
                elif (
                    is_enum
                    and isinstance(decl, ast.Assign)
                    and len(decl.targets) == 1
                    and isinstance(decl.targets[0], ast.Name)
                ):
                    member, spelling = (
                        decl.targets[0].id,
                        f"enum {ast.unparse(decl.value)}",
                    )
                else:
                    continue
                if fixture:
                    exclusions[name] = (
                        "Synthetic provider, benchmark or test-only verification."
                    )
                    continue
                if member in prior.get(name, {}).get("fields", {}):
                    continue
                if name in PRINTED_REVIEW_CONTRACTS:
                    family = "reading"
                elif (qualified_member := f"{name}.{member}") in PRINTED_REVIEW_MEMBERS:
                    family = PRINTED_REVIEW_MEMBERS[qualified_member]
                elif module in groups:
                    family = groups[module]
                elif name in prior:
                    family = next(iter(prior[name]["fields"].values()))["decision"]
                else:
                    raise ValueError(f"Classify new production contract {name}")
                fields[member] = {
                    "type": spelling,
                    "decision": family,
                    "line": decl.lineno,
                }
            if fields:
                index[name] = {
                    "source": str(file.relative_to(ROOT)),
                    "line": cls.lineno,
                    "fields": fields,
                }
    return {
        "scope": "All top-level production class annotations and enum declarations found outside the initial index. A declaration can be a dependency, display field or method configuration. It is not automatically an independent input or a test pass. Dynamic wire and SQLite fields have a separate inventory.",
        "status": "Unproven for independent behavior until matched to a concrete assertion, fixture or receipt.",
        "additional_families": EXTRA_FAMILIES,
        "contracts": index,
        "excluded_fixture_contracts": exclusions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    path = BASE / "additional-contracts.json"
    encoded = json.dumps(run(), indent=2, sort_keys=True) + "\n"
    if args.check:
        if path.read_text() != encoded:
            raise SystemExit("Contract inventory differs from source")
    else:
        path.write_text(encoded)


if __name__ == "__main__":
    main()
