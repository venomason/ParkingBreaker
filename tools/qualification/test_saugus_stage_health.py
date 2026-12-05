"""Local staging diagnosis with a real TLS endpoint and isolated operator doubles."""

import hashlib
import json
import ssl
import subprocess
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread

import pytest
import saugus_post_login as launch
import saugus_stage_health as health


@pytest.mark.parametrize(
    "defect",
    (
        None,
        "counter_for_list",
        "missing_table",
        "intake_row",
        "authorization",
        "paid_order",
        "mail",
        "boolean_count",
        "missing_checkout",
        "wrong_sha",
        "changed_receipt",
        "port_open",
        "unfinished_build",
    ),
)
def test_staging_cleanup_validates_saved_row_lists_and_integer_operations(
    tmp_path, defect
):
    candidate = launch.CANDIDATE
    tables = ("pb_intake_records", "pb_intake_research", "pb_ai_calls", "pb_ai_spend")
    rows = {table: [] for table in tables}
    checkout = {
        "authorization_states": {},
        "paid_orders": [],
        "payment_operations": 0,
        "mail_attempts": 0,
    }
    teardown = {
        "candidate": candidate,
        "database_state": "read_only_quick_check_passed",
        "rows": rows,
        "checkout": checkout,
    }
    if defect == "counter_for_list":
        rows["pb_ai_calls"] = 0
    elif defect == "missing_table":
        del rows["pb_ai_spend"]
    elif defect == "intake_row":
        rows["pb_intake_records"].append({})
    elif defect == "authorization":
        checkout["authorization_states"] = {"declined": 1}
    elif defect == "paid_order":
        checkout["paid_orders"] = [{}]
    elif defect == "mail":
        checkout["mail_attempts"] = 1
    elif defect == "boolean_count":
        checkout["payment_operations"] = False
    elif defect == "missing_checkout":
        del teardown["checkout"]
    elif defect == "wrong_sha":
        teardown["candidate"] = "a" * 40

    raw = json.dumps(teardown).encode()
    cleanup = {
        "teardown_evidence_sha256": hashlib.sha256(raw).hexdigest(),
        "checkout_disposition": "no_unsettled_checkout",
        "build_terminal_state": "FAILURE"
        if defect == "unfinished_build"
        else "SUCCESS",
        "vm_containers_absent_and_port_closed": defect != "port_open",
        "isolated_guest_directory_removed": True,
        "frontend_tag_absent": True,
        "backend_tag_absent": True,
        "created_source_generation_absent": True,
    }
    (tmp_path / "cleanup.json").write_text(json.dumps(cleanup))
    (tmp_path / "teardown-evidence.json").write_bytes(
        raw + (b" " if defect == "changed_receipt" else b"")
    )
    if defect is None:
        assert health.verify_staging_cleanup(candidate, tmp_path) == dict.fromkeys(
            tables, 0
        )
    else:
        with pytest.raises(ValueError):
            health.verify_staging_cleanup(candidate, tmp_path)


def test_probe_over_verified_loopback_tls_keeps_only_closed_fields(tmp_path):
    sha = launch.CANDIDATE
    key, cert = tmp_path / "key", tmp_path / "cert"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
    )
    payloads = {
        "/health": {"status": "ok", "mode": "test", "build_commit": sha},
        "/wrong-mode": {"status": "ok", "mode": "fake", "build_commit": sha},
        "/wrong-sha": {"status": "ok", "mode": "test", "build_commit": "a" * 40},
        "/unhealthy": {"status": "stopped"},
        "/empty": b"",
        "/invalid": b"private diagnostic text",
        "/privacy": b"<html>private</html>",
    }

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data = payloads.get(self.path, b"private upstream error")
            body = data if isinstance(data, bytes) else json.dumps(data).encode()
            self.send_response(200 if self.path in payloads else 502)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        server.socket = ctx.wrap_socket(server.socket, server_side=True)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"https://localhost:{server.server_port}"
        try:
            for path, outcome in (
                ("/health", "ok"),
                ("/wrong-mode", "wrong_mode"),
                ("/wrong-sha", "wrong_build"),
                ("/unhealthy", "unhealthy"),
                ("/empty", "empty"),
                ("/invalid", "invalid_json"),
                ("/privacy", "page_received"),
                ("/bad-gateway", "http_error"),
            ):
                assert health.probe(
                    base + path,
                    sha,
                    tls=("--cacert", str(cert)),
                    privacy=path == "/privacy",
                ) == health.result(outcome, 502 if path == "/bad-gateway" else 200, 0)
            assert health.probe(base + "/health", sha) == health.result(
                "transport_error", 0, 60
            )
        finally:
            server.shutdown()
            thread.join()


