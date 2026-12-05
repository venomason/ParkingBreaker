"""Offline qualification of the fixed post-login command. No cloud calls or private credentials."""

import hashlib
import json
import os
import shlex
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import saugus_cutover as cutover
import saugus_disclosures as disclosures
import saugus_post_login as launch


def test_wait_for_browser_receipt_from_reservation_to_approved_event(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    path = tmp_path / "browser.json"
    assert launch.event("approved-packet") is None
    path.touch(exist_ok=False)
    event = {"event": "approved-packet", "packet_sha256": "7" * 64}
    observations = iter([{"events": []}, {"events": [event]}])

    def publish(_seconds):
        draft = tmp_path / "browser.json.tmp"
        draft.write_text(json.dumps(next(observations)))
        draft.replace(path)

    monkeypatch.setattr(launch.time, "sleep", publish)
    result = launch.wait_for(
        lambda: launch.event("approved-packet"),
        datetime.now(UTC) + timedelta(seconds=30),
    )
    assert result == event


def test_empty_receipt_with_terminated_browser_stops(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    (tmp_path / "browser.json").touch(exist_ok=False)
    with pytest.raises(launch.Stop, match="monitored rehearsal process ended"):
        launch.wait_for(
            lambda: launch.event("approved-packet"),
            datetime.now(UTC) + timedelta(seconds=30),
            (SimpleNamespace(poll=lambda: 1),),
        )


def test_malformed_nonempty_browser_receipt_still_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    (tmp_path / "browser.json").write_bytes(b"{")
    with pytest.raises(json.JSONDecodeError):
        launch.event("approved-packet")


@pytest.mark.parametrize(
    "condition",
    [
        "matching",
        "other-case",
        "changed-record",
        "other-photos",
        "open-admission",
        "live-guest",
    ],
)
def test_refused_owner_snapshot_uses_original_sqlite_bytes(
    isolated, tmp_path, monkeypatch, condition
):
    case_id = "fixture-owner"
    case_hash = hashlib.sha256(case_id.encode()).hexdigest()
    raw = '{"kind":"research", "payload":{"quote":"Hearing Officer"},"version":1}\n'
    record_hash = hashlib.sha256(raw.encode()).hexdigest()
    fixture = isolated / "owner-fixture"
    fixture.mkdir()
    photos = {}
    for side in ("front", "back"):
        file = fixture / f"{side}.png"
        file.write_bytes(side.encode())
        photos[side] = launch.digest(file)
    launch.record(
        fixture / "manifest.json", {"fictional": True, "photo_sha256": photos}
    )
    window = {
        "candidate": launch.CANDIDATE,
        "runner_manifest_sha256": launch.MANIFEST,
        "target": launch.TARGET,
        "private_origin": "https://private.example",
        "public_capacity": 0,
        "approval": launch.PRIVATE_SCOPE["allocation"],
        "owner_selection_sha256": launch.digest(tmp_path / "owner-selection.json"),
    }
    launch.record(isolated / "window.json", window)
    launch.record(
        isolated / "browser.json",
        {
            "revision": launch.CANDIDATE,
            "origin": window["private_origin"],
            "scenario": "registered-owner",
            "photo_sha256": photos,
            "events": [
                {
                    "event": "filing-decision",
                    "state": "STOPPED_NO_CHARGE",
                    "case_id_sha256": case_hash,
                    "decision": {
                        "kind": "stop",
                        "hard_stop": "S2",
                        "no_charge": True,
                        "reason_key": "filing_evidence_unverified",
                    },
                }
            ],
        },
    )
    launch.record(
        isolated / "durable-final.json",
        {
            "candidate": launch.CANDIDATE,
            "mode": "test",
            "allow_live": "0",
            "integrity": "ok",
            "admission": {
                "cap": int(condition == "open-admission"),
                "selected_case_sha256": None,
            },
            "outcomes": [{"case_hash": case_hash}],
            "filing_research": [{"case_sha256": case_hash}],
            "research": [{"sha256": record_hash}],
        },
    )
    launch.record(
        isolated / "target-prerequisites.json",
        {
            "target": launch.TARGET,
            "candidate": launch.CANDIDATE,
            "prerequisites_passed": True,
            "namespace": {"pbsg123-api": "absent"},
        },
    )
    if condition == "other-photos":
        (fixture / "back.png").write_bytes(b"replacement")
    database = tmp_path / "test.sqlite"
    with sqlite3.connect(database) as db:
        db.execute(
            "CREATE TABLE pb_intake_research (intake_id TEXT PRIMARY KEY, research_json TEXT)"
        )
        db.execute(
            "INSERT INTO pb_intake_research VALUES (?,?)", ("unrelated-case", raw)
        )
        if condition != "other-case":
            db.execute(
                "INSERT INTO pb_intake_research VALUES (?,?)",
                (case_id, raw + " " if condition == "changed-record" else raw),
            )
    real_run = subprocess.run
    calls = []

    def local_guest(args, *, input, capture_output, timeout, check):
        calls.append(args)
        command = shlex.split(args[-1].removeprefix("--command="))
        assert command[:8] == [
            "sudo",
            "-n",
            "docker",
            "exec",
            "-i",
            "pbsg123-api",
            "python",
            "-I",
        ]
        assert command[8:] == ["-", launch.CANDIDATE, case_hash, record_hash]
        guest = input.replace(
            b"file:/data/parkingbreaker.sqlite", database.as_uri().encode()
        )
        return real_run(
            [sys.executable, "-I", *command[8:]],
            input=guest,
            capture_output=capture_output,
            check=check,
            timeout=timeout,
            env={
                **os.environ,
                "PB_BUILD_COMMIT": launch.CANDIDATE,
                "PB_PROVIDER_MODE": "live" if condition == "live-guest" else "test",
                "PB_ALLOW_LIVE": "0",
            },
        )

    monkeypatch.setattr(launch.subprocess, "run", local_guest)
    cutoff = datetime.now(UTC) + timedelta(seconds=30)
    evidence = tmp_path / f"filing-{case_hash}-{record_hash}.private.json"
    if condition == "matching":
        launch.retain_refused_owner_research(cutoff)
        assert evidence.read_bytes() == raw.encode()
        assert evidence.stat().st_mode & 0o777 == 0o600
        launch.retain_refused_owner_research(cutoff)
        assert len(calls) == 1
        evidence.chmod(0o644)
        with pytest.raises(launch.Stop, match="Previous private filing evidence"):
            launch.retain_refused_owner_research(cutoff)
        assert len(calls) == 1
    else:
        with pytest.raises(launch.Stop):
            launch.retain_refused_owner_research(cutoff)
        assert not evidence.exists()
        assert len(calls) == int(condition not in {"open-admission", "other-photos"})


def test_submission_uses_same_host_python_as_its_import_check(monkeypatch):
    execute = Mock()
    monkeypatch.setattr(launch, "execute", execute)
    launch.script("build-site.py", "submit")
    launch.script("order-op.py", "prepare")
    assert execute.call_args_list[0].args[0] == [
        launch.BUILD_PYTHON,
        str(launch.RUNNER / "build-site.py"),
        "submit",
    ]
    assert execute.call_args_list[1].args[0] == [
        launch.PYTHON,
        str(launch.RUNNER / "order-op.py"),
        "prepare",
    ]


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    runner = tmp_path / "runner"
    runner.mkdir()
    (runner / "callbacks").mkdir()
    (tmp_path / "qualified-runner").symlink_to(runner, target_is_directory=True)
    monkeypatch.setattr(launch, "RUNNER", runner)
    monkeypatch.setattr(launch, "STATE", tmp_path)
    monkeypatch.setattr(launch, "verify_local", lambda: None)
    monkeypatch.setattr(launch, "authenticate", lambda: None)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    launch.record(tmp_path / "owner-selection.json", launch.PRIVATE_SCOPE)
    return runner


@pytest.mark.parametrize(
    "older",
    [
        "release-569c4f0/qualified-runner",
        "qualified-runner-95eafc5",
        "release-8aadfc2/qualified-runner",
        "pb-instructions-20261203.HeJ1eMmm/qualified-runner",
    ],
)
def test_spent_window_on_previous_candidate_cannot_start_new_runner(
    isolated, monkeypatch, older
):
    monkeypatch.setattr(launch, "RUNS", isolated.parent)
    previous = isolated.parent / older
    previous.mkdir(parents=True)
    (previous / "window.json").write_text("{}")
    cloud = Mock(side_effect=AssertionError("No cloud or model call should occur"))
    monkeypatch.setattr(launch, "authenticate", cloud)
    monkeypatch.setattr(launch, "score_component", cloud)
    with pytest.raises(launch.Stop, match="earlier runner"):
        launch.run("run")
    cloud.assert_not_called()
    assert not (isolated / "window.json").exists()


@pytest.mark.parametrize("older_selected", [True, False])
def test_unselected_runner_stops_before_authentication(
    isolated, monkeypatch, older_selected
):
    selected = isolated.parent / "qualified-runner"
    selected.unlink()
    if older_selected:
        selected.mkdir()
    cloud = Mock(side_effect=AssertionError("No cloud or model call should occur"))
    monkeypatch.setattr(launch, "authenticate", cloud)
    monkeypatch.setattr(launch, "score_component", cloud)
    with pytest.raises(launch.Stop, match="selects a different release"):
        launch.run("run")
    cloud.assert_not_called()
    assert not (isolated / "window.json").exists()


def test_expired_login_cannot_reserve_or_start(isolated, monkeypatch):
    def expired():
        raise launch.Stop("expired")

    monkeypatch.setattr(launch, "authenticate", expired)
    transport = Mock()
    monkeypatch.setattr(launch, "score_component", transport)
    with pytest.raises(launch.Stop, match="expired"):
        launch.run("run")
    transport.assert_not_called()
    assert not (isolated / "window.json").exists()


@pytest.mark.parametrize("failure", ["model", "target", "after-reservation"])
def test_only_an_open_window_runs_teardown_and_never_runs_twice(
    isolated, monkeypatch, failure
):
    calls = []

    def stage(name):
        calls.append(name)
        if name == failure:
            raise launch.Stop(failure)

    monkeypatch.setattr(launch, "score_component", lambda: stage("model"))
    monkeypatch.setattr(launch, "preflight_target", lambda: stage("target"))

    def simulated(name, *args, **kwargs):
        stage(name)

    monkeypatch.setattr(launch, "script", simulated)

    def private(cutoff):
        window = launch.read(isolated / "window.json")
        start = datetime.fromisoformat(window["started_utc"])
        end = datetime.fromisoformat(window["not_after_utc"])
        assert start < cutoff < end <= start + timedelta(minutes=90)
        assert window["public_capacity"] == 0
        assert window["incremental_max_cents"] == 182
        assert (
            window["lob_test_letter_limit"] == window["stripe_test_capture_limit"] == 1
        )
        stage("after-reservation")

    monkeypatch.setattr(launch, "run_private", private)
    with pytest.raises(launch.Stop, match=failure):
        launch.run("run")
    if failure == "after-reservation":
        assert calls == [
            "model",
            "target",
            "arm-expiry.py",
            "after-reservation",
            "cleanup.py",
        ]
        with pytest.raises(launch.Stop, match="already started"):
            launch.run("run")
        assert calls.count("arm-expiry.py") == 1
    else:
        assert calls == (["model"] if failure == "model" else ["model", "target"])
        assert not (isolated / "window.json").exists()


def test_reserved_component_cannot_send_again(tmp_path, monkeypatch):
    monkeypatch.setattr(launch, "ARCHIVE", tmp_path)
    (tmp_path / "component-reservation.json").touch()
    monkeypatch.setattr(launch, "STATE", tmp_path)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    send = Mock()
    monkeypatch.setattr(launch, "execute", send)
    with pytest.raises(launch.Stop, match="saved replacement reply"):
        launch.score_component()
    send.assert_not_called()


def test_real_response_requires_both_scores(tmp_path, monkeypatch):
    archive = tmp_path / "archive"
    archive.mkdir()
    monkeypatch.setattr(launch, "ARCHIVE", archive)
    monkeypatch.setattr(launch, "STATE", tmp_path)
    wire = archive / "component-request.private.json"
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    reply = archive / "component-reply.private.json"
    reply.write_bytes(b"synthetic reply for scorer interface test")
    monkeypatch.setattr(launch, "PINNED", {wire: "a" * 64, reply: launch.digest(reply)})
    original_score = archive / "real-component-score.json"
    launch.record(original_score, {"original_build": True})
    launch.record(
        archive / "component-reservation.json",
        {"request_sha256": "a" * 64, "allocation": launch.ALLOCATION},
    )
    launch.record(
        archive / "component-durable-call.json",
        {
            "state": "reply_saved",
            "reply_sha256": launch.digest(reply),
            "allocation": launch.ALLOCATION,
        },
    )
    score = {
        "mode": "score",
        "request_sha256": "a" * 64,
        "registered_owner_passed": True,
        "nonowner_specific_permission_refusal": False,
        "guarded_deadline_period_governs": True,
        "both_controls_passed": False,
    }
    monkeypatch.setattr(
        launch, "execute", lambda *args, **kwargs: json.dumps(score).encode()
    )
    with pytest.raises(launch.Stop, match="failed a filing control"):
        launch.score_component()
    assert launch.read(tmp_path / "archived-filing-score.json") == score
    assert launch.read(original_score) == {"original_build": True}


def test_passing_private_receipts_cannot_open_public_intake(isolated, monkeypatch):
    receipt = isolated / "callbacks/settled-readback.json"
    launch.record(receipt, {"mode": "test", "letters": 1, "captured_count": 1})
    cleanup_receipt = launch.STATE / "private-cleanup.json"
    launch.record(cleanup_receipt, {"observed": True})
    launch.record(
        launch.STATE / "private-pass.json",
        {
            "candidate": launch.CANDIDATE,
            "runner": launch.MANIFEST,
            "settled_sha256": launch.digest(receipt),
            "cleanup_sha256": launch.digest(cleanup_receipt),
        },
    )
    action = Mock()
    monkeypatch.setattr(cutover.subprocess, "run", action)
    launch.run("run")
    with pytest.raises(RuntimeError, match="Missing owner"):
        launch.run("cutover")
    action.assert_not_called()
    receipt.write_text("{}")
    with pytest.raises(launch.Stop, match="mismatch"):
        launch.run("cutover")


def packet_fixture(tmp_path):
    d = tmp_path / "release-evidence"
    d.mkdir()
    now = datetime.now(UTC)
    packet = {
        "action": "activate-one-live-saugus-order",
        "candidate": launch.CANDIDATE,
        "project": launch.PROJECT,
        "host": "staged-vm",
        "zone": "us-west1-a",
        "public_origin": "https://parkingbreaker.com",
        "starts_at": (now - timedelta(seconds=5)).isoformat(),
        "ends_at": (now + timedelta(minutes=5)).isoformat(),
        "cap": 1,
        "price_cents": 2499,
        "funded_postage_cents": 1000,
        "cash_refund_reserve_cents": 2499,
        "stop_owner": "fictional owner",
        "gates": {},
    }
    for k in (
        "intake_sha256",
        "offer_sha256",
        "host_descriptor_sha256",
        "environment_sha256",
    ):
        packet[k] = "a" * 64
    (d / "artifacts").mkdir()
    for k in cutover.GATES:
        attachment = d / "artifacts" / (k + ".txt")
        attachment.write_text("synthetic evidence for the operator test " + k)
        path = d / (k + ".json")
        launch.record(
            path,
            {
                "candidate": launch.CANDIDATE,
                "passed": True,
                "environment": cutover.GATE_ENVIRONMENTS[k],
                "observation": "Controlled example",
                "artifacts": {attachment.name: cutover.sha(attachment)},
                **(
                    {
                        "public_documents": {
                            doc: "1" * 64 for doc in disclosures.DOCUMENTS
                        }
                    }
                    if k == "price_disclosures_retention"
                    else {}
                ),
            },
        )
        packet["gates"][k] = cutover.sha(path)
    launch.record(tmp_path / "private-pass.json", {"synthetic": True})
    packet["private_qualification_sha256"] = cutover.sha(tmp_path / "private-pass.json")
    return now, packet


@pytest.mark.parametrize(
    "wrong",
    [
        "candidate",
        "host",
        "public_origin",
        "cap",
        "ends_at",
        "funded_postage_cents",
        "gates",
        "changed-proof",
        "missing-original",
    ],
)
def test_cutover_requires_correct_authority_time_target_and_evidence(tmp_path, wrong):
    now, packet = packet_fixture(tmp_path)
    cutover.decision(packet, launch.CANDIDATE, tmp_path, now)
    mutations = {
        "candidate": "0" * 40,
        "host": "pb-qual-backend-01",
        "public_origin": "https://example.test",
        "cap": 2,
        "ends_at": now.isoformat(),
        "funded_postage_cents": 0,
        "gates": {},
    }
    if wrong == "missing-original":
        (tmp_path / "release-evidence/artifacts/human_alert.txt").unlink()
    elif wrong == "changed-proof":
        (tmp_path / "release-evidence/standing_target.json").write_text("{}")
    else:
        packet[wrong] = mutations[wrong]
    with pytest.raises(RuntimeError):
        cutover.decision(packet, launch.CANDIDATE, tmp_path, now)


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        (None, None),
        ("missing-stripe", "stripe callback"),
        ("wrong-lob-method", "lob callback"),
        ("redirected-lob", "lob callback"),
        ("unexpected-success", "stripe callback"),
    ],
)
def test_public_cutover_requires_both_post_callback_paths(monkeypatch, fault, error):
    import io
    import urllib.request
    from email.message import Message
    from urllib.error import HTTPError
    from urllib.response import addinfourl

    origin = "https://parkingbreaker.com"
    urls = []

    def read(url, *, timeout):
        assert 0 < timeout <= 12
        urls.append(url)
        if url == f"{origin}/api/health" or fault == "unexpected-success":
            health = json.dumps(
                {"status": "ok", "build_commit": launch.CANDIDATE, "mode": "preview"}
            )
            return addinfourl(io.BytesIO(health.encode()), Message(), url)
        headers = Message()
        headers["Allow"] = (
            "GET"
            if fault == "wrong-lob-method" and url.endswith("/lob")
            else "OPTIONS, POST"
        )
        status = 404 if fault == "missing-stripe" and url.endswith("/stripe") else 405
        final = (
            "https://wrong.example.invalid"
            if fault == "redirected-lob" and url.endswith("/lob")
            else url
        )
        raise HTTPError(final, status, "fixture", headers, io.BytesIO())

    monkeypatch.setattr(urllib.request, "urlopen", read)
    if error is None:
        cutover.public_health(launch.CANDIDATE)
        assert urls == [
            f"{origin}/api/health",
            f"{origin}/api/webhooks/stripe",
            f"{origin}/api/webhooks/lob",
        ]
    else:
        with pytest.raises(RuntimeError, match=error):
            cutover.public_health(launch.CANDIDATE)


