"""Replay one synthetic interrupted paid order across two signed checkouts, offline."""

import argparse
import asyncio
import base64
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import uuid
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

CANDIDATE = "95eafc51ab9e2045b062156f27360ebecac2d38b"
FALLBACK = "849f9e57d990a1a582d588e6b29394c12dbd63c5"


async def interrupt(folder):
    import pytest
    from parkingbreaker.lob_fakes import FakeLobClient
    from parkingbreaker.lob_submission import LobResponse, Uncertain
    from test_case_service import stripe
    from test_effect_dispatch import payment_fixture
    from test_route_revocation_dispatch import (
        SCOPE,
        change_route,
        ready_case,
        resolved_issuer_matches_saved_research,
    )

    with pytest.MonkeyPatch.context() as patches:
        resolved_issuer_matches_saved_research.__wrapped__(patches)
        async with ready_case(folder, patches, free_beta=False) as ready:
            change_route(ready.store, SCOPE, 0, ready.clock(), address=ready.recipient)
            ready.approve()
            prepared = ready.store.get(ready.token, 1)
            manifest = ready.store.get_approval_manifest(ready.token, 1)
            lob = FakeLobClient([LobResponse(None)])
            payments, transport = stripe(payment_fixture())
            object.__setattr__(ready.service._deps, "lob", lob)
            object.__setattr__(ready.service._deps, "payments", payments)
            ready.dispatch()
            cursor = ready.store.submission_cursor(ready.token, 1)
            assert isinstance(cursor.outcome, Uncertain)
            assert lob.calls == [(prepared.key, prepared.request)]
            assert not any(call[1].endswith("/capture") for call in transport.calls)
            change_route(ready.store, SCOPE, 1, ready.clock(), status="revoked")
            data = {
                "db": str(ready.store.path),
                "case": ready.case_id,
                "token": ready.token,
                "after": cursor.next_at.isoformat(),
                "original": prepared.request.submission_token,
                "manifest": manifest.manifest_sha256,
                "pdf": manifest.packet_pdf_sha256,
                "envelope": manifest.envelope_sha256,
                "creates": len(lob.calls),
                "photos": [
                    [owner, ref, base64.b64encode(value).decode()]
                    for (owner, ref), value in ready.service._deps.photos.items.items()
                ],
            }
            (folder / "fixture.json").write_text(json.dumps(data))


def resume(folder, candidate_revision, fallback_revision):
    from unittest.mock import patch

    from parkingbreaker.case_state import CaseState
    from parkingbreaker.lob_fakes import FakeLobClient
    from parkingbreaker.lob_submission import Accepted, MetadataLookup, Uncertain
    from parkingbreaker.payment_state import PaymentState
    from test_case_service import Clock, service, stripe
    from test_effect_dispatch import payment_fixture

    data = json.loads((folder / "fixture.json").read_text())
    clock = Clock()
    clock.now = datetime.fromisoformat(data["after"])
    payments, transport = stripe(payment_fixture(), payment_fixture("succeeded"))
    svc = service(Path(data["db"]), payments, clock)
    # A new process uses the production UUID allocator, never a restarted fixture counter.
    object.__setattr__(svc._deps, "new_id", lambda: uuid.uuid4().hex)
    try:
        lob = FakeLobClient([])
        lob.letters[data["original"]] = "ltr_original"
        object.__setattr__(svc._deps, "lob", lob)
        for owner, ref, value in data["photos"]:
            assert svc._deps.photos.put(owner, base64.b64decode(value)) == ref
        with patch.object(
            lob, "find_by_metadata", return_value=MetadataLookup(authoritative=False)
        ) as missing:
            svc.dispatch(data["case"])
        missing.assert_called_once_with(data["original"])
        waiting = svc._store.submission_cursor(data["token"], 1)
        assert isinstance(waiting.outcome, Uncertain) and not lob.calls
        clock.now = waiting.next_at
        for _ in range(3):
            svc.dispatch(data["case"])
        state = svc.status(data["case"])
        manifest = svc._store.get_approval_manifest(data["token"], 1)
        cursor = svc._store.submission_cursor(data["token"], 1)
        assert (
            state.state is CaseState.IN_TRANSIT
            and state.payment_state is PaymentState.CAPTURED
        ), (
            state.state,
            state.payment_state,
            cursor.outcome,
            [call[0] for call in transport.calls],
        )
        assert cursor.outcome == Accepted("ltr_original")
        assert manifest.manifest_sha256 == data["manifest"]
        assert (
            manifest.packet_pdf_sha256 == manifest.dispatched_pdf_sha256 == data["pdf"]
        )
        assert manifest.envelope_sha256 == data["envelope"]
        assert lob.lookups == [data["original"]] and not lob.calls
        captures = sum(call[1].endswith("/capture") for call in transport.calls)
        assert captures == 1
        print(
            json.dumps(
                {
                    "candidate": candidate_revision,
                    "fallback": fallback_revision,
                    "environment": "two local signed checkouts, simulated providers",
                    "state": state.state.value,
                    "payment": state.payment_state.value,
                    "original_lookups": 1 + len(lob.lookups),
                    "total_creates": data["creates"] + len(lob.calls),
                    "captures": captures,
                    "approved_pdf_and_envelope_preserved": True,
                }
            )
        )
    finally:
        svc._store.close()


