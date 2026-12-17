import json
import os
from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase, override_settings

from orders.business_calendar import business_days_remaining
from orders.policy import INTAKE_MIN_BUSINESS_DAYS, LA, Stop, assess, live_guard, timing, validate

MOMENT = datetime(2026, 6, 1, 10, tzinfo=LA)
BASIC = {
    "agencies": ["City of Santa Monica"],
    "number": "0001987",
    "amount": "64.00",
    "issued": "2026-06-01",
    "stage": "initial",
    "document": "parking_ticket",
    "conflict": False,
    "sources": {
        key: ["ticket", 1, s]
        for key, s in (
            ("agencies", "City of Santa Monica"),
            ("number", "0001987"),
            ("issued", "Date issued"),
            ("amount", "$64.00"),
        )
    },
}


class Rules(SimpleTestCase):
    def reject(self, code, **changes):
        with self.assertRaises(Stop) as exc:
            assess({**BASIC, **changes}, MOMENT)
        self.assertEqual(exc.exception.code, code)

    def test_printed_role(self):
        for name in (
            "City of Torrance",
            "Torrance",
            "Santa Monica College",
            "Pasadena, Texas",
            "City of Long Beach",
            "90210",
            "312 W. 2nd",
            "Los Angeles",
            "CHP",
            "Parking Violations Bureau",
            "LAPD",
        ):
            with self.subTest(name=name):
                self.reject("issuer", agencies=[name])
        self.reject("conflict", agencies=["City of Pasadena"], state="TX")
        self.reject("conflict", agencies=["LASD"])
        self.reject("dual", agencies=["CHP", "LASD"], sheriff_processes=True)
        self.reject("dual", agencies=["City of Los Angeles", "City of Santa Monica"])
        self.reject("conflict", conflict=True)
        for vendor in ["Conduent", "Citation Processing Center", "Data Ticket", "Duncan"]:
            valid = {**BASIC, "agencies": ["LADOT", vendor, "City of Los Angeles"]}
            self.assertEqual(assess(valid, MOMENT)[0], "ladot")

    def test_missing(self):
        for field in ["agencies", "number", "issued", "amount"]:
            with self.subTest(field=field):
                self.reject("unreadable", **{field: None})
        for amt in ("-1.00", "19", "0.00", "NaN", "1,234.56"):
            self.reject("unreadable", amount=amt)
        self.reject("unreadable", issued="2026-02-29")
        self.reject("stage", stage="paid")
        self.reject("stage", document="hearing")

    def test_clocks(self):
        self.assertEqual(assess(BASIC, MOMENT)[1], date(2026, 6, 22))
        notice = {
            "number": BASIC["number"],
            "agency": BASIC["agencies"][0],
            "mailed": "2026-03-20",
            "first": True,
        }
        april = datetime(2026, 4, 15, 10, tzinfo=LA)
        notice = {**notice, "mailed": "2026-04-10"}
        f = dict(BASIC, issued="2026-03-01", notice=notice)
        self.assertEqual(assess(f, april)[1], date(2026, 4, 24))
        for changes in (
            {"first": False},
            {"mailed": ""},
            {"number": "other"},
            {"agency": "LADOT"},
            {"mailed": "2026-06-30"},
        ):
            self.reject("notice", notice={**notice, **changes})

    def test_midnight_dst(self):
        for month, day in ((3, 1), (11, 1)):
            local = datetime(2026, month, day, 0, 1, tzinfo=LA)
            check = datetime(2025, 11, 10, 12, tzinfo=LA)
            facts = dict(BASIC, issued="2025-11-01")
            self.assertEqual(assess(facts, check)[1], date(2025, 11, 22))
            future = dict(BASIC, issued=local.date().isoformat())
            with self.assertRaises(Stop):
                assess(future, local - timedelta(minutes=2))

    def test_exact_cutoff_and_weekend(self):
        self.assertEqual(
            timing(BASIC, "P2300", MOMENT.replace(hour=13, minute=59))["projected_send"], "2026-06-02"
        )
        late = timing(BASIC, "P2300", MOMENT.replace(hour=15))["projected_send"]
        early = timing(BASIC, "P2300", MOMENT.replace(hour=13, minute=59))["projected_send"]
        self.assertLessEqual(early, late)
        monday = MOMENT.replace(day=8)
        self.assertEqual(
            timing(BASIC, "P2300", monday.replace(hour=13, minute=59))["projected_send"],
            timing(BASIC, "P2300", monday.replace(hour=10))["projected_send"],
        )

    @override_settings(MODE="test")
    def test_closure_and_missing_estimate(self):
        spec = {
            "cutoff": "14:00",
            "workdays": 1,
            "closures": ["2026-06-02"],
            "valid_until": "2027-01-01",
            "source": "test",
            "transit": 5,
            "buffer": 2,
        }
        with patch.dict(os.environ, PB_TIMING=json.dumps({"santa_monica": {"standard": spec}})):
            self.assertEqual(timing(BASIC, "P2300", MOMENT)["projected_send"], "2026-06-03")
            with self.assertRaises(Stop):
                timing(BASIC, "P3000", MOMENT)

    def test_tamper_and_live(self):
        raw = settings.PROFILE_PATH.read_bytes()
        for target, replacement in [(b"30247", b"30420"), (b"515214", b"515213"), (b"2300", b"1600")]:
            with self.assertRaises(ImproperlyConfigured):
                validate(raw.replace(target, replacement))
        with override_settings(MODE="live"), self.assertRaises(ImproperlyConfigured):
            live_guard()

    @override_settings(MODE="live")
    def test_intake_business_day_gate(self):
        self.assertEqual(INTAKE_MIN_BUSINESS_DAYS, 12)
        for remaining, day in ((11, 16), (12, 17), (13, 18)):
            end = date(2026, 6, day)
            self.assertEqual(business_days_remaining(MOMENT.date(), end), remaining)
            facts = dict(BASIC, issued=(end - timedelta(days=21)).isoformat())
            if remaining < 12:
                self.reject("dead_ticket", issued=facts["issued"])
            else:
                self.assertEqual(assess(facts, MOMENT), ("santa_monica", end))
        self.reject(
            "dead_ticket",
            issued="2026-04-01",
            notice={
                "agency": "City of Santa Monica",
                "number": BASIC["number"],
                "mailed": "2026-06-01",
                "first": True,
            },
        )
