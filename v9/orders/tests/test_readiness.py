"""Failure cases for staging configuration and customer access."""

import json
import os
from datetime import timedelta
from unittest.mock import patch

from django.contrib.sessions.middleware import SessionMiddleware
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone

from orders import access
from orders.configuration import check_configuration, intake_open
from orders.models import Challenge, Order
from orders.policy import PRICES, PROFILES, Stop, service
from orders.views import DEMO

from .test_journey import commit, drain, setup_packet


def fixtures():
    plan = {
        "valid_until": (timezone.localdate() + timedelta(days=1)).isoformat(),
        "workdays": 1,
        "transit": 4,
        "buffer": 2,
        "cutoff": "14:30",
        "source": "synthetic",
        "closures": [],
    }
    schedules = {}
    for agency in PROFILES:
        schedules[agency] = {}
        for key in PRICES:
            try:
                schedules[agency][service(agency, key)] = plan
            except Stop:
                continue
    return {
        "PB_DEEPSEEK_API_KEY": "unused",
        "PB_DEEPSEEK_MODEL": "deepseek-synthetic",
        "PB_OCR_PERMITTED": "yes",
        "PB_STRIPE_KEY": "sk_test_fake",
        "PB_STRIPE_PUBLIC": "pk_test_fake",
        "PB_STRIPE_WEBHOOK": "one",
        "PB_POSTALFORM_KEY": "pf_test_fake",
        "PB_POSTALFORM_WEBHOOK": "two",
        "PB_UPLOAD_HOSTS": "uploads.example.invalid",
        "PB_MAX_POSTAGE_CENTS": "1000",
        "PB_SUPPORT": "help@example.invalid",
        "PB_FROM": "test@example.invalid",
        "PB_SMTP_HOST": "example.invalid",
        "PB_SMTP_USER": "sample",
        "PB_SMTP_PASSWORD": "synthetic",
        "PB_STAFF_GATE": "g" * 64,
        "PB_MAIL_PROVIDER": "postalform",
        "PB_TIMING": json.dumps(schedules),
        "PB_TEST_RECIPIENTS": "sample@example.invalid",
    }


