"""Private, disposable dress rehearsal with real TLS and a process restart. No provider access."""

import base64
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlencode

import httpx
import psycopg
from psycopg import sql

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from qa.release import ROOT, candidate_id, inputs

LOOPBACK = "127.0.0.1"
PG = ROOT / "node_modules/@embedded-postgres/linux-x64/native/bin"
BASE = {"PATH": os.environ["PATH"], "LANG": "C.UTF-8", "PYTHONNOUSERSITE": "1"}
PYTHON = ROOT / ".venv/bin/python"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def free_port():
    with socket.socket() as sock:
        sock.bind((LOOPBACK, 0))
        return sock.getsockname()[1]


def run(args, cwd, env=BASE):
    p = subprocess.run(args, check=False, cwd=cwd, env=env, capture_output=True, timeout=60)
    if p.returncode:
        raise RuntimeError(f"Local rehearsal failed in {Path(args[0]).name} {args[1]}")
    return p.stdout


def cert(path):
    run(
        [
            "openssl",
            "req",
            "-new",
            "-x509",
            "-nodes",
            "-newkey",
            "rsa:2048",
            "-days",
            "1",
            "-subj",
            "/CN=local-only.invalid",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
            "-out",
            "local.crt",
            "-keyout",
            "local.key",
        ],
        path,
    )
    (path / "local.key").chmod(0o600)


@contextmanager
def database(path):
    port = free_port()
    data = path / "pg"
    token = secrets.token_urlsafe(48)
    admin_file = path / "init-password"
    admin_file.write_text(secrets.token_urlsafe(48))
    admin_file.chmod(0o600)
    run(
        [
            PG / "initdb",
            "--locale=C",
            "--encoding=UTF8",
            "-U",
            "drill_admin",
            "--auth-local=trust",
            "--auth-host=scram-sha-256",
            f"--pwfile={admin_file}",
            "-D",
            data,
        ],
        path,
    )
    admin_file.unlink()
    (data / "pg_hba.conf").write_text(
        "local all drill_admin trust\nhostssl trial trial 127.0.0.1/32 scram-sha-256\n"
    )
    with (data / "postgresql.conf").open("a") as out:
        out.write(
            f"\nlisten_addresses = '{LOOPBACK}'\nport = {port}\n"
            f"unix_socket_directories = '{path}'\nunix_socket_permissions = 0700\n"
            f"ssl = on\nssl_cert_file = '{path}/local.crt'\nssl_key_file = '{path}/local.key'\n"
        )
    control = [PG / "pg_ctl", "-D", data, "-w"]
    run([*control, "start", "-l", path / "postgres.log"], path)
    try:
        with psycopg.connect(
            dbname="postgres", user="drill_admin", host=str(path), port=port, autocommit=True
        ) as admin:
            admin.execute(sql.SQL("create role trial login password {}").format(sql.Literal(token)))
            admin.execute("create database trial owner trial")
        query = urlencode({"sslmode": "verify-full", "sslrootcert": str(path / "local.crt")})
        url = f"postgresql://trial:{token}@{LOOPBACK}:{port}/trial?{query}"
        with psycopg.connect(url, autocommit=True) as conn:
            row = conn.execute(
                "select ssl,version from pg_stat_ssl where pid=pg_backend_pid()"
            ).fetchone()
            require(row and row[0], "Expected encrypted PostgreSQL")
            try:
                wrong = psycopg.connect(url, hostaddr=LOOPBACK, host="wrong.invalid", connect_timeout=2)
            except psycopg.OperationalError as exc:
                require("does not match" in str(exc), "Expected rejection of mismatched server name")
            else:
                wrong.close()
                raise RuntimeError("Incorrect PostgreSQL certificate accepted")
            yield url, conn, row[1]
    finally:
        run([*control, "stop", "-m", "fast"], path)


@contextmanager
def serve(path, env):
    port = free_port()
    bind = f"{LOOPBACK}:{port}"
    context = ssl.create_default_context(cafile=str(path / "local.crt"))
    with (
        (path / "http.log").open("ab") as log,
        httpx.Client(
            base_url="https://" + bind,
            verify=context,
            trust_env=False,
            timeout=10,
            follow_redirects=True,
        ) as client,
    ):
        proc = subprocess.Popen(
            [
                PYTHON,
                "-m",
                "gunicorn",
                "pb.wsgi:application",
                "--workers",
                "2",
                "--bind",
                bind,
                "--certfile",
                path / "local.crt",
                "--keyfile",
                path / "local.key",
            ],
            cwd=path / "v9",
            env=env,
            stdout=log,
            stderr=log,
        )
        try:
            for _ in range(60):
                require(proc.poll() is None, "Gunicorn stopped unexpectedly")
                try:
                    response = client.get("/health/")
                except httpx.ConnectError:
                    time.sleep(0.1)
                    continue
                require(
                    response.status_code == 200 and response.json() == {"ok": True},
                    "Database health check failed",
                )
                break
            else:
                raise RuntimeError("Timed out waiting for loopback HTTPS")
            client.headers.update({"Origin": "https://" + bind})
            yield client
        finally:
            proc.terminate()
            proc.wait(timeout=25)


