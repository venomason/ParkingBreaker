"""AI audit records, articulation approvals and retention-preserving sweep."""

import hashlib
from datetime import timedelta

from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from orders.ai_log import get_articulation_record, record_ai_call, save_articulation_record
from orders.management.commands.sweep import PRESERVED_ARTIFACT_ROLES
from orders.models import (
    AiCall,
    Approval,
    ArticulationRecord,
    Artifact,
    Challenge,
    ImmutableRecordError,
    Order,
)


def _artifact(order, role, content=b"sample"):
    return Artifact.objects.create(
        order=order,
        role=role,
        content=content,
        mime="application/octet-stream",
        digest=hashlib.sha256(content).hexdigest(),
    )


class AiCallTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(step="preview")

    def test_record_ai_call_defaults_and_metadata(self):
        call = record_ai_call(
            order=self.order,
            provider="deepseek",
            model="deepseek-flash",
            role="formalize",
            status="ok",
        )
        self.assertIsNotNone(call)
        call.refresh_from_db()
        self.assertEqual(call.order_id, self.order.pk)
        self.assertEqual(
            (call.provider, call.model, call.role, call.status),
            ("deepseek", "deepseek-flash", "formalize", "ok"),
        )
        self.assertEqual(call.input_tokens, 0)
        self.assertEqual(call.output_tokens, 0)
        self.assertIsNone(call.cached_tokens)
        self.assertIsNone(call.cost_cents)
        self.assertIsNotNone(call.created)

        zero = record_ai_call(
            provider="deepseek",
            model="deepseek-flash",
            role="check",
            status="ok",
            input_tokens=120,
            output_tokens=30,
            cached_tokens=0,
            cost_cents=0,
        )
        zero.refresh_from_db()
        self.assertIsNone(zero.order_id)
        self.assertEqual(
            (zero.input_tokens, zero.output_tokens, zero.cached_tokens, zero.cost_cents), (120, 30, 0, 0)
        )

    def test_ai_call_rejects_invalid_input_best_effort(self):
        cases = (
            {"input_tokens": -1},
            {"output_tokens": -1},
            {"cached_tokens": -1},
            {"cost_cents": -1},
            {"input_tokens": True},
            {"output_tokens": "10"},
            {"cached_tokens": 1.5},
            {"cost_cents": "free"},
            {"role": "unknown"},
            {"provider": ""},
            {"model": "   "},
            {"status": ""},
        )
        for extra in cases:
            with self.subTest(extra=extra):
                kwargs = {
                    "order": self.order,
                    "provider": "deepseek",
                    "model": "deepseek-flash",
                    "role": "intake",
                    "status": "ok",
                }
                kwargs.update(extra)
                self.assertIsNone(record_ai_call(**kwargs))
        self.assertFalse(AiCall.objects.exists())

        with self.assertRaises(ValueError):
            AiCall(
                provider="deepseek",
                model="deepseek-flash",
                role="intake",
                status="ok",
                input_tokens=-5,
            ).save()
        with self.assertRaises(ValueError):
            AiCall(
                provider="deepseek",
                model="deepseek-flash",
                role="bogus",
                status="ok",
            ).save()
        self.assertFalse(AiCall.objects.exists())

    def test_ai_call_has_no_raw_text_fields(self):
        names = {f.name for f in AiCall._meta.concrete_fields}
        self.assertEqual(
            names,
            {
                "id",
                "order",
                "provider",
                "model",
                "role",
                "status",
                "input_tokens",
                "output_tokens",
                "cached_tokens",
                "cost_cents",
                "created",
            },
        )
        for forbidden in ("prompt", "response", "text", "content", "raw", "body", "messages"):
            self.assertNotIn(forbidden, names)

    def test_ai_call_is_append_only_and_keeps_row_on_order_delete(self):
        call = record_ai_call(
            order=self.order,
            provider="deepseek",
            model="deepseek-flash",
            role="formalize",
            status="ok",
            cost_cents=3,
        )
        call.provider = "other"
        with self.assertRaises(ImmutableRecordError):
            call.save()
        with self.assertRaises(ImmutableRecordError):
            call.delete()
        with self.assertRaises(ImmutableRecordError):
            AiCall.objects.filter(pk=call.pk).update(provider="other")
        with self.assertRaises(ImmutableRecordError):
            AiCall.objects.filter(pk=call.pk).delete()
        call.refresh_from_db()
        self.assertEqual(call.provider, "deepseek")

        self.order.delete()
        call.refresh_from_db()
        self.assertIsNone(call.order_id)


