"""Offline provenance tests for office evidence and the California calendar."""

import copy
from datetime import date, datetime, timedelta
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings

from orders import offices
from orders.business_calendar import (
    CA_STATE_HOLIDAYS,
    business_days_remaining,
    is_business_day,
)
from orders.models import OfficeCheck
from orders.policy import LA, PIN, PROFILES, Stop

CITY = "santa_monica"
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=LA)


def inspection(issuer=CITY):
    profile = PROFILES[issuer]
    return {
        "issuer": issuer,
        "pin": PIN,
        "quote": " ".join(profile["mail"]["lines"]),
        "sources": [
            {"url": url, "document": "1" * 64, "section": section}
            for url, section in zip(profile["review_sources"], offices.REVIEWED[issuer], strict=True)
        ],
    }


def evidence(issuer=CITY, checked=None):
    return {
        **inspection(issuer),
        "kind": "official",
        "checked": (checked or NOW).isoformat(),
    }


class QuoteAndFreshnessTests(SimpleTestCase):
    def test_quote_is_exact_with_only_curly_apostrophe_equivalence(self):
        expected = " ".join(PROFILES[CITY]["mail"]["lines"])
        self.assertTrue(offices.matches(CITY, expected))
        lasd = " ".join(PROFILES["lasd"]["mail"]["lines"])
        self.assertTrue(offices.matches("lasd", lasd))
        self.assertTrue(offices.matches("lasd", lasd.replace("'", "’")))
        for bad in (
            expected + " extra",
            " " + expected,
            expected + " ",
            expected.replace(" ", "  ", 1),
            expected + "\n",
            "",
            None,
            42,
        ):
            with self.subTest(bad=bad):
                self.assertFalse(offices.matches(CITY, bad))
        self.assertFalse(offices.matches("unknown", expected))

    def test_fresh_uses_la_midnight_or_24_hours(self):
        late = datetime(2026, 12, 16, 23, 59, tzinfo=LA)
        self.assertFalse(offices.fresh(late, late + timedelta(minutes=2)))
        start = datetime(2026, 12, 17, 0, 0, 30, tzinfo=LA)
        self.assertTrue(offices.fresh(start, datetime(2026, 12, 17, 23, 59, 59, tzinfo=LA)))
        self.assertFalse(offices.fresh(start, start + timedelta(hours=24)))
        self.assertFalse(offices.fresh(start, start - timedelta(seconds=1)))
        self.assertFalse(offices.fresh(datetime(2026, 12, 17, 1, 0), NOW))
        self.assertFalse(offices.fresh("not a datetime", NOW))


@override_settings(MODE="live")
class OfficeProvenanceTests(SimpleTestCase):
    def assert_refused(self, proof, now=NOW):
        with (
            patch("orders.offices.timezone.now", return_value=now),
            self.assertRaises(Stop) as exc,
        ):
            offices.validate(CITY, proof)
        self.assertEqual(exc.exception.code, "source")

    def test_valid_official_evidence_and_pinned_sources(self):
        proof = evidence(checked=NOW - timedelta(hours=1))
        with patch("orders.offices.timezone.now", return_value=NOW):
            offices.validate(CITY, proof)
            offices.validate(CITY, proof, official=True)
        self.assertTrue(offices.valid_sources(CITY, proof["sources"]))
        self.assertEqual(offices.pinned_urls(CITY), tuple(PROFILES[CITY]["review_sources"]))

    def test_url_section_document_and_quote_mismatches_refused(self):
        mutations = [
            lambda p: p["sources"][0].__setitem__("url", "https://evil.example/review.htm"),
            lambda p: p["sources"][0].__setitem__("section", "0" * 64),
            lambda p: p["sources"][0].__setitem__("document", "A" * 64),
            lambda p: p["sources"][0].__setitem__("document", "1" * 63),
            lambda p: p["sources"][0].__setitem__("document", "g" * 64),
            lambda p: p["sources"].pop(),
            lambda p: p["sources"].append(copy.deepcopy(p["sources"][-1])),
            lambda p: p["sources"].reverse(),
            lambda p: p.__setitem__("quote", p["quote"] + " extra"),
            lambda p: p.__setitem__("quote", " " + p["quote"]),
            lambda p: p.__setitem__("kind", "sample"),
            lambda p: p.__setitem__("pin", "x"),
            lambda p: p.__setitem__("issuer", "lasd"),
            lambda p: p.pop("checked"),
            lambda p: p.pop("sources"),
            lambda p: p.__setitem__("checked", "not-a-date"),
            lambda p: p.__setitem__("checked", "2026-12-17T12:00:00"),
        ]
        for mutate in mutations:
            proof = evidence(checked=NOW - timedelta(hours=1))
            mutate(proof)
            with self.subTest(proof=proof):
                self.assert_refused(proof)

    def test_stale_and_future_evidence_refused(self):
        for checked in (
            NOW - timedelta(hours=24),
            NOW + timedelta(seconds=1),
            datetime(2026, 12, 16, 23, 59, tzinfo=LA),
        ):
            with self.subTest(checked=checked):
                self.assert_refused(evidence(checked=checked))

    def test_inspect_rejects_unpinned_or_mismatched_source_hashes(self):
        profile = PROFILES[CITY]
        quote = " ".join(profile["mail"]["lines"])
        anchor = "You can request an Initial Review by writing to the following address: "
        shaped = f"{offices.SM_START} {anchor}{quote} Write a letter {offices.SM_END}"
        rows = [
            ("https://evil.example/review.htm", "1" * 64, shaped),
            (profile["review_sources"][0], "2" * 64, shaped),
        ]
        for row in rows:
            with (
                self.subTest(row=row),
                patch(
                    "orders.sources.source_text",
                    return_value=iter([row, (profile["review_sources"][1], "1" * 64, "x")]),
                ),
                self.assertRaises(Stop),
            ):
                offices.inspect(CITY)


