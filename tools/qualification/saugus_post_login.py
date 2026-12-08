"""Perform the single authorized private Saugus qualification and report the release decision."""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import runpy
import shlex
import signal
import stat
import subprocess
import sys
import time
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from pathlib import Path

BASE = Path.home() / "Vault/Ops"
RUNS = BASE / "runs"
HISTORY = RUNS / "pb-launch-next-20261203.Rn527Qjt"
STATE = RUNS / "pb-f50129c.a7410687" / "f50129c-execution"
RUNNER = STATE / "qualified-runner"
ARCHIVE = HISTORY / "component-replacement-02/after-action"
ALLOCATION = "saugus-extraction-02"
SCORER = ARCHIVE / "component-replay.py"
CANDIDATE = "f50129c7647237180075c07a91af25f6c75a058a"
MANIFEST = "9d7098e8f8c154ff2c444cde7b8693e2eb0c6ef8ea92f824f28abbba3e86e852"
PINNED = {
    RUNNER / "preflight-evidence.sha256": MANIFEST,
    ARCHIVE
    / "component-reply.private.json": "8525bb29fe380b4383031fb92a4fa0b0ee814edd6680e4e17d93f31e0f88b985",
    SCORER: "ad070efa0130db109aea8d389b9b049d86afd68ea625bd7f66a58b86af8c1936",
    ARCHIVE
    / "component-request.private.json": "e89389aec78da3402fab5174db1f3d50dda31920e461c159d684aa5cb29fc08d",
}
PROJECT = "neuraldraft-parkingbreaker"
TARGET = "pb-qual-backend-01"
APPLICATION = Path("/var/tmp/pb-export-f50129c")
PYTHON = str(
    Path.home() / "Desktop/ParkingBreaker-Codebase/backend/.venv/bin/python"
)
BUILD_PYTHON = "/usr/bin/python3"  # Build submission uses the host's PyYAML package.
PRIVATE = ["--project=" + PROJECT, "--region=us-west1", "--quiet"]


# The consumed December 3 window is historical. A new allocation is a separate
# owner decision. Pin its scope and the primary receipts for the previous run.
PRIVATE_SCOPE = {
    "allocation": "saugus-launch-f50129c-unattended",
    "candidate": CANDIDATE,
    "runner_manifest_sha256": MANIFEST,
    "target": TARGET,
    "incremental_max_cents": 182,
    "maximum_minutes": 90,
    "stripe_test_capture_limit": 1,
    "lob_test_letter_limit": 1,
    "public_capacity": 0,
}
PINNED.update(
    {
        HISTORY
        / "release-86a0c4c/qualified-runner/window.json": "a129480be05ebe60e96fabd7a38269b13553bb6378383b422768312566b4e22f",
        HISTORY
        / "device-stops-gut3ca8l/hosted-finish/cleanup-initial.json": "4fe9d8cc35d895b64582cb9f4278b35f9e082ab9f063e4a0739ab0f16d62ba62",
        HISTORY
        / "checkout4-execution/qualified-runner/window.json": "ab16a10ece02bf3b8844218f38454290d35a963b5f2deca36e84d4bb5b4f998f",
        # The independent expiry run refreshed the original mutable report.
        # These copies match its service journal and the original durable case readback.
        HISTORY
        / "checkout4-execution/expiry-receipt/cleanup.json": "ec9c3f9ab61cdeeb8816518d8b09e6f444d1f409f0a5331f261204d1996f1822",
        HISTORY
        / "checkout4-execution/expiry-receipt/teardown-evidence.json": "2a677ecb7a3b028b90a62a781d857c837f0fb7de2167fded77d44c307561f9df",
        HISTORY
        / "checkout4-execution/qualified-runner/durable-final.json": "1eb019d5244cd0c82af4f10d170af1ead27b09a3a622049f5892fbabc220ded5",
    }
)


class Stop(RuntimeError):
    pass


def require(ok, reason):
    if not ok:
        raise Stop(reason)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def record(path, value):
    record_bytes(path, (json.dumps(value, indent=2) + "\n").encode())


def record_bytes(path, payload):
    # Never replace a reservation or a qualification result, even after a crash.
    # Link only after fsync so readers cannot observe a half-written decision.
    import tempfile

    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        draft = Path(temp.name)
        try:
            temp.write(payload)
            temp.flush()
            os.fsync(temp.fileno())
            os.link(draft, path)
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            draft.unlink(missing_ok=True)


def stopped():
    require(not (BASE / "STOP").exists(), "Operations stop is active.")


def execute(args, *, timeout=130, cwd=RUNNER, output=False):
    result = subprocess.run(
        args,
        check=False,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        env={
            **os.environ,
            "CLOUDSDK_CORE_DISABLE_PROMPTS": "1",
            "PB_HEADLESS_HANDOFF": "1",
            "PYTHONOPTIMIZE": "",
        },
    )
    if result.returncode:
        # Retain provider and browser diagnostics only inside the restricted Ops directory.
        with (STATE / "command-errors.private.log").open("ab") as log:
            log.write(
                f"\n{datetime.now(UTC).isoformat()} {Path(args[0]).name} {result.returncode}\n".encode()
            )
            log.write(
                b"Captured output suppressed to protect provider and browser data.\n"
            )
        raise Stop(
            f"{Path(args[1]).name if len(args) > 1 else Path(args[0]).name} failed (exit {result.returncode}). See the private command log."
        )
    return result.stdout if output else None