def charge_status(service, case_id):
    status = service.status(case_id)
    stop = status.stop
    assert stop is not None and status.payment_state is not None
    return {
        "payment": status.payment_state.value,
        "reason": stop.reason_key,
        "no_charge": stop.no_charge,
        "message": stop.message,
        "work_preserved": stop.work_preserved,
    }


async def write_stopped_charge(folder):
    import pytest
    from parkingbreaker.lob_fakes import FakeLobClient
    from parkingbreaker.payment_fakes import FakePaymentClient
    from test_appeal_packet import image
    from test_case_service import stripe
    from test_effect_dispatch import payment_fixture
    from test_route_revocation_dispatch import (
        SCOPE,
        change_route,
        ready_case,
        resolved_issuer_matches_saved_research,
    )

    with pytest.MonkeyPatch.context() as patches:
        resolved_issuer_matches_saved_research.__wrapped__(patches)
        async with ready_case(
            folder,
            patches,
            free_beta=False,
            required_copy_pages=(image(),),
            copy_source_age=timedelta(days=1),
        ) as ready:
            change_route(ready.store, SCOPE, 0, ready.clock(), address=ready.recipient)
            ready.approve()
            printer = FakeLobClient()
            payments, _ = stripe(
                payment_fixture(), payment_fixture(), payment_fixture("succeeded")
            )
            object.__setattr__(ready.service._deps, "lob", printer)
            object.__setattr__(ready.service._deps, "payments", payments)
            for _ in range(3):
                ready.dispatch()
            case = ready.store.get_case(ready.token)
            assert case is not None
            assert case.letter_state.value == "STOPPED_NO_CHARGE"
            assert case.payment_state.value == "CAPTURED"
            settled, _ = stripe(payment_fixture("succeeded"))
            bank = FakePaymentClient(case.authorization_ref)
            bank.object = settled.retrieve(case.authorization_ref)
            object.__setattr__(ready.service._deps, "payments", bank)
            observations = {}
            for state, explanation in (
                ("CAPTURED", "A full refund is pending."),
                ("REFUNDED", "a full refund was issued."),
            ):
                if state == "REFUNDED":
                    for _ in range(4):
                        cursor = ready.store.payment_cursor(ready.token)
                        assert cursor is not None
                        ready.clock.now = max(cursor.next_at, ready.clock())
                        ready.dispatch()
                observed = charge_status(ready.service, ready.case_id)
                assert observed["payment"] == state and observed["no_charge"] is False
                assert explanation in observed["message"]
                observations[state] = {
                    "status": observed,
                    "clock": ready.clock().isoformat(),
                }
                with closing(sqlite3.connect(folder / f"stop-{state}.sqlite")) as copy:
                    ready.store._require_open().backup(copy)
            assert not printer.calls
            data = {
                "case": ready.case_id,
                "photos": [
                    [owner, ref, base64.b64encode(value).decode()]
                    for (owner, ref), value in ready.service._deps.photos.items.items()
                ],
                "observations": observations,
            }
            (folder / "stopped-charge.json").write_text(json.dumps(data))


