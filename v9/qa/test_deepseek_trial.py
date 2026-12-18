"""Offline protocol, cost and routing checks. No real API calls."""

import json
from unittest.mock import patch

import httpx
from django.test import SimpleTestCase

from qa import deepseek_trial as trial
from qa.fixtures import _agency_label


def answer(case):
    names = [_agency_label(c) for c in (["lasd", "santa_monica"] if case == "dual" else [case])]
    return {
        "agencies": names,
        "number": "0001987",
        "amount": "68.00",
        "issued": "2026-12-15",
        "state": "CA",
        "document": "parking_ticket",
        "stage": "initial",
        "conflict": case == "dual",
        "plate": "TEST001",
        "violation": "123",
        "notice": None,
        "printed_deadline": "",
        "contest_address": "",
        "sheriff_processes": case in ("lasd", "dual"),
        "sources": {
            "agencies": ["ticket", 1, " / ".join(names)],
            "number": ["ticket", 1, "Citation number: 0001987"],
            "amount": ["ticket", 1, "Amount due: $68.00"],
            "issued": ["ticket", 1, "Date issued: 2026-12-15"],
        },
    }


class DeepSeekTrialTests(SimpleTestCase):
    def exercise(self, *, balance="0.05", status=200, edit=None, timeout=False, prior=None):
        images = set()

        def fake(request):
            self.assertEqual(request.url.host, "api.deepseek.com")
            if request.method == "GET":
                self.assertEqual(request.url.path, "/user/balance")
                return httpx.Response(
                    status,
                    json={
                        "is_available": True,
                        "balance_infos": [{"currency": "USD", "total_balance": balance}],
                    },
                )
            self.assertEqual(request.url.path, "/chat/completions")
            body = json.loads(request.content)
            self.assertEqual(body["model"], "deepseek-flash")
            self.assertLessEqual(body["max_tokens"], 1536)
            text, image = body["messages"][0]["content"]
            self.assertNotIn("0001987", text["text"])
            url = image["image_url"]["url"]
            self.assertTrue(url.startswith("data:image/jpeg;base64,"))
            self.assertNotIn(url, images)
            facts = answer(trial.CASES[len(images) + int(prior is not None)])
            images.add(url)
            if timeout:
                raise httpx.ReadTimeout("lost response")
            if edit:
                edit(facts)
            return httpx.Response(
                200,
                json={
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(facts)}}],
                    "usage": {"prompt_tokens": 1600, "completion_tokens": 380},
                },
            )

        with httpx.Client(transport=httpx.MockTransport(fake)) as client:
            report = trial.run(client, prior=prior)
        self.assertEqual(report["requests"], len(images))
        self.assertNotIn("0001987", json.dumps(report))
        self.assertFalse(report["release_authority"])
        return report

    def test_all_seven_including_unsupported_and_ambiguous(self):
        report = self.exercise()
        self.assertTrue(report["complete"], report)
        self.assertEqual(report["requests"], 7)

    def test_no_request_without_verified_funds(self):
        self.assertEqual(self.exercise(status=401)["requests"], 0)
        self.assertEqual(self.exercise(balance="0.01")["requests"], 0)
        self.assertEqual(self.exercise(balance="NaN")["requests"], 0)

    def test_abort_on_unknown_effect(self):
        self.assertEqual(self.exercise(timeout=True)["requests"], 1)

    def test_wrong_plate_stops_after_santa_monica(self):
        result = self.exercise(edit=lambda f: f.update(plate="TEST00I"))
        self.assertEqual(result["requests"], 1)
        self.assertEqual(result["stopped"], "santa_monica_mismatch")

    def test_missing_leading_zeros_fail_evidence_validation(self):
        report = self.exercise(edit=lambda f: f.update(number="1987"))
        self.assertEqual(report["stopped"], "validation")
        self.assertEqual(report["results"][0]["invalid_fields"], ["evidence"])

    def test_resume_only_unused_images_without_crediting_a_failed_first_case(self):
        prior = self.exercise(edit=lambda f: f.pop("sources"))
        self.assertEqual(prior["results"][0]["invalid_fields"], ["sources"])
        result = self.exercise(prior=prior)
        self.assertEqual([r["sample"] for r in result["results"]], list(trial.CASES[1:]))
        self.assertEqual(result["passed"], 6)
        self.assertFalse(result["complete"])
        self.assertEqual(self.exercise(prior=result)["requests"], 0)

    def test_diagnostics_are_limited_to_known_field_labels(self):
        prior = self.exercise(edit=lambda f: f.pop("plate"))
        result = self.exercise(prior=prior, edit=lambda f: f["sources"].update(issued="secret-example"))
        self.assertEqual(result["requests"], 6)
        self.assertEqual(result["passed"], 0)
        self.assertEqual(result["results"][0]["invalid_fields"], ["sources.issued"])
        self.assertNotIn("secret-example", json.dumps(result))

    def test_no_arbitrary_images_or_calls_when_paused(self):
        with self.assertRaises(ValueError):
            trial.payload("uploaded.jpg")
        with patch.object(trial, "PAUSE") as pause:
            pause.exists.return_value = True
            self.assertEqual(self.exercise()["stopped"], "paused")
