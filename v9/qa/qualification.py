"""Collate only matching local simulations and external sandbox receipts. No release authority."""

import hashlib
import json

from qa.release import ROOT, candidate_id

OUTPUT = ROOT / "output"
EVIDENCE = OUTPUT / "evidence"


def collect():
    current = candidate_id()
    receipts = {}
    gaps = []

    def check(path, predicate):
        name = path.relative_to(OUTPUT).as_posix()
        try:
            raw = path.read_bytes()
            data = json.loads(raw)
            if data["candidate"] != current or not predicate(data):
                raise ValueError
            receipts[name] = hashlib.sha256(raw).hexdigest()
        except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError):
            gaps.append(name)

    def verified(report):
        names = (
            "tests.log",
            "matrix.json",
            "print.json",
            "candidate.txt",
            "tls.json",
            "hosted.log",
            "queue.json",
            "readiness.json",
        )
        return all(
            hashlib.sha256((EVIDENCE / name).read_bytes()).hexdigest() == report["sha256"][name]
            for name in names
        )

    check(EVIDENCE / "verification.json", verified)
    for engine in ("chromium", "firefox", "webkit"):
        folder = OUTPUT / "playwright" / engine
        check(
            folder / "journey.json",
            lambda d, engine=engine: (
                d["engine"] == engine
                and d["errors"] == d["reports"] == []
                and len(d["results"]) == 6
                and {r[1] for r in d["results"]}
                == {"santa_monica", "lasd", "pasadena", "beverly_hills", "ladot", "torrance"}
            ),
        )
        check(
            folder / "checkout.json",
            lambda d, engine=engine: (
                d["engine"] == engine
                and d["result"] == "pass"
                and d["payments"] == ["authorize", "verify", "capture"]
                and d["mail_calls"] == 1
                and d["reader_calls"] == 2
            ),
        )
    for tier, price, pages in (("P2300", 2300, 3), ("P3000", 3000, 4)):
        check(
            EVIDENCE / f"provider-{tier}.json",
            lambda d, tier=tier, price=price, pages=pages: (
                d["result"] == "passed"
                and d["tier"] == tier
                and d["price_cents"] == price
                and d["proof_pages"] == pages
                and d["issuer"] == "santa_monica"
                and d["stripe_mode"] == d["lob_mode"] == "test"
                and all(
                    d[k] is True
                    for k in (
                        "manual_hold",
                        "lob_rendered",
                        "capture_confirmed",
                        "full_refund_confirmed",
                        "matching_operation",
                    )
                )
            ),
        )
    return {
        "candidate": current,
        "scope": "Browser simulations, offline verification and Santa Monica sandbox only",
        "complete": not gaps,
        "missing_failed_or_stale": gaps,
        "sha256": receipts,
    }


if __name__ == "__main__":
    result = collect()
    (EVIDENCE / "qualification.json").write_text(json.dumps(result, indent=2) + "\n")
    print("Matched", len(result["sha256"]), "receipts.", result["missing_failed_or_stale"])
    raise SystemExit(int(not result["complete"]))