def script(name, *arguments, timeout=130, output=False):
    interpreter = BUILD_PYTHON if name == "build-site.py" else PYTHON
    return execute(
        [interpreter, str(RUNNER / name), *arguments], timeout=timeout, output=output
    )


def verify_local():
    require(
        sys.flags.optimize == 0,
        "Python assertions must be enabled for the sealed runner.",
    )
    stopped()
    if (
        subprocess.run(
            ["git", "verify-commit", CANDIDATE],
            cwd=APPLICATION,
            capture_output=True,
            check=False,
        ).returncode
        != 0
    ):
        execute(["git", "cat-file", "-e", CANDIDATE + "^{commit}"], cwd=APPLICATION)
    require(
        execute(["git", "rev-parse", "HEAD"], cwd=APPLICATION, output=True)
        .decode()
        .strip()
        == CANDIDATE,
        "The application checkout has moved.",
    )
    require(
        not execute(
            ["git", "status", "--porcelain", "--untracked-files=no"],
            cwd=APPLICATION,
            output=True,
        ),
        "The pinned application checkout has tracked edits.",
    )
    for path, expected in PINNED.items():
        require(
            path.is_file() and not path.is_symlink() and digest(path) == expected,
            f"Pin mismatch for {path.name}.",
        )
    execute(["sha256sum", "--strict", "--quiet", "-c", "preflight-evidence.sha256"])
    proof = read(RUNNER / "source-proof.json")
    require(
        proof["signed_commit"] == CANDIDATE
        and proof["archive_sha256"] == digest(RUNNER / "source.tar.gz"),
        "Wrong archive.",
    )
    for path in (
        BASE / "credentials/pb-qual-1126-recovery.key",
        BASE / "credentials/parkingbreaker-stripe-test-publishable.env",
        BASE / "credentials/parkingbreaker-lob-test.env",
        Path.home() / "Desktop/ParkingBreaker-Codebase/backend/.env.qualification",
    ):
        require(
            path.is_file()
            and not path.is_symlink()
            and path.stat().st_mode & 0o077 == 0,
            f"Missing or exposed private prerequisite {path.name}.",
        )
    require(
        (
            RUNS / "pb-paid-qual-20261126-bqlmuirp/313b963/offhost/recovery-cert.pem"
        ).is_file(),
        "Missing restore certificate.",
    )
    require(
        os.access(RUNS / "pb-launch-20261127-14GEmC/joined/cloudflared", os.X_OK),
        "Missing callback relay.",
    )
    # Import the actual submission program without executing its main entry point.
    execute([BUILD_PYTHON, "-c", "import runpy; runpy.run_path('build-site.py')"])
    for mode, passes in (("positive-control", True), ("self-test", False)):
        control = json.loads(execute([PYTHON, str(SCORER), mode], output=True))
        require(
            control["request_sha256"]
            == PINNED[ARCHIVE / "component-request.private.json"]
            and control["both_controls_passed"] is passes,
            "Archived request or scorer controls changed.",
        )
    replay = json.loads(
        script("replay_saugus_filing_inspector.py", str(HISTORY), output=True)
    )
    require(
        replay["original_refused_hosted_period"] is True
        and replay["corrected_passed_both_period_encodings_and_both_controls"] is True,
        "The sealed independent inspector failed its saved-response replay.",
    )
    if not (RUNNER / "window.json").exists():
        script("filing-pair-session.py", "--prepare-fixtures")
    if not (RUNNER / "filing-pair-started").exists():
        script("filing-pair-session.py", "--offline")


def authenticate():
    result = subprocess.run(
        ["gcloud", "auth", "print-access-token", "--quiet", "--project=" + PROJECT],
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=25,
    )
    require(
        result.returncode == 0,
        "Google Cloud sign-in is still required on this workstation.",
    )


def score_component():
    reply = ARCHIVE / "component-reply.private.json"
    reservation = ARCHIVE / "component-reservation.json"
    durable = ARCHIVE / "component-durable-call.json"
    require(
        reply.is_file() and reservation.is_file() and durable.is_file(),
        "The saved replacement reply and its original receipts are required for offline scoring.",
    )
    committed = read(durable)
    require(
        read(reservation)["request_sha256"]
        == PINNED[ARCHIVE / "component-request.private.json"]
        and read(reservation).get("allocation")
        == committed.get("allocation")
        == ALLOCATION
        and committed.get("state") == "reply_saved"
        and committed.get("reply_sha256") == digest(reply) == PINNED[reply],
        "Saved reply does not match the original request and transport receipt.",
    )
    scored = json.loads(execute([PYTHON, str(SCORER), "score"], output=True))
    require(
        scored["mode"] == "score"
        and scored["request_sha256"] == read(reservation)["request_sha256"],
        "Expected a real saved response to the sealed request.",
    )
    receipt = RUNNER / "archived-filing-score.json"
    if receipt.exists():
        require(read(receipt) == scored, "Previous extraction score differs.")
    else:
        record(receipt, scored)
    require(
        all(
            scored[k] is True
            for k in (
                "registered_owner_passed",
                "nonowner_specific_permission_refusal",
                "guarded_deadline_period_governs",
                "both_controls_passed",
            )
        ),
        "The archived real reply failed a filing control. Its score is saved. Checkout remains closed.",
    )


