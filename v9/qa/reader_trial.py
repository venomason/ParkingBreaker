"""Offline legibility check on seven fixed fictional citations. No persisted orders or uploads."""

import argparse
import json
import re
import subprocess
from datetime import UTC, datetime

from ops.provider_status import PAUSE
from qa.fixtures import _agency_label, ticket_png
from qa.release import candidate_id

CASES = ("santa_monica", "lasd", "pasadena", "beverly_hills", "ladot", "torrance", "dual")

NUMBER = "0001987"
ISSUED = "2026-12-15"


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


def run():
    rows = []
    for name in CASES:
        if PAUSE.exists():
            raise SystemExit("Paused")
        raw = sample(name)
        row = {"sample": name}
        rows.append(row)
        facts = offline(raw)
        expected = ["lasd", "santa_monica"] if name == "dual" else [name]
        row["names_exact"] = sorted(map(_norm, facts["agencies"])) == sorted(
            _norm(_agency_label(x)) for x in expected
        )
        row["core_exact"] = all(
            facts.get(k) == v
            for k, v in {"number": NUMBER, "issued": ISSUED, "amount": "68.00"}.items()
        )
        row["plate_exact"] = facts.get("plate") == "TEST001"
    return {
        "candidate": candidate_id(),
        "time": datetime.now(UTC).isoformat(),
        "engine": "tesseract-psm11",
        "synthetic_only": True,
        "results": rows,
        "release_authority": False,
    }


def _norm(value):
    from orders.policy import norm

    return norm(value)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--offline", action="store_true", required=True)
    p.parse_args()
    print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()