@pytest.mark.parametrize("promote", [False, True])
def test_missing_public_callback_stops_before_paid_admission(
    tmp_path, monkeypatch, promote
):
    import subprocess

    _, packet = packet_fixture(tmp_path)
    if promote:
        packet["frontend_route"] = {"synthetic": True}
    launch.record(tmp_path / "r07.json", packet)
    monkeypatch.setattr(launch, "authenticate", lambda: None)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    host_checks = []
    promotions = []

    def run(command, **kwargs):
        if command[0] == "gpg":
            return subprocess.CompletedProcess(
                command, 0, stdout=f"[GNUPG:] VALIDSIG {cutover.SIGNER} fixture\n"
            )
        assert command[:3] == ["gcloud", "compute", "ssh"]
        host_checks.append(kwargs["input"].splitlines()[0])
        return subprocess.CompletedProcess(command, 0)

    def refused(candidate):
        assert candidate == launch.CANDIDATE
        raise RuntimeError("The public lob callback does not advertise POST.")

    monkeypatch.setattr(cutover.subprocess, "run", run)
    monkeypatch.setattr(cutover, "public_health", refused)
    monkeypatch.setattr(
        cutover, "front_route", lambda route, apply=False: promotions.append(apply)
    )
    with pytest.raises(RuntimeError, match="lob callback"):
        cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    assert host_checks == [b"apply = False"]
    assert promotions == ([False, True] if promote else [])
    assert (tmp_path / "cutover-attempt.json").exists() == promote
    assert not (tmp_path / "cutover-observed.json").exists()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "public-health",
        "apply-response-lost",
        "close-response-lost",
        "receipt-write",
    ],
)
def test_unverified_paid_cutover_requests_close_without_reapplying(
    tmp_path, monkeypatch, capsys, fault
):
    import subprocess

    _, packet = packet_fixture(tmp_path)
    launch.record(tmp_path / "r07.json", packet)
    activation = cutover.sha(tmp_path / "r07.json")
    monkeypatch.setattr(launch, "authenticate", lambda: None)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    original_record = launch.record
    host_calls = []
    public_calls = []

    def save(path, value):
        if fault == "receipt-write" and path.name == "cutover-observed.json":
            raise OSError("synthetic receipt write failed")
        return original_record(path, value)

    def run(command, **kwargs):
        if command[0] == "gpg":
            return subprocess.CompletedProcess(
                command, 0, stdout=f"[GNUPG:] VALIDSIG {cutover.SIGNER} fixture\n"
            )
        action = kwargs["input"].splitlines()[0]
        host_calls.append((command, action))
        if (action, fault) in {
            (b"apply = True", "apply-response-lost"),
            (b"close = True", "close-response-lost"),
        }:
            raise subprocess.TimeoutExpired(command[0], kwargs["timeout"])
        return subprocess.CompletedProcess(command, 0)

    def health(candidate, *, live=False):
        assert candidate == launch.CANDIDATE
        public_calls.append(live)
        if live and fault in {"public-health", "close-response-lost"}:
            raise RuntimeError("public live confirmation failed")

    monkeypatch.setattr(launch, "record", save)
    monkeypatch.setattr(cutover.subprocess, "run", run)
    monkeypatch.setattr(cutover, "public_health", health)
    monkeypatch.setattr(cutover, "verify_public", lambda documents: None)
    if fault == "none":
        cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    elif fault == "apply-response-lost":
        with pytest.raises(subprocess.TimeoutExpired):
            cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    elif fault == "receipt-write":
        with pytest.raises(OSError, match="receipt write failed"):
            cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    else:
        with pytest.raises(RuntimeError, match="public live confirmation failed"):
            cutover.release(launch.CANDIDATE, tmp_path, apply=True)

    host, actions = zip(*host_calls)
    assert all(command == host[0] for command in host)
    assert host[0][-1].endswith(" " + activation)
    assert launch.read(tmp_path / "cutover-attempt.json")["packet_sha256"] == activation
    assert actions[:2] == (b"apply = False", b"apply = True")
    assert actions[2:] == (() if fault == "none" else (b"close = True",))
    assert public_calls == (
        [False] if fault == "apply-response-lost" else [False, True]
    )
    assert (tmp_path / "cutover-observed.json").exists() is (fault == "none")
    close_receipt = tmp_path / "cutover-close-request.json"
    if fault == "none":
        assert not close_receipt.exists()
    else:
        saved = launch.read(close_receipt)
        assert saved["requested"] is (fault != "close-response-lost")
        assert saved["closure_verified"] is False
        assert "Verify the live cap" in capsys.readouterr().err
    with pytest.raises(
        RuntimeError, match="Existing cutover attempt requires a readback"
    ):
        cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    assert len(host_calls) == len(actions)


