"""Attribute passing decision tables to the 156 previously unmeasured family pairs."""

import argparse
import ast
import json
from collections import Counter
from itertools import combinations, product
from pathlib import Path
from xml.etree import ElementTree as ET


def read(path):
    return json.loads(path.read_bytes())


def passed(path):
    return [
        t
        for t in ET.parse(path).iter("testcase")
        if all(t.find(tag) is None for tag in ("failure", "error", "skipped"))
    ]


def callback_cutoff_rows(receipt):
    """Require the complete named sweep and its durable per-case observations."""
    identities = ("original-letter", "conflicting-letter", "unclaimed-letter")
    offsets = ("before", "at", "after")
    rules = ("J31-receipt", "J32-postmark", "J15-cutoff")
    tests = list(ET.parse(receipt).iter("testcase"))
    by_name = {node.get("name"): node for node in tests}
    expected_names = {
        f"test_signed_lob_callback_identity_across_print_cutoff[{identity}-{offset}-{rule}]"
        for identity, offset, rule in product(identities, offsets, rules)
    }
    if (
        set(by_name) != expected_names
        or len(tests) != len(expected_names)
        or any(
            node.find(tag) is not None
            for node in tests
            for tag in ("failure", "error", "skipped")
        )
    ):
        raise ValueError("Callback cutoff receipt lacks the exact passing test sweep.")
    rows = []
    for identity, offset, rule in product(identities, offsets, rules):
        name = f"test_signed_lob_callback_identity_across_print_cutoff[{identity}-{offset}-{rule}]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observation = json.loads(prop.get("value", ""))
        expected = {
            "state": "IN_TRANSIT",
            "payment": "CAPTURED",
            "tracking_events": int(identity == "original-letter"),
            "unclaimed_event_parked": identity == "unclaimed-letter",
            "conflicting_event_archived": identity == "conflicting-letter",
            "mail_creates": 1,
            "payment_operations_after_callback": 0,
        }
        if observation != expected:
            raise ValueError(f"Unexpected observed outcome for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_t21_initial_timing.py::{name}",
                "levels": {
                    "letter_identity": identity,
                    "callback_time": offset,
                    "deadline_rule": rule,
                },
                "observed_outcome": observation,
            }
        )
    return rows


def hold_route_rows(receipt):
    """Read the six exact passing first-mailing observations from the route suite."""
    prefix = "test_first_paid_mailing_requires_current_route_and_original_hold"
    holds = ("active", "canceled", "unreadable")
    routes = ("current", "revoked")
    tests = [
        node
        for node in passed(receipt)
        if (node.get("name") or "").startswith(prefix + "[")
    ]
    by_name = {node.get("name"): node for node in tests}
    names = {f"{prefix}[{hold}-{route}]" for hold, route in product(holds, routes)}
    if set(by_name) != names or len(tests) != len(names):
        raise ValueError("Hold and route receipt lacks the exact passing test sweep.")
    rows = []
    for hold, route in product(holds, routes):
        name = f"{prefix}[{hold}-{route}]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observation = json.loads(prop.get("value", ""))
        if observation["pending_before_restart"] != ("FROZEN" if hold == "unreadable" else None):
            raise ValueError(f"Unexpected recorded hold wait for {name}")
        sends = route == "current" and hold != "canceled"
        expected = {
            "state": "IN_TRANSIT" if sends else "STOPPED_NO_CHARGE",
            "payment": "CAPTURED" if sends else "RELEASED",
            "mail_creates": int(sends),
            "captures": int(sends),
            "cancels": int(route == "revoked" and hold != "canceled"),
        }
        if any(observation[key] != value for key, value in expected.items()):
            raise ValueError(f"Unexpected observed outcome for {name}")
        reason = None
        if hold == "canceled":
            reason = "stop.transaction_failure.authorization_expired"
        elif route == "revoked":
            reason = "stop.transaction_failure.destination_not_confirmed"
        if observation["stop_reason"] != reason or bool(observation["customer_message"]) != bool(
            reason
        ):
            raise ValueError(f"Unexpected customer stop for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_route_revocation_dispatch.py::{name}",
                "levels": {"original_hold": hold, "mailing_route": route},
                "observed_outcome": observation,
            }
        )
    return rows


