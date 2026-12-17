"""Explicit browser test in Django's disposable test database. No provider connections."""

import base64
import json
import os
import re
import subprocess
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core import mail
from django.test import override_settings
from django.utils import timezone

from orders.models import Action, Order
from orders.policy import Stop
from orders.tests.test_journey import drain
from orders.tests.test_policy import BASIC
from orders.views import DEMO
from qa.fixtures import ticket_png
from qa.release import candidate_id


@override_settings(
    MODE="test",
    INTAKE=True,
    AUTHORIZATIONS=True,
    DISPATCH=True,
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
)
class Checkout(StaticLiveServerTestCase):
    host = "127.0.0.1"

    def test_mobile_upload_to_receipt(self):
        engine = os.getenv("PB_BROWSER", "chromium")
        if engine not in ("chromium", "webkit", "firefox"):
            raise ValueError("Unknown browser")
        destination = Path("output/playwright") / engine
        destination.mkdir(parents=True, exist_ok=True)
        candidate = candidate_id()
        result_file = destination / "checkout.json"
        result_file.unlink(missing_ok=True)
        issued = timezone.localdate().isoformat()
        facts = dict(BASIC, issued=issued, notice=None, contest_address="")
        data = base64.b64encode(ticket_png("santa_monica", issued, BASIC["number"], "$64.00")).decode()
        estimate = {
            "valid_until": "2099-01-01",
            "source": "synthetic",
            "closures": [],
            "workdays": 1,
            "buffer": 2,
            "transit": 4,
            "cutoff": "14:00",
        }
        calls = []

        def payment(o, d, a):
            calls.append(a.kind)
            if a.kind == "authorize":
                return {"status": "needs_card", "pi": "test", "client_secret": "dummy"}
            if a.kind == "verify":
                return {
                    "status": "authorized",
                    "pi": "test",
                    "expires": timezone.now() + timedelta(days=5),
                }
            if a.kind == "capture" and o.mail == "accepted":
                return {"status": "captured"}
            raise AssertionError("Unexpected payment effect")

        with (
            patch.dict(
                os.environ,
                PB_MAIL_PROVIDER="lob",
                PB_LOB_KEY="test_fixture",
                PB_MAX_POSTAGE_CENTS="1500",
                PB_RETURN_ADDRESS=json.dumps(
                    {
                        "name": "TEST ONLY",
                        "line1": "185 Berry St",
                        "city": "San Francisco",
                        "state": "CA",
                        "postal_code": "94107",
                    }
                ),
                PB_TIMING=json.dumps({"santa_monica": {"standard": estimate}}),
                PB_STRIPE_PUBLIC="pk_test_dummy",
            ),
            patch("orders.reader.extract", side_effect=[Stop("reader"), facts]) as reader,
            patch("orders.providers.pay", side_effect=payment),
            patch(
                "orders.providers.send", return_value={"status": "accepted", "mail_id": "sample"}
            ) as send,
            subprocess.Popen(
                ["node", "qa/checkout.mjs", self.live_server_url, engine],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                text=True,
            ) as browser,
        ):

            def communicate(msg):
                browser.stdin.write(json.dumps(msg) + "\n")
                browser.stdin.flush()

            def expect(msg):
                self.assertEqual(browser.stdout.readline().strip(), msg)

            try:
                communicate({"data": data, "fields": DEMO})
                expect("retry")
                drain()
                self.assertEqual(reader.call_count, 1)
                communicate("ok")
                expect("facts")
                drain()
                self.assertEqual(reader.call_count, 2)
                communicate("ok")
                expect("verify")
                self.assertEqual(len(mail.outbox), 1)
                communicate(re.search(r"code is (\d{6})", mail.outbox[0].body).group(1))
                expect("approved")
                drain()
                self.assertEqual(calls, ["authorize"])
                send.assert_not_called()
                communicate("ok")
                expect("confirmed")
                Action.objects.filter(kind="verify").update(next_check=timezone.now())
                drain()
                self.assertEqual(calls, ["authorize", "verify", "capture"])
                self.assertEqual(send.call_count, 1)
                self.assertEqual(Order.objects.get().step, "receipt")
                communicate("ok")
                self.assertEqual(browser.wait(timeout=25), 0)
            finally:
                if browser.poll() is None:
                    browser.terminate()
        self.assertEqual(candidate, candidate_id())
        result_file.write_text(
            json.dumps(
                {
                    "candidate": candidate_id(),
                    "engine": engine,
                    "scope": "local test database, mock OCR, email, Stripe and mail",
                    "reader_calls": reader.call_count,
                    "payments": calls,
                    "mail_calls": send.call_count,
                    "result": "pass",
                },
                indent=2,
            )
            + "\n"
        )