@override_settings(MODE="live")
class OfficeCheckProvenanceTests(TestCase):
    def test_check_validates_before_caching_and_invalidates_bad_evidence(self):
        with (
            patch("orders.offices.timezone.now", return_value=NOW),
            patch.object(offices, "inspect", return_value=inspection()),
        ):
            proof = offices.intake(CITY)
        self.assertEqual(proof["kind"], "official")
        self.assertEqual(proof["checked"], NOW.isoformat())
        row = OfficeCheck.objects.get(issuer=CITY)
        self.assertEqual(row.evidence["sources"], inspection()["sources"])

        bad = inspection()
        bad["sources"][0]["document"] = "not-a-hash"
        with (
            patch("orders.offices.timezone.now", return_value=NOW),
            patch.object(offices, "inspect", return_value=bad),
            self.assertRaises(Stop),
        ):
            offices.check(CITY, force=True)
        row.refresh_from_db()
        self.assertFalse(row.evidence)
        self.assertIsNone(row.checked)
        self.assertIsNotNone(row.retry_after)

    def test_confirm_current_and_before_effect_refuse_changed_document_hash(self):
        with (
            patch("orders.offices.timezone.now", return_value=NOW),
            patch.object(offices, "inspect", return_value=inspection()),
        ):
            original = offices.intake(CITY)
        altered = copy.deepcopy(original)
        altered["sources"][0]["document"] = "2" * 64
        with patch("orders.offices.timezone.now", return_value=NOW), self.assertRaises(Stop):
            offices.confirm_current(CITY, altered)

        changed = inspection()
        changed["sources"][0]["document"] = "2" * 64
        with (
            patch("orders.offices.timezone.now", return_value=NOW),
            patch.object(offices, "inspect", return_value=changed),
            self.assertRaises(Stop),
        ):
            offices.before_effect(CITY, original, "send")


class CalendarTests(SimpleTestCase):
    def test_known_california_holidays_2026_and_2027(self):
        expected = {
            date(2026, 1, 1),
            date(2026, 1, 19),
            date(2026, 2, 16),
            date(2026, 3, 31),
            date(2026, 5, 25),
            date(2026, 7, 3),
            date(2026, 9, 7),
            date(2026, 11, 11),
            date(2026, 11, 26),
            date(2026, 11, 27),
            date(2026, 12, 25),
            date(2027, 1, 1),
            date(2027, 1, 18),
            date(2027, 2, 15),
            date(2027, 3, 31),
            date(2027, 5, 31),
            date(2027, 7, 5),
            date(2027, 9, 6),
            date(2027, 11, 11),
            date(2027, 11, 25),
            date(2027, 11, 26),
            date(2027, 12, 24),
            date(2027, 12, 31),
        }
        self.assertEqual(CA_STATE_HOLIDAYS, frozenset(expected))
        for day in expected:
            self.assertFalse(is_business_day(day))
        for day in (
            date(2026, 7, 4),
            date(2026, 7, 5),
            date(2027, 12, 25),
            date(2027, 12, 26),
        ):
            self.assertFalse(is_business_day(day))
        for day in (
            date(2026, 1, 2),
            date(2026, 7, 6),
            date(2027, 1, 4),
            date(2027, 12, 23),
            date(2027, 12, 27),
        ):
            self.assertTrue(is_business_day(day))
        extra = frozenset({date(2026, 7, 6)})
        self.assertFalse(is_business_day(date(2026, 7, 6), extra))

    def test_year_boundaries_and_business_day_counting(self):
        self.assertEqual(business_days_remaining(date(2026, 12, 30), date(2027, 1, 4)), 2)
        self.assertEqual(business_days_remaining(date(2026, 12, 31), date(2027, 1, 4)), 1)
        self.assertEqual(business_days_remaining(date(2026, 12, 31), date(2027, 1, 1)), 0)
        self.assertEqual(business_days_remaining(date(2026, 7, 2), date(2026, 7, 6)), 1)
        self.assertEqual(business_days_remaining(date(2027, 12, 23), date(2027, 12, 27)), 1)
        self.assertEqual(
            business_days_remaining(date(2026, 7, 2), date(2026, 7, 6), frozenset({date(2026, 7, 6)})),
            0,
        )
        for intake in (date(2026, 12, 31), date(2027, 1, 5)):
            self.assertEqual(business_days_remaining(intake, intake), 0)
            self.assertEqual(business_days_remaining(intake, intake - timedelta(days=1)), 0)