def copy_access_rows(receipt):
    """Match the private-access sweep to its actual HTTP and durable outcomes."""
    prefix = "test_registration_copies_after_private_link_expiry_or_recovery"
    access_states = {
        "expired": (401, 401, 1),
        "renewed": (200, 403, 2),
        "unrelated": (404, 404, 0),
    }
    copies_states = ("saved", "missing")
    tests = [node for node in passed(receipt) if (node.get("name") or "").startswith(prefix + "[")]
    by_name = {node.get("name"): node for node in tests}
    names = {
        f"{prefix}[{access}-{copies}]" for access, copies in product(access_states, copies_states)
    }
    if set(by_name) != names or len(tests) != len(names):
        raise ValueError("Copy and access receipt lacks the exact passing test sweep.")
    rows = []
    for access, copies in product(access_states, copies_states):
        name = f"{prefix}[{access}-{copies}]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observed = json.loads(prop.get("value", ""))
        status, denied_write, emails = access_states[access]
        reopened = access == "renewed"
        saved = copies == "saved"
        expected = {
            "status_http": status,
            "copy_http": (200 if saved else 409) if reopened else status,
            "denied_write_http": denied_write,
            "original_appeal_reopened": reopened,
            "saved_copies_ready": saved,
            "exact_copy_served": reopened and saved,
            "in_process_emails": emails,
            "new_authorizations_payments_or_submissions": 0,
        }
        if observed != expected:
            raise ValueError(f"Unexpected copy recovery outcome for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_case_required_copies.py::{name}",
                "levels": {"access_state": access, "registration_copy": copies},
                "observed_outcome": observed,
            }
        )
    return rows


def reading_recovery_rows(receipt):
    """Require each original-reading interruption and photo-binding observation."""
    prefix = "test_reading_recovery_keeps_exact_paired_photos_and_directions"
    photo_pairs = ("unchanged", "new-back")
    outcomes = ("saved", "interrupted")
    tests = [test for test in passed(receipt) if (test.get("name") or "").startswith(prefix + "[")]
    by_name = {test.get("name"): test for test in tests}
    names = {
        f"{prefix}[{pair}-{outcome}-asyncio]" for pair, outcome in product(photo_pairs, outcomes)
    }
    if set(by_name) != names or len(tests) != len(names):
        raise ValueError("Reading recovery receipt lacks the exact passing test sweep.")
    rows = []
    for pair, outcome in product(photo_pairs, outcomes):
        name = f"{prefix}[{pair}-{outcome}-asyncio]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observed = json.loads(prop.get("value", ""))
        unchanged = pair == "unchanged"
        has_original = unchanged and outcome == "saved"
        completed = has_original or not unchanged
        expected = {
            "original_reading_current": unchanged,
            "original_suggestion_returned": has_original,
            "original_request_http": 200 if unchanged else 409,
            "current_reading_status": "success" if completed else "pending",
            "confirmed": completed,
            "simulated_model_calls": 1 if unchanged else 2,
            "simulated_settled_cents": 1 if unchanged else 3,
        }
        if observed != expected:
            raise ValueError(f"Unexpected recovered reading for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_ticket_recovery.py::{name}",
                "levels": {"ticket_photos": pair, "original_reading_commit": outcome},
                "observed_outcome": observed,
            }
        )
    return rows


def official_form_dispatch_rows(receipt):
    prefix = "test_real_form_research_to_inspected_frozen_packet"
    combinations = list(product(("current", "changed"), ("unsubmitted", "reply-lost")))
    expected_names = {f"{prefix}[{form}-{mail}]" for form, mail in combinations}
    tests = [node for node in passed(receipt) if node.get("name") in expected_names]
    by_name = {node.get("name"): node for node in tests}
    if set(by_name) != expected_names or len(tests) != len(expected_names):
        raise ValueError(
            "Official form dispatch receipt lacks the exact passing test sweep."
        )
    rows = []
    for form, mail in combinations:
        name = f"{prefix}[{form}-{mail}]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observed = json.loads(prop.get("value", ""))
        lost = mail == "reply-lost"
        stopped = form == "changed" and not lost
        expected = {
            "state": "STOPPED_NO_CHARGE" if stopped else "IN_TRANSIT",
            "payment": "RELEASED" if stopped else "WRITTEN_OFF" if lost else "CAPTURED",
            "customer_stop": "stop.transaction_failure.letter_not_submittable"
            if stopped
            else None,
            "customer_message": (
                "We stopped before mailing because this letter could not be prepared for mailing. "
                "Nothing was charged. Your work is saved. "
                "You can review your saved details and try again."
                if stopped
                else None
            ),
            "provider_creates": int(not stopped),
            "original_lookups": 2 if lost else 0,
            "payment_writes": ["cancel"] if stopped else [] if lost else ["capture"],
            "approved_bytes_preserved": True,
            "original_authorization_preserved": True,
        }
        if observed != expected:
            raise ValueError(f"Unexpected official form dispatch outcome for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_forms_runtime.py::{name}",
                "levels": {"form_after_reopen": form, "original_submission": mail},
                "observed_outcome": observed,
            }
        )
    return rows


