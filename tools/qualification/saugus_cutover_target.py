"""Host half of an R07 single-order cutover. Invoked on stdin with the apply flag."""

import hashlib
import json
import os
import re
import socket
import sqlite3
import stat
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

CLOSE_PROGRAM = Path("/usr/local/libexec/parkingbreaker/close_paid_admission.py")
CLOSE_SCOPE = Path("/etc/parkingbreaker/paid-close.json")


def check(ok, reason):
    if not ok:
        raise SystemExit(reason)


def root_file(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as source:
        item = os.fstat(source.fileno())
        check(
            stat.S_ISREG(item.st_mode)
            and item.st_uid == 0
            and not (item.st_mode & 0o022),
            "The operational input must be a root-owned regular file without shared write access.",
        )
        return source.read(), stat.S_IMODE(item.st_mode)


def controlled(path, expected):
    data, mode = root_file(path)
    check(not mode & 0o077, "The operational input must have private permissions.")
    check(
        hashlib.sha256(data).hexdigest() == expected, "Staged production input changed."
    )
    return data


def command(*args):
    return (
        subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=20)
        .decode()
        .strip()
    )


def verify_standing_timers():
    for name in ("parkingbreaker-backup", "parkingbreaker-route-monitor"):
        timer = name + ".timer"
        service = name + ".service"
        observed = command(
            "systemctl",
            "show",
            timer,
            "-p",
            "UnitFileState",
            "-p",
            "ActiveState",
            "-p",
            "LastTriggerUSec",
            "-p",
            "Triggers",
            "-p",
            "NeedDaemonReload",
        )
        state = dict(line.split("=", 1) for line in observed.splitlines())
        check(
            state.get("UnitFileState") == "enabled"
            and state.get("ActiveState") == "active"
            and state.get("Triggers") == service
            and state.get("NeedDaemonReload") == "no"
            and state.get("LastTriggerUSec") not in (None, "", "n/a"),
            f"The qualified {timer} must be enabled, active and have triggered {service}.",
        )
        # systemctl renders this timer timestamp as a duration. Read the raw D-Bus
        # microseconds so the comparison uses the same clock as the service exit.
        unit_path = (
            "/org/freedesktop/systemd1/unit/" + name.replace("-", "_2d") + "_2etimer"
        )
        trigger = json.loads(
            command(
                "busctl",
                "--json=short",
                "get-property",
                "org.freedesktop.systemd1",
                unit_path,
                "org.freedesktop.systemd1.Timer",
                "LastTriggerUSecMonotonic",
            )
        )["data"]
        observed = command(
            "systemctl",
            "show",
            service,
            "-p",
            "LoadState",
            "-p",
            "ActiveState",
            "-p",
            "NeedDaemonReload",
            "-p",
            "Result",
            "-p",
            "ExecMainCode",
            "-p",
            "ExecMainStatus",
            "-p",
            "ExecMainStartTimestampMonotonic",
            "-p",
            "ExecMainExitTimestampMonotonic",
        )
        outcome = dict(line.split("=", 1) for line in observed.splitlines())
        started = outcome.get("ExecMainStartTimestampMonotonic", "")
        finished = outcome.get("ExecMainExitTimestampMonotonic", "")
        check(
            outcome.get("LoadState") == "loaded"
            and outcome.get("ActiveState") == "inactive"
            and outcome.get("NeedDaemonReload") == "no"
            and outcome.get("Result") == "success"
            and outcome.get("ExecMainCode") == "1"  # CLD_EXITED
            and outcome.get("ExecMainStatus") == "0"
            and started.isdecimal()
            and finished.isdecimal()
            and 0 < int(started) <= int(finished)
            and type(trigger) is int
            and 0 < trigger <= int(finished),
            f"{service} must complete successfully at or after the latest {timer} trigger. Inspect the unit journal before retrying.",
        )


def verify_registry(container, path, expected):
    actual = command(
        "docker",
        "exec",
        container,
        "python",
        "-c",
        "import hashlib,os,sys; from pathlib import Path; "
        "print(hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest() "
        "if os.getenv('PB_DOTGOV_SNAPSHOT') == sys.argv[1] else '')",
        path,
    )
    check(
        actual == expected,
        "The running service has a different official registry snapshot.",
    )


def verify_fresh_off_host_backup(container):
    # Use the running release's existing verification and source-snapshot cutoff.
    probe = """\
import sys
from datetime import datetime, timedelta
from pathlib import Path
from parkingbreaker.health import OFF_HOST_STALE_AFTER
from parkingbreaker.health_service import _last_off_host_replica

backups = Path(sys.argv[1])
now = datetime.fromisoformat(sys.argv[2])
if backups.is_dir() and not backups.is_symlink():
    snapshot = _last_off_host_replica(backups, now)
    if snapshot is not None and timedelta(0) <= now - snapshot <= OFF_HOST_STALE_AFTER:
        print('verified')
"""
    observed = command(
        "docker",
        "exec",
        container,
        "python",
        "-c",
        probe,
        "/data/recovery",
        datetime.now(UTC).isoformat(),
    )
    check(
        observed == "verified",
        "The order authority needs a fresh verified off-host backup. Check the recovery receipt and backup job.",
    )