class ArticulationRecordTests(TestCase):
    def setUp(self):
        self.order = Order.objects.create(step="preview")

    def test_create_read_and_computed_hashes(self):
        self.assertIsNone(get_articulation_record(self.order))
        record = save_articulation_record(
            order=self.order,
            revision=1,
            original_text="I saw a sign.",
            formalized_text="I observed a sign.",
            approved_text="I observed a sign.",
            check_json={"passed": True, "flags": []},
            language="en",
            mode="formalize",
        )
        self.assertIsInstance(record, ArticulationRecord)
        loaded = get_articulation_record(self.order)
        self.assertEqual(loaded.pk, record.pk)
        self.assertEqual(loaded.original_text, "I saw a sign.")
        self.assertEqual(loaded.formalized_text, "I observed a sign.")
        self.assertEqual(loaded.approved_text, "I observed a sign.")
        self.assertEqual(loaded.check_json, {"passed": True, "flags": []})
        self.assertEqual(loaded.mode, "formalize")
        self.assertEqual(loaded.language, "en")
        self.assertEqual(loaded.original_sha256, hashlib.sha256(b"I saw a sign.").hexdigest())
        self.assertEqual(loaded.formalized_sha256, hashlib.sha256(b"I observed a sign.").hexdigest())
        self.assertEqual(loaded.approved_sha256, hashlib.sha256(b"I observed a sign.").hexdigest())
        self.assertIsNotNone(loaded.created)

    def test_revisions_and_explicit_hashes(self):
        first = save_articulation_record(
            order=self.order,
            revision=1,
            original_text="one",
            formalized_text="two",
            approved_text="one",
            mode="verbatim",
            approved_sha256="a" * 64,
            original_sha256="b" * 64,
            formalized_sha256="c" * 64,
        )
        second = save_articulation_record(
            order=self.order,
            revision=2,
            original_text="one",
            formalized_text="three",
            approved_text="three",
        )
        self.assertEqual(first.approved_sha256, "a" * 64)
        self.assertEqual(first.mode, "verbatim")
        self.assertEqual(get_articulation_record(self.order).pk, second.pk)
        self.assertEqual(get_articulation_record(self.order, revision=1).pk, first.pk)
        self.assertIsNone(get_articulation_record(self.order, revision=99))

    def test_immutable_update_and_delete_rejected(self):
        record = save_articulation_record(
            order=self.order,
            revision=1,
            original_text="original",
            formalized_text="formalized",
            approved_text="approved",
            check_json={"ok": True},
        )
        record.approved_text = "tampered"
        with self.assertRaises(ImmutableRecordError):
            record.save()
        with self.assertRaises(ImmutableRecordError):
            record.delete()
        with self.assertRaises(ImmutableRecordError):
            ArticulationRecord.objects.filter(pk=record.pk).update(approved_text="tampered")
        with self.assertRaises(ImmutableRecordError):
            ArticulationRecord.objects.filter(pk=record.pk).delete()
        loaded = get_articulation_record(self.order)
        self.assertEqual(loaded.approved_text, "approved")

    def test_invalid_values_rejected(self):
        with self.assertRaises(ValueError):
            save_articulation_record(
                order=self.order,
                revision=1,
                original_text="one",
                formalized_text="two",
                approved_text="three",
                mode="rewrite",
            )
        with self.assertRaises(ValueError):
            save_articulation_record(
                order=self.order,
                revision=1,
                original_text="one",
                formalized_text="two",
                approved_text="three",
                approved_sha256="",
            )
        with self.assertRaises(ValueError):
            ArticulationRecord(
                order=self.order,
                revision=1,
                original_text=None,
                formalized_text="two",
                approved_text="three",
                check_json={},
                approved_sha256="a" * 64,
                original_sha256="b" * 64,
                formalized_sha256="c" * 64,
            ).save()
        self.assertFalse(ArticulationRecord.objects.exists())


