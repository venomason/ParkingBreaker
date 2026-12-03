"""Replay one synthetic interrupted paid order across two signed checkouts, offline."""

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime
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


def resume(folder):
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
                    "candidate": CANDIDATE,
                    "fallback": FALLBACK,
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("fallback", type=Path)
    parser.add_argument("--stage", choices=("interrupt", "resume"))
    parser.add_argument("--fixture", type=Path)
    opts = parser.parse_args()
    if sys.flags.optimize:
        raise SystemExit("Verification requires enabled assertions.")
    if opts.stage:
        import parkingbreaker.case_service as loaded

        expected = opts.candidate if opts.stage == "interrupt" else opts.fallback
        assert (
            Path(loaded.__file__)
            .resolve()
            .is_relative_to(expected.resolve() / "backend/src")
        )
        if opts.stage == "interrupt":
            asyncio.run(interrupt(opts.fixture))
        else:
            resume(opts.fixture)
        return
    with tempfile.TemporaryDirectory(prefix="pb-cross-release-") as scratch:
        for root, revision, stage in (
            (opts.candidate, CANDIDATE, "interrupt"),
            (opts.fallback, FALLBACK, "resume"),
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