def callback_private_access_rows(receipt):
    prefix = "test_carrier_callback_across_private_link_recovery"
    cases = list(
        product(
            ("original", "conflicting", "unclaimed", "bad-signature"),
            ("expired", "renewed", "unrelated"),
        )
    )
    names = {f"{prefix}[{event}-{access}]" for event, access in cases}
    tests = [node for node in passed(receipt) if node.get("name") in names]
    by_name = {node.get("name"): node for node in tests}
    if set(by_name) != names or len(tests) != len(names):
        raise ValueError("Carrier access receipt lacks the exact passing test sweep.")
    rows = []
    for event, access in cases:
        name = f"{prefix}[{event}-{access}]"
        prop = by_name[name].find("properties/property[@name='observed']")
        if prop is None:
            raise ValueError(f"Missing observed outcome for {name}")
        observed = json.loads(prop.get("value", ""))
        access_http = {"expired": 401, "renewed": 200, "unrelated": 404}[access]
        expected = {
            "callback_http": [400, 400] if event == "bad-signature" else [200, 200],
            "status_http": access_http,
            "tracking_http": access_http,
            "original_event_count": int(event == "original"),
            "owner_sees_carrier_event": event == "original" and access == "renewed",
            "unclaimed_event_parked": event == "unclaimed",
            "conflicting_event_archived": event == "conflicting",
            "original_authorization_preserved": True,
            "mail_creates": 1,
            "payment_operations_after_callback": 0,
        }
        if observed != expected:
            raise ValueError(f"Unexpected carrier access outcome for {name}")
        rows.append(
            {
                "test": f"backend/tests/test_callback_private_access.py::{name}",
                "levels": {"carrier_event": event, "private_access": access},
                "observed_outcome": observed,
            }
        )
    return rows


