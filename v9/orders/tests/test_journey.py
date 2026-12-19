"""Full HTTP, database, actual artifacts, durable worker. No paid traffic."""

import hashlib
import io
import json
import os
import uuid
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, TransactionTestCase
from django.utils import timezone
from PIL import Image
from pypdf import PdfReader

from orders import providers
from orders.models import Action, Approval, Order
from orders.policy import DISCLOSURE_VERSION, PIN
from orders.service import approve as approve_order
from orders.service import prepare_replacement
from orders.vault import contents, read, write
from orders.views import DEMO
from orders.worker import run_one
from qa.fixtures import sample_mark_png, sample_receipt_png, ticket_png
from qa.matrix import KEYS, summarize

EXPECTED = {
    "santa_monica": ("City of Santa Monica", "P.O. Box 515214", "Los Angeles, CA 90051-6514"),
    "ladot": ("Parking Violations Bureau", "P.O. Box 30247", "Los Angeles, CA 90030"),
    "beverly_hills": ("City of Beverly Hills", "P.O. Box 515258", "Los Angeles, CA 90051-6558"),
    "pasadena": (
        "City of Pasadena Parking Office",
        "100 N. Garfield Ave, Room N106",
        "Pasadena, CA 91101",
    ),
    "lasd": (
        "Los Angeles County Sheriff's Department",
        "P.O. Box 30629",
        "Los Angeles, CA 90030-0629",
    ),
}


def attachment():
    return SimpleUploadedFile(
        "mock.png", ticket_png("santa_monica", "2026-01-01", "009999", "$24"), content_type="image/png"
    )


def drain():
    for _ in range(12):
        if not run_one():
            return
    raise AssertionError("Unbounded action chain")


def setup_packet(client, city="santa_monica", tier="P2300", window=21, attach=False):
    output = client.post("/orders/", {"sample": city, "window": window})
    assert output.status_code == 302
    url = output.url
    o = Order.objects.get(pk=url.split("/")[2])
    assert o.step == "facts"
    f = read(o)["facts"]
    assert bool(f["notice"]) == (int(window) == 14)
    resp = client.post(url + "facts/", {"revision": 1, "confirm": "yes"})
    assert resp.status_code == 302
    fields = {**DEMO, "tier": tier, "attested": "on", "revision": 1}
    if city == "beverly_hills":
        fields["signature"] = SimpleUploadedFile("test-mark.png", sample_mark_png(), "image/png")
    if attach:
        fields["evidence"] = SimpleUploadedFile(
            "test-receipt.png", sample_receipt_png(f["issued"], fields["plate"]), "image/png"
        )
    resp = client.post(url + "details/", fields)
    assert resp.status_code == 302
    resp = client.post(
        url + "verify/", {"revision": 1, "code": client.session["sample_code:" + str(o.pk)]}
    )
    assert resp.status_code == 302
    resp = client.post(url + "statement/", {"revision": 1, "choice": "original"})
    assert resp.status_code == 302
    o.refresh_from_db()
    assert o.step == "preview", o.step
    return url, o


def commit(client, url, o):
    response = client.post(
        url + "approve/",
        {
            "revision": o.revision,
            "proof": o.proof,
            "agree": "yes",
            "destination": "yes",
            "acknowledge_disclosure": "yes",
            "authorship_acknowledged": "yes",
            "signature_name": DEMO["name"],
        },
    )
    assert response.status_code == 302