def test_mutation_during_signature_check_stops_before_any_cutover(
    tmp_path, monkeypatch
):
    import subprocess

    _, packet = packet_fixture(tmp_path)
    path = tmp_path / "r07.json"
    launch.record(path, packet)
    signed = path.read_bytes()

    def verify(command, **kwargs):
        assert command[0] == "gpg"
        assert command[-1] == "-"
        assert kwargs["input"].encode("utf-8") == signed
        path.write_text(json.dumps({**packet, "host": "other-project-host"}))
        return subprocess.CompletedProcess(
            command, 0, stdout=f"[GNUPG:] VALIDSIG {cutover.SIGNER} fixture\n"
        )

    monkeypatch.setattr(cutover.subprocess, "run", verify)
    with pytest.raises(RuntimeError, match="owner activation packet changed"):
        cutover.release(launch.CANDIDATE, tmp_path, apply=True)
    assert not (tmp_path / "cutover-attempt.json").exists()


def test_private_packet_machine_review_requires_all_optical_pages(
    tmp_path, monkeypatch
):
    """Render an actual ParkingBreaker PDF from current fictional photos; reject visible changes."""
    from parkingbreaker.appeal.packet import build_packet
    from PIL import Image

    original = launch.RUNNER
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    shutil.copyfile(original / "packet-inspect.py", tmp_path / "packet-inspect.py")
    import subprocess

    subprocess.run(
        [
            sys.executable,
            str(original / "saugus_ticket.py"),
            str(tmp_path / "owner-fixture"),
        ],
        check=True,
    )
    fixture = tmp_path / "owner-fixture"
    ticket = launch.read(fixture / "manifest.json")["ticket"]
    cover = f"Jordan Sample\nParking Hearings Officer\n298 Central Street\nSaugus, MA 01906\nTicket {ticket}\nThe meter display showed time remaining when I parked."
    from parkingbreaker.appeal.letter import enclosure_line

    cover += "\n\n" + str(enclosure_line(True, 0, encloses_citation_back=True))
    packet = build_packet(
        cover,
        (fixture / "front.png").read_bytes(),
        [],
        datetime.now(UTC),
        citation_back_image=(fixture / "back.png").read_bytes(),
        citation_number=ticket,
    )
    evidence = tmp_path / "browser.json.evidence"
    evidence.mkdir()
    (evidence / "packet.pdf").write_bytes(packet.pdf)
    launch.record(
        tmp_path / "browser.json",
        {
            "events": [
                {
                    "event": "frozen-preview",
                    "case_id_sha256": "a" * 64,
                    "packet_sha256": hashlib.sha256(packet.pdf).hexdigest(),
                    "envelope_sha256": "b" * 64,
                }
            ]
        },
    )
    # Use the actual fixture scripts under test, routed to the isolated test directory.
    monkeypatch.setattr(
        launch,
        "script",
        lambda name, *args: subprocess.run(
            [sys.executable, str(tmp_path / name), *args], check=True
        ),
    )
    launch.inspect_render()
    assert launch.read(tmp_path / "inspected-packet.json")[
        "packet_sha256"
    ] == launch.digest(evidence / "packet.pdf")
    (tmp_path / "inspected-packet.json").unlink()
    monkeypatch.setattr(launch, "script", lambda *args: None)
    Image.new("RGB", (1100, 850), "white").save(tmp_path / "packet-render/page-3.png")
    with pytest.raises(launch.Stop, match="page 3"):
        launch.inspect_render()
    assert not (tmp_path / "inspected-packet.json").exists()