def collect(
    receipts,
    inventory,
    callback_cutoff=None,
    hold_route=None,
    copy_access=None,
    reading_recovery=None,
    form_dispatch=None,
    callback_access=None,
):
    original = read(inventory / "family-interactions.json")["pairs"]
    families = read(inventory / "fields.json")["families"]
    debt = {
        tuple(row["families"]): []
        for row in original
        if row["status"].startswith("unproven")
    }
    assert len(debt) == 156
    tables = {}

    def add(name, axes, rows, scope):
        assert rows and len({(r["test"], r.get("observation")) for r in rows}) == len(
            rows
        )
        tables[name] = {"axes": axes, "cases": rows, "scope": scope}
        for a, b in combinations(axes, 2):
            fa, fb = axes[a], axes[b]
            key = tuple(sorted((fa, fb)))
            if key not in debt:
                continue
            seen = {(r["levels"][a], r["levels"][b]) for r in rows}
            expected = set(
                product({r["levels"][a] for r in rows}, {r["levels"][b] for r in rows})
            )
            if (
                len({pair[0] for pair in seen}) > 1
                and len({pair[1] for pair in seen}) > 1
                and seen == expected
            ):
                debt[key].append(
                    {
                        "table": name,
                        "axes": [a, b],
                        "all_declared_state_pairs": len(seen),
                    }
                )

    shardnodes = {
        t.get("file") + "::" + t.get("name")
        for path in receipts.glob("full/shard-*.xml")
        for t in passed(path)
    }
    assert len(shardnodes) > 14000
    obs = {
        r["id"]
        for r in read(inventory / "observations.json")["scenarios"]
        if r["result"] == "passed"
    }
    for name, axes, default, scope in [
        (
            "journeys",
            {
                "directory_referral": "source",
                "out_of_state_plate": "identity",
                "matching_printed": "dates",
                "separate_notice": "dates",
                "address_unit": "customer",
                "alternate_statement": "customer",
                "reload_offer": "session",
                "retry_authorization": "hold",
                "reinspect_packet": "packet",
                "lost_acceptance": "recovery",
            },
            {},
            "Eligible Saugus owner only. The original nine archived-source journeys and their simulated checkout and mailing outcomes ran again on the candidate application.",
        ),
        (
            "matrix",
            {
                "evidence": "source",
                "printed": "dates",
                "relation": "standing",
                "stage": "scope",
                "stale": "source",
            },
            {"stage": "Initial appeal", "stale": False},
            "Saugus filing decision and attempted authorization on each refusal. Saved research output and source snapshots.",
        ),
    ]:
        dataset = read(inventory / (name + ".json"))
        rows = []
        for case in dataset["cases"]:
            assert (
                case["test"].removeprefix("backend/") in shardnodes
                and case["id"] in obs
            )
            levels = default | case["fixture"]
            assert all(levels[k] in vals for k, vals in dataset["factors"].items())
            rows.append({"test": case["test"], "levels": levels})
        add(name, axes, rows, scope)
    for name, file, prefix, module, axes, labels, scope in [
        (
            "copy_dispatch",
            "release-8aadfc2/copy-dispatch.xml",
            "test_original_mailing_preserves_required_copies",
            "test_launch_copy_dispatch",
            {
                "pages": "copies",
                "printer_reply": "mail",
                "process": "recovery",
                "funding": "terms",
            },
            [
                ["one-page", "two-pages"],
                ["acknowledged", "reply-lost"],
                ["same-process", "reopened"],
                ["paid", "no-charge"],
            ],
            (
                "Locally prepared and approved registration pages. Every previewed pixel and the "
                "frozen envelope are checked against the original simulated letter. After a lost "
                "response and expiry of the original printer key, an incomplete lookup leaves the "
                "order pending. A positive lookup identifies one original letter. An expired hold "
                "confirmed canceled is written off. Promptly acknowledged paid orders capture once."
            ),
        ),
        (
            "copy_source_clock",
            "release-8aadfc2/copy-dispatch.xml",
            "test_required_copy_source_cutoff_before_first_mailing",
            "test_launch_copy_dispatch",
            {"pages": "copies", "source_age": "clock"},
            [["one-page", "two-pages"], ["before", "at", "after"]],
            (
                "One microsecond before, at and after 24 hours since retrieval of the enclosure "
                "instruction. The reopened first submission sends the approved packet only before "
                "expiry. At and after the limit it releases the hold once, offers review of saved "
                "details and leaves the original approval without a dispatched letter."
            ),
        ),
        (
            "packet_print_cutoff",
            "packet-print-cutoff.xml",
            "test_revised_packet_approval_at_print_cutoff",
            "test_t21_initial_timing",
            {"tab": "packet", "instant": "clock", "filing_rule": "clock"},
            [
                ["current-preview", "previous-preview"],
                ["before", "at", "after"],
                ["J31-receipt", "J32-postmark", "J15-cutoff"],
            ],
            (
                "Paid synthetic initial orders. A customer with an older tab attempts approval "
                "after a revision has been adopted. The previous wording never creates a mailing. "
                "Only the latest inspected packet can freeze, one microsecond before the printing "
                "cutoff. At or after cutoff the order stops and the original hold is released. "
                "The worker reopens SQLite. Packet hashes and simulated provider counts are checked."
            ),
        ),
        (
            "return_source_approval",
            "return-source-approval.xml",
            "test_returned_packet_review_across_source_expiry",
            "test_launch_return_deadline",
            {"actor": "session", "clock": "clock", "source": "source"},
            [
                ["owner", "other-user"],
                ["before", "at", "after"],
                ["current-source", "aging-source"],
            ],
            (
                "Returned paid letter, different verified destination and an exact preview made "
                "while all sources were current. After reopening SQLite, the acting customer "
                "submits the saved packet and envelope hashes one microsecond before, exactly at, "
                "or one microsecond after the older source's 24-hour limit. A recently retrieved "
                "source independently controls for time. A foreign account cannot approve. An "
                "expired source blocks replacement and the worker refunds the original charge once. "
                "An eligible owner produces one replacement with identical previewed bytes and no "
                "extra charge. Local HTTP, real store and simulated providers."
            ),
        ),
        (
            "return_date",
            "return-date-final.xml",
            "test_returned_original_and_printed_date",
            "test_launch_return_deadline",
            {"process": "recovery", "responsibility": "remedy", "printed": "dates"},
            [
                ["current", "reopened"],
                ["original-unknown", "verified-system-error"],
                ["matching", "earlier", "later"],
            ],
            "Reopened or current returned paid order with a verified alternate destination. Conflicting dates block replacement and preserve an exact original refund. The verified system error refunds even with a matching date. A matching date and unknown responsibility permit corrected-packet review only; no second send or charge without fresh approval.",
        ),
        (
            "payment_scope",
            "prior-payment.xml",
            "test_only_matching_prior_action_changes_review",
            "test_launch_prior_payment_scope",
            {
                "issuer": "identity",
                "stage": "scope",
                "source": "source",
                "answer": "prior_payment",
                "action": "prior_payment",
            },
            [
                ["same-issuer", "other-issuer"],
                ["same-stage", "other-stage"],
                ["official", "secondary", "unmatched-bytes"],
                ["unanswered", "unknown", "yes", "no"],
                ["fine", "deposit", "installments"],
            ],
            "Synthetic policy fixtures only. Missing or foreign official evidence cannot waive review. Correct finite questions, unresolved outcomes and the exact quote for an explicit bar are asserted. No provider effects at this layer.",
        ),
        (
            "form_packet",
            "forms.xml",
            "test_exact_form_in_customer_packet",
            "test_launch_form_combinations",
            {
                "exhibits": "copies",
                "filled_form": "forms",
                "source": "source",
                "stage": "scope",
                "jurisdiction": "identity",
            },
            [
                ["ticket-only", "with-exhibits"],
                ["complete", "blank", "different-citation"],
                ["verified", "secondary", "changed-hash"],
                ["initial", "later"],
                ["matched", "other"],
            ],
            "Local packet builder and approval for a synthetic required form. Wrong issuer, stage, untrusted or changed source, or incorrect customer fields reject the packet. Valid packets retain the selected number of exhibit pages. No HTTP or providers.",
        ),
        (
            "original_callbacks",
            "callback-expanded.xml",
            "test_original_delivery_survives_changed_filing_rules",
            "test_launch_callback_interactions",
            {
                "arrival": "callback",
                "route": "route",
                "phase": "terms",
                "approved_text": "packet",
            },
            [
                ["ordered", "newest-first"],
                ["original", "changed-address", "revoked"],
                ["no-charge", "paid"],
                ["original-text", "edited-text"],
            ],
            "Authenticated local callbacks after original acceptance, repeated across a restart. One original letter, exact frozen artifact, single paid capture or no charge.",
        ),
        (
            "interrupted_dispatch",
            "cross-final.xml",
            "test_revoked_route_looks_up_the_original_intent_with_no_second_create",
            "test_route_revocation_dispatch",
            {"reopen": "recovery", "route": "route", "free": "terms"},
            [
                ["False", "True"],
                ["revoked", "new-address", "current"],
                ["False", "True"],
            ],
            "Lost reply, inconclusive lookup, then original production evidence. Same packet and one original send. Paid/free is the service phase. The free/current arm also runs past the original provider retry window.",
        ),
    ]:
        tests = {t.get("name") for t in passed(receipts / file)}
        rows = []
        for vals in product(*labels):
            ident = prefix + "[" + "-".join(vals) + "]"
            assert ident in tests, ident
            rows.append(
                {
                    "test": "backend/tests/" + module + ".py::" + ident,
                    "levels": dict(zip(axes, vals, strict=True)),
                }
            )
        add(name, axes, rows, scope)
    boundary_axes = {
        "process": "recovery",
        "provider_lookup": "mail",
        "filing_feasible": "clock",
        "retry_offset": "recovery",
    }
    boundary_levels = (
        ["same-process", "reopened"],
        ["original-found", "lookup-incomplete"],
        ["can-file", "past-filing-cutoff"],
        ["before", "at", "after"],
    )
    verified_boundary = {x.get("name") for x in passed(receipts / "retry-boundary.xml")}
    rows = []
    for values in product(*boundary_levels):
        test = "test_filing_clock_and_original_attempt_cutoff[" + "-".join(values) + "]"
        assert test in verified_boundary
        rows.append(
            {
                "test": "backend/tests/test_launch_retry_boundary.py::" + test,
                "levels": dict(zip(boundary_axes, values, strict=True)),
            }
        )
    add(
        "two_cutoffs",
        boundary_axes,
        rows,
        "Paid operations forbidden on this free synthetic order. One second before, exactly at and one second after the safe retry cutoff, with a reverted process or reopened SQLite, independently changing filing feasibility and original metadata availability. Assert exact request identity, count, customer state and no new letter.",
    )
    payment_axes = {
        "acting_customer": "session",
        "question": "prior_payment",
        "answer": "prior_payment",
    }
    rows = []
    for question, answer in product(
        ("PAID_FINE", "PAID_HEARING_DEPOSIT", "ENTERED_PLAN"), ("True", "False", "None")
    ):
        test = (
            "backend/tests/test_t21_payment_questions_api.py::test_payment_question_answers_are_explicit_and_persisted["
            + answer
            + "-"
            + question
            + "]"
        )
        assert test.removeprefix("backend/") in shardnodes
        for actor in ("owner", "other user"):
            rows.append(
                {
                    "test": test,
                    "observation": actor,
                    "levels": {
                        "acting_customer": actor,
                        "question": question,
                        "answer": answer,
                    },
                }
            )
    add(
        "prior_payment_answers",
        payment_axes,
        rows,
        "Each of nine passing API tests calls the same answer endpoint as a different customer and the owner. Foreign attempt returns 404 and preserves the original record. Owner gets drafting or a specific no-charge stop, and the literal answer is persisted.",
    )
    module = "backend/tests/test_returned_mail.py"
    syntax = ast.parse((inventory.parents[2] / module).read_text())
    table = next(
        node.value
        for node in syntax.body
        if isinstance(node, ast.AnnAssign) and node.target.id == "TABLE"
    )
    axes = {
        "cause": "remedy",
        "feasible": "clock",
        "alternate": "route",
        "prior_remails": "mail",
    }
    rows = []
    for i, key in enumerate(table.keys):
        ident = f"{module}::test_remedy_table[key{i}-expected{i}]"
        assert ident.removeprefix("backend/") in shardnodes
        cause, feasible, alternate, attempt = key.elts
        rows.append(
            {
                "test": ident,
                "levels": dict(
                    zip(
                        axes,
                        [cause.attr, feasible.value, alternate.value, attempt.value],
                        strict=True,
                    )
                ),
            }
        )
    assert len(rows) == 24
    add(
        "return_remedy",
        axes,
        rows,
        "All 24 cells in the existing synthetic returned-mail policy table. Original cause, verified feasibility, alternate address and exhausted replacement attempt. This policy test checks the selected remedy, without calling a payment or print provider.",
    )
    obs = []
    reviewed = passed(receipts / "filing.xml")
    for test in reviewed:
        if not test.get("name").startswith("test_reviewed_printed_instructions["):
            continue
        data = json.loads(
            test.find("properties/property[@name='observed']").get("value")
        )
        assert (
            data["foreign_checkout_http"] == 404
            and data["no_consent_checkout_http"] == 422
            and not any(data["persisted"].values())
        )
        if (
            data["source_fixture"] == "grounded"
            and data["stage"] == "Initial appeal"
            and data["source_age"] == "current"
        ):
            obs.append(
                {
                    "test": "backend/" + test.get("file") + "::" + test.get("name"),
                    "levels": {
                        "instruction": data["fixture"],
                        "relationship": "owner" if data["owner"] else "non-owner",
                    },
                }
            )
    assert len(reviewed) == 46
    # Each of these cases also exercises the same refusal for foreign ownership and malformed consent.
    add(
        "printed_filing",
        {"instruction": "reading", "relationship": "standing"},
        obs,
        "Same-photo reviewed directions. Customer confirmation and protected authorization after reopen. Both forbidden requests create zero authorization, payment or mailing records. OCR suggestions are separately tested in the UI.",
    )

    for extra, family, levels in (
        ("actor", "session", ("other user", "owner")),
        ("consent", "terms", ("refused", "accepted")),
    ):
        rows = []
        for test in reviewed:
            if not test.get("name").startswith("test_reviewed_printed_instructions["):
                continue
            data = json.loads(
                test.find("properties/property[@name='observed']").get("value")
            )
            if data["decision"] != "stop":
                continue
            for state in levels:
                rows.append(
                    {
                        "test": "backend/" + test.get("file") + "::" + test.get("name"),
                        "observation": state,
                        "levels": {
                            "printed": data["fixture"],
                            "relationship": "owner" if data["owner"] else "non-owner",
                            "source": data["source_fixture"],
                            "stage": data["stage"],
                            extra: state,
                        },
                    }
                )
        add(
            "denied_checkout_" + extra,
            {
                "printed": "reading",
                "relationship": "standing",
                "source": "source",
                "stage": "scope",
                extra: family,
            },
            rows,
            "Retried only the saved filing refusals. Foreign valid-consent requests returned 404, owner false-consent 422, owner valid-consent 409. No authorization, payment or mailing rows. The two controls are measured independently; their cross-product was not tested.",
        )

    if callback_cutoff is not None:
        add(
            "callback_filing_cutoff",
            {
                "letter_identity": "callback",
                "callback_time": "clock",
                "deadline_rule": "clock",
            },
            callback_cutoff_rows(callback_cutoff),
            "After an original simulated letter was accepted and captured while feasible, "
            "receive and replay locally signed tracking callbacks one microsecond before, exactly "
            "at and one microsecond after the filing print cutoff. Use exact, conflicting and "
            "unclaimed identities under the three listed rules. Inspect the customer tracking "
            "record, unresolved and unmatched queues, frozen approval and both provider ledgers "
            "after SQLite reopen. No delivery proof, new create or new payment operation.",
        )

    if hold_route is not None:
        add(
            "first_mailing_hold_route",
            {"original_hold": "hold", "mailing_route": "route"},
            hold_route_rows(hold_route),
            "Real local customer API and dispatch worker reopen SQLite before first mailing. "
            "An unreadable original authorization leaves the exact approval pending without a "
            "submission or payment operation. After another reopen the provider confirms an "
            "active hold. A current route can send the frozen original and capture once. A revoked "
            "route refuses that send and releases the active hold. A provider-confirmed canceled "
            "hold stops before submission and requires no payment write on either route. "
            "The provider responses are simulated.",
        )

    if copy_access is not None:
        add(
            "registration_copy_private_access",
            {"access_state": "session", "registration_copy": "copies"},
            copy_access_rows(copy_access),
            "Actual private customer HTTP auth, access-link outbox and SQLite reopen. "
            "At expiry there is no session; a renewed link restores the exact original appeal. "
            "The authenticated owner gets the exact saved copy or the specific open requirement. "
            "An unrelated account and a mismatched CSRF token cannot change the evidence. "
            "The recording mailbox is in-process, and no new authorization, payment or mail "
            "operation is recorded.",
        )

    if reading_recovery is not None:
        add(
            "paired_photos_reading_recovery",
            {"ticket_photos": "photo", "original_reading_commit": "recovery"},
            reading_recovery_rows(reading_recovery),
            "Actual local HTTP, committed OCR identity and SQLite reopen. An unchanged pair "
            "can reuse a saved suggestion or stay pending if the result could not be recorded. "
            "Changing only the back invalidates the original suggestion and replay key. "
            "One new simulated extraction on the exact pair permits explicit customer "
            "confirmation. No intake submission, authorization or mail attempt.",
        )

    if form_dispatch is not None:
        add(
            "approved_official_form_dispatch",
            {"form_after_reopen": "forms", "original_submission": "mail"},
            official_form_dispatch_rows(form_dispatch),
            "Real local form research, preview, exact frozen approval, customer status HTTP "
            "and reopened SQLite. The saved form satisfies the current validator or a synthetic "
            "revision refuses it. The first mail request is still unsent or was accepted with "
            "a lost reply. After expiry and an incomplete lookup the accepted original is "
            "recovered without any new payment write. Simulated provider boundaries.",
        )

    if callback_access is not None:
        add(
            "carrier_callback_private_access",
            {"carrier_event": "callback", "private_access": "session"},
            callback_private_access_rows(callback_access),
            "Actual local signed carrier ingress, original private customer status and tracking, "
            "and reopened SQLite. The original link expires before the first event. Callback identity "
            "and signature vary independently from renewed, expired and unrelated access. Original "
            "events appear once and remain visible only to the renewed owner. Simulated mail, payment "
            "and in-process email clients.",
        )

    def priority(pair):
        financial = {"hold", "mail", "packet", "callback", "recovery", "remedy"}
        eligibility = {
            "source",
            "clock",
            "dates",
            "scope",
            "standing",
            "prior_payment",
            "forms",
            "route",
        }
        a, b = pair
        if a in financial and b in financial:
            return "original order and financial effects"
        if a in eligibility or b in eligibility:
            return "filing eligibility or deadline"
        return "upstream state preservation"

    pairs = []
    for pair, linked in debt.items():
        row = {
            "families": list(pair),
            "status": "verified for listed state axes"
            if linked
            else "independent sweep open",
            "risk": priority(pair),
            "tables": linked,
        }
        if not linked:
            a, b = (families[f] for f in pair)
            row["next_local_case"] = {
                "first_condition": a["subject"],
                "second_condition": b["subject"],
                "expected_fallbacks": [a["fallback"], b["fallback"]],
                "test_basis": "Select independent valid and adverse states at the first shared decision. Verify the customer result, saved record and permitted operations. If the first decision terminates the journey, prove the downstream operation cannot start.",
            }
        pairs.append(row)
    return {
        "candidate": "95eafc51ab9e2045b062156f27360ebecac2d38b",
        "revision_scope": {
            "candidate": "Application baseline of the original combination audit.",
            "copy_dispatch_and_copy_source_clock": {
                "test_revision": "b609aae9a5058f8cea7d7d89dd05e21cbde83c84",
                "application_revision": "8aadfc21e8fce2bd14972336d744ecc3d7522cd2",
                "evidence": "../saugus-launch-continuation-2026-12-03.json",
            },
            "packet_print_cutoff": {
                "test_revision": "423231cc70dd63609b374be67530fbc3dd9b4835",
                "verified_release": "8aadfc21e8fce2bd14972336d744ecc3d7522cd2",
                "evidence": "../saugus-launch-continuation-2026-12-03.json",
            },
            **(
                {
                    "callback_filing_cutoff": {
                        "test_revision": "0d447568afa023533f45ee459f60291ee4a070a2",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if callback_cutoff is not None
                else {}
            ),
            **(
                {
                    "first_mailing_hold_route": {
                        "test_revision": "c3627f92036d7d95d284fbd7f0f5bc051a54c739",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if hold_route is not None
                else {}
            ),
            **(
                {
                    "registration_copy_private_access": {
                        "test_revision": "51e5a0abce35279f9cd0d9cec68b4f358abb2b1e",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if copy_access is not None
                else {}
            ),
            **(
                {
                    "paired_photos_reading_recovery": {
                        "test_revision": "12f1953b6a28e078fb6b2df451a274ef6169e3d0",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if reading_recovery is not None
                else {}
            ),
            **(
                {
                    "approved_official_form_dispatch": {
                        "test_revision": "69f0ec8ad6fbd43562eeb90afb7e906d1898f18f",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if form_dispatch is not None
                else {}
            ),
            **(
                {
                    "carrier_callback_private_access": {
                        "test_revision": "06b79fe88d201367de96aaf792b41b6ef4c69f7a",
                        "application_revision": "00913b093791b2e5ff48c402b4dd923e583681cb",
                        "evidence": "../saugus-comparison-2026-12-03.json",
                    }
                }
                if callback_access is not None
                else {}
            ),
        },
        "scope": "Local evidence, independently varied named axes only. The original 54 named interactions retain their scope. This audit enumerates the other 156. No nationwide or hosted inference.",
        "totals": dict(Counter(row["status"] for row in pairs)),
        "tables": tables,
        "pairs": pairs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--callback-cutoff-receipt", type=Path)
    parser.add_argument("--hold-route-receipt", type=Path)
    parser.add_argument("--copy-access-receipt", type=Path)
    parser.add_argument("--reading-recovery-receipt", type=Path)
    parser.add_argument("--form-dispatch-receipt", type=Path)
    parser.add_argument("--callback-access-receipt", type=Path)
    args = parser.parse_args()
    directory = (
        Path(__file__).resolve().parents[2] / "docs/verification/ticket-scenarios"
    )
    print(
        json.dumps(
            collect(
                args.receipts,
                directory,
                args.callback_cutoff_receipt,
                args.hold_route_receipt,
                args.copy_access_receipt,
                args.reading_recovery_receipt,
                args.form_dispatch_receipt,
                args.callback_access_receipt,
            ),
            indent=2,
        )
    )
