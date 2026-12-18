import json
import os
from datetime import timedelta
from unittest.mock import MagicMock, patch

from django.test import TestCase
from django.utils import timezone

from orders.billing.adapters import BalanceSnapshot, SecurityRefillError, TransferResult
from orders.billing.refill import RefillDecision, margin_allows, run_refill_cycle
from orders.models import Limit


class BillingRefillTests(TestCase):
    def test_security_event_latches_without_transfer(self):
        wallet = MagicMock()
        wallet.name = "lob"
        wallet.read_balance.side_effect = SecurityRefillError("lob", 401, "rotate_keys")

        decisions = run_refill_cycle(dry_run=True, wallets=[wallet], funding=MagicMock())
        self.assertEqual(decisions[0].action, "security_event")
        self.assertTrue(Limit.objects.filter(key="billing-refill:security:lob").exists())

    def test_preflight_noop_when_recovered(self):
        wallet = MagicMock()
        wallet.name = "lob"
        wallet.read_balance.side_effect = [
            BalanceSnapshot("lob", 500, "test"),
            BalanceSnapshot("lob", 5000, "test"),
        ]
        funding = MagicMock()

        with (
            patch("orders.billing.refill.load_policies") as policies,
            patch("orders.billing.refill.margin_allows", return_value=(True, "ok")),
        ):
            from orders.billing.config import ProviderPolicy

            policies.return_value = {
                "lob": ProviderPolicy("lob", 4000, 5000, 20_000),
            }
            decisions = run_refill_cycle(dry_run=True, wallets=[wallet], funding=funding)
        self.assertEqual(decisions[0].action, "noop")
        self.assertEqual(decisions[0].reason, "preflight_recovered")
        funding.transfer.assert_not_called()

    def test_circuit_opens_after_failures(self):
        now = timezone.now()
        Limit.objects.create(
            key="billing-refill:circuit:lob",
            expires=now + timedelta(hours=1),
            hits=3,
        )
        wallet = MagicMock()
        wallet.name = "lob"

        with patch("orders.billing.refill.load_policies") as policies:
            from orders.billing.config import ProviderPolicy

            policies.return_value = {"lob": ProviderPolicy("lob", 4000, 5000, 20_000)}
            decisions = run_refill_cycle(dry_run=True, wallets=[wallet], funding=MagicMock())
        self.assertEqual(decisions[0].action, "circuit_open")
        wallet.read_balance.assert_not_called()

    def test_dry_run_transfer_planned(self):
        wallet = MagicMock()
        wallet.name = "lob"
        wallet.read_balance.side_effect = [
            BalanceSnapshot("lob", 100, "test"),
            BalanceSnapshot("lob", 100, "test"),
        ]
        funding = MagicMock()
        funding.transfer.return_value = TransferResult(
            "lob", 5000, True, False, "stripe", "would_transfer"
        )

        with (
            patch("orders.billing.refill.load_policies") as policies,
            patch("orders.billing.refill.margin_allows", return_value=(True, "ok")),
        ):
            from orders.billing.config import ProviderPolicy

            policies.return_value = {"lob": ProviderPolicy("lob", 4000, 5000, 20_000)}
            decisions = run_refill_cycle(dry_run=True, wallets=[wallet], funding=funding)
        self.assertEqual(decisions[0].action, "dry_run_transfer")
        funding.transfer.assert_called_once()

    def test_margin_gate_queues_without_transfer(self):
        wallet = MagicMock()
        wallet.name = "lob"
        wallet.read_balance.return_value = BalanceSnapshot("lob", 100, "test")
        funding = MagicMock()

        with (
            patch("orders.billing.refill.load_policies") as policies,
            patch("orders.billing.refill.margin_allows", return_value=(False, "no_profit")),
        ):
            from orders.billing.config import ProviderPolicy

            policies.return_value = {"lob": ProviderPolicy("lob", 4000, 5000, 20_000)}
            decisions = run_refill_cycle(dry_run=True, wallets=[wallet], funding=funding)
        self.assertEqual(decisions[0].action, "queued")
        self.assertEqual(decisions[0].reason, "margin_gate")
        funding.transfer.assert_not_called()

    def test_decision_json_roundtrip(self):
        blob = RefillDecision("lob", "noop", 900, 4000, 5000, "above_floor", "", True).to_json()
        self.assertIn('"action": "noop"', blob)
        self.assertEqual(json.loads(blob)["balance_cents"], 900)

    def test_deepseek_is_default_reasoning_and_stripe_funding(self):
        from orders.billing.adapters import (
            DeepSeekReasoningAdapter,
            default_funding,
            default_reasoning_backend,
            default_wallets,
            pipeline_selection,
        )
        from orders.billing.config import deepseek_model

        self.assertEqual(deepseek_model(), "deepseek-flash")
        self.assertIsInstance(default_reasoning_backend(), DeepSeekReasoningAdapter)
        self.assertEqual(default_funding().name, "stripe")
        self.assertEqual([wallet.name for wallet in default_wallets()], ["lob", "deepseek"])
        self.assertEqual(
            pipeline_selection(),
            {"reasoning_backend": "deepseek", "funding_source": "stripe"},
        )

    def test_deepseek_model_is_configurable(self):
        from orders.billing.config import deepseek_model

        with patch.dict(os.environ, PB_DEEPSEEK_MODEL="deepseek-reasoner"):
            self.assertEqual(deepseek_model(), "deepseek-reasoner")