@pytest.mark.parametrize(
    "breakpoint", ["none", "stage", "filing", "inspection", "after-create"]
)
def test_qualified_choreography_preserves_original_operation(
    isolated, monkeypatch, breakpoint
):
    """Run the actual sequence with local provider/host doubles and verify stop boundaries."""
    calls = []
    gate = {"opened": False}

    def step(name, *args, **kwargs):
        calls.append((name, *args))
        if breakpoint == "filing":
            if (name, *args) == ("vm-operation.py", "stage"):
                (isolated / "vm-starting").touch()
            if (name, *args) == ("read-durable.py", "final"):
                launch.record(isolated / "durable-final.json", {})
        if breakpoint == "stage" and (name, *args) == ("vm-operation.py", "stage"):
            (isolated / "vm-starting").touch()
            raise launch.Stop("unverified private HTTPS health")
        if (name, *args) == ("order-op.py", "crash"):
            (isolated / "worker-create-started").touch()
            if breakpoint == "after-create":
                raise launch.Stop("uncertain original create")
        elif (name, *args) == ("callbacks/readback.py", "settled"):
            launch.record(
                isolated / "callbacks/settled-readback.json",
                {
                    "candidate": launch.CANDIDATE,
                    "mode": "test",
                    "captured_count": 1,
                    "letters": 1,
                    "original_objects": True,
                },
            )
        elif (name, *args) == ("build-site.py", "submit"):
            launch.record(isolated / "submission.json", {"id": "test-build"})
        elif (name, *args) == ("vm-operation.py", "runtime"):
            launch.record(
                isolated / "runtime.json",
                {
                    "PB_BUILD_COMMIT": launch.CANDIDATE,
                    "PB_PROVIDER_MODE": "test",
                    "PB_ALLOW_LIVE": "0",
                },
            )

    def child(stack, name, *args):
        calls.append((name, *args))
        stack.callback(calls.append, ("closed", name))
        proc = Mock()
        proc.poll.return_value = None
        proc.wait.return_value = 0
        if name == "callbacks/transport.py":
            for f in [
                "ready.json",
                "lob-event.private.json",
                "stripe-event.private.json",
            ]:
                (isolated / "callbacks" / f).touch()
            launch.record(
                isolated / "callbacks/endpoint-teardown.json",
                {"sandbox_subscriptions_absent": {"stripe": True, "lob": True}},
            )
        return proc

    def observe(name):
        if name == "frozen-preview":
            if breakpoint == "filing":
                raise launch.Stop("filing pair refused")
            gate["opened"] = True
        return gate["opened"]

    def inspect():
        calls.append(("verify exact print",))
        if breakpoint == "inspection":
            raise launch.Stop("different print")

    def unavailable_snapshot(cutoff):
        calls.append(("observe refused filing",))
        raise launch.Stop("private snapshot unavailable")

    monkeypatch.setattr(launch, "script", step)
    monkeypatch.setattr(launch, "execute", lambda *_a, **_k: b"SUCCESS")
    monkeypatch.setattr(launch, "child", child)
    monkeypatch.setattr(
        launch,
        "capture_failed_stage",
        lambda cutoff: calls.append(("stage-diagnostic",)),
    )
    monkeypatch.setattr(launch, "inspect_render", inspect)
    monkeypatch.setattr(launch, "retain_refused_owner_research", unavailable_snapshot)
    monkeypatch.setattr(launch, "event", observe)
    monkeypatch.setattr(launch, "rendered_letter", lambda _: True)
    monkeypatch.setattr(
        launch.runpy,
        "run_path",
        lambda _: {"verify_tunnel_ready": lambda *a, **k: None},
    )
    deadline = datetime.now(UTC) + timedelta(minutes=2)
    if breakpoint == "none":
        assert launch.run_private(deadline)["captured_count"] == 1
        expected = [
            ("verify exact print",),
            ("order-op.py", "anchors"),
            ("order-op.py", "crash"),
            ("vm-operation.py", "restart"),
            ("read-durable.py", "interrupted"),
            ("recovery/check.py",),
            ("order-op.py", "replay"),
            ("order-op.py", "fallback"),
            ("callbacks/hosted-ingest.py", "lob"),
            ("callbacks/hosted-ingest.py", "stripe"),
            ("read-durable.py", "final"),
            ("vm-operation.py", "rollback"),
        ]
        assert [call for call in calls if call in expected] == expected
        assert ("order-op.py", "release") not in calls
    else:
        with pytest.raises(
            launch.Stop, match="filing pair refused" if breakpoint == "filing" else None
        ):
            launch.run_private(deadline)
        if breakpoint == "filing":
            assert calls[-4:] == [
                ("read-durable.py", "final"),
                ("observe refused filing",),
                ("closed", "filing-pair-session.py"),
                ("closed", "vm-operation.py"),
            ]
        assert calls.count(("stage-diagnostic",)) == int(breakpoint == "stage")
        if breakpoint == "stage":
            assert ("vm-operation.py", "runtime") not in calls
        assert ("order-op.py", "fallback") not in calls
        assert calls.count(("order-op.py", "crash")) == int(
            breakpoint == "after-create"
        )
        assert calls.count(("order-op.py", "release")) == int(
            breakpoint == "inspection"
        )


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "qualified-references",
        "split",
        "drift",
        "not-ready",
        "wrong-service",
        "unsigned-network",
        "missing-network",
        "broken-network",
        "wrong-subnet",
        "wrong-tag",
        "wrong-egress",
        "public-ingress",
        "unreconciled",
        "unobserved-generation",
        "missing-etag",
    ],
)
def test_frontend_promotion_moves_only_the_qualified_revision(monkeypatch, fault):
    name = "parkingbreaker-frontend"
    old, new = name + "-00001-old", name + "-00002-new"
    images = {
        role: f"us-west1-docker.pkg.dev/{cutover.PROJECT}/parkingbreaker/{role}@sha256:"
        + digit * 64
        for role, digit in [("web", "a"), ("ingress", "b")]
    }
    private_network = {"network": "pb-private", "subnetwork": "pb-frontend"}
    attached = {**private_network, "tags": ["parkingbreaker-frontend"]}
    if fault == "qualified-references":
        attached["network"] = f"projects/{cutover.PROJECT}/global/networks/pb-private"
        attached["subnetwork"] = (
            f"projects/{cutover.PROJECT}/regions/us-west1/subnetworks/pb-frontend"
        )
    if fault == "wrong-subnet":
        attached["subnetwork"] = "another-subnet"
    if fault == "wrong-tag":
        attached["tags"] = ["unreviewed-tag"]
    current = {
        "name": cutover.FRONTEND_RESOURCE,
        "ingress": "all"
        if fault == "public-ingress"
        else "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER",
        "generation": "7",
        "observedGeneration": "6" if fault == "unobserved-generation" else "7",
        "reconciling": fault == "unreconciled",
        "terminalCondition": {"state": "CONDITION_SUCCEEDED"},
        "etag": None if fault == "missing-etag" else "old-etag",
        "trafficStatuses": [
            {"revision": old, "percent": 100},
            {"revision": new, "tag": "qualification", "percent": 0},
        ],
    }
    if fault == "split":
        current["trafficStatuses"] = [
            {"revision": old, "percent": 50},
            {"revision": new, "percent": 50},
        ]
    calls = []

    def read(command, **options):
        assert "revisions" in command
        containers = [
            {"name": role, "image": digest} for role, digest in images.items()
        ]
        if fault == "drift":
            containers[0]["image"] += "a"
        result = {
            "metadata": {
                "name": new,
                "labels": {
                    "serving.knative.dev/service": name
                    if fault != "wrong-service"
                    else "other"
                },
                "annotations": {
                    "run.googleapis.com/vpc-access-egress": "all-traffic"
                    if fault == "wrong-egress"
                    else "private-ranges-only",
                    "run.googleapis.com/network-interfaces": {
                        "broken-network": "{",
                        "missing-network": "[]",
                    }.get(fault, json.dumps([attached])),
                },
            },
            "spec": {"containers": containers},
            "status": {
                "conditions": [
                    {
                        "type": "Ready",
                        "status": "False" if fault == "not-ready" else "True",
                    },
                ]
            },
        }
        return json.dumps(result).encode()

    def cloudrun(method, token, body=None):
        assert token == "fixture-token"
        if method == "GET":
            return current.copy()
        assert method == "PATCH"
        calls.append(body)
        current.update(
            generation="8", observedGeneration="8", trafficStatuses=body["traffic"]
        )
        return {"name": "fixture-operation"}

    monkeypatch.setattr(cutover.subprocess, "check_output", read)
    monkeypatch.setattr(cutover, "_traffic_token", lambda: "fixture-token")
    monkeypatch.setattr(cutover, "_cloudrun", cloudrun)
    route = {"images": images, "from_revision": old, "to_revision": new}
    if fault != "unsigned-network":
        route["private_network"] = private_network
    if fault in ("none", "qualified-references"):
        cutover.front_route(route)
        assert not calls
        cutover.front_route(route, apply=True)
        assert calls == [
            {
                "name": cutover.FRONTEND_RESOURCE,
                "etag": "old-etag",
                "traffic": [
                    {
                        "type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION",
                        "revision": new,
                        "tag": "qualification",
                        "percent": 100,
                    },
                ],
            }
        ]
    else:
        with pytest.raises(RuntimeError):
            cutover.front_route(route, apply=True)
        assert not calls


