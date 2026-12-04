"""Replay the printed-instruction checkout test on Android using a verified local web build."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "build-kit/scripts"))
import synthetic_rehearsal as rehearsal


def verified_web(receipt_path: Path) -> tuple[Path, int]:
    receipt = json.loads(receipt_path.read_bytes())
    assert all(
        receipt.get(key) is True
        for key in (
            "passed",
            "synthetic_only",
            "production_web",
            "ticket_reading_preview",
            "code_unchanged_during_rehearsal",
            "owned_services_stopped",
        )
    )
    assert receipt["service_phase"] == "paid"
    web = Path(receipt["runtime"]) / "web"
    assert (web.parent / "SYNTHETIC_ONLY").read_text() == rehearsal.MARKER
    manifest = (receipt_path.parent / "web-source.json").read_bytes()
    assert hashlib.sha256(manifest).hexdigest() == receipt["web_source_manifest_sha256"]
    # Test code can advance independently. The served application must match the tested source.
    for name, digest in json.loads(manifest).items():
        assert name.startswith("web/") and ".." not in Path(name).parts
        assert hashlib.sha256((web.parent / name).read_bytes()).hexdigest() == digest
        if not name.startswith("web/tests/"):
            assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == digest
    rewrites = json.loads((web / ".next/routes-manifest.json").read_bytes())["rewrites"]
    (health,) = [
        urlsplit(row["destination"])
        for group in rewrites.values()
        for row in group
        if row["source"] == "/api/health"
    ]
    assert health.scheme == "http" and health.hostname == "127.0.0.1" and health.port
    return web, health.port


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--desktop-receipt", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--rotate",
        action="store_true",
        help="Check physical landscape and portrait during packet approval.",
    )
    parser.add_argument(
        "--case",
        choices=(
            "ocr-suggestion",
            "printed-refusal",
            "packet-approval",
            "text-fidelity",
            "stale-packet",
        ),
        default="printed-refusal",
    )
    args = parser.parse_args()
    if args.rotate and args.case != "packet-approval":
        parser.error("--rotate requires --case packet-approval")
    title = {
        "ocr-suggestion": "a photo-bound OCR suggestion",
        "printed-refusal": "reviewed printed direction",
        "packet-approval": "required OCR, corrected facts and confirmed intake through the paid mailing record",
        "text-fidelity": "unprintable customer wording stays editable",
        "stale-packet": "an older packet preview recovers the saved wording",
    }[args.case]
    web, api_port = verified_web(args.desktop_receipt)
    output = rehearsal.new_evidence_directory(args.out)
    runtime = Path(tempfile.mkdtemp(prefix="pb-a56-", dir="/var/tmp"))
    (runtime / "SYNTHETIC_ONLY").write_text(rehearsal.MARKER)
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", api_port))
    web_port, tls_port = rehearsal.ports(2)
    worker, lob = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    tools = rehearsal.prerequisites()
    env = {
        **rehearsal.clean_environment(),
        "SYNTHETIC_REHEARSAL": "1",
        "PB_PROVIDER_MODE": "fake",
        "PB_SERVICE_PHASE": "paid",
        "PB_TICKET_READING_PREVIEW": "1",
        "PB_AUTH_MODE": "",
        "PB_DATA_DIR": str(runtime / "data"),
        "PB_DEV_WORKER": "0",
        "PB_SYNTHETIC_RUNTIME": str(runtime),
        "PB_SYNTHETIC_ORIGIN": rehearsal.ORIGIN,
        "PB_WORKER_SECRET": worker,
        "PB_SYNTHETIC_WORKER_SECRET": worker,
        "PB_SYNTHETIC_LOB_SECRET": lob,
        "PB_API_ORIGIN": f"http://127.0.0.1:{api_port}",
        "PYTHONPATH": os.pathsep.join(
            (str(ROOT / "backend/src"), str(ROOT / "build-kit/scripts"))
        ),
        "NEXT_PUBLIC_LIVE_API": "1",
        "NEXT_PUBLIC_PREVIEW_AUTH": "0",
        "NEXT_PUBLIC_OFFLINE_FIXTURES": "1",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": "pk_test_synthetic_rehearsal",
        "NEXT_TELEMETRY_DISABLED": "1",
        "TMPDIR": "/var/tmp",
    }
    owned = rehearsal.OwnedProcesses()
    try:
        owned.run(
            [
                tools["openssl"],
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-nodes",
                "-days",
                "1",
                "-keyout",
                str(runtime / "key.pem"),
                "-out",
                str(runtime / "cert.pem"),
                "-subj",
                "/CN=portal.example.test",
            ],
            env,
            output / "tls.log",
            30,
        )
        api = owned.launch(
            [
                tools["python"],
                "-m",
                "uvicorn",
                "synthetic_api:create_rehearsal_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(api_port),
                "--no-access-log",
            ],
            env,
            output / "api.log",
        )
        rehearsal.wait_fake(f"http://127.0.0.1:{api_port}/health", [api])
        app = owned.launch(
            [
                tools["node"],
                tools["next"],
                "start",
                "--hostname",
                "127.0.0.1",
                "--port",
                str(web_port),
            ],
            {**env, "NODE_ENV": "production"},
            output / "web.log",
            cwd=web,
        )
        rehearsal.wait_fake(f"http://127.0.0.1:{web_port}/api/health", [api, app])
        tls = owned.launch(
            [
                sys.executable,
                rehearsal.__file__,
                "--proxy",
                str(runtime),
                "--web-port",
                str(web_port),
                "--tls-port",
                str(tls_port),
            ],
            env,
            output / "proxy.log",
        )
        rehearsal.wait_fake(f"https://127.0.0.1:{tls_port}/api/health", [api, app, tls])
        serial = subprocess.check_output(
            ["adb", "get-serialno"], text=True, timeout=10
        ).strip()
        if not serial or serial == "unknown":
            raise RuntimeError("Exactly one authorized Android device is required.")
        adb = ["adb", "-s", serial]
        port = subprocess.check_output(
            [*adb, "forward", "tcp:0", "localabstract:chrome_devtools_remote"],
            text=True,
            timeout=10,
        ).strip()
        assert port.isdigit()
        rotation = None
        try:
            test_env = {
                **env,
                "PB_ANDROID_PRINTED": "1",
                "PB_ANDROID_CDP": f"http://127.0.0.1:{port}",
                "SECURE_BASE": f"https://printed-{secrets.token_hex(6)}.example.test",
                "SECURE_TRANSPORT_BASE": f"https://127.0.0.1:{tls_port}",
                "INGRESS_WORKER_SECRET": worker,
                "INGRESS_API_BASE": env["PB_API_ORIGIN"],
                "PLAYWRIGHT_CHROME_PATH": tools["chrome"],
            }
            if args.rotate:
                rotation_command = [*adb, "shell", "wm", "user-rotation"]
                previous = subprocess.check_output(
                    rotation_command, text=True, timeout=10
                ).strip()
                if previous not in ("free", "lock 0", "lock 1", "lock 2", "lock 3"):
                    raise RuntimeError(
                        "Could not save the Android display rotation setting."
                    )
                rotation = previous.split()
                subprocess.run([*rotation_command, "lock", "0"], check=True, timeout=10)
                test_env["PB_ANDROID_ROTATION_SERIAL"] = serial
            with (output / "result.json").open("w") as log:
                subprocess.run(
                    [
                        "npm",
                        "exec",
                        "--offline",
                        "--",
                        "playwright",
                        "test",
                        "tests/beta-ticket-vision.spec.ts",
                        "-g",
                        title,
                        "--reporter=json",
                    ],
                    cwd=ROOT / "web",
                    env=test_env,
                    stdout=log,
                    check=True,
                    timeout=180,
                )
            stats = json.loads((output / "result.json").read_bytes())["stats"]
            assert stats["expected"] == 1 and not any(
                stats[k] for k in ("unexpected", "flaky", "skipped")
            )
            print(
                f"Physical Android {args.case} passed with local HTTPS and simulated providers."
            )
        finally:
            try:
                if rotation is not None:
                    subprocess.run(
                        [*rotation_command, *rotation], check=True, timeout=10
                    )
                    restored = subprocess.check_output(
                        rotation_command, text=True, timeout=10
                    ).strip()
                    if restored != previous:
                        raise RuntimeError(
                            "Android did not restore the original display rotation setting."
                        )
            finally:
                subprocess.run(
                    [*adb, "forward", "--remove", "tcp:" + port], check=True, timeout=10
                )
    finally:
        assert owned.close()
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    raise SystemExit(main())