def submit(client, page, path, **body):
    csrf = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    require(csrf, "Missing form token")
    return client.post(path, data={"csrfmiddlewaretoken": csrf[1], "revision": "1", **body})


def exercise(path, env, db):
    with serve(path, env) as client:
        start = client.get("/start/")
        require("max-age=" in start.headers["strict-transport-security"], "Missing HSTS")
        require("no-store" in start.headers["cache-control"], "Private page cacheable")
        require(
            "frame-ancestors 'none'" in start.headers["content-security-policy"],
            "Missing frame restriction",
        )
        require(client.get("/ops/login/").status_code == 404, "Unguarded staff access")
        require(
            client.get("/ops/login/", headers={"X-PB-Staff-Gate": env["PB_STAFF_GATE"]}).status_code
            == 200,
            "Staff login unavailable behind gateway",
        )
        require(
            client.post("/orders/", data={"sample": "santa_monica"}).status_code == 403,
            "Missing CSRF refusal",
        )
        facts = submit(client, start, "/orders/", sample="santa_monica")
        url = facts.url.path
        require(url.startswith("/orders/") and "Does this match?" in facts.text, "Could not open sample")
        require(
            all(c.secure and c.has_nonstandard_attr("HttpOnly") for c in client.cookies.jar),
            "Missing secure cookie constraints",
        )
        details = submit(client, facts, url + "facts/", confirm="yes")
        verify = submit(
            client,
            details,
            url + "details/",
            name="Test Driver",
            street="123 Test St",
            city="Santa Monica",
            state="CA",
            zip="90401",
            email="synthetic@example.invalid",
            statement="My test meter was paid when the sample was issued.",
            tier="P3000",
            attested="on",
        )
        match = re.search(r"data-code>(\d{6})", verify.text)
        require(match, "Expected local-only verification")
        preview = submit(client, verify, url + "verify/", code=match[1])
        digest = re.search(r'name="proof" value="([0-9a-f]{64})"', preview.text)
        require(digest, "Preview unavailable")
        raw = client.get(url + "file/download/").content
        require(raw.startswith(b"%PDF-"), "Missing approved PDF")
        submit(
            client,
            preview,
            url + "approve/",
            agree="yes",
            destination="yes",
            acknowledge_disclosure="yes",
            proof=digest[1],
        )
        cookies = client.cookies
        total = db.execute(
            "select count(*) from orders_action where status='ready' and kind='authorize'"
        ).fetchone()
        require(total == (1,), "Missing durable commitment")
    # Simulate closing new intake with an active order in the queue.
    closed = {**env, "PB_INTAKE": "no"}
    for _ in range(2):
        run([PYTHON, "manage.py", "work", "--drain"], path / "v9", closed)
    with serve(path, closed) as restarted:
        require(restarted.get(url + "file/download/").status_code == 404, "Unscoped download")
        restarted.cookies.update(cookies)
        status = restarted.get(url)
        require("Sample complete" in status.text, "Order did not survive restart")
        require(restarted.get(url + "file/download/").content == raw, "Approved packet changed")
        require(restarted.get(url + "file/posting/").content.startswith(b"%PDF-"), "Missing posting PDF")
        require(
            submit(restarted, preview, "/orders/", sample="santa_monica").status_code == 503,
            "New intake still open",
        )
    actions = db.execute("select kind,status from orders_action order by created").fetchall()
    require(
        actions == [(k, "done") for k in ("authorize", "quote", "send", "capture")],
        "Missing or repeated effect",
    )
    hook_key = secrets.token_bytes(32)
    lob_key = secrets.token_urlsafe(32)
    support = "inbound@example.invalid"
    with serve(
        path,
        {
            **closed,
            "PB_MODE": "test",
            "PB_DISPATCH": "no",
            "PB_AUTHORIZE": "no",
            "PB_RESEND_WEBHOOK": "whsec_" + base64.b64encode(hook_key).decode(),
            "PB_SUPPORT": support,
            "PB_LOB_WEBHOOK": lob_key,
        },
    ) as private:
        private.cookies.update(cookies)
        require(private.get(url).status_code == 404, "Cross-environment access")
        require(
            private.post("/events/stripe/", content=b"{}").status_code == 400,
            "Unsigned notification accepted",
        )
        require(
            private.post("/events/postalform/", content=b"{}").status_code == 400,
            "Unsigned notification accepted",
        )
        for service in ("lob", "resend"):
            require(
                private.post(f"/events/{service}/", content=b"{}").status_code == 400,
                "Unsigned event accepted",
            )
        stamp = str(int(time.time()))
        payload = json.dumps(
            {
                "type": "email.received",
                "data": {"email_id": "709b4c9c-002a-4f0b-bac2-c27d41413970", "to": [support]},
            }
        ).encode()
        signature = hmac.digest(hook_key, f"msg_local.{stamp}.".encode() + payload, "sha256")
        headers = {
            "svix-id": "msg_local",
            "svix-timestamp": stamp,
            "svix-signature": "v1," + base64.b64encode(signature).decode(),
        }
        for raw, expected in ((payload + b" ", 400), (payload, 204), (payload, 204)):
            require(
                private.post("/events/resend/", content=raw, headers=headers).status_code == expected,
                "Email signature or replay handling failed",
            )
        require(
            db.execute(
                "select count(*) from orders_correspondence where kind='inbound' and environment='test'"
            ).fetchone()
            == (1,),
            "Inbound replay created duplicate jobs",
        )
        # A valid signed event for a nonexistent case must reach the order lookup only.
        letter = json.dumps(
            {
                "id": "evt_probe",
                "mode": "test",
                "body": {
                    "object": "letter",
                    "id": "ltr_synthetic01",
                    "metadata": {"order": "d5fa113c-a174-4142-bd7c-ba2b4c00d743"},
                },
            }
        ).encode()
        sig = hmac.new(lob_key.encode(), stamp.encode() + b"." + letter, "sha256").hexdigest()
        for raw, expected in ((letter + b" ", 400), (letter, 404)):
            require(
                private.post(
                    "/events/lob/",
                    content=raw,
                    headers={"lob-signature": sig, "lob-signature-timestamp": stamp},
                ).status_code
                == expected,
                "Letter signature or missing order handling failed",
            )
        require("Intake is closed" in private.get("/start/").text, "Test intake must stay closed")
    logs = (path / "http.log").read_bytes() + (path / "postgres.log").read_bytes()
    for sensitive in (
        url,
        match[1],
        digest[1],
        "synthetic@example.invalid",
        "Test Driver",
        env["PB_STAFF_GATE"],
        env["PB_DATA_KEY"],
        env["DATABASE_URL"],
    ):
        require(sensitive.encode() not in logs, "Sensitive value in local process logs")