class JourneyMatrix(TestCase):
    def assert_printed_image(self, page, raw):
        self.assertEqual(len(page.images), 1)
        with Image.open(io.BytesIO(raw)) as source:
            rgba = source.convert("RGBA")
            background = Image.new("RGBA", rgba.size, "white")
            expected = Image.alpha_composite(background, rgba).convert("RGB")
        actual = page.images[0].image.convert("RGB")
        self.assertEqual(expected.size, actual.size)
        self.assertEqual(
            hashlib.sha256(expected.tobytes()).digest(), hashlib.sha256(actual.tobytes()).digest()
        )

    def test_matrix(self):
        from qa.release import candidate_id

        candidate = candidate_id()
        run = uuid.uuid4().hex
        rows = []
        evidence = {}
        measurements = []
        for key in KEYS:
            city, tier, clock = key.split(":")
            with self.subTest(key=key):
                client = Client()
                url, o = setup_packet(client, city, tier, clock, True)
                raw = client.get(url + "file/download/").content
                pdf = PdfReader(io.BytesIO(raw))
                self.assertEqual(len(pdf.pages), 2)
                self.assertIn("Supporting document 1", pdf.pages[1].extract_text())
                self.assert_printed_image(
                    pdf.pages[1], sample_receipt_png(read(o)["facts"]["issued"], DEMO["plate"])
                )
                if city == "beverly_hills":
                    self.assert_printed_image(pdf.pages[0], sample_mark_png())
                else:
                    self.assertEqual(len(pdf.pages[0].images), 0)
                text = pdf.pages[0].extract_text()
                self.assertIn("TEST COPY", text)
                self.assertIn("68.00", text)
                self.assertIn(read(o)["facts"]["number"], text)
                self.assertIn(DEMO["statement"].split(".")[0], text)
                for line in EXPECTED[city]:
                    self.assertIn(line, text)
                for bad in ("30420", "515213", "10479"):
                    self.assertNotIn("Box " + bad, text)
                self.assertEqual(o.cents, 2300 if tier == "P2300" else 3000)
                opts = providers.mail_options(o)
                self.assertEqual(opts["certified"], city == "ladot" or tier == "P3000")
                self.assertNotIn("return_receipt_format", opts)
                self.assertEqual(providers.destination(city)["line1"], EXPECTED[city][-2])
                self.assertEqual(o.actions.count(), 0)
                commit(client, url, o)
                commit(client, url, o)
                drain()
                o.refresh_from_db()
                self.assertEqual((o.payment, o.mail, o.step), ("captured", "accepted", "receipt"))
                self.assertEqual(o.approvals.count(), 1)
                self.assertEqual(
                    list(o.actions.order_by("created").values_list("kind", flat=True)),
                    ["authorize", "quote", "send", "capture"],
                )
                self.assertEqual(client.get(url + "file/download/").content, raw)
                post = client.get(url + "file/posting/")
                if tier == "P3000":
                    status_text = PdfReader(io.BytesIO(post.content)).pages[0].extract_text()
                    self.assertIn("SIMULATION ONLY", status_text)
                    self.assertNotIn(DEMO["name"], status_text)
                    self.assertNotIn(DEMO["email"], status_text)
                    self.assertIn(EXPECTED[city][-2], status_text)
                    self.assertEqual(Client().get(url + "file/posting/").status_code, 404)
                else:
                    self.assertEqual(post.status_code, 404)
                self.assertEqual(client.get(url + "file/packet/2/").status_code, 200)
                self.assertEqual(Client().get(url + "file/download/").status_code, 404)
                self.assertNotIn(DEMO["name"].encode(), bytes(o.data))
                self.assertNotIn(b"%PDF", bytes(o.files.get(role="packet").content))
                token = hashlib.sha256(raw).hexdigest()
                if os.getenv("PB_EVIDENCE") == "yes":
                    folder = Path("output/evidence/packets")
                    folder.mkdir(parents=True, exist_ok=True)
                    (folder / (token + ".pdf")).write_bytes(raw)
                evidence[token] = {"case_key": key, "run_id": run, "candidate": candidate, "config": PIN}
                rows.append(dict(**evidence[token], outcome="pass", evidence_id=token))
                measurements.append(
                    {
                        "case": key,
                        "packet_sha256": token,
                        "pages": 2,
                        "cents": o.cents,
                        "options": opts,
                        "state": [o.payment, o.mail],
                    }
                )
        result = summarize(rows, run_id=run, candidate=candidate, config=PIN, evidence=evidence)
        self.assertTrue(result["ok"])
        if os.getenv("PB_EVIDENCE") == "yes":
            dest = Path("output/evidence")
            dest.mkdir(parents=True, exist_ok=True)
            (dest / "matrix.json").write_text(
                json.dumps(
                    {
                        "mode": "synthetic demo, no external calls",
                        "run_id": run,
                        "candidate": candidate,
                        "profile": PIN,
                        "report": result,
                        "observations": measurements,
                    },
                    indent=2,
                )
                + "\n"
            )


