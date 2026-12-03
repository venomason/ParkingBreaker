"""Run the production host decision against real SQLite and simulated host services."""

import hashlib
import json
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta

import pytest
import saugus_cutover_target as host
import saugus_post_login as launch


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
    env = b"PB_ALLOW_LIVE=1\nPB_SERVICE_PHASE=paid\nPB_PAID_COHORT_CAP=1\nPB_PROVIDER_MODE=live\nPB_PAID_INTAKE_ID=fictional\n"
    env += ("PB_BUILD_COMMIT=" + revision + "\n").encode()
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
            "scheduled_close": {
                "timer": timer,
                "service": closer,
                "timer_sha256": sha(clock_unit),
                "service_sha256": sha(clock_unit),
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
        ],
    )

    def controlled(path, digest):
        data = desc if path.suffix == ".json" else env
        assert sha(data) == digest
        return data

    monkeypatch.setattr(host, "controlled", controlled)

    def command(*args):
        if args[:2] == ("systemctl", "is-active"):
            return "active"
        if args[0] == "systemctl":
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
            return (
                "api"
                if "Labels" in args[3]
                else str(tmp_path.parent if fault == "wrong-volume" else tmp_path)
            )
        assert args[:2] == ("docker", "ps")
        return "a" * 12

    monkeypatch.setattr(host, "command", command)
    monkeypatch.setattr(
        host.subprocess, "check_output", lambda *args, **opts: clock_unit
    )
    calls = []

    def run(args, **opts):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(host.subprocess, "run", run)
    if fault != "none":
        with pytest.raises(SystemExit):
            host.main(True)
        assert not any("--apply" in c for c in calls)
        return
    host.main(False)
    assert not any("--apply" in c for c in calls)
    host.main(True)
    assert sum("--apply" in c for c in calls) == 1
    assert sum(c[:3] == ["docker", "exec", "a" * 12] for c in calls) == 2
