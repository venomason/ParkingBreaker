"""Join annotated fields, exact assertions and explicitly qualified scenario claims."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from ticket_contract_inventory import PRINTED_REVIEW_CONTRACTS, PRINTED_REVIEW_MEMBERS


def main() -> None:
    r = Path(__file__).resolve().parents[2] / "docs/verification/ticket-scenarios"
    base = json.loads((r / "fields.json").read_text())
    extra = json.loads((r / "additional-contracts.json").read_text())
    refs = json.loads((r / "field-assertions.json").read_text())
    types = base["contracts"].copy()
    for cls, contract in extra["contracts"].items():
        if cls in types:
            types[cls]["fields"].update(contract["fields"])
        else:
            types[cls] = contract
    totals = Counter()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    target = parser.parse_args().out
    with target.open("w") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(
            [
                "qualified_member",
                "source",
                "decision_family",
                "current_evidence",
                "bounded_claim_or_limit",
                "primary_test_or_scenario",
                "direct_assertion_selectors",
                "production_branch_locations",
            ]
        )
        for cls, c in sorted(types.items()):
            for member, val in sorted(c["fields"].items()):
                ident = cls + "." + member
                assertions = refs["index"].get(ident, {})
                decisions = refs["production_decisions"].get(ident, {})
                ref = next(iter(assertions), None)
                old = val.get("asserted_in", [])
                if not ref and old:
                    ref = old[0]
                status = "partially covered" if ref else "unproven"
                claim = (
                    "Named test assertion references this typed field. Its states and effects must be read in that test."
                    if assertions
                    else (
                        "A baseline assertion was linked. No direct typed assertion was indexed here."
                        if ref
                        else "No independent behavioral proof identified in this audit. The family gives controlling authority and fallback."
                    )
                )
                if cls in PRINTED_REVIEW_CONTRACTS or ident in PRINTED_REVIEW_MEMBERS:
                    status, ref, claim = (
                        "partially covered",
                        "saugus-printed-instructions-2026-12-03.json; backend/tests/test_printed_instruction_intake.py",
                        "Local intake/SQLite decision matrix, invalid review controls and Android form checks. See field-level scope in the receipt. Hosted attribution remains open.",
                    )
                elif cls == "api.schemas.TicketFacts":
                    status, ref, claim = (
                        "covered",
                        "BIND-ALL",
                        "Confirmation identity for original versus alternative, across all 8192 edit sets. Other meanings of this field require separate evidence.",
                    )
                elif ident == "research.resolution.ResearchAnswers.notice_issue_date":
                    status, ref, claim = (
                        "covered",
                        "NOTICE-28, NOTICE-29, NOTICE-30, NOTICE-31, NOTICE-AND-OFFICE",
                        "Stored and effective trigger on absent, impossible, explicit equal and later dates, including legacy replay; two simultaneous gaps use issuer guidance.",
                    )
                elif ident == "research.questions.FactKey.DEADLINE_ABSOLUTE":
                    status, ref, claim = (
                        "partially covered",
                        "SG-1, SG-9, SG-11, SG-13, RULE-5",
                        "Verified explicit non-applicability versus missing or conflicting information at checkout; actual model emission after the prompt change remains unobserved.",
                    )
                elif ident == "submission_records.SubmissionCursor.lookup_only":
                    status, ref, claim = (
                        "covered",
                        "LOST-32, LOST-33",
                        "48-hour expired-key reopen after acceptance. The original is adopted or remains lookup-only, with one create. Human acknowledgement is a separate outcome.",
                    )
                elif cls == "research.questions.FactKey" and member in [
                    "CODE_EXCEPTIONS",
                    "GOVERNING_CODE_SECTION",
                ]:
                    status, ref, claim = (
                        "no longer applicable",
                        "backend/src/parkingbreaker/research/questions.py#RETIRED_KEYS",
                        "Removed from contemporary extraction. Historical decoding remains supported.",
                    )
                w.writerow(
                    [
                        ident,
                        c["source"],
                        val["decision"],
                        status,
                        claim,
                        ref or "",
                        len(assertions),
                        sum(len(v) for v in decisions.values()),
                    ]
                )
                totals[status] += 1
    print(dict(totals))


if __name__ == "__main__":
    main()
