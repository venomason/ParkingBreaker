"""Close new paid admission on the bound launch target without restarting it."""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import stat
import subprocess
from pathlib import Path
from typing import TypedDict, cast

DATABASE = "/data/parkingbreaker.sqlite"
PAUSED = "controlled_free_beta"
SHA256 = re.compile(r"[a-f0-9]{64}")
PROBE = """
import hashlib, os, sys
e = os.environ
cap = e.get("PB_PAID_COHORT_CAP")
assert e.get("PB_BUILD_COMMIT") == sys.argv[1]
assert e.get("PB_PROVIDER_MODE") == "live" and e.get("PB_ALLOW_LIVE") == "1"
assert e.get("PB_DATA_DIR") == "/data"
assert cap in {"0", "1"}
assert hashlib.sha256(e["PB_PAID_INTAKE_ID"].encode()).hexdigest() == sys.argv[2]
"""


class Scope(TypedDict):
    host: str
    candidate: str
    intake_sha256: str
    activation_sha256: str
    data_path: str


def _scope(path: Path) -> Scope:
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        metadata = os.fstat(source.fileno())
        if (
            not stat.S_ISREG(metadata.st_mode)
            or metadata.st_uid != 0
            or stat.S_IMODE(metadata.st_mode) != 0o600
            or metadata.st_size > 8192
        ):
            raise ValueError("use the protected root-owned closure scope")
        raw = json.load(source)
    if (
        not isinstance(raw, dict)
        or set(raw) != set(Scope.__annotations__)
        or any(not isinstance(value, str) for value in raw.values())
        or re.fullmatch(r"[a-f0-9]{40}", raw["candidate"]) is None
        or SHA256.fullmatch(raw["intake_sha256"]) is None
        or SHA256.fullmatch(raw["activation_sha256"]) is None
        or re.fullmatch(r"[a-z][a-z0-9-]{0,62}", raw["host"]) is None
        or not Path(raw["data_path"]).is_absolute()
    ):
        raise ValueError("invalid closure scope")
    return cast(Scope, raw)


def _docker(*args: str) -> bytes:
    # Restrict the target to the local engine. Keep child errors out of the journal.
    result = subprocess.run(
        ["/usr/bin/docker", "--host", "unix:///var/run/docker.sock", *args],
        env={"PATH": "/usr/bin:/bin", "HOME": "/root"},
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=True,
        timeout=20,
    )
    return result.stdout


def _phase(container: str, *args: str) -> dict[str, object]:
    output = _docker(
        "exec",
        container,
        "python",
        "-m",
        "parkingbreaker.service_phase_cli",
        "--database",
        DATABASE,
        *args,
    )
    result = json.loads(output)
    if (
        not isinstance(result, dict)
        or result.get("ok") is not True
        or result.get("database") != DATABASE
    ):
        raise ValueError("closing command did not return the bound database")
    return result


def close(scope: Scope) -> int:
    if socket.gethostname().split(".")[0] != scope["host"]:
        raise ValueError("closure scope does not name this host")
    container = (
        _docker(
            "ps",
            "--filter",
            "label=com.docker.compose.project=parkingbreaker",
            "--filter",
            "label=com.docker.compose.service=api",
            "--format",
            "{{.ID}}",
        )
        .decode()
        .strip()
    )
    if re.fullmatch(r"[a-f0-9]{12,64}", container) is None:
        raise ValueError("expected one running standing API")
    mounts = json.loads(_docker("inspect", "--format", "{{json .Mounts}}", container))
    data = [mount for mount in mounts if mount.get("Destination") == "/data"]
    if len(data) != 1 or (
        data[0].get("Type"),
        data[0].get("Source"),
        data[0].get("RW"),
    ) != ("bind", scope["data_path"], True):
        raise ValueError("standing API has a different data mount")

    _docker(
        "exec",
        container,
        "python",
        "-I",
        "-c",
        PROBE,
        scope["candidate"],
        scope["intake_sha256"],
    )
    prior = _phase(container, "status")
    revision = prior["revision"]
    phase = prior["stored_override"]
    if phase == PAUSED and type(revision) is int and revision > 0:
        return revision
    if phase is None and revision is None:
        revision = 0
    elif phase != "paid" or type(revision) is not int or revision < 1:
        raise ValueError("cannot verify prior service phase")
    try:
        _phase(
            container,
            "set",
            "--phase",
            PAUSED,
            "--expected-revision",
            str(revision),
            "--command-id",
            f"r07-close-{scope['activation_sha256']}",
            "--actor",
            "R07 closing service",
            "--reason",
            "Close the funded paid admission window",
        )
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, ValueError):
        # A timed-out write or another authorized close may already have committed.
        # Read the current phase before reporting failure or requesting a retry.
        pass
    after = _phase(container, "status")
    current = after.get("revision")
    if (
        after.get("stored_override") != PAUSED
        or type(current) is not int
        or current <= revision
    ):
        raise ValueError("durable paid admission closure could not be verified")
    return current


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scope", type=Path)
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.exit(1, "The standing closure service requires root.\n")
    try:
        revision = close(_scope(args.scope))
    except (
        OSError,
        subprocess.SubprocessError,
        ValueError,
        KeyError,
        TypeError,
    ) as error:
        parser.exit(1, f"Paid admission close unverified ({type(error).__name__}).\n")
    print(json.dumps({"stored_override": PAUSED, "revision": revision}))


if __name__ == "__main__":
    main()