def verify_close(closing, scope):
    unit = closing["service"]
    check(
        re.fullmatch(r"parkingbreaker-[a-z0-9-]+\.service", unit),
        "Unrecognized close service.",
    )
    definition = subprocess.check_output(["systemctl", "cat", unit], timeout=15)
    check(
        hashlib.sha256(definition).hexdigest() == closing["service_sha256"],
        "The qualified closing service changed.",
    )
    commands = [
        line.strip()
        for line in definition.splitlines()
        if line.lstrip().startswith(b"ExecStart=")
    ]
    check(
        commands
        == [f"ExecStart=/usr/bin/python3 {CLOSE_PROGRAM} {CLOSE_SCOPE}".encode()]
        and command("systemctl", "show", unit, "-p", "NeedDaemonReload", "--value")
        == "no",
        "The loaded closing service does not match the qualified program.",
    )
    program, _ = root_file(CLOSE_PROGRAM)
    check(
        hashlib.sha256(program).hexdigest() == closing["program_sha256"],
        "The qualified admission closing program changed.",
    )
    content, mode = root_file(CLOSE_SCOPE)
    check(
        mode == 0o600 and json.loads(content) == scope,
        "The closing scope does not match the approved activation.",
    )


def request_close(closing, scope):
    verify_close(closing, scope)
    subprocess.run(
        ["systemctl", "start", "--no-block", closing["service"]], check=True, timeout=15
    )