@pytest.mark.parametrize(
    ("fault", "failure"),
    [
        ("lost-reply", None),
        ("conflict-409", "rejected a stale traffic observation"),
        ("conflict-412", "rejected a stale traffic observation"),
        ("traffic-drift", "need reconciliation"),
        ("lost-readbacks", "could not be verified"),
    ],
)
def test_frontend_promotion_never_repeats_an_uncertain_update(
    monkeypatch, fault, failure
):
    old, new = cutover.FRONTEND + "-one", cutover.FRONTEND + "-two"
    calls = []
    tags = {"qual": new, "previous": old}
    clock = iter(range(0, 1000, 35))
    monkeypatch.setattr(
        cutover,
        "time",
        SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda seconds: None),
    )

    def cloudrun(method, token, body=None):
        assert token == "fixture-token"
        calls.append((method, body))
        if method == "PATCH":
            assert body["etag"] == "observation-etag"
            assert body["traffic"] == [
                {
                    "type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION",
                    "revision": new,
                    "tag": "qual",
                    "percent": 100,
                },
                {
                    "type": "TRAFFIC_TARGET_ALLOCATION_TYPE_REVISION",
                    "revision": old,
                    "tag": "previous",
                    "percent": 0,
                },
            ]
            if fault.startswith("conflict-"):
                raise cutover.CloudRunResponseError(int(fault.split("-")[-1]))
            if fault == "lost-reply":
                raise TimeoutError("accepted, response lost")
            return {"name": "fixture-operation"}
        assert method == "GET"
        if fault == "lost-readbacks":
            raise TimeoutError("readback unavailable")
        return {
            "name": cutover.FRONTEND_RESOURCE,
            "ingress": "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER",
            "generation": "8",
            "observedGeneration": "8",
            "terminalCondition": {"state": "CONDITION_SUCCEEDED"},
            "reconciling": len(calls) == 2,
            "trafficStatuses": [
                {"revision": new, "tag": "qual", "percent": 100},
                {
                    "revision": old,
                    "tag": "previous",
                    "percent": 0 if fault != "traffic-drift" else 1,
                },
            ],
        }

    monkeypatch.setattr(cutover, "_cloudrun", cloudrun)
    if failure is None:
        cutover._promote_traffic("fixture-token", "observation-etag", 7, new, tags)
        assert [method for method, _ in calls] == ["PATCH", "GET", "GET"]
    else:
        with pytest.raises(RuntimeError, match=failure):
            cutover._promote_traffic("fixture-token", "observation-etag", 7, new, tags)
    assert [method for method, _ in calls].count("PATCH") == 1
    if fault.startswith("conflict-"):
        assert len(calls) == 1


