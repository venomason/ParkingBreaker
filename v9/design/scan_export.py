"""Render a standalone, synthetic ticket-flow demo. Only the transcription is simulated."""

from datetime import datetime
import json
import sys
from pathlib import Path
from django.conf import settings

root = Path(__file__).resolve().parents[1]
docs = root.parent / "docs/v9"
sys.path.insert(0, str(root))
settings.configure(MODE="demo", PROFILE_PATH=docs / "build-kit/issuers.la-metro.json")
from orders.policy import LA, NAMES, Stop, assess  # noqa: E402

now = datetime(2026, 12, 15, 10, tzinfo=LA)
base = dict(
    number="00123456",
    issued="2026-12-13",
    amount="68.00",
    document="parking_ticket",
    stage="initial",
    state="CA",
    conflict=False,
    notice=None,
)
cases = {}


def add(key, title, names, expected, **updates):
    facts = {**base, "agencies": names, **updates}
    try:
        result = assess(facts, now)[0]
    except Stop as reason:
        result = reason.code
    assert result == expected
    cases[key] = dict(title=title, printed=names, result=result, agency=NAMES.get(result, ""))


sm = ["City of Santa Monica Parking Services"]
add("clear", "Clear ticket", sm, "santa_monica")
add("typo", "One digit misread", sm, "santa_monica", number="00123458")
add("glare", "Glare on the name", [], "unreadable")
add("vendor", "Processor only", ["Citation Processing Center"], "unreadable")
add("dual", "Two agencies", ["City of Santa Monica", "City of Los Angeles"], "dual")
add("outside", "Outside coverage", ["City of Torrance"], "issuer")
add("sheriff", "Sheriff, role unclear", ["LASD"], "conflict", sheriff_processes=False)
add("outage", "Reader unavailable", sm, "santa_monica")
cases["outage"]["retry"] = True
doc = (docs / "FRONTEND-COMPARISON.html").read_text()
fonts = doc.split("<style>", 1)[1].split("*{box-sizing", 1)[0]


def asset(name):
    return doc.split(name + '="data:', 1)[1].split('"', 1)[0]


source = (root / "design/scan.html").read_text()
source = (
    source.replace("/* FONTS */", fonts)
    .replace("MARK", "data:" + asset("logo"))
    .replace("STAMP", "data:" + asset("art"))
    .replace("/* EXAMPLES */", json.dumps(cases, ensure_ascii=False))
)
assert "://" not in source and "fetch(" not in source
(docs / "TICKET-SCAN.html").write_text(source)
print(len(cases), "sample scenarios validated with v9 issuer rules")
