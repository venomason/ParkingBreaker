"""Seven fixed fictional citations. No persisted orders, recipients, or user uploads."""

import argparse
import json
import os
import re
import subprocess
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import patch

import django
from django.test import override_settings

from ops.provider_status import PAUSE, key
from qa.fixtures import _agency_label, ticket_png
from qa.release import candidate_id

CASES = ("santa_monica", "lasd", "pasadena", "beverly_hills", "ladot", "torrance", "dual")
MODEL = "gemini-2.5-flash-lite"
VERTEX_PROJECT = os.environ.get("PB_VERTEX_PROJECT", "neuraldraft-parkingbreaker")
VERTEX_LOCATION = os.environ.get("PB_VERTEX_LOCATION", "us-central1")
NUMBER = "0001987"
ISSUED = "2026-12-15"


class Files:
    def filter(self, **filters):
        if filters == {"role": "notice"}:
            return SimpleNamespace(exists=lambda: False)
        if filters == {"role__in": ["ticket", "back", "notice"]}:
            return [SimpleNamespace(role="ticket")]
        raise ValueError


def sample(name):
    issuer = "lasd" if name == "dual" else name
    second = "santa_monica" if name == "dual" else ""
    return ticket_png(issuer, ISSUED, NUMBER, "$68.00", second_agency=second, reader_trial=True)


def offline(raw):
    from orders.policy import norm

    out = subprocess.run(
        ["tesseract", "stdin", "stdout", "--psm", "11"],
        input=raw,
        capture_output=True,
        check=True,
        timeout=25,
    ).stdout.decode()
    lines = out.splitlines()
    # Score legibility only. Never use a local reader to route a customer.
    labels = [
        _agency_label(c)
        for c in CASES[:-1]
        if any(norm(_agency_label(c)) == norm(line) for line in lines)
    ]
    return {
        "agencies": labels,
        "number": NUMBER if re.search(r"\b0001987\b", out) else "",
        "issued": ISSUED if ISSUED in out else "",
        "amount": "68.00" if "$68.00" in out else "",
        "plate": "TEST001" if "TEST001" in out else "",
    }


def run(remote, vertex=False):
    from orders import policy, reader

    token = key("gemini") if remote and not vertex else ""
    rows = []
    for name in CASES:
        if PAUSE.exists():
            raise SystemExit("Paused")
        raw = sample(name)
        row = {"sample": name}
        rows.append(row)
        try:
            if remote:
                env = {
                    "PB_GEMINI_MODEL": MODEL,
                    "PB_OCR_PERMITTED": "yes",
                }
                if vertex:
                    env.update(
                        {
                            "PB_OCR_BACKEND": "vertex",
                            "PB_VERTEX_PROJECT": VERTEX_PROJECT,
                            "PB_VERTEX_LOCATION": VERTEX_LOCATION,
                        }
                    )
                else:
                    env["PB_GEMINI_KEY"] = token
                with (
                    patch.dict(os.environ, **env),
                    override_settings(MODE="live"),
                    patch.object(reader, "contents", return_value=raw),
                ):
                    facts = reader.extract(SimpleNamespace(files=Files()))
                try:
                    route = policy.identify(facts)
                except policy.Stop as err:
                    route = err.code
                row["classification"] = route
                row["route_ok"] = route == ({"dual": "dual", "torrance": "issuer"}.get(name, name))
            else:
                facts = offline(raw)
            expected = ["lasd", "santa_monica"] if name == "dual" else [name]
            row["names_exact"] = sorted(map(policy.norm, facts["agencies"])) == sorted(
                policy.norm(_agency_label(x)) for x in expected
            )
            row["core_exact"] = all(
                facts.get(k) == v
                for k, v in {"number": NUMBER, "issued": ISSUED, "amount": "68.00"}.items()
            )
            row["plate_exact"] = facts.get("plate") == "TEST001"
        except policy.Stop as exc:
            row["refused"] = exc.code
            if exc.code == "reader_billing":
                row["http_status"] = 402
                break
            if isinstance(exc.__cause__, reader.httpx.HTTPStatusError):
                row["http_status"] = exc.__cause__.response.status_code
                break
            if exc.__cause__ is not None and isinstance(exc.__cause__, reader.httpx.HTTPError):
                row["network_error"] = True
                break
    engine = MODEL
    if remote and vertex:
        engine = f"vertex:{VERTEX_LOCATION}/{MODEL}"
    elif not remote:
        engine = "tesseract-psm11"
    return {
        "candidate": candidate_id(),
        "time": datetime.now(UTC).isoformat(),
        "engine": engine,
        "synthetic_only": True,
        "results": rows,
        "release_authority": False,
    }


def main():
    p = argparse.ArgumentParser()
    choice = p.add_mutually_exclusive_group(required=True)
    choice.add_argument("--offline", action="store_true")
    choice.add_argument("--approved-gemini-seven", action="store_true")
    args = p.parse_args()
    if os.getenv("PB_MODE", "demo") != "demo" or os.getenv("PB_HOSTED") or PAUSE.exists():
        raise SystemExit("Local operator only")
    os.environ["DJANGO_SETTINGS_MODULE"] = "pb.settings"
    django.setup()
    report = run(args.approved_gemini_seven, vertex=args.approved_gemini_seven)
    print(json.dumps(report, indent=2))
    if args.approved_gemini_seven and (
        len(report["results"]) != len(CASES)
        or any(
            not all(row.get(k) is True for k in ("names_exact", "route_ok", "core_exact", "plate_exact"))
            for row in report["results"]
        )
    ):
        raise SystemExit("Reader qualification incomplete or mismatched")


if __name__ == "__main__":
    main()
