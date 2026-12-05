"""Collect bounded, read-only observations from the isolated Saugus staging network."""

import hashlib
import ipaddress
import json
import re
import socket
import subprocess
import sys
from pathlib import Path

ROUTES = ("api_health", "web_health", "gateway_health", "gateway_privacy")
OUTCOMES = {
    "ok",
    "page_received",
    "empty",
    "invalid_json",
    "wrong_build",
    "wrong_mode",
    "unhealthy",
    "http_error",
    "transport_error",
    "scope_unverified",
    "unavailable",
}


def result(outcome, http=0, curl=None):
    return {"outcome": outcome, "http": http, "curl_exit": curl}


def checked_report(data):
    if not isinstance(data, dict) or set(data) != set(ROUTES):
        raise ValueError("Unexpected stage probe routes")
    for entry in data.values():
        if (
            not isinstance(entry, dict)
            or set(entry) != {"outcome", "http", "curl_exit"}
            or not isinstance(entry["outcome"], str)
            or entry["outcome"] not in OUTCOMES
            or type(entry["http"]) is not int
            or not (entry["http"] == 0 or 100 <= entry["http"] <= 599)
            or not (
                entry["curl_exit"] is None
                or type(entry["curl_exit"]) is int
                and 0 <= entry["curl_exit"] <= 255
            )
        ):
            raise ValueError("Unexpected stage probe result")
    return data


def verify_staging_cleanup(candidate, directory):
    """Verify a completed health-only run from its original teardown and cleanup receipts."""
    raw = (directory / "teardown-evidence.json").read_bytes()
    cleanup = json.loads((directory / "cleanup.json").read_bytes())
    teardown = json.loads(raw)
    if not (
        re.fullmatch(r"[a-f0-9]{40}", candidate)
        and teardown.get("candidate") == candidate
        and teardown.get("database_state") == "read_only_quick_check_passed"
        and cleanup.get("teardown_evidence_sha256") == hashlib.sha256(raw).hexdigest()
        and cleanup.get("checkout_disposition") == "no_unsettled_checkout"
        and cleanup.get("build_terminal_state") == "SUCCESS"
        and all(
            cleanup.get(field) is True
            for field in (
                "vm_containers_absent_and_port_closed",
                "isolated_guest_directory_removed",
                "frontend_tag_absent",
                "backend_tag_absent",
                "created_source_generation_absent",
            )
        )
    ):
        raise ValueError(
            "Staging identity, SQLite integrity or resource cleanup is unverified."
        )
    # The collector returns projected records for these tables and integer counts for operations.
    tables = ("pb_intake_records", "pb_intake_research", "pb_ai_calls", "pb_ai_spend")
    rows = teardown.get("rows")
    checkout = teardown.get("checkout")
    if not (
        rows == {table: [] for table in tables}
        and isinstance(checkout, dict)
        and checkout.get("authorization_states") == {}
        and checkout.get("paid_orders") == []
        and all(
            type(checkout.get(field)) is int and checkout[field] == 0
            for field in ("payment_operations", "mail_attempts")
        )
    ):
        raise ValueError("A zero-transaction staging teardown could not be verified.")
    return {table: len(rows[table]) for table in tables}


def probe(url, sha, *, tls=(), privacy=False):
    cmd = [
        "curl",
        "--disable",
        "--silent",
        "--noproxy",
        "*",
        "--max-time",
        "3",
        "--max-filesize",
        "65536",
        "--write-out",
        "\\n%{http_code}",
        *tls,
        url,
    ]
    try:
        done = subprocess.run(cmd, check=False, capture_output=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return result("unavailable")
    body, _, trailer = done.stdout.rpartition(b"\n")
    status = int(trailer) if re.fullmatch(rb"[1-5][0-9]{2}", trailer) else 0
    if done.returncode:
        return result(
            "transport_error",
            status,
            done.returncode if done.returncode >= 0 else 128 - done.returncode,
        )
    if status != 200:
        return result("http_error", status, 0)
    if not body.strip():
        return result("empty", status, 0)
    if privacy:
        return result("page_received", status, 0)
    try:
        value = json.loads(body)
    except (ValueError, RecursionError):
        return result("invalid_json", status, 0)
    if not isinstance(value, dict):
        return result("invalid_json", status, 0)
    if value.get("status") != "ok":
        return result("unhealthy", status, 0)
    if value.get("mode") != "test":
        return result("wrong_mode", status, 0)
    if value.get("build_commit") != sha:
        return result("wrong_build", status, 0)
    return result("ok", status, 0)


def docker(*args):
    done = subprocess.run(
        ["docker", *args], check=False, capture_output=True, text=True, timeout=3
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def observe(sha, scope, prefix, port):
    report = {route: result("scope_unverified") for route in ROUTES}
    if not (
        socket.gethostname().split(".")[0] == "pb-qual-backend-01"
        and re.fullmatch(r"[a-f0-9]{40}", sha)
        and re.fullmatch(r"checkout[0-9]+-" + sha[:7], scope)
        and re.fullmatch(r"pbsg[0-9a-f]+", prefix)
        and 1024 <= port <= 65535
    ):
        return report
    label = '{{index .Config.Labels "pb.' + scope + '"}}'
    net = (
        '{{with index .NetworkSettings.Networks "'
        + prefix
        + '-private"}}{{.IPAddress}}{{end}}'
    )
    for role, route, listen, path in (
        ("api", "api_health", 8000, "/health"),
        ("web", "web_health", 3000, "/api/health"),
    ):
        try:
            identity = docker(
                "inspect", "-f", label + " " + net, prefix + "-" + role
            ).split()
            if len(identity) == 2 and identity[0] == sha[:7]:
                addr = ipaddress.IPv4Address(identity[1])
                if addr.is_private and not (
                    addr.is_loopback or addr.is_link_local or addr.is_unspecified
                ):
                    report[route] = probe(f"http://{addr}:{listen}{path}", sha)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            report[route] = result("unavailable")
    gate = prefix + "-gate"
    try:
        if (
            docker("inspect", "-f", label, gate) == sha[:7]
            and docker("port", gate, "8443/tcp") == f"127.0.0.1:{port}"
        ):
            host = f"pb-qual-{sha[:7]}.parkingbreaker.test"
            cert = (
                Path("/srv/parkingbreaker/qualification")
                / ("signed-private-" + scope)
                / "cert.pem"
            )
            tls = (
                "--cacert",
                str(cert),
                "--connect-to",
                f"{host}:443:127.0.0.1:{port}",
            )
            report["gateway_health"] = probe(f"https://{host}/api/health", sha, tls=tls)
            report["gateway_privacy"] = probe(
                f"https://{host}/privacy", sha, tls=tls, privacy=True
            )
    except (OSError, subprocess.TimeoutExpired):
        report["gateway_health"] = report["gateway_privacy"] = result("unavailable")
    return report


if __name__ == "__main__":
    if sys.argv[1:2] == ["verify-cleanup"]:
        _, candidate, directory = sys.argv[1:]
        print(json.dumps(verify_staging_cleanup(candidate, Path(directory))))
    else:
        candidate, scope_name, container_prefix, private_port = sys.argv[1:]
        print(
            json.dumps(
                observe(candidate, scope_name, container_prefix, int(private_port))
            )
        )