def read_stopped_charge(folder, candidate_revision, fallback_revision):
    from rollback_record_readback import logical_digest
    from test_case_service import Clock, service

    data = json.loads((folder / "stopped-charge.json").read_text())
    rows = []
    for state, entry in data["observations"].items():
        clock = Clock()
        clock.now = datetime.fromisoformat(entry["clock"])
        database = folder / f"stop-{state}.sqlite"
        before = logical_digest(database)
        svc = service(database, clock=clock)
        try:
            for owner, ref, value in data["photos"]:
                assert svc._deps.photos.put(owner, base64.b64decode(value)) == ref
            assert svc._store._require_open().execute(
                "PRAGMA integrity_check"
            ).fetchall() == [("ok",)]
            observed = charge_status(svc, data["case"])
        finally:
            svc._store.close()
        rows.append(
            {
                "writer": entry["status"],
                "fallback": observed,
                "matches": observed == entry["status"],
                "authority_unchanged": logical_digest(database) == before,
            }
        )
    passed = all(row["matches"] and row["authority_unchanged"] for row in rows)
    print(
        json.dumps(
            {
                "candidate": candidate_revision,
                "fallback": fallback_revision,
                "local_stopped_charge_readback": rows,
                "passed": passed,
            }
        )
    )
    if not passed:
        raise SystemExit("Rollback changed the original customer charge status.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("fallback", type=Path)
    parser.add_argument("--candidate-revision", default=CANDIDATE)
    parser.add_argument("--fallback-revision", default=FALLBACK)
    parser.add_argument("--stopped-charge", action="store_true")
    parser.add_argument(
        "--stage", choices=("interrupt", "resume", "write-stop", "read-stop")
    )
    parser.add_argument("--fixture", type=Path)
    opts = parser.parse_args()
    if sys.flags.optimize:
        raise SystemExit("Verification requires enabled assertions.")
    for revision in (opts.candidate_revision, opts.fallback_revision):
        if re.fullmatch("[0-9a-f]{40}", revision) is None:
            parser.error("Supply full signed revisions.")
    if opts.stage:
        import parkingbreaker.case_service as loaded

        expected = (
            opts.candidate
            if opts.stage in {"interrupt", "write-stop"}
            else opts.fallback
        )
        assert (
            Path(loaded.__file__)
            .resolve()
            .is_relative_to(expected.resolve() / "backend/src")
        )
        if opts.stage == "interrupt":
            asyncio.run(interrupt(opts.fixture))
        elif opts.stage == "resume":
            resume(opts.fixture, opts.candidate_revision, opts.fallback_revision)
        elif opts.stage == "write-stop":
            asyncio.run(write_stopped_charge(opts.fixture))
        else:
            read_stopped_charge(
                opts.fixture, opts.candidate_revision, opts.fallback_revision
            )
        return
    with tempfile.TemporaryDirectory(prefix="pb-cross-release-") as scratch:
        write, read = (
            ("write-stop", "read-stop")
            if opts.stopped_charge
            else ("interrupt", "resume")
        )
        for root, revision, stage in (
            (opts.candidate, opts.candidate_revision, write),
            (opts.fallback, opts.fallback_revision, read),
        ):
            root = root.resolve()
            for git_args in (
                ["verify-commit", revision],
                ["diff", "--quiet", revision, "--", "backend"],
            ):
                subprocess.run(
                    ["git", "-C", root, *git_args],
                    check=True,
                    stdout=subprocess.DEVNULL,
                )
            assert (
                subprocess.check_output(
                    ["git", "-C", root, "rev-parse", "HEAD"], text=True
                ).strip()
                == revision
            )
            env = {
                **os.environ,
                "PYTHONPATH": os.pathsep.join(
                    str(root / "backend" / p) for p in ("src", "tests")
                ),
                "PYTHONOPTIMIZE": "",
                "PYTHONDONTWRITEBYTECODE": "1",
            }
            subprocess.run(
                [
                    sys.executable,
                    __file__,
                    opts.candidate,
                    opts.fallback,
                    "--candidate-revision",
                    opts.candidate_revision,
                    "--fallback-revision",
                    opts.fallback_revision,
                    "--stage",
                    stage,
                    "--fixture",
                    scratch,
                ],
                cwd=root,
                env=env,
                check=True,
            )


if __name__ == "__main__":
    main()