def remaining(cutoff):
    stopped()
    seconds = (cutoff - datetime.now(UTC)).total_seconds()
    require(seconds > 1, "Private new-work window expired.")
    return seconds


def wait_for(check, cutoff, children=()):
    while True:
        remaining(cutoff)
        value = check()
        if value:
            return value
        for child in children:
            require(
                child.poll() is None,
                "A monitored rehearsal process ended before the expected evidence arrived.",
            )
        time.sleep(min(2, remaining(cutoff)))


def event(name):
    path = RUNNER / "browser.json"
    try:
        snapshot = path.read_bytes()
    except FileNotFoundError:
        return None
    # The browser reserves an empty file, then publishes complete snapshots by rename.
    if not snapshot:
        return None
    return next((e for e in json.loads(snapshot)["events"] if e["event"] == name), None)


_REFUSED_RESEARCH_LOOKUP = """
import hashlib, os, sqlite3, sys
candidate, case_hash, record_hash = sys.argv[1:]
if (os.environ['PB_BUILD_COMMIT'], os.environ['PB_PROVIDER_MODE'], os.environ['PB_ALLOW_LIVE']) != (candidate, 'test', '0'):
    raise SystemExit(2)
with sqlite3.connect('file:/data/parkingbreaker.sqlite?mode=ro', uri=True) as db:
    db.create_function('case_hash', 1, lambda value: hashlib.sha256(value.encode()).hexdigest())
    row = db.execute('SELECT research_json FROM pb_intake_research WHERE case_hash(intake_id)=?', (case_hash,)).fetchone()
    if row is None or hashlib.sha256(row[0].encode()).hexdigest() != record_hash:
        raise SystemExit(3)
    sys.stdout.buffer.write(row[0].encode())
"""


def retain_refused_owner_research(cutoff):
    """Keep the original single-owner S2 record privately before the guest is removed."""
    decision = event("filing-decision")
    if (
        not decision
        or decision["decision"].get("reason_key") != "filing_evidence_unverified"
    ):
        return
    window = read(RUNNER / "window.json")
    browser = read(RUNNER / "browser.json")
    fixture = read(RUNNER / "owner-fixture/manifest.json")
    snapshot = read(RUNNER / "durable-final.json")
    case_hash = decision["case_id_sha256"]
    require(
        window["candidate"] == browser["revision"] == snapshot["candidate"] == CANDIDATE
        and window["target"] == TARGET
        and window["approval"] == PRIVATE_SCOPE["allocation"]
        and window["owner_selection_sha256"] == digest(STATE / "owner-selection.json")
        and window["runner_manifest_sha256"] == MANIFEST
        and window["public_capacity"] == 0
        and window["private_origin"] == browser["origin"]
        and browser["scenario"] == "registered-owner"
        and fixture["fictional"] is True
        and browser["photo_sha256"] == fixture["photo_sha256"]
        and all(
            digest(RUNNER / "owner-fixture" / f"{side}.png")
            == fixture["photo_sha256"][side]
            for side in ("front", "back")
        )
        and (snapshot["mode"], snapshot["allow_live"], snapshot["integrity"])
        == ("test", "0", "ok")
        and snapshot["admission"] == {"cap": 0, "selected_case_sha256": None}
        and decision.get("state") == "STOPPED_NO_CHARGE"
        and decision["decision"].get("kind") == "stop"
        and decision["decision"].get("no_charge") is True
        and decision["decision"].get("hard_stop") == "S2"
        and re.fullmatch(r"[0-9a-f]{64}", case_hash)
        and [row["case_hash"] for row in snapshot["outcomes"]] == [case_hash]
        and [row["case_sha256"] for row in snapshot["filing_research"]] == [case_hash],
        "Refused filing does not match the sole fictional owner in this test window.",
    )
    (research,) = snapshot["research"]
    record_hash = research["sha256"]
    require(re.fullmatch(r"[0-9a-f]{64}", record_hash), "Invalid research fingerprint.")
    destination = STATE / f"filing-{case_hash}-{record_hash}.private.json"
    if destination.exists():
        mode = destination.lstat().st_mode
        require(
            stat.S_ISREG(mode)
            and stat.S_IMODE(mode) == 0o600
            and digest(destination) == record_hash,
            "Previous private filing evidence does not match.",
        )
        return
    prerequisites = read(RUNNER / "target-prerequisites.json")
    (container,) = [
        key
        for key in prerequisites["namespace"]
        if re.fullmatch(r"pbsg[0-9a-f]+-api", key)
    ]
    require(
        prerequisites["target"] == TARGET
        and prerequisites["candidate"] == CANDIDATE
        and prerequisites["prerequisites_passed"] is True,
        "Unexpected research snapshot target.",
    )
    command = shlex.join(
        [
            "sudo",
            "-n",
            "docker",
            "exec",
            "-i",
            container,
            "python",
            "-I",
            "-",
            CANDIDATE,
            case_hash,
            record_hash,
        ]
    )
    reply = subprocess.run(
        [
            "gcloud",
            "compute",
            "ssh",
            TARGET,
            "--project=" + PROJECT,
            "--zone=us-west1-a",
            "--tunnel-through-iap",
            "--quiet",
            "--ssh-flag=-oBatchMode=yes",
            "--command=" + command,
        ],
        input=_REFUSED_RESEARCH_LOOKUP.encode(),
        capture_output=True,
        check=False,
        timeout=min(40, remaining(cutoff)),
    )
    require(
        reply.returncode == 0
        and hashlib.sha256(reply.stdout).hexdigest() == record_hash,
        "Original refused research evidence was unavailable or changed.",
    )
    record_bytes(destination, reply.stdout)