class SweepRetentionTests(TestCase):
    def _populate(self, order):
        approval = Approval.objects.create(
            order=order, revision=1, digest="d" * 64, terms="demo", method="click"
        )
        call = record_ai_call(
            order=order,
            provider="deepseek",
            model="deepseek-flash",
            role="formalize",
            status="ok",
            input_tokens=50,
            output_tokens=20,
            cost_cents=1,
        )
        self.assertIsNotNone(call)
        articulation = save_articulation_record(
            order=order,
            revision=1,
            original_text="original statement",
            formalized_text="formalized statement",
            approved_text="formalized statement",
            check_json={"ok": True},
        )
        kept = [_artifact(order, role) for role in sorted(PRESERVED_ARTIFACT_ROLES)]
        dropped = [_artifact(order, "packet"), _artifact(order, "ticket")]
        Challenge.objects.create(
            order=order,
            purpose="verify",
            target="demo@example.test",
            code="123456",
            expires=timezone.now() - timedelta(minutes=1),
        )
        return approval, call, articulation, kept, dropped

    def _assert_preserved(self, order, approval, call, articulation, kept):
        order.refresh_from_db()
        self.assertEqual(order.step, "expired")
        self.assertEqual(bytes(order.data), b"")
        self.assertEqual(order.verified, "")
        self.assertEqual(order.identity, "")
        self.assertFalse(order.challenge_set.exists())
        self.assertEqual(
            set(order.files.values_list("role", flat=True)),
            set(PRESERVED_ARTIFACT_ROLES),
        )
        self.assertEqual(order.files.count(), len(kept))
        self.assertTrue(Approval.objects.filter(pk=approval.pk).exists())
        self.assertTrue(AiCall.objects.filter(pk=call.pk, order=order).exists())
        self.assertEqual(
            get_articulation_record(order).pk,
            articulation.pk,
        )
        # Sweep scrubs statement plaintext but preserves non-PII hashes and mode.
        rec = get_articulation_record(order)
        self.assertEqual(rec.approved_text, "[redacted by CCPA purge]")
        self.assertEqual(rec.original_text, "[redacted by CCPA purge]")
        self.assertEqual(rec.formalized_text, "[redacted by CCPA purge]")
        self.assertEqual(rec.approved_sha256, articulation.approved_sha256)
        self.assertEqual(rec.original_sha256, articulation.original_sha256)
        self.assertEqual(rec.formalized_sha256, articulation.formalized_sha256)
        self.assertEqual(rec.mode, articulation.mode)
        self.assertEqual(rec.check_json, {"redacted": True, "problem_counts": {}})

    def test_24h_abandoned_draft_preserves_audit_and_approvals(self):
        order = Order.objects.create(step="preview", environment=settings.MODE, data=b"private")
        Order.objects.filter(pk=order.pk).update(updated=timezone.now() - timedelta(hours=25))
        approval, call, articulation, kept, dropped = self._populate(order)

        call_command("sweep")

        self._assert_preserved(order, approval, call, articulation, kept)
        self.assertFalse(order.files.filter(pk__in=[a.pk for a in dropped]).exists())

    def test_30d_closed_order_preserves_audit_and_approvals(self):
        now = timezone.now()
        order = Order.objects.create(
            step="preview",
            environment=settings.MODE,
            payment="captured",
            mail="none",
            closed=now - timedelta(days=31),
            data=b"private",
        )
        Order.objects.filter(pk=order.pk).update(updated=now)
        approval, call, articulation, kept, dropped = self._populate(order)

        call_command("sweep")

        self._assert_preserved(order, approval, call, articulation, kept)
        self.assertFalse(order.files.filter(pk__in=[a.pk for a in dropped]).exists())