def test_frontend_v2_write_requests_only_traffic_and_refuses_redirect(monkeypatch):
    response = Mock(status=302)
    context = Mock()
    context.__enter__ = Mock(return_value=response)
    context.__exit__ = Mock(return_value=False)
    conn = Mock()
    conn.getresponse.return_value = context
    https = Mock(return_value=conn)
    monkeypatch.setattr(cutover, "HTTPSConnection", https)
    with pytest.raises(cutover.CloudRunResponseError, match="HTTP 302"):
        cutover._cloudrun(
            "PATCH",
            "fixture-token",
            {
                "name": cutover.FRONTEND_RESOURCE,
                "etag": "observation-etag",
                "traffic": [],
            },
        )
    https.assert_called_once_with("run.googleapis.com", timeout=12)
    conn.request.assert_called_once()
    request = conn.request.call_args
    assert request.args == (
        "PATCH",
        f"/v2/{cutover.FRONTEND_RESOURCE}?updateMask=traffic",
    )
    assert request.kwargs["headers"]["Authorization"] == "Bearer fixture-token"
    assert not response.read.called
    conn.close.assert_called_once()


def test_restart_after_verified_order_only_finishes_teardown(isolated, monkeypatch):
    launch.record(isolated / "window.json", {"synthetic_window": True})
    settled = isolated / "callbacks/settled-readback.json"
    launch.record(
        settled,
        {
            "candidate": launch.CANDIDATE,
            "mode": "test",
            "captured_count": 1,
            "letters": 1,
            "original_objects": True,
        },
    )
    launch.record(
        launch.STATE / "private-before-cleanup.json",
        {
            "candidate": launch.CANDIDATE,
            "runner": launch.MANIFEST,
            "settled_sha256": launch.digest(settled),
            "window_sha256": launch.digest(isolated / "window.json"),
        },
    )

    def cleanup(name, **kwargs):
        assert name == "cleanup.py"
        launch.record(
            isolated / "cleanup.json",
            {
                k: True
                for k in (
                    "isolated_guest_directory_removed",
                    "created_source_generation_absent",
                    "backend_tag_absent",
                    "frontend_tag_absent",
                )
            },
        )

    monkeypatch.setattr(launch, "script", cleanup)
    send = Mock(side_effect=AssertionError("Cannot spend a second allowance"))
    for fn in ("arm", "run_private", "score_component"):
        monkeypatch.setattr(launch, fn, send)
    launch.run("run")
    pass_receipt = launch.read(launch.STATE / "private-pass.json")
    assert pass_receipt["test_captures"] == 1
    report = isolated / "cleanup.json"
    # The independent expiry run rewrites the latest observation after qualification.
    original = launch.read(report)
    report.write_text(json.dumps({**original, "observed_utc": "expiry follow-up"}))
    launch.run("run")
    sealed = launch.STATE / "private-cleanup.json"
    assert launch.read(sealed) == original
    assert pass_receipt["cleanup_sha256"] == launch.digest(sealed)
    sealed.write_text("{}")
    with pytest.raises(launch.Stop, match="Qualification receipt mismatch"):
        launch.run("run")
    send.assert_not_called()