class SignatureInput(TestCase):
    def test_blank_or_reused_signature_never_reaches_approval(self):
        url = self.client.post("/orders/", {"sample": "beverly_hills", "window": "14"}).url
        self.client.post(url + "facts/", {"revision": 1, "confirm": "yes"})
        order = Order.objects.get()
        blank = io.BytesIO()
        Image.new("RGBA", (250, 100), (10, 40, 70, 0)).save(blank, format="PNG")
        for raw, reason in (
            (blank.getvalue(), "signature image is blank"),
            (contents(order.files.get(role="ticket")), "separate signature image"),
            (contents(order.files.get(role="notice")), "separate signature image"),
            (attachment().read(), "separate signature image"),
        ):
            response = self.client.post(
                url + "details/",
                {
                    **DEMO,
                    "attested": "on",
                    "revision": 1,
                    "signature": SimpleUploadedFile("mark.png", raw, "image/png"),
                    "evidence": attachment(),
                },
            )
            self.assertContains(response, reason, status_code=422)
            order.refresh_from_db()
            self.assertEqual(order.step, "details")
            self.assertFalse(order.files.filter(role__in=["signature", "evidence", "packet"]).exists())
            self.assertFalse(order.approvals.exists() or order.actions.exists())

    def test_reused_existing_signature_preserves_previous_evidence(self):
        url, order = setup_packet(self.client, "beverly_hills", attach=True)
        old = order.files.get(role="evidence").digest
        self.client.post(url + "edit/", {"revision": order.revision})
        order.refresh_from_db()
        response = self.client.post(
            url + "details/",
            {
                **DEMO,
                "revision": order.revision,
                "attested": "on",
                "evidence": SimpleUploadedFile("photo.png", sample_mark_png(), "image/png"),
            },
        )
        self.assertContains(response, "separate signature image", status_code=422)
        self.assertEqual(order.files.get(role="evidence").digest, old)
        self.assertFalse(order.approvals.exists() or order.actions.exists())


