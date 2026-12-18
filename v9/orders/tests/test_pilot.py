"""Offline proofs for calendar, office, spending and release boundaries."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.exceptions import ImproperlyConfigured
from django.db import connections
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.utils import timezone
from PIL import Image

from orders import offices, pilot, policy, release
from orders.models import OfficeCheck, Order, PilotReservation
from orders.policy import LA, Stop
from orders.vault import canonical

from .test_policy import BASIC, MOMENT

CITY = "santa_monica"


@override_settings(MODE="live")
class DispatchTests(SimpleTestCase):
    def schedule(self, **changes):
        entry = {
            "cutoff": "14:00",
            "workdays": 1,
            "transit": 4,
            "buffer": 2,
            "valid_until": "2026-06-30",
            "closures": [],
            "source": "test",
            **changes,
        }
        return patch.dict(os.environ, PB_TIMING=json.dumps({CITY: {"standard": entry}}))

    def test_cutoff_closures_and_holiday(self):
        self.assertEqual(policy.dispatch_window(MOMENT)[0], MOMENT + timedelta(hours=4))
        friday = datetime(2026, 12, 25, 11, tzinfo=LA)
        due = datetime(2026, 12, 29, 17, tzinfo=LA)
        self.assertEqual(policy.dispatch_window(friday, {datetime(2026, 12, 28).date()}), (due, due))
        cutoff = MOMENT.replace(hour=13)
        self.assertEqual(policy.dispatch_window(cutoff), (MOMENT.replace(day=2, hour=17),) * 2)
        with self.assertRaises(Stop):
            policy.assess(dict(BASIC, issued="2027-12-20"), MOMENT.replace(year=2027, month=12, day=21))

    def test_new_intake_and_already_approved_are_different(self):
        # Thursday has 12 complete workdays through June 22. Friday has 11.
        thursday = MOMENT.replace(day=4)
        friday = MOMENT.replace(day=5)
        with self.schedule():
            timing = policy.timing(BASIC, "P2300", thursday)
            self.assertEqual(timing["dispatch_due"], friday.replace(hour=17).isoformat())
            with self.assertRaises(Stop):
                policy.timing(BASIC, "P2300", friday)
            policy.timing(BASIC, "P2300", friday, approved_at=thursday)
            with self.assertRaises(Stop):
                policy.timing(BASIC, "P2300", friday.replace(hour=17, minute=1), approved_at=thursday)
        for overrides in [{"closures": ["2026-06-15"]}, {"valid_until": "2026-06-05"}]:
            with self.schedule(**overrides), self.assertRaises(Stop):
                policy.timing(BASIC, "P2300", thursday)

    def test_transit_allows_only_complete_open_days_after_send(self):
        thursday = MOMENT.replace(day=4)
        # Latest handoff Friday after cutoff. Monday printing. Tuesday June 9 send.
        # Nine open days follow, including June 22.
        with self.schedule(transit=7):
            self.assertEqual(policy.timing(BASIC, "P2300", thursday)["projected_send"], "2026-06-09")
        for opts in ({"transit": 8}, {"transit": 7, "closures": ["2026-06-15"]}):
            with self.schedule(**opts), self.assertRaises(Stop) as err:
                policy.timing(BASIC, "P2300", thursday, approved_at=thursday)
            self.assertEqual(err.exception.code, "timing")

    def test_conflicting_printed_date(self):
        with self.assertRaises(Stop) as exc:
            policy.assess(dict(BASIC, printed_deadline="2026-06-25"), MOMENT)
        self.assertEqual(exc.exception.code, "conflict")

    def test_unresolved_routes_stay_off(self):
        with patch.dict(policy.KIT["release"], active_for_sale=list(policy.PROFILES)):
            for issuer in ("ladot", "pasadena", "beverly_hills"):
                self.assertFalse(policy.issuer_for_sale(issuer))
                with self.assertRaises(Stop):
                    offices.inspect(issuer)


@override_settings(MODE="live")
class OfficeTests(TestCase):
    def evidence(self):
        p = policy.PROFILES[CITY]
        return {
            "issuer": CITY,
            "quote": " ".join(p["mail"]["lines"]),
            "pin": policy.PIN,
            "sources": [
                {"url": url, "document": "1" * 64, "section": h}
                for url, h in zip(p["review_sources"], offices.REVIEWED[CITY], strict=True)
            ],
        }

    def test_midnight_and_fall_clock_change(self):
        start = datetime(2026, 11, 1, 0, 5, tzinfo=LA)
        self.assertTrue(offices.fresh(start, start.replace(hour=22)))
        self.assertFalse(offices.fresh(start, start.replace(hour=23)))
        self.assertFalse(offices.fresh(start.replace(hour=23), start.replace(day=2)))
        self.assertFalse(offices.fresh(start, start - timedelta(seconds=1)))

    def test_force_on_dispatch_and_conflict_flush(self):
        with patch.object(offices, "inspect", return_value=self.evidence()) as fetch:
            proof = offices.intake(CITY)
            offices.confirm_current(CITY, proof)
            offices.before_effect(CITY, proof, "authorize")
            self.assertEqual(fetch.call_count, 1)
            offices.before_effect(CITY, proof, "send")
            self.assertEqual(fetch.call_count, 2)
            fetch.side_effect = Stop("source")
            with self.assertRaises(Stop):
                offices.before_effect(CITY, proof, "send")
            row = OfficeCheck.objects.get(issuer=CITY)
            self.assertIsNone(row.checked)
            with self.assertRaises(Stop):
                offices.confirm_current(CITY, proof)
            self.assertFalse(row.evidence)
            with self.assertRaises(Stop):
                offices.intake(CITY)
            self.assertEqual(fetch.call_count, 3)

    def test_proof_tamper_and_other_office(self):
        with patch.object(offices, "inspect", return_value=self.evidence()):
            proof = offices.intake(CITY)
        for tamper in [{"quote": "new office"}, {"pin": "x"}, {"sources": []}, {"issuer": "lasd"}]:
            with self.assertRaises(Stop):
                offices.validate(CITY, {**proof, **tamper})


@override_settings(MODE="live")
class SpendingTests(TestCase):
    def order(self, **kwargs):
        return Order.objects.create(proof="f" * 64, **kwargs)

    def test_cost_floor_band_and_reserve_rounding(self):
        costs = json.loads((release.DOCS / "PRICING-MANIFEST.json").read_bytes())["costs"]
        good = pilot.economics(2300, 2300, 201, costs)
        self.assertTrue(good["target_met"])
        self.assertEqual(good["fees"], 97)
        self.assertEqual(good["reserve"], 122)
        for price, postage in ((2300, 1500), (2531, 100), (2069, 100), (2300, True)):
            with self.assertRaises(Stop):
                pilot.economics(price, 2300, postage, costs)

    def test_dispatch_requires_original_proof_and_reservation(self):
        o = self.order()
        with self.assertRaises(Stop):
            pilot.reserve(o, 400, {}, dispatch=True)
        pilot.reserve(o, 400, {})
        pilot.reserve(o, 400, {}, dispatch=True)
        self.assertEqual(PilotReservation.objects.count(), 1)
        with self.assertRaises(Stop):
            pilot.reserve(o, 401, {}, dispatch=True)
        o.proof = "different"
        with self.assertRaises(Stop):
            pilot.reserve(o, 400, {}, dispatch=True)
        with self.assertRaises(Stop):
            pilot.reserve(self.order(), 1501, {})
        with self.assertRaises(Stop):
            pilot.reserve(self.order(replacement=True), 500, {})

    def test_five_unique_orders_and_replacement_budget(self):
        rows = [self.order(step="receipt") for _ in range(5)]
        for o in rows:
            pilot.reserve(o, 1000, {})
        with self.assertRaises(Stop):
            pilot.reserve(self.order(step="receipt"), 1, {})
        for o in rows:
            o.revision += 1
            o.replacement = True
            o.save()
            with self.assertRaises(Stop):
                pilot.reserve(o, 1, {})
        PilotReservation.objects.update(day=timezone.localdate() - timedelta(days=2))
        for o in rows:
            pilot.reserve(o, 1000, {})
        PilotReservation.objects.update(day=timezone.localdate() - timedelta(days=2))
        o.revision += 1
        with self.assertRaises(Stop):
            pilot.reserve(o, 1, {})

    def test_unresolved_includes_open_alerts(self):
        pilot.reserve(self.order(step="receipt", alert="returned"), 100, {})
        pilot.reserve(self.order(step="hold"), 100, {})
        with self.assertRaises(Stop):
            pilot.reserve(self.order(), 100, {})


@override_settings(MODE="live")
class ConcurrencyTests(TransactionTestCase):
    def test_three_simultaneous_approvals_admit_only_two(self):
        barrier = Barrier(3)

        def submit(o):
            try:
                barrier.wait(timeout=10)
                pilot.reserve(o, 300, {})
                return True
            except Stop as exc:
                self.assertEqual(exc.code, "capacity")
                return False
            finally:
                connections.close_all()

        orders = [Order.objects.create(proof="a" * 64) for _ in range(3)]
        with ThreadPoolExecutor(max_workers=3) as pool:
            self.assertEqual(sum(pool.map(submit, orders)), 2)
        self.assertEqual(PilotReservation.objects.count(), 2)


@override_settings(MODE="live", HOSTED=True)
class OwnerTests(SimpleTestCase):
    def test_offline_fixture_requires_exact_signature_evidence_and_configuration(self):
        # Test key is ephemeral and never used to sign an actual release.
        key = Ed25519PrivateKey.generate()
        with TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = json.loads((release.DOCS / "PRICING-MANIFEST.json").read_bytes())
            manifest["costs_verified"] = True
            (root / "PRICING-MANIFEST.json").write_bytes(canonical(manifest))
            record = json.loads((release.DOCS / "OWNER-RELEASE.json").read_bytes())
            commit = "b" * 40
            candidate = "a" * 64
            fp = root / "fixture.json"
            proof = root / "verification.json"
            proof.write_bytes(
                canonical(
                    {
                        "candidate": candidate,
                        "matrix_run": "fixture",
                        "sha256": dict.fromkeys(
                            [
                                "matrix.json",
                                "tests.log",
                                "tls.json",
                                "hosted.log",
                                "candidate.txt",
                                "print.json",
                                "queue.json",
                                "readiness.json",
                            ],
                            "0" * 64,
                        ),
                    }
                )
            )
            now = timezone.now()
            record.update(
                status="signed",
                expires_at=(now + timedelta(minutes=10)).isoformat(),
                owner={"name": "TEST", "signed_at": now.isoformat(), "signature_method": "ed25519"},
                authorization={
                    "paid_intake": True,
                    "live_mail": True,
                    "active_for_sale": [CITY],
                    "active_services": {CITY: ["P3000"]},
                    "environments": ["live"],
                },
                evidence=dict.fromkeys(release.EVIDENCE, True),
            )
            record["artifacts"].update(
                git_commit=commit,
                candidate_id=candidate,
                application_fingerprint=candidate,
                pricing_manifest_digest=policy.digest(canonical(manifest)),
                configuration_digest=release.runtime_digest(),
                verification_digest=policy.digest(proof.read_bytes()),
            )
            fp.write_bytes(canonical(record))
            sig = fp.with_suffix(".json.sig")
            sig.write_bytes(key.sign(fp.read_bytes()))
            with (
                patch.object(release, "DOCS", root),
                patch.object(release, "candidate_id", return_value=candidate),
                patch.dict(
                    os.environ,
                    PB_OWNER_PUBLIC_KEY=key.public_key().public_bytes_raw().hex(),
                    PB_OWNER_RECORD=str(fp),
                    PB_VERIFICATION_PATH=str(proof),
                    PB_OWNER_RELEASE=candidate,
                    PB_BUILD_COMMIT=commit,
                ),
                patch.dict(
                    policy.KIT["release"],
                    active_for_sale=[CITY],
                    active_services={CITY: ["P3000"]},
                    open_findings={"all": []},
                    paid_intake_authorized=True,
                    live_mail_authorized=True,
                    acceptance_evidence="passed",
                ),
            ):
                self.assertEqual(release.authorized(), manifest)
                for env in (
                    {"PB_TIMING": "changed"},
                    {"PB_OWNER_RELEASE": "x"},
                    {"PB_BUILD_COMMIT": "d" * 40},
                ):
                    with patch.dict(os.environ, env), self.assertRaises(ImproperlyConfigured):
                        release.authorized()
                original = proof.read_bytes()
                proof.write_bytes(original + b" ")
                with self.assertRaises(ImproperlyConfigured):
                    release.authorized()
                proof.write_bytes(original)
                fp.write_bytes(fp.read_bytes() + b" ")
                with self.assertRaises(ImproperlyConfigured):
                    release.authorized()


class DiagnosticsTests(TestCase):
    def test_probe_exposes_conflicting_boxes_without_updating_cache(self):
        from orders.management.commands.office_probe import observe

        with patch(
            "orders.sources.download", side_effect=[b"P.O. Box 30247", TimeoutError(), b"PO Box 30420"]
        ):
            a, b, c = observe("ladot")["sources"]
        self.assertEqual(a["box_numbers"], ["30247"])
        self.assertEqual(b["download"], "unverified")
        self.assertEqual(c["box_numbers"], ["30420"])
        self.assertFalse(OfficeCheck.objects.exists())

    @override_settings(MODE="live")
    def test_dispatch_monitor_soft_target_and_hard_stop(self):
        from django.core.management import call_command

        from orders.status import dispatch_state
        from orders.vault import write

        now = timezone.now()
        o = Order.objects.create(step="processing", payment="authorized")
        write(
            o,
            {
                "dispatch_window": {
                    "dispatch_target": (now - timedelta(hours=1)).isoformat(),
                    "dispatch_due": (now + timedelta(hours=1)).isoformat(),
                }
            },
        )
        o.save()
        self.assertEqual(dispatch_state(o, now), "past_target")
        with patch(
            "orders.management.commands.sweep.timezone.now", return_value=now + timedelta(hours=2)
        ):
            call_command("sweep")
        o.refresh_from_db()
        self.assertEqual(o.alert, "dispatch_overdue")
        self.assertEqual(o.payment, "authorized")
        self.assertFalse(o.actions.exists())

    @override_settings(MODE="test")
    def test_two_hour_confirmation_alert_is_idempotent(self):
        from django.core.management import call_command

        from orders.service import enqueue

        o = Order.objects.create(step="processing", payment="authorized", mail="submitted")
        action = enqueue(o, "send")
        o.actions.filter(pk=action.pk).update(
            created=timezone.now() - timedelta(minutes=119), status="done"
        )
        call_command("sweep")
        o.refresh_from_db()
        self.assertFalse(o.alert)
        o.actions.filter(pk=action.pk).update(created=timezone.now() - timedelta(minutes=121))
        call_command("sweep")
        call_command("sweep")
        o.refresh_from_db()
        self.assertEqual(o.alert, "confirm_send")
        self.assertEqual(o.events.filter(code="alert_confirm_send").count(), 1)


@override_settings(MODE="live", INTAKE=True, AUTHORIZATIONS=True, DISPATCH=True)
class SyntheticPilot(TestCase):
    def setUp(self):
        from orders import reader, service
        from orders.vault import store
        from qa.fixtures import ticket_png

        self.now = MOMENT
        self.enterContext(patch("django.utils.timezone.now", return_value=self.now))
        manifest = json.loads((release.DOCS / "PRICING-MANIFEST.json").read_bytes())
        # Synthetic operator configuration and deterministic transports. No provider HTTP requests.
        self.enterContext(patch("orders.release.authorized", return_value=manifest))
        self.enterContext(patch("orders.worker.permits_new_work", return_value=True))
        from orders.monitor import pulse

        self.enterContext(patch.dict(os.environ, PB_OWNER_RELEASE="a" * 64))
        pulse("a" * 64)
        self.enterContext(patch("orders.service.permits_new_work", return_value=True))
        self.enterContext(
            patch.dict(
                policy.KIT["release"],
                active_for_sale=[CITY],
                active_services={CITY: ["P3000"]},
                open_findings={"all": []},
            )
        )
        self.enterContext(
            patch.dict(
                os.environ,
                PB_DEEPSEEK_API_KEY="fixture",
                PB_DEEPSEEK_MODEL="deepseek-test",
                PB_OCR_PERMITTED="yes",
                PB_LOB_KEY="live_fixture",
                PB_MAIL_PROVIDER="lob",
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
                PB_TIMING=json.dumps(
                    {
                        CITY: {
                            "certified": {
                                "cutoff": "14:00",
                                "workdays": 1,
                                "transit": 4,
                                "buffer": 2,
                                "valid_until": "2026-07-01",
                                "closures": [],
                                "source": "test",
                            }
                        }
                    }
                ),
                PB_LOB_RATES=json.dumps(
                    {"certified": {str(k): 900 for k in range(3, 19)}, "valid_until": "2026-07-01"}
                ),
            )
        )
        self.post = self.enterContext(patch.object(reader.httpx, "post"))
        self.fetch = self.enterContext(
            patch.object(offices, "inspect", return_value=OfficeTests().evidence())
        )
        self.o = Order.objects.create()
        store(
            self.o, "ticket", ticket_png(CITY, BASIC["issued"], BASIC["number"], "$64.00"), "image/png"
        )
        self.facts = dict(
            BASIC,
            notice=None,
            state="CA",
            sheriff_processes=False,
            printed_deadline="",
            contest_address="",
            sources={**BASIC["sources"], "issued": ["ticket", 1, "Issued 06/01/2026"]},
        )
        self.o.verified = service.verified_key("sample@example.invalid")

    def extract(self, **changes):
        from orders import reader

        self.post.return_value.raise_for_status.return_value.json.return_value = {
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": {"content": json.dumps({**self.facts, **changes})},
                }
            ]
        }
        return reader.extract(self.o)

    def test_reader_rejects_input_over_token_cap_before_provider_call(self):
        from orders import reader

        with patch.object(reader, "MAX_INPUT_TOKENS", 100), self.assertRaises(Stop):
            self.extract()
        self.post.assert_not_called()

    def test_reader_rejects_large_image_over_token_cap_before_provider_call(self):
        from orders import reader

        with (
            patch.object(reader, "_image_tokens", return_value=reader.MAX_INPUT_TOKENS),
            self.assertRaises(Stop),
        ):
            self.extract()
        self.post.assert_not_called()

    def test_reader_accepts_payload_within_token_cap(self):
        from orders import reader

        self.extract()
        self.assertEqual(self.post.call_count, 1)
        self.assertLessEqual(
            reader._text_tokens(reader.PROMPT)
            + reader._text_tokens("ticket page 1")
            + reader._image_tokens(Image.new("RGB", (1200, 1600))),
            reader.MAX_INPUT_TOKENS,
        )

    def test_reader_rejects_changed_values_and_wrong_page(self):
        for change in (
            {"number": "1987"},
            {"amount": "4.00"},
            {"issued": "2026-06-02"},
            {"agencies": ["City of Pasadena"]},
            {"state": "TX"},
            {"sources": {**self.facts["sources"], "issued": ["ticket", 2, "Issued June 1, 2026"]}},
        ):
            with self.assertRaises(Stop):
                self.extract(**change)

    def prepare(self):
        from orders import service
        from orders.vault import read
        from orders.views import DEMO

        service.reading(self.o, self.extract())
        data = read(self.o)
        data["driver"] = {**DEMO, "tier": "P3000", "attested": True}
        service.make_packet(self.o, data)
        self.o.save()
        service.approve(self.o, self.o.proof, "button")

    def test_verified_order_to_tracking_and_receipt(self):
        from orders import providers, worker
        from orders.models import Correspondence
        from orders.vault import read

        self.prepare()
        destination = {**providers.destination(CITY), "line1": "PO BOX 515214"}
        with (
            patch.object(
                providers,
                "pay",
                side_effect=[
                    {"status": "authorized", "pi": "test", "expires": self.now + timedelta(days=5)},
                    {"status": "captured"},
                ],
            ) as payment,
            patch.object(
                providers,
                "send",
                return_value={
                    "recipient": destination,
                    "mail_id": "test",
                    "status": "in_transit",
                    "tracking": "123",
                    "scans": [{"id": "evt_01", "name": "In Transit"}],
                },
            ) as send,
        ):
            for _ in range(4):
                self.assertTrue(worker.run_one())
        self.o.refresh_from_db()
        self.assertEqual(self.o.step, "receipt", self.o.alert)
        self.assertEqual(self.o.payment, "captured")
        self.assertEqual(self.fetch.call_count, 2)
        self.assertEqual(send.call_count, 1)
        self.assertEqual(payment.call_count, 2)
        self.assertEqual(read(self.o)["submitted_office"]["recipient"], destination)
        self.assertEqual(PilotReservation.objects.get().cents, 900)
        self.assertCountEqual(
            Correspondence.objects.values_list("kind", flat=True), ["tracking", "status"]
        )

    def test_new_source_conflict_cancels_uncaptured_hold(self):
        from orders import providers, worker

        self.prepare()
        self.fetch.side_effect = Stop("source")
        with (
            patch.object(
                providers,
                "pay",
                side_effect=[
                    {"status": "authorized", "pi": "test", "expires": self.now + timedelta(days=5)},
                    {"status": "canceled"},
                ],
            ),
            patch.object(providers, "send") as send,
        ):
            for _ in range(4):
                self.assertTrue(worker.run_one())
        self.o.refresh_from_db()
        send.assert_not_called()
        self.assertEqual(self.o.payment, "canceled")
        self.assertEqual(self.o.mail, "none")
        self.assertFalse(self.o.actions.filter(kind="capture").exists())