def child(stack, filename, *args):
    log = stack.enter_context(
        (STATE / (Path(filename).stem + ".private.log")).open("ab")
    )
    proc = subprocess.Popen(
        [PYTHON, str(RUNNER / filename), *args],
        cwd=RUNNER,
        stdin=subprocess.DEVNULL,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env={
            **os.environ,
            "PB_HEADLESS_HANDOFF": "1",
            "PYTHONOPTIMIZE": "",
            "CLOUDSDK_CORE_DISABLE_PROMPTS": "1",
        },
    )

    def close():
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait(10)

    stack.callback(close)
    return proc


def preflight_target():
    # A readback is current only for this invocation. Preserve superseded observations.
    target = RUNNER / "target-prerequisites.json"
    if target.exists():
        target.rename(STATE / f"previous-target-{time.time_ns()}.json")
    script("read-target-prerequisites.py")
    obs = read(target)
    require(
        obs["candidate"] == CANDIDATE
        and obs["target"] == TARGET
        and obs["prerequisites_passed"] is True,
        "The test host or its isolated namespace failed preflight.",
    )
    for region in ("global", "us-west1"):
        builds = json.loads(
            execute(
                [
                    "gcloud",
                    "builds",
                    "list",
                    "--project=" + PROJECT,
                    "--region=" + region,
                    "--filter=tags:pb-checkout5-"
                    + CANDIDATE[:7]
                    + " AND status=(QUEUED OR WORKING OR PENDING)",
                    "--limit=1",
                    "--format=json(id,status)",
                ],
                output=True,
            )
        )
        require(
            builds == [],
            "A build for this private rehearsal is already active. The private window has not been opened.",
        )


def require_allocation():
    path = STATE / "owner-selection.json"
    require(
        path.is_file()
        and not path.is_symlink()
        and json.dumps(read(path), sort_keys=True)
        == json.dumps(PRIVATE_SCOPE, sort_keys=True),
        "A fresh owner allocation for this private rehearsal and its exact limits is required.",
    )


def arm():
    now = datetime.now(UTC)
    cutoff = now + timedelta(minutes=74)
    window = {
        "candidate": CANDIDATE,
        "runner_manifest_sha256": MANIFEST,
        "target": TARGET,
        "private_origin": "https://pb-qual-" + CANDIDATE[:7] + ".parkingbreaker.test",
        "public_capacity": 0,
        "approval": PRIVATE_SCOPE["allocation"],
        "owner_selection_sha256": digest(STATE / "owner-selection.json"),
        "incremental_max_cents": 182,
        "stripe_test_capture_limit": 1,
        "lob_test_letter_limit": 1,
        "started_utc": now.isoformat(),
        "new_work_until_utc": cutoff.isoformat(),
        "not_after_utc": (now + timedelta(minutes=90)).isoformat(),
    }
    # Reserve this exact allocation before creating resources. A second invocation never re-arms it.
    record(RUNNER / "window.json", window)
    script("arm-expiry.py", "--arm")
    record(
        RUNNER / "budget-preflight.json",
        {
            "uncommitted_budget_confirmed": True,
            "basis": "Single new owner allocation; no other run of this approval found",
            "ceiling_cents": 182,
            "actual_billed_cents": None,
            "window_sha256": digest(RUNNER / "window.json"),
        },
    )
    return cutoff


