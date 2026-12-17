"""Unit tests for matrix summarizer and fixture PNGs."""

from __future__ import annotations

import io
import unittest

from PIL import Image

from qa.fixtures import ticket_png
from qa.matrix import KEYS, summarize


def _row(case_key: str, *, outcome: str = "pass", evidence_id: str = "e1") -> dict:
    return {
        "case_key": case_key,
        "run_id": "run-1",
        "candidate": "cand-a",
        "config": "cfg-1",
        "outcome": outcome,
        "evidence_id": evidence_id,
    }


def _proof(case_key: str, eid: str = "e1") -> dict:
    return {
        eid: {
            "case_key": case_key,
            "run_id": "run-1",
            "candidate": "cand-a",
            "config": "cfg-1",
        }
    }


class TestKeys(unittest.TestCase):
    def test_keys_shape_and_first_issuer(self) -> None:
        self.assertEqual(len(KEYS), 18)
        self.assertEqual(
            {k for k in KEYS if k.startswith("ladot:")}, {"ladot:P3000:14", "ladot:P3000:21"}
        )
        self.assertTrue(all(":" in k for k in KEYS))
        self.assertTrue(KEYS[0].startswith("santa_monica:"))

    def test_keys_unique(self) -> None:
        self.assertEqual(len(KEYS), len(set(KEYS)))


class TestSummarizeHappyPath(unittest.TestCase):
    def test_all_pass_ok(self) -> None:
        evidence = {}
        rows = []
        for i, key in enumerate(KEYS):
            eid = f"ev-{i}"
            rows.append(_row(key, evidence_id=eid))
            evidence[eid] = _proof(key, eid)[eid]

        report = summarize(
            rows,
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence=evidence,
        )
        self.assertTrue(report["ok"])
        self.assertEqual(report["reason_codes"], [])
        self.assertEqual(report["counts"]["total"], 18)
        self.assertEqual(report["counts"]["pass"], 18)
        self.assertNotIn("run-1", str(report.values()))


class TestSummarizeRejections(unittest.TestCase):
    def test_malformed_row_keys(self) -> None:
        bad = {"case_key": KEYS[0], "run_id": "run-1", "outcome": "pass"}
        report = summarize(
            [bad],  # type: ignore[list-item]
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence={},
        )
        self.assertFalse(report["ok"])
        self.assertEqual(report["reason_codes"], ["MALFORMED"])

    def test_mixed_context(self) -> None:
        row = _row(KEYS[0])
        row["run_id"] = "other-run"
        report = summarize(
            [row],
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence=_proof(KEYS[0]),
        )
        self.assertIn("MIXED", report["reason_codes"])

    def test_duplicate_and_incomplete(self) -> None:
        rows = [_row(KEYS[0]), _row(KEYS[0])]
        report = summarize(
            rows,
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence=_proof(KEYS[0]),
        )
        self.assertIn("DUPLICATE", report["reason_codes"])
        self.assertIn("INCOMPLETE", report["reason_codes"])

    def test_unexpected_key(self) -> None:
        row = _row("torrance:P2300:21")
        report = summarize(
            [row],
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence=_proof("torrance:P2300:21"),
        )
        self.assertIn("UNEXPECTED", report["reason_codes"])

    def test_missing_proof(self) -> None:
        row = _row(KEYS[0], evidence_id="")
        report = summarize(
            [row],
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence={},
        )
        self.assertIn("MISSING_PROOF", report["reason_codes"])

    def test_skipped_without_evidence_okish(self) -> None:
        rows = [_row(KEYS[0], outcome="skipped", evidence_id="")]
        report = summarize(
            rows,
            run_id="run-1",
            candidate="cand-a",
            config="cfg-1",
            evidence={},
        )
        self.assertNotIn("MISSING_PROOF", report["reason_codes"])


class TestTicketPng(unittest.TestCase):
    def test_citation_png_readable(self) -> None:
        data = ticket_png("santa_monica", "2026-01-15", "SM-999", "$82.00")
        self.assertTrue(data.startswith(b"\x89PNG"))
        img = Image.open(io.BytesIO(data))
        self.assertEqual(img.size, (1200, 1600))
        self.assertEqual(img.mode, "RGB")

    def test_notice_png(self) -> None:
        data = ticket_png(
            "ladot",
            "2026-01-10",
            "LA-100",
            "$1500.00",
            notice_date="2026-02-01",
            second_agency="lasd",
        )
        img = Image.open(io.BytesIO(data))
        self.assertGreater(img.width, 0)


if __name__ == "__main__":
    unittest.main()