@pytest.mark.parametrize(
    "edge",
    [
        "valid",
        "no-window",
        "upload-attempt",
        "used",
        "provider-step",
        "remote-object",
        "remote-error",
        "build",
        "expired",
        "later-failure",
    ],
)
def test_preupload_recovery_preserves_one_window(isolated, monkeypatch, edge):
    from types import SimpleNamespace

    cutoff = datetime.now(UTC) + timedelta(minutes=50)
    end = cutoff + timedelta(minutes=15)
    launch.record(isolated / "window.json", {"original": True})
    launch.record(
        launch.STATE / "private-first-failure.json",
        {
            "step": "build-site.py submit"
            if edge != "later-failure"
            else "vm-operation.py stage",
            "runner": launch.MANIFEST,
            "candidate": launch.CANDIDATE,
            "saved_evidence": {"window.json": launch.digest(isolated / "window.json")},
        },
    )
    launch.record(isolated / "cleanup.json", {"observed_utc": "original"})
    launch.record(isolated / "stripe-pair-check.json", {"new_payment_or_letter": False})
    launch.record(
        isolated / "expiry-arm.json",
        {
            "candidate": launch.CANDIDATE,
            "target": launch.TARGET,
            "scheduled_end_utc": end.isoformat(),
            "timer": "pb-"
            + launch.PRIVATE_SCOPE["allocation"].removeprefix("saugus-")
            + "-expiry.timer",
        },
    )
    steps = ["provider-preflight.py", "build-site.py submit"]
    if edge == "provider-step":
        steps.append("order-op.py replay")
    (launch.STATE / "private-steps.jsonl").write_text(
        "".join(json.dumps({"step": s}) + "\n" for s in steps)
    )
    if edge == "upload-attempt":
        (isolated / "uploading").touch()
    if edge == "used":
        (isolated / "preupload-continuation.json").touch()
    if edge == "no-window":
        (isolated / "window.json").unlink()
    if edge == "expired":
        cutoff -= timedelta(hours=2)
    helpers = {
        "read_window": lambda: (None, cutoff, end),
        "bucket": "bucket",
        "object_name": "object",
        "tag_filter": "tag",
    }
    monkeypatch.setattr(launch.runpy, "run_path", lambda *_: helpers)
    monkeypatch.setattr(
        launch, "execute", lambda *_a, **_kw: b"[{}]" if edge == "build" else b"[]"
    )
    monkeypatch.setattr(
        launch.subprocess,
        "run",
        lambda *_a, **_kw: SimpleNamespace(
            returncode=0 if edge == "remote-object" else 1,
            stderr="forbidden" if edge == "remote-error" else "not found: 404.",
        ),
    )
    monkeypatch.setattr(launch, "score_component", lambda: None)
    monkeypatch.setattr(launch, "preflight_target", lambda: None)
    arm = Mock(side_effect=AssertionError("Cannot reserve a second window"))
    monkeypatch.setattr(launch, "arm", arm)
    original = Mock(side_effect=launch.Stop("observed existing cutoff"))
    monkeypatch.setattr(launch, "run_private", original)
    monkeypatch.setattr(launch, "cleanup_window", lambda: None)
    with pytest.raises(launch.Stop):
        launch.run("resume-before-upload")
    arm.assert_not_called()
    if edge == "valid":
        original.assert_called_once_with(cutoff)
        assert (
            launch.read(isolated / "preupload-continuation.json")["not_after_utc"]
            == end.isoformat()
        )
        with pytest.raises(launch.Stop):
            launch.run("resume-before-upload")
        assert original.call_count == 1
    else:
        original.assert_not_called()


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("missing", None),
        ("allocation", "saugus-checkout2-86a0c4c"),
        ("candidate", "0" * 40),
        ("runner_manifest_sha256", "0" * 64),
        ("target", "standing-host"),
        ("incremental_max_cents", 183),
        ("maximum_minutes", 91),
        ("stripe_test_capture_limit", True),
        ("lob_test_letter_limit", 2),
        ("public_capacity", 1),
    ],
)
def test_new_private_window_needs_its_exact_owner_selection(
    isolated, monkeypatch, field, value
):
    selection = launch.STATE / "owner-selection.json"
    selection.unlink()
    if field != "missing":
        launch.record(selection, {**launch.PRIVATE_SCOPE, field: value})
    actions = Mock(side_effect=AssertionError("No external actions"))
    monkeypatch.setattr(launch, "authenticate", actions)
    monkeypatch.setattr(launch, "arm", actions)
    with pytest.raises(launch.Stop, match="fresh owner allocation"):
        launch.run("run")
    actions.assert_not_called()
    assert not (isolated / "window.json").exists()