def inspect_render():
    """Independent optical read of the three rendered pages of this fictional ticket only."""
    script("packet-inspect.py")
    root = RUNNER / "packet-render"
    proof = read(root / "machine-check.json")
    original = read(RUNNER / "owner-fixture/manifest.json")
    require(
        original["fictional"] is True,
        "Only synthetic tickets may pass automated packet review.",
    )
    checks = [
        (
            "Jordan Sample",
            "meter display showed time remaining",
            "Parking Hearings Officer",
            "298 Central Street",
            "01906",
        ),
        (
            "Town of Saugus",
            "Parking Ticket",
            "Example Street",
            "Expired meter",
            "Initial appeal",
        ),
        (
            "Fictional private test",
            "does not print a notice date or an absolute deadline",
            "plate during customer confirmation",
        ),
    ]

    def tokens(text):
        return re.findall(r"[a-z0-9]+", text.casefold())

    for i, fragments in enumerate(checks, 1):
        text = execute(
            ["tesseract", str(root / f"page-{i}.png"), "stdout", "--psm", "6"],
            output=True,
        ).decode()
        words = " ".join(tokens(text))
        require(
            all(" ".join(tokens(fragment)) in words for fragment in fragments),
            f"Rendered page {i} failed optical inspection. Retain this exact packet.",
        )
    require(
        proof["letter_pages"] == 3
        and proof["us_letter"] is True
        and len(proof["exact_photo_pixel_hashes"]) == 2,
        "Exact packet dimensions or original photos differ.",
    )
    record(
        RUNNER / "inspected-packet.json",
        {
            **proof,
            "inspection": "machine check of frozen bytes, exact original pixels, optical read of all three rendered pages",
        },
    )


def checkpoint(name):
    # All labels come from the fixed runner. Raw provider/browser values never enter this log.
    with (STATE / "private-steps.jsonl").open("a") as stream:
        stream.write(
            json.dumps({"utc": datetime.now(UTC).isoformat(), "step": name}) + "\n"
        )
        stream.flush()


def capture_failed_stage(cutoff):
    """Keep the original failure and preserve only closed diagnostic fields before teardown."""
    import sys

    stage_dir = str(Path(__file__).resolve().parent)
    if stage_dir not in sys.path:
        sys.path.insert(0, stage_dir)
    import saugus_stage_health as health

    receipt = STATE / "private-stage-health.json"
    try:
        seconds = min(40, remaining(cutoff))
        prerequisites = read(RUNNER / "target-prerequisites.json")
        window = read(RUNNER / "window.json")
        require(
            prerequisites["candidate"] == window["candidate"] == CANDIDATE
            and prerequisites["target"] == window["target"] == TARGET
            and prerequisites["prerequisites_passed"] is True
            and window["runner_manifest_sha256"] == MANIFEST
            and window["approval"] == PRIVATE_SCOPE["allocation"],
            "Stage diagnostic target mismatch.",
        )
        gates = [
            key[:-5]
            for key in prerequisites["namespace"]
            if re.fullmatch(r"pbsg[0-9a-f]+-gate", key)
        ]
        require(len(gates) == 1, "Unexpected staging namespace.")
        port = read(RUNNER / "base-provenance.json")["private_port"]
        require(type(port) is int and 1024 <= port <= 65535, "Invalid private port.")
        command = shlex.join(
            [
                "sudo",
                "-n",
                "python3",
                "-I",
                "-",
                CANDIDATE,
                window["approval"].removeprefix("saugus-"),
                gates[0],
                str(port),
            ]
        )
        reply = subprocess.run(
            [
                "gcloud",
                "compute",
                "ssh",
                TARGET,
                "--project=" + PROJECT,
                "--zone=us-west1-a",
                "--tunnel-through-iap",
                "--quiet",
                "--ssh-flag=-oBatchMode=yes",
                "--command=" + command,
            ],
            check=False,
            input=Path(health.__file__).read_bytes(),
            capture_output=True,
            timeout=seconds,
        )
        require(reply.returncode == 0, "Stage diagnostic unavailable.")
        routes = health.checked_report(json.loads(reply.stdout))
        record(
            receipt,
            {
                "utc": datetime.now(UTC).isoformat(),
                "candidate": CANDIDATE,
                "window_sha256": digest(RUNNER / "window.json"),
                "routes": routes,
            },
        )
    except (
        RuntimeError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        subprocess.SubprocessError,
    ):
        print(
            "Private stage diagnostic unavailable. Continuing the original failure cleanup."
        )


