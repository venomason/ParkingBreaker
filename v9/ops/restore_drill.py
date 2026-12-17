"""Local synthetic PostgreSQL restore to a new disposable database, never over the source."""

import json
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

import psycopg
from psycopg import sql

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pb.settings")
import django

django.setup()
from django.conf import settings
from django.core.management import call_command
from django.db import connection

from orders.policy import digest
from orders.vault import unseal


def inventory(conn):
    summary = {}
    for table in (
        "orders_order",
        "orders_action",
        "orders_event",
        "orders_approval",
        "orders_artifact",
        "orders_correspondence",
        "orders_pilotreservation",
        "orders_officecheck",
        "orders_workerpulse",
        "orders_limit",
    ):
        cursor = conn.execute(sql.SQL("SELECT * FROM {} ORDER BY 1").format(sql.Identifier(table)))
        summary[table] = []
        for row in cursor:
            summary[table].append(digest(repr(row).encode()))
    return summary


def check(conn):
    for key, payload in conn.execute("SELECT id,data FROM orders_order WHERE octet_length(data)>0"):
        json.loads(unseal(payload, key))
    for key, payload in conn.execute("SELECT key,payload FROM orders_correspondence"):
        json.loads(unseal(payload, key))
    for key, oid, role, payload, expected in conn.execute(
        "SELECT id,order_id,role,content,digest FROM orders_artifact"
    ):
        if digest(unseal(payload, f"{oid}/{key}/{role}")) != expected:
            raise RuntimeError("Corrupt content")
    if conn.execute("SELECT count(*) FROM orders_action WHERE status<>'done'").fetchone()[0]:
        raise RuntimeError("Use a quiescent synthetic database for the local restore drill.")


def main():
    if settings.MODE != "demo" or settings.HOSTED:
        raise SystemExit("Local demo only")
    socket = str(root / ".private/socket")
    env = {"PGHOST": socket, "PGUSER": "pb_local", "PATH": os.getenv("PATH", "")}
    apt = root / ".private/pgtools/usr/lib"
    if apt.exists():
        env.update(
            PATH=str(apt / "postgresql/18/bin") + ":" + env["PATH"],
            LD_LIBRARY_PATH=str(apt / "x86_64-linux-gnu"),
        )
    target = "pb_drill_" + uuid.uuid4().hex

    def connect(db):
        return psycopg.connect(host=socket, user="pb_local", dbname=db, autocommit=True)

    source = settings.DATABASES["default"]["NAME"]
    with connect(source) as src, tempfile.TemporaryDirectory(dir=root / ".private") as wd:
        before = inventory(src)
        if not before["orders_artifact"]:
            raise SystemExit("No synthetic evidence")
        path = Path(wd) / "demo.dump"
        subprocess.run(
            ["pg_dump", "--format=custom", "--no-owner", "--file", path, source], env=env, check=True
        )
        with connect("postgres") as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target)))
            try:
                subprocess.run(
                    ["pg_restore", "--exit-on-error", "--no-owner", "-d", target, path],
                    env=env,
                    check=True,
                )
                with connect(target) as restored:
                    check(restored)
                    if before != inventory(restored):
                        raise RuntimeError("Restored snapshot did not match source")
                    if not restored.execute(
                        "SELECT count(*) FROM orders_order WHERE closed IS NOT NULL"
                    ).fetchone()[0]:
                        raise RuntimeError("A completed sample is required")
                    restored.execute(
                        "UPDATE orders_order SET closed=now()-interval '31 days' WHERE closed IS NOT NULL"
                    )
                    connection.close()
                    connection.settings_dict["NAME"] = target
                    try:
                        with connection.cursor() as cur:
                            cur.execute("SELECT current_database()")
                            if cur.fetchone()[0] != target:
                                raise RuntimeError("Drill target mismatch")
                        call_command("sweep")
                        if restored.execute(
                            "SELECT count(*) FROM orders_order o WHERE o.closed IS NOT NULL AND (o.step <> 'expired' OR octet_length(data)>0 OR EXISTS (SELECT 1 FROM orders_artifact a WHERE a.order_id=o.id))"
                        ).fetchone()[0]:
                            raise RuntimeError("Restored private content did not expire")
                    finally:
                        connection.close()
                    if before != inventory(src):
                        raise RuntimeError("Source changed during restore drill")
                    print(
                        json.dumps(
                            {
                                "result": "passed",
                                "scope": "local synthetic snapshot only",
                                "expired_in_restored_copy_only": True,
                                "rows": {k: len(v) for k, v in before.items()},
                            },
                            indent=2,
                        )
                    )
            finally:
                admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(target)))


if __name__ == "__main__":
    main()
