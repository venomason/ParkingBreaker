"""Run the production host decision against real SQLite and simulated host services."""

import hashlib
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import saugus_cutover_target as host
import saugus_post_login as launch


def closing_inputs(tmp_path, monkeypatch, hostname, fault):
    program = b"synthetic qualified close program"
    scope = {
        "host": hostname,
        "candidate": launch.CANDIDATE,
        "intake_sha256": hashlib.sha256(b"fictional").hexdigest(),
        "activation_sha256": "d" * 64,
        "data_path": str(tmp_path),
    }
    mutations = {
        "wrong-scope-host": ("host", "different-host"),
        "wrong-scope-candidate": ("candidate", "0" * 40),
        "wrong-scope-intake": ("intake_sha256", "0" * 64),
        "wrong-scope-activation": ("activation_sha256", "0" * 64),
        "wrong-scope-directory": ("data_path", str(tmp_path.parent)),
    }
    if fault in mutations:
        name, value = mutations[fault]
        scope[name] = value

    def read_file(path):
        if path == host.CLOSE_PROGRAM:
            return (
                b"changed program" if fault == "changed-program" else program
            ), 0o644
        assert path == host.CLOSE_SCOPE
        return json.dumps(
            scope
        ).encode(), 0o640 if fault == "loose-scope-mode" else 0o600

    monkeypatch.setattr(host, "root_file", read_file)
    script = "/usr/local/libexec/parkingbreaker/close_paid_admission.py"
    config = "/etc/parkingbreaker/paid-close.json"
    if fault == "wrong-unit-command":
        config = "/etc/parkingbreaker/unrelated.json"
    return f"ExecStart=/usr/bin/python3 {script} {config}\n".encode(), hashlib.sha256(
        program
    ).hexdigest()


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "already-consumed",
        "prior-attempt",
        "wrong-price",
        "extra-tier",
        "free-override",
        "quarantined",
        "wrong-volume",
        "late-close",
        "close-during-deploy",
        "unarmed-backup",
        "unfired-route-monitor",
        "backup-service-failed",
        "backup-never-completed",
        "backup-missing-trigger",
        "route-running",
        "route-older-than-trigger",
        "route-finishes-at-trigger",
        "route-stale-unit",
        "backup-service-failed-after-deploy",
        "off-host-backup-missing",
        "off-host-backup-lost-after-deploy",
        "wrong-scope-intake",
        "wrong-scope-directory",
        "changed-program",
        "stale-timer",
        "wrong-compose-project",
        "registry-unpinned",
        "registry-drift",
        "registry-drift-after-deploy",
        "deploy-failure",
    ],
)
def test_host_applies_only_the_qualified_offer(tmp_path, monkeypatch, fault):
    revision = launch.CANDIDATE
    future = datetime.now(UTC) + timedelta(hours=1)
    sha = lambda data: hashlib.sha256(data).hexdigest()
    service = "parkingbreaker"
    db_path = tmp_path / "parkingbreaker.sqlite"
    tiers = [
        {"tier": "CERTIFIED", "amount_cents": 1999 if fault == "wrong-price" else 2499}
    ]
    if fault == "extra-tier":
        tiers.append({"tier": "STANDARD", "amount_cents": 999})
    offer = json.dumps(
        {
            "kind": "offer",
            "issuer": {"issuer_id": "MA:saugus-ma.gov", "stage": "Initial appeal"},
            "tiers": tiers,
        }
    )
    with sqlite3.connect(db_path) as db:
        db.executescript(
            "CREATE TABLE pb_intake_records(intake_id,prehold_json,case_token); CREATE TABLE pb_intake_authorization_attempts(intake_id); CREATE TABLE pb_cases(amount_cents); CREATE TABLE pb_runtime_service_phase(revision,phase);"
        )
        db.execute("INSERT INTO pb_intake_records VALUES('fictional',?,NULL)", (offer,))
        if fault == "already-consumed":
            db.execute("INSERT INTO pb_cases VALUES (2499)")
        if fault == "prior-attempt":
            db.execute(
                "INSERT INTO pb_intake_authorization_attempts VALUES ('fictional')"
            )
        if fault == "free-override":
            db.execute(
                "INSERT INTO pb_runtime_service_phase VALUES (1,'controlled_free_beta')"
            )
    if fault == "quarantined":
        (tmp_path / "RESTORE_QUARANTINE.json").touch()
    clock_unit = b"synthetic verified unit"
    timer = "parkingbreaker-test.timer"
    closer = "parkingbreaker-test.service"
    close_unit, close_program = closing_inputs(tmp_path, monkeypatch, service, fault)
    registry = "/data/registry/dotgov-2026-12-03.csv"
    registry_digest = sha(b"fictional qualified full registry")
    env = b"PB_ALLOW_LIVE=1\nPB_SERVICE_PHASE=paid\nPB_PAID_COHORT_CAP=1\nPB_PROVIDER_MODE=live\nPB_PAID_INTAKE_ID=fictional\n"
    env += ("PB_BUILD_COMMIT=" + revision + "\n").encode()
    env += ("PB_DOTGOV_SNAPSHOT=" + registry + "\n").encode()
    conf = {
        k: str(tmp_path)
        for k in (
            "PB_RELEASE",
            "PB_OLD_RELEASE",
            "PB_OLD_PROJECT",
            "PB_ENV_FILE",
            "PB_DATA_PATH",
            "PB_TLS_PATH",
            "PB_DISK_NAME",
            "PB_VM_ID",
            "PB_DISK_MOUNT",
            "PB_DISK_DEVICE",
        )
    }
    conf.update(
        PB_DOMAIN="parkingbreaker.com",
        PB_PROVIDER_MODE="live",
        PB_BUILD_COMMIT=revision,
        PB_DEPLOY_TOPOLOGY="single-vm",
    )
    desc = json.dumps(
        {
            "environment": conf,
            "serving_api_container": "synthetic",
            "official_registry_sha256": None
            if fault == "registry-unpinned"
            else registry_digest,
            "scheduled_close": {
                "timer": timer,
                "service": closer,
                "timer_sha256": sha(clock_unit),
                "service_sha256": sha(close_unit),
                "program_sha256": close_program,
            },
        }
    ).encode()
    monkeypatch.setattr(host.os, "geteuid", lambda: 0)
    monkeypatch.setattr(host.socket, "gethostname", lambda: service)
    monkeypatch.setattr(
        host.sys,
        "argv",
        [
            "host",
            service,
            revision,
            sha(desc),
            sha(env),
            sha(b"fictional"),
            sha(offer.encode()),
            "2499",
            future.isoformat(),
            "d" * 64,
        ],
    )

    def controlled(path, digest):
        data = desc if path.suffix == ".json" else env
        assert sha(data) == digest
        return data

    monkeypatch.setattr(host, "controlled", controlled)

    def command(*args):
        if args[0] == "busctl":
            path = args[-3]
            assert path in {
                "/org/freedesktop/systemd1/unit/parkingbreaker_2dbackup_2etimer",
                "/org/freedesktop/systemd1/unit/parkingbreaker_2droute_2dmonitor_2etimer",
            }
            assert args[-2:] == (
                "org.freedesktop.systemd1.Timer",
                "LastTriggerUSecMonotonic",
            )
            return json.dumps(
                {
                    "type": "t",
                    "data": 0
                    if fault == "backup-missing-trigger" and "backup" in path
                    else 100,
                }
            )
        if args[:2] == ("systemctl", "is-active"):
            return "active"
        if args[0] == "systemctl":
            if "LastTriggerUSec" in args:
                enabled = "disabled" if fault == "unarmed-backup" else "enabled"
                last_trigger = (
                    ""
                    if fault == "unfired-route-monitor"
                    and args[2] == "parkingbreaker-route-monitor.timer"
                    else "2026-12-03 12:00:00 UTC"
                )
                service = args[2].removesuffix(".timer") + ".service"
                return (
                    f"UnitFileState={enabled}\nActiveState=active\nLastTriggerUSec={last_trigger}\n"
                    f"Triggers={service}\nNeedDaemonReload=no"
                )
            if "ExecMainExitTimestampMonotonic" in args:
                backup = args[2] == "parkingbreaker-backup.service"
                failed = backup and (
                    fault == "backup-service-failed"
                    or fault == "backup-service-failed-after-deploy"
                    and any("--apply" in call for call in calls)
                )
                return "\n".join(
                    (
                        "LoadState=loaded",
                        "ActiveState="
                        + (
                            "activating"
                            if not backup and fault == "route-running"
                            else "inactive"
                        ),
                        "NeedDaemonReload="
                        + (
                            "yes"
                            if not backup and fault == "route-stale-unit"
                            else "no"
                        ),
                        "Result=" + ("exit-code" if failed else "success"),
                        "ExecMainCode=1",
                        "ExecMainStatus=" + ("1" if failed else "0"),
                        "ExecMainStartTimestampMonotonic=90",
                        "ExecMainExitTimestampMonotonic="
                        + (
                            "0"
                            if backup and fault == "backup-never-completed"
                            else "99"
                            if not backup and fault == "route-older-than-trigger"
                            else "100"
                            if not backup and fault == "route-finishes-at-trigger"
                            else "200"
                        ),
                    )
                )
            if "NeedDaemonReload" in args:
                return "yes" if fault == "stale-timer" and args[2] == timer else "no"
            return closer if "Triggers" in args else "synthetic time"
        if args[0] == "date":
            return str(
                int(datetime.now(UTC).timestamp() + 30)
                if fault == "close-during-deploy"
                else int(future.timestamp()) + (5 if fault == "late-close" else -60)
            )
        if args[0] == "git":
            return revision if "rev-parse" in args else ""
        if args[:2] == ("docker", "inspect"):
            if "com.docker.compose.project" in args[3]:
                return (
                    "different-project"
                    if fault == "wrong-compose-project"
                    else conf["PB_OLD_PROJECT"]
                )
            return (
                "api"
                if "Labels" in args[3]
                else str(tmp_path.parent if fault == "wrong-volume" else tmp_path)
            )
        if args[:2] == ("docker", "exec"):
            if args[-2] == "/data/recovery":
                backup_reads.append(args[2])
                if fault == "off-host-backup-missing" or (
                    fault == "off-host-backup-lost-after-deploy"
                    and args[2] != "synthetic"
                ):
                    return ""
                return "verified"
            assert args[-1] == registry
            if fault == "registry-drift" or (
                fault == "registry-drift-after-deploy" and args[2] != "synthetic"
            ):
                return "0" * 64
            return registry_digest
        assert args[:2] == ("docker", "ps")
        return "a" * 12

    monkeypatch.setattr(host, "command", command)
    monkeypatch.setattr(
        host.subprocess,
        "check_output",
        lambda args, **opts: close_unit if args[-1] == closer else clock_unit,
    )
    calls = []
    backup_reads = []

    def run(args, **opts):
        calls.append(args)
        if fault == "deploy-failure" and "--apply" in args:
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(host.subprocess, "run", run)
    post_deploy_failures = {
        "registry-drift-after-deploy": "different official registry snapshot",
        "backup-service-failed-after-deploy": "parkingbreaker-backup.service must complete successfully",
        "off-host-backup-lost-after-deploy": "fresh verified off-host",
    }
    if fault in post_deploy_failures:
        host.main(False)
        with pytest.raises(SystemExit, match=post_deploy_failures[fault]):
            host.main(True)
        assert sum("--apply" in c for c in calls) == 1
        assert calls[-1] == ["systemctl", "start", "--no-block", closer]
        return
    if fault == "deploy-failure":
        with pytest.raises(subprocess.CalledProcessError):
            host.main(True)
        assert calls[-1] == ["systemctl", "start", "--no-block", closer]
        return
    if fault not in {"none", "route-finishes-at-trigger"}:
        with pytest.raises(SystemExit):
            host.main(True)
        assert not any("--apply" in c for c in calls)
        return
    host.main(False)
    assert not any("--apply" in c for c in calls)
    host.main(True)
    assert sum("--apply" in c for c in calls) == 1
    assert sum(c[:3] == ["docker", "exec", "a" * 12] for c in calls) == 2
    assert backup_reads == ["synthetic", "synthetic", "a" * 12]
    assert ["systemctl", "start", "--no-block", closer] not in calls