class Integrity(TestCase):
    def setUp(self):
        self.url, self.o = setup_packet(self.client)

    def test_proof_tamper(self):
        d = read(self.o)
        d["driver"]["statement"] = "Changed after review"
        write(self.o, d)
        self.o.save()
        commit(self.client, self.url, self.o)
        self.assertFalse(Approval.objects.exists())
        self.assertFalse(Action.objects.exists())

    def test_edited(self):
        self.client.post(self.url + "edit/", {"revision": 1})
        commit(self.client, self.url, self.o)
        self.assertFalse(Approval.objects.exists())
        self.assertEqual(self.client.get(self.url + "file/download/").status_code, 404)

    def test_cross_browser_and_csrf(self):
        self.assertEqual(Client().get(self.url).status_code, 404)
        self.assertEqual(
            Client(enforce_csrf_checks=True).post(self.url + "approve/", {}).status_code, 403
        )

    def test_approval_requires_explicit_clerical_disclosure_acknowledgment(self):
        url, o = setup_packet(self.client)
        base = {
            "revision": o.revision,
            "proof": o.proof,
            "agree": "yes",
            "destination": "yes",
            "authorship_acknowledged": "yes",
            "signature_name": DEMO["name"],
        }
        for missing in ({}, {"acknowledge_disclosure": "no"}):
            response = self.client.post(url + "approve/", {**base, **missing})
            self.assertEqual(response.status_code, 302)
            self.assertFalse(Approval.objects.exists())
            self.assertFalse(Action.objects.exists())
            o.refresh_from_db()
            self.assertEqual((o.step, o.payment), ("preview", "none"))
        with self.assertRaises(ValueError):
            approve_order(o, o.proof, "button", authorship_acknowledged=True, typed_signature_name=DEMO["name"])
        with self.assertRaises(ValueError):
            approve_order(o, o.proof, "button", disclosure_acknowledged=True)
        with self.assertRaises(ValueError):
            approve_order(
                o,
                o.proof,
                "button",
                disclosure_acknowledged=True,
                authorship_acknowledged=True,
                typed_signature_name="Wrong Name",
            )
        with self.assertRaises(ValueError):
            approve_order(o, o.proof, "button", disclosure_acknowledged=True, authorship_acknowledged=True)
        self.assertFalse(Approval.objects.exists())
        self.assertFalse(Action.objects.exists())
        preview = self.client.get(url)
        self.assertContains(preview, "acknowledge_disclosure")
        self.assertContains(preview, "clerical document-preparation and mailing service, not a law firm")
        self.assertContains(preview, "provides no legal advice or outcome guarantee")
        response = self.client.post(url + "approve/", {**base, "acknowledge_disclosure": "yes"})
        self.assertEqual(response.status_code, 302)
        approval = Approval.objects.get()
        self.assertTrue(approval.disclosure_acknowledged)
        self.assertTrue(approval.authorship_acknowledged)
        self.assertEqual(approval.statement_mode, "verbatim")
        self.assertEqual(approval.disclosure_version, DISCLOSURE_VERSION)
        o.refresh_from_db()
        self.assertEqual(o.step, "processing")
        self.assertEqual(o.payment, "authorizing")
        self.assertTrue(o.actions.filter(kind="authorize").exists())
        self.assertEqual(Action.objects.filter(kind="authorize").count(), 1)

    def test_refusal(self):
        res = self.client.post("/orders/", {"sample": "torrance"}, follow=True)
        self.assertContains(res, "$0.00 charged")
        self.assertFalse(Action.objects.exists())

    def test_cancel_after_expired_margin(self):
        commit(self.client, self.url, self.o)
        run_one()
        Order.objects.filter(pk=self.o.pk).update(expires=timezone.now() + timedelta(minutes=30))
        drain()
        self.o.refresh_from_db()
        self.assertEqual(self.o.payment, "canceled")
        self.assertFalse(Action.objects.filter(kind="send").exists())

    def test_ambiguous_dispatch(self):
        commit(self.client, self.url, self.o)
        with patch("orders.providers.send", side_effect=TimeoutError) as send:
            drain()
        drain()
        self.o.refresh_from_db()
        self.assertEqual(send.call_count, 1)
        self.assertEqual(self.o.mail, "pending")
        self.assertFalse(Action.objects.filter(kind__in=["capture", "cancel"]).exists())
        self.assertIn("uncertain", self.o.alert)

    def test_uncertain_capture(self):
        commit(self.client, self.url, self.o)
        for _ in range(3):
            run_one()
        with patch("orders.providers.pay", side_effect=TimeoutError):
            drain()
        self.o.refresh_from_db()
        self.assertEqual((self.o.payment, self.o.mail), ("unknown", "accepted"))
        self.assertFalse(Action.objects.filter(kind="cancel").exists())

    def test_unknown_after_restart(self):
        commit(self.client, self.url, self.o)
        for _ in range(2):
            run_one()
        Action.objects.filter(kind="send").update(
            status="running", next_check=timezone.now() - timedelta(minutes=5)
        )
        with patch("orders.providers.send") as send:
            drain()
        self.assertFalse(send.called)
        self.assertEqual(Action.objects.get(kind="send").status, "unknown")

    def test_post_acceptance_margin(self):
        commit(self.client, self.url, self.o)
        for _ in range(3):
            run_one()
        Order.objects.filter(pk=self.o.pk).update(expires=timezone.now() + timedelta(minutes=29))
        with patch("orders.providers.pay") as pay:
            drain()
        self.assertFalse(pay.called)
        self.o.refresh_from_db()
        self.assertEqual(self.o.mail, "accepted")
        self.assertTrue(self.o.alert)

    def test_one_replacement(self):
        from orders.policy import Stop

        commit(self.client, self.url, self.o)
        drain()
        self.o.refresh_from_db()
        o = self.o
        original = self.client.get(self.url + "file/download/").content
        o.mail = "returned"
        d = read(o)
        d.update(return_verified=True, correction_verified=True)
        write(o, d)
        o.save()
        prepare_replacement(o)
        self.assertIsNone(o.closed)
        self.client.post(self.url + "details/", dict(**DEMO, revision=2, attested="on"))
        self.client.post(self.url + "statement/", {"revision": 2, "choice": "original"})
        o.refresh_from_db()
        self.assertEqual(o.step, "preview")
        commit(self.client, self.url, o)
        drain()
        o.refresh_from_db()
        self.assertEqual(o.step, "receipt")
        self.assertEqual(o.actions.filter(kind="capture").count(), 1)
        self.assertEqual(o.actions.filter(kind="send").count(), 2)
        self.assertEqual(self.client.get(self.url + "file/original/").content, original)
        o.mail = "returned"
        with self.assertRaises(Stop):
            prepare_replacement(o)

    def test_expired_data(self):
        Order.objects.filter(pk=self.o.pk).update(updated=timezone.now() - timedelta(days=2))
        call_command("sweep")
        self.o.refresh_from_db()
        self.assertFalse(self.o.files.exists())
        self.assertFalse(self.o.data)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_no_purge_unknown(self):
        commit(self.client, self.url, self.o)
        with patch("orders.providers.send", side_effect=TimeoutError):
            drain()
        Order.objects.filter(pk=self.o.pk).update(updated=timezone.now() - timedelta(days=40))
        call_command("sweep")
        self.assertTrue(self.o.files.exists())


class ConcurrentCommit(TransactionTestCase):
    def test_two_tabs(self):
        from concurrent.futures import ThreadPoolExecutor

        from django.db import connections

        url, o = setup_packet(self.client)

        def tab(i):
            try:
                c = Client()
                c.cookies = self.client.cookies.copy()
                commit(c, url, o)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as executor:
            list(executor.map(tab, range(2)))
        self.assertEqual(Approval.objects.count(), 1)

        def process(i):
            try:
                drain()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as executor:
            list(executor.map(process, range(2)))
        o.refresh_from_db()
        self.assertEqual(o.payment, "captured")
        self.assertEqual(Action.objects.filter(kind="send").count(), 1)
        self.assertEqual(Action.objects.filter(kind="capture").count(), 1)