def main():
    require(not os.environ.get("PB_HOSTED") and os.getenv("PB_MODE", "demo") == "demo", "Local only")
    out = ROOT / "output/evidence"
    out.mkdir(parents=True, exist_ok=True)
    result = out / "tls.json"
    result.unlink(missing_ok=True)
    private = ROOT / ".private"
    private.mkdir(mode=0o700, exist_ok=True)
    candidate = candidate_id()
    with tempfile.TemporaryDirectory(prefix="tls-", dir=private) as temp:
        path = Path(temp)
        for file in inputs():
            dest = path / file.relative_to(ROOT.parent)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, dest)
        cert(path)
        with database(path) as (db_url, db, protocol):
            env = {
                **BASE,
                "PB_MODE": "demo",
                "PB_HOSTED": "yes",
                "PB_HOST": LOOPBACK,
                "DATABASE_URL": db_url,
                "PB_SECRET": secrets.token_urlsafe(64),
                "PB_DATA_KEY": secrets.token_urlsafe(64),
                "PB_STAFF_GATE": secrets.token_urlsafe(64),
            }
            require(
                run([PYTHON, "qa/release.py"], path / "v9", env).decode().strip() == candidate,
                "Stage fingerprint drift",
            )
            for command in ("collectstatic", "migrate"):
                run([PYTHON, "manage.py", command, "--noinput"], path / "v9", env)
            exercise(path, env, db)
    report = {
        "candidate": candidate,
        "result": "pass",
        "environment": "loopback TLS, disposable database, synthetic demo and isolated closed test mode",
        "postgres": protocol,
        "database_hostname_mismatch_refused": True,
        "gunicorn_workers": 2,
        "checks": [
            "HTTPS with ephemeral certificate",
            "staff gateway",
            "CSRF and cookie flags",
            "restart after approval",
            "closed intake and two worker drains",
            "one simulated mailing and capture",
            "exact approved bytes",
            "private status",
            "cross-environment isolation",
            "unsigned notices",
            "Resend signature, tamper and replay",
            "Lob signature, tamper and unknown order",
            "synthetic markers absent from local application and database logs",
        ],
        "external_calls": False,
    }
    result.write_text(json.dumps(report, indent=2) + "\n")
    print("Loopback HTTPS and PostgreSQL", protocol, "restart and isolation checks passed.")


if __name__ == "__main__":
    main()