def run_private(cutoff):
    def step(name, *args, timeout=130):
        checkpoint(" ".join((name, *args)))
        script(name, *args, timeout=min(timeout, remaining(cutoff)))

    step("provider-preflight.py")
    sealed = read(RUNNER / "build-status.json") if (RUNNER / "build-status.json").is_file() else {}
    if sealed.get("pre_sealed") and sealed.get("status") == "SUCCESS":
        checkpoint("pre-sealed cloud images")
        digests = read(RUNNER / "digests.json")

        def digest_sha(ref: str) -> str:
            marker = "@sha256:"
            require(marker in ref, "Digest reference must include @sha256:.")
            return ref.rsplit(marker, 1)[-1]

        backend = digest_sha(digests["backend"])
        frontend = digest_sha(digests["frontend"])
        for key, got in (("backend_digest", backend), ("frontend_digest", frontend)):
            expected = sealed.get(key)
            if expected:
                require(
                    digest_sha(str(expected)) == got,
                    "Pre-sealed digests do not match build-status.json.",
                )
        canonical_backend = sealed.get("canonical_backend_digest")
        if canonical_backend:
            require(
                digest_sha(str(canonical_backend)) == backend
                or sealed.get("allow_qual_backend_override"),
                "Pre-sealed backend must match the canonical f50129c seal unless override is set.",
            )
    else:
        step("build-site.py", "submit", timeout=180)
        build = read(RUNNER / "submission.json")["id"]

        def built():
            status = (
                execute(
                    [
                        "gcloud",
                        "builds",
                        "describe",
                        build,
                        *PRIVATE,
                        "--format=value(status)",
                    ],
                    output=True,
                    timeout=min(35, remaining(cutoff)),
                )
                .decode()
                .strip()
            )
            require(
                status in {"SUCCESS", "QUEUED", "WORKING", "PENDING"},
                f"Qualification build ended with {status}.",
            )
            return status == "SUCCESS"

        wait_for(built, cutoff)
        step("build-site.py", "record")
    try:
        step("vm-operation.py", "stage", timeout=250)
    except (Stop, subprocess.TimeoutExpired):
        if (RUNNER / "vm-starting").is_file():
            capture_failed_stage(cutoff)
        raise
    for op in ("runtime", "cert"):
        step("vm-operation.py", op)
    runtime = read(RUNNER / "runtime.json")
    require(
        (
            runtime["PB_BUILD_COMMIT"],
            runtime["PB_PROVIDER_MODE"],
            runtime["PB_ALLOW_LIVE"],
        )
        == (CANDIDATE, "test", "0"),
        "Private host failed build or provider-mode check.",
    )
    step("registry/mounted-preflight.py")
    with ExitStack() as stack:
        tunnel = child(stack, "vm-operation.py", "tunnel")
        helpers = runpy.run_path(str(RUNNER / "filing-pair-session.py"))
        helpers["verify_tunnel_ready"](cutoff, after_restart=True)
        step("read-durable.py", "empty")
        checkpoint("verify both filing decisions and exact packet preview")
        pair = child(stack, "filing-pair-session.py", "--run")
        try:
            wait_for(lambda: event("frozen-preview"), cutoff, (pair, tunnel))
            checkpoint("inspect all three printed pages")
            inspect_render()
            wait_for(lambda: event("approved-packet"), cutoff, (pair, tunnel))
            wait_for(lambda: event("checkout-handoff"), cutoff, (pair, tunnel))
            step("order-op.py", "anchors")
            relay = child(stack, "callbacks/transport.py")
            try:
                wait_for(
                    lambda: (RUNNER / "callbacks/ready.json").exists(),
                    cutoff,
                    (relay, tunnel),
                )
                step("order-op.py", "crash", timeout=145)
                step("vm-operation.py", "restart")
                step("order-op.py", "snapshot")
                step("read-durable.py", "interrupted")
                step("callbacks/readback.py", "interrupted")
                step("recovery/check.py", timeout=450)
                step("order-op.py", "replay")
                # Wait for the original provider object to render before executing capture fallback.
                wait_for(lambda: rendered_letter(cutoff), cutoff, (relay, tunnel))
                step("order-op.py", "fallback")
                step("callbacks/readback.py", "settled")
                for provider in ("lob", "stripe"):
                    wait_for(
                        lambda provider=provider: (
                            RUNNER / f"callbacks/{provider}-event.private.json"
                        ).exists(),
                        cutoff,
                        (relay,),
                    )
                    step("callbacks/hosted-ingest.py", provider)
            finally:
                (RUNNER / "callbacks/finish").touch()
                require(
                    relay.wait(timeout=170) == 0,
                    "Callback teardown needs reconciliation.",
                )
            step("read-durable.py", "final")
            step("vm-operation.py", "rollback")
            settled = read(RUNNER / "callbacks/settled-readback.json")
            require(
                (
                    settled["candidate"],
                    settled["mode"],
                    settled["captured_count"],
                    settled["letters"],
                    settled["original_objects"],
                )
                == (CANDIDATE, "test", 1, 1, True),
                "Original provider objects did not settle exactly once.",
            )
            require(
                read(RUNNER / "callbacks/endpoint-teardown.json")[
                    "sandbox_subscriptions_absent"
                ]
                == {"stripe": True, "lob": True},
                "Test callback removal is unverified.",
            )
        finally:
            if (
                event("sandbox-authorization")
                and not (RUNNER / "worker-create-started").exists()
                and not (RUNNER / "release-readback.json").exists()
            ):
                script("order-op.py", "release")
            if (RUNNER / "vm-starting").exists() and not (
                RUNNER / "durable-final.json"
            ).exists():
                script("read-durable.py", "final")
            if (RUNNER / "durable-final.json").is_file():
                try:
                    retain_refused_owner_research(cutoff)
                except (
                    RuntimeError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    subprocess.SubprocessError,
                ):
                    print(
                        "Private filing snapshot unavailable. Continuing original teardown."
                    )
    return settled


