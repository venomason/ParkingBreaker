"""Transfer one sealed Saugus extraction. The remote worker saves its reply before transport."""

import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

REQUEST_SHA = "e89389aec78da3402fab5174db1f3d50dda31920e461c159d684aa5cb29fc08d"
RUNS = Path.home() / "Vault/Ops/runs"
ARCHIVE = RUNS / "pb-saugus-runner-9e58138-window-f3mnoaee/after-action"
OPERATIONS = RUNS / "pb-launch-next-20261203.Rn527Qjt"
RESERVATION = "component-call-20261203.reserved.json"
GUEST = Path("/data") / (".saugus-archived-" + REQUEST_SHA)
PRESET = "gemini-3.5-flash-lite"


def utc():
    return datetime.now(UTC).isoformat()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def publish(path, data, *, accept_existing=False):
    """Publish a complete, private file once. A concurrent reader sees old or complete."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        draft = Path(handle.name)
        try:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
            try:
                os.link(draft, path)
            except FileExistsError:
                if (
                    not accept_existing
                    or path.is_symlink()
                    or path.read_bytes() != data
                ):
                    raise
            directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            draft.unlink(missing_ok=True)


def checked_request(wire):
    if sha(wire) != REQUEST_SHA:
        raise ValueError("Wrong archived request")
    return json.loads(wire)


def validate_reply(raw):
    reply = json.loads(raw)
    if (
        reply.get("object") != "chat.completion"
        or not isinstance(reply.get("choices"), list)
        or len(reply["choices"]) != 1
        or not isinstance(reply["choices"][0].get("message", {}).get("content"), str)
    ):
        raise ValueError("Original completion is missing or incomplete")
    return reply


def guest_client():
    from parkingbreaker.llm_gemini import _SdkChatTransport
    from parkingbreaker.llm_models import GEMINI_BASE_URL

    if (
        GEMINI_BASE_URL != "https://generativelanguage.googleapis.com/v1beta/openai/"
        or os.getenv("PB_PROVIDER_MODE") != "test"
        or os.getenv("PB_ALLOW_LIVE", "").lower() in {"1", "true", "yes"}
        or os.getenv("PB_LLM_RESEARCH_PRESET") != PRESET
        or "/data"
        not in [
            line.split()[4]
            for line in Path("/proc/self/mountinfo").read_text().splitlines()
        ]
    ):
        raise RuntimeError(
            "Expected the standing test runtime and its mounted data volume"
        )
    key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
    if not key or not key.strip():
        raise RuntimeError("Missing research provider configuration")
    client = _SdkChatTransport(key)
    if client._client.max_retries != 0:
        raise RuntimeError("Provider retries are enabled")
    return client


def stage(directory, wire):
    checked_request(wire)
    directory.mkdir(mode=0o700, exist_ok=True)
    parent = os.open(directory.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(parent)
    finally:
        os.close(parent)
    if directory.is_symlink() or directory.stat().st_mode & 0o077:
        raise ValueError("Expected a private checkpoint directory")
    publish(directory / "request.json", wire, accept_existing=True)


def work(directory, create):
    wire = (directory / "request.json").read_bytes()
    request = checked_request(wire)
    publish(
        directory / "attempt.json",
        json.dumps({"started_utc": utc(), "request_sha256": REQUEST_SHA}).encode(),
    )
    # An uncertain failure after this point is terminal until the original is reconciled.
    raw = create(request).model_dump_json().encode()
    validate_reply(raw)
    result = {
        "request_sha256": REQUEST_SHA,
        "reply_sha256": sha(raw),
        "body": raw.decode(),
    }
    publish(directory / "result.json", json.dumps(result).encode())


def fetch(directory):
    result = directory / "result.json"
    if not result.is_file():
        return {
            "state": "waiting" if (directory / "attempt.json").is_file() else "absent"
        }
    return json.loads(result.read_bytes())


def guest(action):
    if action == "fetch":
        print(json.dumps(fetch(GUEST)))
        return
    client = guest_client()
    if action == "stage":
        stage(GUEST, sys.stdin.buffer.read())
    elif action == "work":
        work(GUEST, client.create)
    else:
        raise ValueError("Unknown guest command")


def ssh(action, data=None):
    # Docker starts the worker detached. Closing the terminal cannot close its output stream.
    flag = "-d" if action == "work" else "-i"
    cmd = shlex.join(
        [
            "sudo",
            "-n",
            "docker",
            "exec",
            flag,
            "pb-api",
            "python",
            "-c",
            Path(__file__).read_text(),
            "guest",
            action,
        ]
    )
    result = subprocess.run(
        [
            "gcloud",
            "compute",
            "ssh",
            "pb-qual-backend-01",
            "--project=neuraldraft-parkingbreaker",
            "--zone=us-west1-a",
            "--tunnel-through-iap",
            "--quiet",
            "--ssh-flag=-oBatchMode=yes",
            "--command=" + cmd,
        ],
        check=False,
        input=data or b"",
        capture_output=True,
        timeout=65,
    )
    if result.returncode:
        raise RuntimeError(f"Private {action} returned {result.returncode}")
    return result.stdout


def import_checkpoint(result):
    raw = result["body"].encode()
    if result["request_sha256"] != REQUEST_SHA or result["reply_sha256"] != sha(raw):
        raise ValueError("Original request or reply digest did not match")
    validate_reply(raw)
    # No chronological guess about when the original request succeeded is needed for replay.
    receipt = {
        "request_sha256": REQUEST_SHA,
        "reply_sha256": sha(raw),
        "state": "reply_saved",
        "source": "mounted-private-guest-checkpoint",
    }
    publish(ARCHIVE / "component-reply.private.json", raw, accept_existing=True)
    publish(
        OPERATIONS / "component-durable-call.json",
        json.dumps(receipt).encode(),
        accept_existing=True,
    )


def local(mode):
    wire = (ARCHIVE / "component-request.private.json").read_bytes()
    checked_request(wire)
    if (RUNS.parent / "STOP").exists():
        raise RuntimeError("Operations stop is active")
    reserved = ARCHIVE / RESERVATION
    if mode == "run":
        if reserved.exists() or (ARCHIVE / "component-reply.private.json").exists():
            raise RuntimeError("The original call is already allocated")
        ssh("stage", wire)
        if (RUNS.parent / "STOP").exists():
            raise RuntimeError("Operations stop is active")
        publish(
            reserved,
            json.dumps(
                {
                    "utc": utc(),
                    "request_sha256": REQUEST_SHA,
                    "cap_cents": 6,
                    "requests_allowed": 1,
                }
            ).encode(),
        )
        ssh("work")
    elif mode != "recover":
        raise ValueError("Unknown operator command")
    if json.loads(reserved.read_bytes())["request_sha256"] != REQUEST_SHA:
        raise ValueError("Reservation does not match the archive")
    until = time.monotonic() + (60 if mode == "run" else 0)
    while True:
        original = json.loads(ssh("fetch"))
        if "body" in original:
            import_checkpoint(original)
            return
        if time.monotonic() >= until:
            raise RuntimeError(
                "No saved guest reply. Preserve the original reservation."
            )
        time.sleep(3)


if __name__ == "__main__":
    if sys.argv[1:2] == ["guest"] and len(sys.argv) == 3:
        guest(sys.argv[2])
    elif len(sys.argv) == 2:
        local(sys.argv[1])
    else:
        raise SystemExit("Specify run or recover")