@override_settings(MODE="test", HOSTED=True, INTAKE=True, AUTHORIZATIONS=True, DISPATCH=True)
class ProviderPrerequisites(TestCase):
    def test_wrong_modes_and_incomplete_sender(self):
        config = fixtures()
        self.assertFalse(any(check_configuration("test", config).values()))
        for key, bad in (
            ("STRIPE_KEY", "sk_live_dummy"),
            ("STRIPE_PUBLIC", "pk_live_dummy"),
            ("POSTALFORM_KEY", "pf_live_dummy"),
            ("MAX_POSTAGE_CENTS", "0"),
            ("TIMING", "{}"),
            ("OCR_PERMITTED", "no"),
            ("UPLOAD_HOSTS", "*.example.org"),
            ("STAFF_GATE", "short"),
            ("TEST_RECIPIENTS", "anyone"),
            ("STRIPE_WEBHOOK", "two"),
        ):
            with self.subTest(key=key), patch.dict(os.environ, {**config, "PB_" + key: bad}):
                checks = check_configuration("test", os.environ)
                self.assertIn(key, checks["invalid_setting_names"])
                self.assertNotIn("dummy", json.dumps(checks))
                self.assertFalse(intake_open())
                self.assertEqual(self.client.post("/orders/").status_code, 503)
        self.assertFalse(Order.objects.exists())

    def test_operator_return_address_is_forbidden_and_customer_address_is_per_order(self):
        from orders.configuration import return_address

        config = fixtures()
        checks = check_configuration("test", config)
        self.assertNotIn("RETURN_ADDRESS", checks["missing_setting_names"])
        for value in (
            "{}",
            "[]",
            json.dumps(
                {
                    "name": "Neural Draft LLC",
                    "line1": "1 Business Way",
                    "city": "San Francisco",
                    "state": "CA",
                    "postal_code": "94107",
                }
            ),
        ):
            with (
                self.subTest(value=value),
                patch.dict(os.environ, {**config, "PB_RETURN_ADDRESS": value}),
            ):
                checks = check_configuration("test", os.environ)
                self.assertIn("RETURN_ADDRESS", checks["invalid_setting_names"])
                self.assertFalse(intake_open())

        driver = {
            "name": "Alex Rivera",
            "street": "123 Sample Street",
            "unit": "4B",
            "city": "Santa Monica",
            "state": "CA",
            "zip": "90401",
        }
        self.assertEqual(
            return_address(driver),
            {
                "name": "Alex Rivera",
                "line1": "123 Sample Street",
                "line2": "4B",
                "city": "Santa Monica",
                "state": "CA",
                "postal_code": "90401",
            },
        )
        with self.assertRaises(ValueError):
            return_address({**driver, "name": "Neural Draft LLC"})
        with self.assertRaises(ValueError):
            return_address({**driver, "street": "Neural Draft LLC"})
        with self.assertRaises(ValueError):
            return_address({**driver, "city": "Parking Breaker LA"})
        with self.assertRaises(ValueError):
            return_address({**driver, "zip": ""})

    def test_expired_route_does_not_mark_all_valid(self):
        config = fixtures()
        timetable = json.loads(config["PB_TIMING"])
        timetable["ladot"]["certified"]["valid_until"] = "2020-01-01"
        config["PB_TIMING"] = json.dumps(timetable)
        checks = check_configuration("test", config)
        self.assertEqual(checks["unverified_schedules"], ["ladot.certified"])
        with patch.dict(os.environ, config):
            self.assertTrue(intake_open())
        for k in ("STRIPE_KEY", "STRIPE_PUBLIC", "POSTALFORM_KEY"):
            config["PB_" + k] = config["PB_" + k].replace("_test_", "_live_")
        with override_settings(MODE="live"), patch.dict(os.environ, config):
            self.assertFalse(intake_open())

    def test_mail_failure_is_visible_and_code_revoked(self):
        request = RequestFactory().post("/")
        SessionMiddleware(lambda req: None).process_request(request)
        o = Order.objects.create()
        with (
            patch.dict(os.environ, fixtures()),
            patch("orders.access.send_mail", side_effect=[OSError, 1]) as send,
        ):
            self.assertFalse(access.challenge(request, o, "blocked@example.invalid", "verify"))
            self.assertFalse(send.called)
            with self.captureOnCommitCallbacks(execute=True):
                self.assertTrue(access.challenge(request, o, DEMO["email"], "verify"))
            self.assertTrue(Challenge.objects.get().consumed)
            self.assertTrue(request.session["email_failed:" + str(o.pk)])
            self.assertTrue(o.events.filter(code="access_email_failed").exists())
            with self.captureOnCommitCallbacks(execute=True):
                self.assertTrue(access.challenge(request, o, DEMO["email"], "verify"))
            self.assertNotIn("email_failed:" + str(o.pk), request.session)
            self.assertEqual(Challenge.objects.filter(consumed=False).count(), 1)


class PrivateStatus(TestCase):
    def test_two_open_tickets_can_verify_independently(self):
        urls = []
        for city in ["santa_monica", "pasadena"]:
            url = self.client.post("/orders/", {"sample": city}).url
            self.client.post(url + "facts/", {"confirm": "yes", "revision": "1"})
            self.client.post(url + "details/", dict(**DEMO, attested="on", revision=1))
            urls.append(url)
        for url in urls:
            oid = url.split("/")[2]
            code = self.client.session["sample_code:" + oid]
            self.assertContains(self.client.get(url), code)
            self.client.post(url + "verify/", {"revision": 1, "code": code})
            self.client.post(url + "statement/", {"revision": 1, "choice": "original"})
            self.assertEqual(Order.objects.get(pk=oid).step, "preview")
            self.assertNotIn("sample_code:" + oid, self.client.session)

    def test_uncertainty_does_not_imply_submission_or_collection(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        with patch("orders.providers.send", side_effect=TimeoutError):
            drain()
        page = self.client.get(url)
        self.assertContains(page, "checking whether your packet was sent")
        self.assertContains(page, "Temporary hold")
        self.assertContains(page, "You approved the packet", count=1)
        self.assertNotContains(page, "Service fee charged")
        self.assertNotContains(page, "Accepted by the mailing service")
        self.assertNotContains(page, "$0.00 charged")

    def test_history_excludes_internal_references_and_deduplicates_polls(self):
        url, o = setup_packet(self.client)
        commit(self.client, url, o)
        drain()
        for _ in range(3):
            o.events.create(code="track_accepted")
        o.events.create(code="unlisted_secret")
        response = self.client.get(url)
        self.assertContains(response, "Accepted by the mailing service", count=1)
        self.assertContains(response, "Service fee charged", count=1)
        self.assertNotContains(response, "unlisted_secret")