def rendered_letter(cutoff):
    # The sealed guest verifies the original id, production evidence and send date again at decision time.
    program = """import json
from providers import api
from parkingbreaker.lob_client import _has_render_failure, _is_rendered_letter
letter=json.load(open('../provider-return.json'))['letter']
anchor=json.load(open('../order-anchors.private.json'))['submission']
code, item=api('lob','GET','letters/'+letter)
assert code==200 and item['id']==letter and item.get('mode','test')=='test'
assert not _has_render_failure(item), 'Original test letter failed to render'
print(json.dumps(bool(_is_rendered_letter(item,letter,anchor) and item.get('send_date'))))
"""
    return json.loads(
        execute(
            [PYTHON, "-c", program],
            cwd=RUNNER / "callbacks",
            output=True,
            timeout=min(30, remaining(cutoff)),
        )
    )


def cleanup_window():
    # Canceling a still-running build may require a subsequent readback of its disappearance.
    for attempt in range(3):
        try:
            script("cleanup.py", timeout=310)
            receipt = RUNNER / "cleanup.json"
            if receipt.is_file() and read(receipt).get(
                "retained_authority_for_reconciliation"
            ):
                print(
                    "Private service stopped. Its restricted checkout authority needs original-provider reconciliation."
                )
            return
        except (Stop, subprocess.TimeoutExpired):
            if attempt == 2:
                raise
            time.sleep(3)


def finish_qualification():
    precleanup = read(STATE / "private-before-cleanup.json")
    settled = read(RUNNER / "callbacks/settled-readback.json")
    receipt = STATE / "private-cleanup.json"
    require(not receipt.is_symlink(), "Invalid private cleanup receipt.")
    recorded = receipt.is_file()
    cleanup = read(receipt if recorded else RUNNER / "cleanup.json")
    require(
        precleanup
        == {
            "candidate": CANDIDATE,
            "runner": MANIFEST,
            "settled_sha256": digest(RUNNER / "callbacks/settled-readback.json"),
            "window_sha256": digest(RUNNER / "window.json"),
        }
        and (
            settled["candidate"],
            settled["mode"],
            settled["captured_count"],
            settled["letters"],
            settled["original_objects"],
        )
        == (CANDIDATE, "test", 1, 1, True),
        "The original operation did not produce matching qualification evidence.",
    )
    require(
        all(
            cleanup.get(key) is True
            for key in (
                "isolated_guest_directory_removed",
                "created_source_generation_absent",
                "backend_tag_absent",
                "frontend_tag_absent",
            )
        ),
        "Teardown could not be verified.",
    )
    # Expiry can independently repeat cleanup and refresh the runner's report.
    # Publish the verified observation once before binding it to the pass record.
    if not recorded:
        record(receipt, cleanup)
    record(
        STATE / "private-pass.json",
        {
            "candidate": CANDIDATE,
            "runner": MANIFEST,
            "settled_sha256": precleanup["settled_sha256"],
            "cleanup_sha256": digest(receipt),
            "test_captures": 1,
            "test_letters": 1,
        },
    )


def resumed_build_cutoff():
    """Resume the same funded window only after a proven pre-upload failure."""
    window = RUNNER / "window.json"
    failure = read(STATE / "private-first-failure.json")
    cleanup = read(RUNNER / "cleanup.json")
    first_steps = [
        json.loads(line)["step"]
        for line in (STATE / "private-steps.jsonl").read_text().splitlines()
    ]
    require(
        failure.get("step") == "build-site.py submit"
        and failure.get("candidate") == CANDIDATE
        and failure.get("runner") == MANIFEST
        and failure.get("saved_evidence") == {"window.json": digest(window)}
        and first_steps == ["provider-preflight.py", "build-site.py submit"]
        and set(cleanup) == {"observed_utc"}
        and not any(
            (RUNNER / name).exists()
            for name in (
                "uploading",
                "uploaded.json",
                "submitting",
                "submission.json",
                "vm-starting",
                "runtime.json",
                "filing-pair-started",
                "snapshot.json",
                "preupload-continuation.json",
            )
        ),
        "The original operation has possible external effects or was already resumed.",
    )
    helpers = runpy.run_path(str(RUNNER / "arm-expiry.py"))
    _, cutoff, end = helpers["read_window"]()
    remaining(cutoff)
    timer = read(RUNNER / "expiry-arm.json")
    require(
        timer["candidate"] == CANDIDATE
        and timer["target"] == TARGET
        and datetime.fromisoformat(timer["scheduled_end_utc"]) == end
        and timer["timer"] == "pb-checkout5-" + CANDIDATE[:7] + "-expiry.timer",
        "The original expiry timer must still protect this window.",
    )
    execute(["systemctl", "--user", "is-active", "--quiet", timer["timer"]])
    config = runpy.run_path(str(RUNNER / "build-site.py"))
    history = json.loads(
        execute(
            [
                "gcloud",
                "builds",
                "list",
                *PRIVATE,
                "--filter=tags:" + config["tag_filter"],
                "--format=json(id,status)",
            ],
            output=True,
        )
    )
    uri = "gs://" + config["bucket"] + "/" + config["object_name"]
    remote = subprocess.run(
        [
            "gcloud",
            "storage",
            "objects",
            "describe",
            uri,
            "--project=" + PROJECT,
            "--quiet",
            "--format=value(generation)",
        ],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=25,
    )
    require(
        history == []
        and remote.returncode == 1
        and "not found: 404" in remote.stderr.lower(),
        "The original build and source object must both be absent.",
    )
    remaining(cutoff)
    record(
        RUNNER / "preupload-continuation.json",
        {
            "candidate": CANDIDATE,
            "runner": MANIFEST,
            "window_sha256": digest(window),
            "first_failure_sha256": digest(STATE / "private-first-failure.json"),
            "initial_cleanup": cleanup,
            "provider_preflight": read(RUNNER / "stripe-pair-check.json"),
            "source_absent": True,
            "build_absent": True,
            "new_work_until_utc": cutoff.isoformat(),
            "not_after_utc": end.isoformat(),
        },
    )
    return cutoff


