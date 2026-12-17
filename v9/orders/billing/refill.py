"""Fail-visible refill orchestration: pre-flight balances, queue on shortfall, circuit breaker."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from orders.billing.adapters import (
    FundingSource,
    ProviderWallet,
    SecurityRefillError,
    default_funding,
    default_wallets,
)
from orders.billing.config import ProviderPolicy, load_policies
from orders.models import Limit, Order, PilotReservation
from orders.pilot import economics
from orders.policy import PILOT_MAX_ORDER_POSTAGE_CENTS, PRICES
from orders.release import DOCS

PAUSE_FILE = Path.home() / "Vault/Ops/STOP"
LOG_DIR = Path(__file__).resolve().parents[2] / ".private" / "billing-refill"
CIRCUIT_FAILURES = 3
MONTHLY_SPENT_PREFIX = "billing-refill:spent-month:"


@dataclass(frozen=True)
class RefillDecision:
    provider: str
    action: str
    balance_cents: int | None
    floor_cents: int
    increment_cents: int
    reason: str
    detail: str
    dry_run: bool

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


def _log_decision(decision: RefillDecision) -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    day = timezone.now().date().isoformat()
    path = LOG_DIR / f"decisions-{day}.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(decision.to_json() + "\n")


def _limit_key(kind: str, provider: str) -> str:
    return f"billing-refill:{kind}:{provider}"


def _circuit_open(provider: str, now):
    row = Limit.objects.filter(key=_limit_key("circuit", provider)).first()
    return bool(row and row.expires > now)


def _backoff_active(provider: str, now):
    row = Limit.objects.filter(key=_limit_key("backoff", provider)).first()
    return bool(row and row.expires > now)


def _security_latched(provider: str):
    return Limit.objects.filter(key=_limit_key("security", provider)).exists()


def _record_failure(provider: str, now):
    key = _limit_key("failures", provider)
    with transaction.atomic():
        row, _ = Limit.objects.select_for_update().get_or_create(
            key=key, defaults={"expires": now + timedelta(days=30), "hits": 0}
        )
        row.hits += 1
        row.expires = now + timedelta(days=30)
        row.save(update_fields=["hits", "expires"])
        failures = row.hits
        backoff_seconds = min(3600, 60 * (2**min(failures, 6)))
        Limit.objects.update_or_create(
            key=_limit_key("backoff", provider),
            defaults={"expires": now + timedelta(seconds=backoff_seconds), "hits": failures},
        )
        if failures >= CIRCUIT_FAILURES:
            Limit.objects.update_or_create(
                key=_limit_key("circuit", provider),
                defaults={"expires": now + timedelta(hours=1), "hits": failures},
            )


def _record_success(provider: str):
    Limit.objects.filter(
        key__in=[
            _limit_key("failures", provider),
            _limit_key("backoff", provider),
            _limit_key("circuit", provider),
        ]
    ).delete()


def _queue_shortfall(provider: str, needed_cents: int, balance_cents: int | None):
    now = timezone.now()
    Limit.objects.update_or_create(
        key=_limit_key("queued", provider),
        defaults={
            "expires": now + timedelta(days=7),
            "hits": max(needed_cents, 1),
        },
    )


def _month_spent_cents(provider: str) -> int:
    month = timezone.now().strftime("%Y-%m")
    row = Limit.objects.filter(key=f"{MONTHLY_SPENT_PREFIX}{provider}:{month}").first()
    return int(row.hits) if row else 0


def _add_month_spent(provider: str, cents: int):
    month = timezone.now().strftime("%Y-%m")
    key = f"{MONTHLY_SPENT_PREFIX}{provider}:{month}"
    with transaction.atomic():
        row, _ = Limit.objects.select_for_update().get_or_create(
            key=key, defaults={"expires": timezone.now() + timedelta(days=400), "hits": 0}
        )
        row.hits += cents
        row.save(update_fields=["hits"])


def _throughput_batch_orders() -> int:
    if settings.MODE == "demo":
        return 2
    week_ago = timezone.now() - timedelta(days=7)
    captured = Order.objects.filter(
        environment="live", payment="captured", created__gte=week_ago
    ).count()
    if captured:
        return max(1, min(5, (captured + 6) // 7))
    return 2


def dynamic_floor(policy: ProviderPolicy) -> int:
    batch = _throughput_batch_orders()
    if policy.name == "lob":
        return batch * PILOT_MAX_ORDER_POSTAGE_CENTS + 2_000
    return max(policy.floor_cents, batch * 15)  # ~3 OCR attempts/order at ~5¢


def _load_costs() -> dict:
    manifest = json.loads((DOCS / "PRICING-MANIFEST.json").read_bytes())
    return manifest["costs"]


def margin_allows(refill_cents: int) -> tuple[bool, str]:
    contributions = [
        int((row.economics or {}).get("contribution", 0))
        for row in PilotReservation.objects.filter(order__environment="live").select_related("order")
    ]
    pooled = sum(contributions)
    if pooled < refill_cents:
        return False, f"pooled_contribution_{pooled}_lt_refill_{refill_cents}"
    costs = _load_costs()
    worst_price = max(PRICES.values())
    unit = economics(worst_price, worst_price, PILOT_MAX_ORDER_POSTAGE_CENTS, costs)
    if unit["contribution"] <= 0:
        return False, "negative_unit_contribution"
    return True, "ok"


def status_snapshot() -> dict:
    now = timezone.now()
    providers = {}
    for policy in load_policies().values():
        providers[policy.name] = {
            "circuit_open": _circuit_open(policy.name, now),
            "backoff_until": Limit.objects.filter(key=_limit_key("backoff", policy.name))
            .values_list("expires", flat=True)
            .first(),
            "security_latched": _security_latched(policy.name),
            "queued_shortfall_cents": Limit.objects.filter(key=_limit_key("queued", policy.name))
            .values_list("hits", flat=True)
            .first(),
            "month_spent_cents": _month_spent_cents(policy.name),
        }
    return {"billing_refill": providers}


def run_refill_cycle(*, dry_run: bool = True, wallets: list[ProviderWallet] | None = None, funding: FundingSource | None = None):
    if PAUSE_FILE.exists():
        decision = RefillDecision("all", "paused", None, 0, 0, "stop_file", str(PAUSE_FILE), dry_run)
        _log_decision(decision)
        return [decision]
    if os.environ.get("PB_BILLING_REFILL", "dry-run").strip().lower() in ("off", "0", "false", "no"):
        decision = RefillDecision("all", "disabled", None, 0, 0, "env_off", "PB_BILLING_REFILL", dry_run)
        _log_decision(decision)
        return [decision]

    now = timezone.now()
    policies = load_policies()
    wallet_by_name = {w.name: w for w in (wallets if wallets is not None else default_wallets())}
    funding = funding if funding is not None else default_funding()
    decisions: list[RefillDecision] = []

    for policy in policies.values():
        wallet = wallet_by_name.get(policy.name)
        if not wallet:
            if policy.name == "gemini_dev":
                wallet = wallet_by_name.get("gemini_dev")
            if not wallet:
                d = RefillDecision(
                    policy.name, "skip", None, 0, 0, "no_wallet_adapter", "", dry_run
                )
                _log_decision(d)
                decisions.append(d)
                continue

        if _security_latched(policy.name):
            d = RefillDecision(
                policy.name,
                "security_latched",
                None,
                dynamic_floor(policy),
                policy.increment_cents,
                "prior_401_403",
                "clear_security_limit_after_key_rotation",
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        if _circuit_open(policy.name, now):
            d = RefillDecision(
                policy.name,
                "circuit_open",
                None,
                dynamic_floor(policy),
                policy.increment_cents,
                "consecutive_failures",
                f"threshold={CIRCUIT_FAILURES}",
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        if _backoff_active(policy.name, now):
            d = RefillDecision(
                policy.name,
                "backoff",
                None,
                dynamic_floor(policy),
                policy.increment_cents,
                "exponential_backoff",
                "",
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        floor = dynamic_floor(policy)
        try:
            snapshot = wallet.read_balance()
        except SecurityRefillError as exc:
            Limit.objects.update_or_create(
                key=_limit_key("security", policy.name),
                defaults={"expires": now + timedelta(days=30), "hits": exc.status},
            )
            d = RefillDecision(
                policy.name,
                "security_event",
                None,
                floor,
                policy.increment_cents,
                "http_auth",
                exc.hint,
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        balance = snapshot.cents
        if balance is None:
            d = RefillDecision(
                policy.name,
                "balance_unknown",
                None,
                floor,
                policy.increment_cents,
                snapshot.source,
                "configure_snapshot_or_key",
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        if balance >= floor:
            d = RefillDecision(
                policy.name,
                "noop",
                balance,
                floor,
                policy.increment_cents,
                "above_floor",
                snapshot.source,
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            _record_success(policy.name)
            continue

        shortfall = floor - balance
        increment = policy.increment_cents
        month_spent = _month_spent_cents(policy.name)
        if month_spent + increment > policy.monthly_cap_cents:
            _queue_shortfall(policy.name, shortfall, balance)
            d = RefillDecision(
                policy.name,
                "queued",
                balance,
                floor,
                increment,
                "monthly_cap",
                f"spent={month_spent} cap={policy.monthly_cap_cents}",
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        ok, margin_reason = margin_allows(increment)
        if not ok:
            _queue_shortfall(policy.name, shortfall, balance)
            d = RefillDecision(
                policy.name,
                "queued",
                balance,
                floor,
                increment,
                "margin_gate",
                margin_reason,
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        # Pre-flight immediately before a transfer attempt (no blind retries).
        try:
            preflight = wallet.read_balance()
        except SecurityRefillError as exc:
            Limit.objects.update_or_create(
                key=_limit_key("security", policy.name),
                defaults={"expires": now + timedelta(days=30), "hits": exc.status},
            )
            d = RefillDecision(
                policy.name,
                "security_event",
                balance,
                floor,
                increment,
                "preflight_http_auth",
                exc.hint,
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            continue

        if preflight.cents is not None and preflight.cents >= floor:
            d = RefillDecision(
                policy.name,
                "noop",
                preflight.cents,
                floor,
                increment,
                "preflight_recovered",
                preflight.source,
                dry_run,
            )
            _log_decision(d)
            decisions.append(d)
            _record_success(policy.name)
            continue

        transfer = funding.transfer(
            provider=policy.name,
            cents=increment,
            dry_run=dry_run,
            reason=f"floor={floor} balance={preflight.cents} shortfall={shortfall}",
        )

        if transfer.executed:
            _add_month_spent(policy.name, increment)
            _record_success(policy.name)
            Limit.objects.filter(key=_limit_key("queued", policy.name)).delete()
            d = RefillDecision(
                policy.name,
                "refilled",
                preflight.cents,
                floor,
                increment,
                transfer.funding_source,
                transfer.detail,
                dry_run,
            )
        elif dry_run:
            d = RefillDecision(
                policy.name,
                "dry_run_transfer",
                preflight.cents,
                floor,
                increment,
                transfer.funding_source,
                transfer.detail,
                True,
            )
        else:
            _record_failure(policy.name, now)
            _queue_shortfall(policy.name, shortfall, preflight.cents)
            d = RefillDecision(
                policy.name,
                "queued",
                preflight.cents,
                floor,
                increment,
                "transfer_not_executed",
                transfer.detail,
                dry_run,
            )
        _log_decision(d)
        decisions.append(d)

    return decisions