def test_scope_and_port_bind_every_probe(monkeypatch):
    monkeypatch.setattr(health.socket, "gethostname", lambda: "pb-qual-backend-01")
    short = launch.CANDIDATE[:7]

    def docker(*args):
        return {
            "pbsg50091-api": short + " 172.18.0.3",
            "pbsg50091-web": "another 172.18.0.4",
            "pbsg50091-gate": short,
            "8443/tcp": "0.0.0.0:19523",
        }[args[-1]]

    monkeypatch.setattr(health, "docker", docker)
    calls = []

    def probe(url, *args, **kwargs):
        calls.append(url)
        return health.result("ok", 200, 0)

    monkeypatch.setattr(health, "probe", probe)
    report = health.observe(launch.CANDIDATE, "checkout5-" + short, "pbsg50091", 19523)
    assert calls == ["http://172.18.0.3:8000/health"]
    assert health.checked_report(report) == report
    assert (
        report["gateway_health"]
        == report["gateway_privacy"]
        == report["web_health"]
        == health.result("scope_unverified")
    )
    monkeypatch.setattr(health.socket, "gethostname", lambda: "another-host")
    assert all(
        r["outcome"] == "scope_unverified"
        for r in health.observe(
            launch.CANDIDATE, "checkout5-" + short, "pbsg50091", 19523
        ).values()
    )
    assert len(calls) == 1


@pytest.mark.parametrize(
    "case", ["valid", "bad-report", "wrong-window", "ssh-failed", "expired"]
)
def test_report_is_bound_to_original_window_and_never_retains_raw_output(
    tmp_path, monkeypatch, case
):
    monkeypatch.setattr(launch, "RUNNER", tmp_path)
    monkeypatch.setattr(launch, "STATE", tmp_path)
    monkeypatch.setattr(launch, "BASE", tmp_path)
    window = {
        "candidate": launch.CANDIDATE,
        "runner_manifest_sha256": launch.MANIFEST,
        "target": launch.TARGET,
        "approval": "different"
        if case == "wrong-window"
        else launch.PRIVATE_SCOPE["allocation"],
    }
    launch.record(tmp_path / "window.json", window)
    launch.record(
        tmp_path / "target-prerequisites.json",
        {
            "candidate": launch.CANDIDATE,
            "target": launch.TARGET,
            "prerequisites_passed": True,
            "namespace": {"pbsg50091-gate": "absent"},
        },
    )
    launch.record(tmp_path / "base-provenance.json", {"private_port": 19523})
    report = {key: health.result("http_error", 502, 0) for key in health.ROUTES}
    if case == "bad-report":
        report["gateway_health"]["body"] = "private response body"
    calls = []

    def ssh(args, **kwargs):
        calls.append(args)
        assert args[:4] == ["gcloud", "compute", "ssh", launch.TARGET]
        assert b"Collect bounded" in kwargs["input"] and 0 < kwargs["timeout"] <= 40
        return subprocess.CompletedProcess(
            args,
            1 if case == "ssh-failed" else 0,
            json.dumps(report).encode(),
            b"private stderr",
        )

    monkeypatch.setattr(launch.subprocess, "run", ssh)
    cutoff = datetime.now(UTC) + timedelta(seconds=-2 if case == "expired" else 60)
    launch.capture_failed_stage(cutoff)
    receipt = tmp_path / "private-stage-health.json"
    assert receipt.exists() == (case == "valid")
    assert len(calls) == int(case not in ("expired", "wrong-window"))
    if receipt.exists():
        d = json.loads(receipt.read_text())
        assert d["routes"] == report and d["window_sha256"] == launch.digest(
            tmp_path / "window.json"
        )
        assert "private stderr" not in receipt.read_text()