def run(mode):
    verify_local()
    if mode == "offline":
        score_component()
        print(
            "Verified signed source, runner, archived real filing pair and scorer controls offline."
        )
        return
    with (STATE / "post-login.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        selected = STATE / "qualified-runner"
        require(
            selected.is_dir() and selected.samefile(RUNNER),
            "The installed rehearsal still selects a different release.",
        )
        previous_runners = (
            STATE / "release-569c4f0/qualified-runner",
            STATE / "qualified-runner-95eafc5",
            STATE / "release-8aadfc2/qualified-runner",
            RUNS / "pb-instructions-20261203.HeJ1eMmm/qualified-runner",
        )
        require(
            all(not (folder / "window.json").exists() for folder in previous_runners),
            "An earlier runner used this rehearsal window. Reconcile its allocation.",
        )
        require_allocation()
        resume = mode == "resume-before-upload"
        if resume:
            require(
                (RUNNER / "window.json").is_file()
                and not (STATE / "private-before-cleanup.json").exists()
                and not (STATE / "private-pass.json").exists(),
                "Pre-upload recovery requires the original unfinished window.",
            )
        if not (STATE / "private-pass.json").exists():
            if (RUNNER / "window.json").exists() and not resume:
                if not (STATE / "private-before-cleanup.json").is_file():
                    raise Stop(
                        "This window already started. Reconcile its receipts; a second rehearsal is forbidden."
                    )
                # A prior process finished the provider checks and stopped before publishing cleanup.
                authenticate()
                cleanup_window()
                finish_qualification()
            else:
                authenticate()
                score_component()
                preflight_target()
                stopped()
                cutoff = resumed_build_cutoff() if resume else None
                try:
                    if cutoff is None:
                        cutoff = arm()
                    run_private(cutoff)
                    record(
                        STATE / "private-before-cleanup.json",
                        {
                            "candidate": CANDIDATE,
                            "runner": MANIFEST,
                            "settled_sha256": digest(
                                RUNNER / "callbacks/settled-readback.json"
                            ),
                            "window_sha256": digest(RUNNER / "window.json"),
                        },
                    )
                except (
                    RuntimeError,
                    OSError,
                    ValueError,
                    subprocess.SubprocessError,
                    KeyError,
                ) as error:
                    failure_file = STATE / (
                        "private-continuation-failure.json"
                        if resume
                        else "private-first-failure.json"
                    )
                    if (RUNNER / "window.json").is_file() and not failure_file.exists():
                        steps = STATE / "private-steps.jsonl"
                        last = (
                            json.loads(steps.read_text().splitlines()[-1])
                            if steps.exists() and steps.stat().st_size
                            else {"step": "arm expiry"}
                        )
                        record(
                            failure_file,
                            {
                                "candidate": CANDIDATE,
                                "runner": MANIFEST,
                                "error_type": type(error).__name__,
                                "step": last["step"],
                                "utc": datetime.now(UTC).isoformat(),
                                "saved_evidence": {
                                    name: digest(RUNNER / name)
                                    for name in (
                                        "window.json",
                                        "browser.json",
                                        "negative.json",
                                        "filing-pair.json",
                                        "runtime.json",
                                        "snapshot.json",
                                        "callbacks/interrupted-readback.json",
                                    )
                                    if (RUNNER / name).is_file()
                                },
                            },
                        )
                    raise
                finally:
                    if (RUNNER / "window.json").exists():
                        cleanup_window()
                finish_qualification()
        qualification = read(STATE / "private-pass.json")
        cleanup_receipt = STATE / "private-cleanup.json"
        require(
            qualification.get("candidate") == CANDIDATE
            and qualification.get("runner") == MANIFEST
            and qualification.get("settled_sha256")
            == digest(RUNNER / "callbacks/settled-readback.json")
            and cleanup_receipt.is_file()
            and not cleanup_receipt.is_symlink()
            and qualification.get("cleanup_sha256") == digest(cleanup_receipt),
            "Qualification receipt mismatch.",
        )
        from saugus_cutover import release

        release(CANDIDATE, STATE, mode == "cutover")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "mode",
        nargs="?",
        choices=["run", "offline", "cutover", "resume-before-upload"],
        default="run",
    )
    os.umask(0o077)
    try:
        run(parser.parse_args().mode)
    except (RuntimeError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(str(exc)) from None
