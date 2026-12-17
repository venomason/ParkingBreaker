import json
import re
from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from orders.models import Action, Order

UUID_RE = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}",
    re.IGNORECASE,
)


def _assert_safe_stdout(text):
    self_low = text.lower()
    assert "@" not in text
    assert UUID_RE.search(text) is None
    assert "secret" not in self_low
    assert "password" not in self_low


@override_settings(MODE="test")
class QueueReportCommandTests(TestCase):
    def _run_report(self, *args):
        out = StringIO()
        call_command("queue_report", *args, stdout=out)
        raw = out.getvalue().strip()
        _assert_safe_stdout(raw)
        return json.loads(raw)

    def test_empty_database_summary(self):
        report = self._run_report()
        self.assertEqual(report["step"]["upload"], 0)
        self.assertEqual(report["due"]["overdue"], 0)
        self.assertEqual(report["past_next_check"]["ready"], 0)

    def test_aggregates_and_environment_filter(self):
        now = timezone.now()
        Order.objects.create(
            environment="test",
            step="payment",
            payment="authorized",
            mail="submitted",
            alert="timing",
            due=now - timedelta(hours=1),
        )
        Order.objects.create(
            environment="test",
            step="bogus_step",
            payment="bogus_pay",
            mail="bogus_mail",
            alert="custom_alert_code",
            due=now + timedelta(hours=12),
        )
        Order.objects.create(environment="demo", step="receipt", payment="captured")

        report = self._run_report()
        self.assertEqual(report["step"]["payment"], 1)
        self.assertEqual(report["step"]["other"], 1)
        self.assertEqual(report["step"]["receipt"], 0)
        self.assertEqual(report["payment"]["authorized"], 1)
        self.assertEqual(report["payment"]["other"], 1)
        self.assertEqual(report["mail"]["submitted"], 1)
        self.assertEqual(report["mail"]["other"], 1)
        self.assertEqual(report["alert"]["timing"], 1)
        self.assertEqual(report["alert"]["other"], 1)
        self.assertEqual(report["due"]["overdue"], 1)
        self.assertEqual(report["due"]["next_24h"], 1)

    def test_closed_orders_excluded_from_due_counts(self):
        now = timezone.now()
        Order.objects.create(
            environment="test",
            closed=now,
            due=now - timedelta(days=1),
        )
        report = self._run_report()
        self.assertEqual(report["due"]["overdue"], 0)

    def test_action_status_and_past_next_check(self):
        now = timezone.now()
        order = Order.objects.create(environment="test")
        Action.objects.create(
            order=order,
            revision=1,
            kind="dispatch",
            status="ready",
            next_check=now - timedelta(minutes=5),
        )
        Action.objects.create(
            order=order,
            revision=1,
            kind="mail",
            status="done",
            next_check=now - timedelta(minutes=5),
        )
        Action.objects.create(
            order=order,
            revision=1,
            kind="pay",
            status="weird",
            next_check=now - timedelta(minutes=5),
        )

        report = self._run_report()
        self.assertEqual(report["action_status"]["ready"], 1)
        self.assertEqual(report["action_status"]["done"], 1)
        self.assertEqual(report["action_status"]["other"], 1)
        self.assertEqual(report["past_next_check"]["ready"], 1)
        self.assertEqual(report["past_next_check"]["running"], 0)

    def test_no_private_fields_in_output(self):
        marker = "7e4d0c9a-private-marker-not-in-allowlist"
        Order.objects.create(
            environment="test",
            identity=marker,
            issuer="City of Springfield",
            reason="manual-review",
            alert=marker,
        )
        out = StringIO()
        call_command("queue_report", stdout=out)
        text = out.getvalue()
        self.assertNotIn(marker, text)
        self.assertNotIn("Springfield", text)
        _assert_safe_stdout(text)

    def test_fail_on_alert_exits_when_unresolved(self):
        Order.objects.create(environment="test", alert="payment")
        out = StringIO()
        with self.assertRaises(SystemExit) as ctx:
            call_command("queue_report", "--fail-on-alert", stdout=out)
        self.assertEqual(ctx.exception.code, 1)
        _assert_safe_stdout(out.getvalue())

    def test_fail_on_alert_ok_when_closed_or_empty(self):
        now = timezone.now()
        Order.objects.create(environment="test", alert="", closed=None)
        Order.objects.create(environment="test", alert="reader", closed=now)
        out = StringIO()
        call_command("queue_report", "--fail-on-alert", stdout=out)
        self.assertEqual(out.getvalue().strip()[0], "{")

    def test_output_is_single_compact_json_object(self):
        Order.objects.create(environment="test", step="upload")
        out = StringIO()
        call_command("queue_report", stdout=out)
        raw = out.getvalue()
        self.assertLessEqual(raw.count("\n"), 1)
        self.assertNotIn(" ", raw.strip())
        parsed = json.loads(raw.strip())
        self.assertIsInstance(parsed, dict)
        self.assertEqual(sorted(parsed.keys()), sorted(parsed.keys()))