@pytest.mark.parametrize(
    ("snapshot_age", "fault", "passes"),
    [
        (3_599_999_999, None, True),
        (3_600_000_000, None, True),
        (3_600_000_001, None, False),
        (-1, None, False),
        (0, "missing-receipt", False),
        (0, "changed-manifest", False),
        (0, "incomplete", False),
    ],
)
def test_off_host_guard_runs_real_receipt_reader(
    tmp_path, monkeypatch, snapshot_age, fault, passes
):
    from parkingbreaker.recovery import OFF_HOST_RECEIPT, SNAPSHOT_TIME

    backups = tmp_path / "recovery"
    bundle = backups / "scheduled-20261204T090000Z-1"
    bundle.mkdir(parents=True)
    (bundle / "COMPLETE").touch()
    (bundle / "manifest.json").write_text("{}")

    def command(*args):
        assert args[:5] == ("docker", "exec", "tested-api", "python", "-c")
        assert args[-2] == "/data/recovery"
        now = datetime.fromisoformat(args[-1])
        snapshot_time = (now - timedelta(microseconds=snapshot_age)).isoformat()
        (bundle / SNAPSHOT_TIME).write_text(snapshot_time)
        if fault != "missing-receipt":
            manifest = b"old" if fault == "changed-manifest" else b"{}"
            (bundle / OFF_HOST_RECEIPT).write_text(
                json.dumps(
                    {
                        "snapshot_at": snapshot_time,
                        "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                    }
                )
            )
        if fault == "incomplete":
            (bundle / "INCOMPLETE").touch()
        backend = Path(__file__).resolve().parents[2] / "backend/src"
        result = subprocess.check_output(
            [sys.executable, "-c", args[5], str(backups), args[-1]],
            env={"PYTHONPATH": str(backend)},
            text=True,
            timeout=20,
        )
        return result.strip()

    monkeypatch.setattr(host, "command", command)
    if passes:
        host.verify_fresh_off_host_backup("tested-api")
    else:
        with pytest.raises(SystemExit, match="fresh verified off-host"):
            host.verify_fresh_off_host_backup("tested-api")


@pytest.mark.parametrize(
    "fault",
    [
        "none",
        "wrong-host",
        "wrong-descriptor",
        "changed-unit",
        "wrong-unit-command",
        "stale-unit",
        "changed-program",
        "loose-scope-mode",
        "wrong-scope-host",
        "wrong-scope-candidate",
        "wrong-scope-intake",
        "wrong-scope-activation",
        "wrong-scope-directory",
    ],
)
def test_post_cutover_close_authenticates_scope_and_works_after_expiry(
    tmp_path, monkeypatch, fault
):
    candidate = launch.CANDIDATE
    unit = "parkingbreaker-paid-close.service"
    definition, close_program = closing_inputs(tmp_path, monkeypatch, "staging", fault)
    data = json.dumps(
        {
            "environment": {"PB_DATA_PATH": str(tmp_path)},
            "scheduled_close": {
                "service": unit,
                "service_sha256": hashlib.sha256(definition).hexdigest(),
                "program_sha256": close_program,
            },
        }
    ).encode()
    descriptor_digest = hashlib.sha256(data).hexdigest()
    expired = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    monkeypatch.setattr(host.os, "geteuid", lambda: 0)
    monkeypatch.setattr(
        host.socket,
        "gethostname",
        lambda: "foreign" if fault == "wrong-host" else "staging",
    )
    monkeypatch.setattr(
        host.sys,
        "argv",
        [
            "script",
            "staging",
            candidate,
            descriptor_digest,
            "env",
            hashlib.sha256(b"fictional").hexdigest(),
            "offer",
            "2499",
            expired,
            "d" * 64,
        ],
    )

    def load(path, expected):
        assert path.name == f"launch-{candidate}.json"
        assert expected == descriptor_digest
        if fault == "wrong-descriptor":
            raise SystemExit("Staged production input changed.")
        return data

    def unit_definition(command, *, timeout):
        assert command == ["systemctl", "cat", unit]
        assert timeout == 15
        return b"different unit" if fault == "changed-unit" else definition

    calls = []
    monkeypatch.setattr(host, "controlled", load)
    monkeypatch.setattr(
        host, "command", lambda *_: "yes" if fault == "stale-unit" else "no"
    )
    monkeypatch.setattr(host.subprocess, "check_output", unit_definition)
    monkeypatch.setattr(
        host.subprocess, "run", lambda command, **opts: calls.append(command)
    )
    if fault == "none":
        host.main(False, close_release=True)
        assert calls == [["systemctl", "start", "--no-block", unit]]
    else:
        with pytest.raises(SystemExit):
            host.main(False, close_release=True)
        assert not calls


def test_registry_readback_requires_effective_path_and_verified_bytes(
    tmp_path, monkeypatch
):
    registry = tmp_path / "dotgov-2026-12-03.csv"
    registry.write_bytes(b"qualified registry bytes")
    accepted = hashlib.sha256(registry.read_bytes()).hexdigest()
    monkeypatch.setenv("PB_DOTGOV_SNAPSHOT", str(registry))

    def execute(*args):
        assert args[:4] == ("docker", "exec", "api", "python")
        return subprocess.check_output([sys.executable, *args[4:]], text=True).strip()

    monkeypatch.setattr(host, "command", execute)
    host.verify_registry("api", str(registry), accepted)
    with pytest.raises(SystemExit, match="different official registry snapshot"):
        host.verify_registry("api", str(tmp_path / "other.csv"), accepted)
    registry.write_bytes(b"different registry bytes")
    with pytest.raises(SystemExit, match="different official registry snapshot"):
        host.verify_registry("api", str(registry), accepted)