@pytest.mark.parametrize("alteration", [None, {}, {"/terms": "a" * 64}, [1, 2, 3]])
def test_owner_evidence_must_bind_each_policy_document(tmp_path, alteration):
    now, packet = packet_fixture(tmp_path)
    path = tmp_path / "release-evidence/price_disclosures_retention.json"
    evidence = launch.read(path)
    evidence["public_documents"] = alteration
    path.write_text(json.dumps(evidence))
    packet["gates"]["price_disclosures_retention"] = cutover.sha(path)
    with pytest.raises(RuntimeError, match="Owner-approved public policy fingerprints"):
        cutover.decision(packet, launch.CANDIDATE, tmp_path, now)


@pytest.mark.parametrize("promotion", [False, True])
@pytest.mark.parametrize("mismatch", [None, "/terms", "/privacy", "/refund-policy"])
def test_published_copy_gates_live_admission(
    tmp_path, monkeypatch, promotion, mismatch
):
    from types import SimpleNamespace

    _, packet = packet_fixture(tmp_path)
    if promotion:
        packet["frontend_route"] = {"test": "recorded staged route"}
    launch.record(tmp_path / "r07.json", packet)
    events = []
    monkeypatch.setattr(launch, "authenticate", lambda: None)
    monkeypatch.setattr(launch, "stopped", lambda: None)
    monkeypatch.setattr(
        cutover, "public_health", lambda _, live=False: events.append(("health", live))
    )
    monkeypatch.setattr(
        cutover, "front_route", lambda _, apply=False: events.append(("promote", apply))
    )

    def run(args, **options):
        if args[0] == "gpg":
            return SimpleNamespace(
                returncode=0, stdout="[GNUPG:] VALIDSIG " + cutover.SIGNER + " test"
            )
        assert args[0] == "gcloud"
        events.append(("host", options["input"].startswith(b"apply = True")))

    def pages(origin):
        assert origin == disclosures.PUBLIC_ORIGIN
        events.append(("documents", True))
        return {
            path: ("2" if path == mismatch else "1") * 64
            for path in disclosures.DOCUMENTS
        }

    monkeypatch.setattr(cutover.subprocess, "run", run)
    monkeypatch.setattr(disclosures, "capture", pages)
    if mismatch:
        with pytest.raises(RuntimeError, match="Published policy differs") as failure:
            cutover.release(launch.CANDIDATE, tmp_path, True)
        assert mismatch in str(failure.value)
        assert ("host", True) not in events
        assert not (tmp_path / "cutover-observed.json").exists()
    else:
        cutover.release(launch.CANDIDATE, tmp_path, True)
        assert events.index(("documents", True)) < events.index(("host", True))
        assert launch.read(tmp_path / "cutover-observed.json")["mode"] == "live"
    if promotion:
        assert events.index(("promote", True)) < events.index(("documents", True))