def main(apply_release, close_release=False):
    (
        host,
        revision,
        descriptor,
        env_digest,
        intake_hash,
        offer_hash,
        price,
        expiry,
        activation,
    ) = sys.argv[1:]
    check(
        os.geteuid() == 0
        and socket.gethostname().split(".")[0] == host
        and re.fullmatch("[0-9a-f]{40}", revision)
        and re.fullmatch("[0-9a-f]{64}", activation),
        "Wrong target.",
    )
    expires = datetime.fromisoformat(expiry)
    descriptor_data = json.loads(
        controlled(
            Path("/etc/parkingbreaker") / ("launch-" + revision + ".json"), descriptor
        )
    )
    closing = descriptor_data["scheduled_close"]
    plan = descriptor_data["environment"]
    directory = Path(plan["PB_DATA_PATH"]).resolve(strict=True)
    scope = {
        "host": host,
        "candidate": revision,
        "intake_sha256": intake_hash,
        "activation_sha256": activation,
        "data_path": str(directory),
    }
    if close_release:
        # Closure must still work after expiry or failure of the public route.
        request_close(closing, scope)
        return
    registry_digest = descriptor_data.get("official_registry_sha256")
    check(
        isinstance(registry_digest, str)
        and re.fullmatch(r"[0-9a-f]{64}", registry_digest),
        "The staged descriptor must pin the qualified official registry snapshot.",
    )
    verify_standing_timers()
    # Read all facts again on the target immediately before applying the reviewed transition.
    # This existing timer must have been proven to close new intake without dropping active orders.
    timer, unit = closing["timer"], closing["service"]
    check(
        re.fullmatch(r"parkingbreaker-[a-z0-9-]+\.timer", timer)
        and re.fullmatch(r"parkingbreaker-[a-z0-9-]+\.service", unit),
        "Unrecognized close timer.",
    )
    check(
        command("systemctl", "is-active", timer) == "active"
        and command("systemctl", "show", timer, "-p", "Triggers", "--value") == unit
        and command("systemctl", "show", timer, "-p", "NeedDaemonReload", "--value")
        == "no",
        "The qualified closing timer is not armed.",
    )
    definition = subprocess.check_output(["systemctl", "cat", timer], timeout=15)
    check(
        hashlib.sha256(definition).hexdigest() == closing["timer_sha256"],
        "Scheduled closing timer changed.",
    )
    verify_close(closing, scope)
    next_tick = command(
        "systemctl", "show", timer, "-p", "NextElapseUSecRealtime", "--value"
    )
    closes_at = int(command("date", "-d", next_tick, "+%s"))
    check(
        datetime.now(UTC).timestamp() < closes_at <= expires.timestamp(),
        "Close timer is outside the activation window.",
    )
    required = {
        "PB_RELEASE",
        "PB_OLD_RELEASE",
        "PB_OLD_PROJECT",
        "PB_ENV_FILE",
        "PB_DATA_PATH",
        "PB_TLS_PATH",
        "PB_DOMAIN",
        "PB_DISK_NAME",
        "PB_VM_ID",
        "PB_DISK_MOUNT",
        "PB_DISK_DEVICE",
        "PB_DEPLOY_TOPOLOGY",
        "PB_BUILD_COMMIT",
        "PB_PROVIDER_MODE",
    }
    extra = {
        "PB_OLD_DEPLOY_TOPOLOGY",
        "PB_PUBLIC_ORIGIN",
        "PB_PRIVATE_VM_IP",
        "PB_PRIVATE_API_HOST",
        "PB_PRIVATE_TLS_PATH",
        "PB_FRONTEND_SUBNET_CIDR",
    }
    check(
        required <= set(plan) <= required | extra
        and all(isinstance(v, str) and v for v in plan.values()),
        "Incomplete or unsupported deployment settings.",
    )
    check(
        plan["PB_DOMAIN"] == "parkingbreaker.com"
        and plan["PB_BUILD_COMMIT"] == revision
        and plan["PB_PROVIDER_MODE"] == "live",
        "Release, origin or mode mismatch.",
    )
    check(
        plan["PB_DEPLOY_TOPOLOGY"] in {"single-vm", "cloudrun-private-vm"},
        "Unknown topology.",
    )
    root = Path(plan["PB_RELEASE"]).resolve(strict=True)
    check(
        command("git", "-C", str(root), "rev-parse", "HEAD") == revision
        and not command(
            "git", "-C", str(root), "status", "--porcelain", "--untracked-files=no"
        ),
        "The target must stage the exact signed release tree.",
    )
    if plan["PB_DEPLOY_TOPOLOGY"] == "cloudrun-private-vm":
        locked = root / "deploy/private-images.json"
        check(
            not locked.is_symlink()
            and hashlib.sha256(locked.read_bytes()).hexdigest()
            == descriptor_data["image_lock_sha256"],
            "Backend image lock differs from the qualified release.",
        )
    current = descriptor_data["serving_api_container"]
    check(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,100}", current),
        "Unrecognized standing API.",
    )
    mount = command(
        "docker",
        "inspect",
        "-f",
        '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}',
        current,
    )
    check(
        Path(mount).resolve(strict=True)
        == Path(plan["PB_DATA_PATH"]).resolve(strict=True),
        "Standing order authority differs.",
    )
    subprocess.run(
        [
            "docker",
            "exec",
            current,
            "python",
            "-c",
            "import os,sys;sys.exit(0 if os.getenv('PB_PAID_COHORT_CAP')=='0' else 1)",
        ],
        check=True,
        timeout=12,
    )
    check(
        command(
            "docker",
            "inspect",
            "-f",
            '{{index .Config.Labels "com.docker.compose.service"}}',
            current,
        )
        == "api",
        "Standing container is not the customer API.",
    )
    check(
        command(
            "docker",
            "inspect",
            "-f",
            '{{index .Config.Labels "com.docker.compose.project"}}',
            current,
        )
        == plan["PB_OLD_PROJECT"],
        "Standing API belongs to a different Compose project.",
    )
    data = controlled(Path(plan["PB_ENV_FILE"]), env_digest)
    # Accept only unambiguous, plain staged values for consequential runtime settings.
    keys = {
        "PB_PROVIDER_MODE",
        "PB_ALLOW_LIVE",
        "PB_PAID_COHORT_CAP",
        "PB_PAID_INTAKE_ID",
        "PB_SERVICE_PHASE",
        "PB_BUILD_COMMIT",
        "PB_DOTGOV_SNAPSHOT",
    }
    settings = {}
    for raw in data.decode().splitlines():
        key, _, value = raw.partition("=")
        if key in keys:
            check(key not in settings, "Duplicate admission setting.")
            settings[key] = value
    check(
        settings.get("PB_PROVIDER_MODE") == "live"
        and settings.get("PB_ALLOW_LIVE") == "1"
        and settings.get("PB_PAID_COHORT_CAP") == "1"
        and settings.get("PB_SERVICE_PHASE") == "paid",
        "The provisioned environment does not enforce one live paid slot.",
    )
    if plan["PB_DEPLOY_TOPOLOGY"] == "single-vm":
        check(
            settings.get("PB_BUILD_COMMIT") == revision,
            "Single-VM runtime must report the approved revision.",
        )
    selected = settings.get("PB_PAID_INTAKE_ID", "")
    check(
        selected and hashlib.sha256(selected.encode()).hexdigest() == intake_hash,
        "Wrong selected order.",
    )
    registry_path = settings.get("PB_DOTGOV_SNAPSHOT", "")
    check(
        registry_path.startswith("/"), "The staged registry must use an explicit path."
    )
    verify_registry(current, registry_path, registry_digest)
    check(
        not (directory / "RESTORE_QUARANTINE.json").exists(),
        "Original authority requires reconciliation.",
    )
    verify_fresh_off_host_backup(current)
    with sqlite3.connect(
        (directory / "parkingbreaker.sqlite").as_uri() + "?mode=ro", uri=True
    ) as db:
        row = db.execute(
            "SELECT prehold_json FROM pb_intake_records WHERE intake_id=?", (selected,)
        ).fetchone()
        check(
            row and hashlib.sha256(row[0].encode()).hexdigest() == offer_hash,
            "Selected offer changed.",
        )
        check(
            db.execute(
                "SELECT count(*) FROM pb_intake_authorization_attempts WHERE intake_id=?",
                (selected,),
            ).fetchone()
            == (0,),
            "The selected order has a prior authorization attempt and needs reconciliation.",
        )
        override = db.execute(
            "SELECT phase FROM pb_runtime_service_phase ORDER BY revision DESC LIMIT 1"
        ).fetchone()
        check(
            override in (None, ("paid",)),
            "The durable phase requires reconciliation before paid activation.",
        )
        slots = db.execute(
            "SELECT (SELECT count(*) FROM pb_cases WHERE amount_cents > 0) + (SELECT count(DISTINCT a.intake_id) FROM pb_intake_authorization_attempts a JOIN pb_intake_records r ON r.intake_id=a.intake_id WHERE r.case_token IS NULL)"
        ).fetchone()
        check(
            slots == (0,), "The single approved paid place has already been consumed."
        )
        offer = json.loads(row[0])
        check(
            offer["kind"] == "offer"
            and offer["issuer"]["issuer_id"] == "MA:saugus-ma.gov"
            and offer["issuer"]["stage"] == "Initial appeal"
            and [(t["tier"], t["amount_cents"]) for t in offer["tiers"]]
            == [("CERTIFIED", int(price))],
            "The selected order has no matching Saugus offer.",
        )
    check(datetime.now(UTC) < expires, "Activation window expired.")
    env = {
        **plan,
        "PATH": "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/snap/bin",
        "HOME": "/root",
    }
    program = ["bash", str(root / "deploy/lifecycle.sh"), "deploy"]
    subprocess.run([*program, "--dry-run"], cwd=root, env=env, check=True)
    if apply_release:
        # The prequalified release's existing lifecycle owns the host lock and health readback.
        # The expiry job must close an already-started stack. Bound the whole lifecycle
        # process group so a delayed Compose child cannot later reopen the cohort.
        check(
            closes_at - datetime.now(UTC).timestamp() > 570,
            "Insufficient time to finish or fence deployment before the close timer.",
        )
        try:
            subprocess.run(
                ["/usr/bin/timeout", "--kill-after=5s", "550s", *program, "--apply"],
                cwd=root,
                env=env,
                check=True,
                timeout=560,
            )

            # Verify effective settings in both running processes without returning the selected ID.
            probe = (
                "import hashlib,os,sys; e=os.environ; "
                "sys.exit(0 if (e.get('PB_BUILD_COMMIT'),e.get('PB_PROVIDER_MODE'),e.get('PB_ALLOW_LIVE'),e.get('PB_SERVICE_PHASE'),e.get('PB_PAID_COHORT_CAP'),hashlib.sha256(e.get('PB_PAID_INTAKE_ID','').encode()).hexdigest()) == "
                + repr((revision, "live", "1", "paid", "1", intake_hash))
                + " else 1)"
            )
            for role in ("api", "worker"):
                running = command(
                    "docker",
                    "ps",
                    "--filter",
                    "label=com.docker.compose.project=parkingbreaker",
                    "--filter",
                    "label=com.docker.compose.service=" + role,
                    "--format",
                    "{{.ID}}",
                )
                check(
                    re.fullmatch("[0-9a-f]{12,64}", running),
                    "Expected exactly one running " + role,
                )
                subprocess.run(
                    ["docker", "exec", running, "python", "-c", probe],
                    check=True,
                    timeout=15,
                )
                verify_registry(running, registry_path, registry_digest)
                if role == "api":
                    verify_fresh_off_host_backup(running)
            verify_standing_timers()
            verify_close(closing, scope)
        except (OSError, subprocess.SubprocessError, SystemExit, ValueError, KeyError):
            # A candidate may have begun serving. Request the already qualified
            # admission close and preserve the error for checkout reconciliation.
            try:
                request_close(closing, scope)
            except (
                OSError,
                subprocess.SubprocessError,
                SystemExit,
                ValueError,
                KeyError,
            ):
                print(
                    "Automatic admission close could not be queued. Verify the live cap now.",
                    file=sys.stderr,
                )
            else:
                print(
                    "Requested the qualified admission close. Verify the live cap now.",
                    file=sys.stderr,
                )
            raise


if __name__ == "__main__":
    main(globals().get("apply", False), globals().get("close", False))
