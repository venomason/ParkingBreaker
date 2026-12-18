"""Thin wallets and funding sources. Stripe today; bank adapter later without changing orchestration."""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from typing import Protocol

import json

import httpx

from orders.billing.config import deepseek_model, reasoning_backend, vertex_billing_enabled


@dataclass(frozen=True)
class BalanceSnapshot:
    provider: str
    cents: int | None
    source: str  # human-readable origin of the reading


@dataclass(frozen=True)
class TransferResult:
    provider: str
    cents: int
    dry_run: bool
    executed: bool
    funding_source: str
    detail: str


class ProviderWallet(Protocol):
    name: str

    def read_balance(self) -> BalanceSnapshot: ...


class FundingSource(Protocol):
    name: str

    def transfer(
        self, *, provider: str, cents: int, dry_run: bool, reason: str
    ) -> TransferResult: ...


class TicketEvidenceReasoning(Protocol):
    name: str

    def read_balance(self) -> BalanceSnapshot: ...

    def parse_ticket_evidence(self, text: str) -> dict[str, object]: ...


class SecurityRefillError(RuntimeError):
    """401/403 from a provider or funding API — requires credential rotation, never silent."""

    def __init__(self, provider: str, status: int, hint: str):
        super().__init__(f"SECURITY provider={provider} http={status}: {hint}")
        self.provider = provider
        self.status = status
        self.hint = hint


SECURITY_HINT = (
    "Rotate the provider API key in Secret Manager, update PB_LOB_KEY / PB_GEMINI_KEY or "
    "gcloud secrets, verify mode (test vs live), then clear billing-refill security limits "
    "after confirmation. Do not retry automatically."
)


class LobWallet:
    name = "lob"

    def read_balance(self) -> BalanceSnapshot:
        key = os.environ.get("PB_LOB_KEY", "").strip()
        if not key:
            return BalanceSnapshot(self.name, None, "missing_pb_lob_key")
        response = httpx.get(
            "https://api.lob.com/v1/balance",
            auth=(key, ""),
            timeout=20,
            trust_env=False,
        )
        if response.status_code in (401, 403):
            raise SecurityRefillError(self.name, response.status_code, SECURITY_HINT)
        response.raise_for_status()
        payload = response.json()
        # Lob returns balance as a decimal string in dollars.
        dollars = payload.get("balance") or payload.get("available_balance")
        if dollars is None:
            return BalanceSnapshot(self.name, None, "lob_balance_field_missing")
        cents = int(round(float(dollars) * 100))
        return BalanceSnapshot(self.name, cents, "lob_api")


class GeminiPrepaidWallet:
    name = "gemini_dev"

    def read_balance(self) -> BalanceSnapshot:
        # Developer API prepaid has no stable balance endpoint in-product; operator snapshot or env.
        manual = os.environ.get("PB_GEMINI_PREPAID_BALANCE_CENTS", "").strip()
        if manual.isdigit():
            return BalanceSnapshot(self.name, int(manual), "env_snapshot")
        path = os.environ.get("PB_GEMINI_BALANCE_FILE", "").strip()
        if path and os.path.isfile(path):
            raw = open(path, encoding="utf-8").read().strip()  # noqa: SIM115 - small operator file
            if raw.isdigit():
                return BalanceSnapshot(self.name, int(raw), f"file:{path}")
        return BalanceSnapshot(self.name, None, "no_snapshot_configured")


def _deepseek_api_key() -> str:
    return (
        os.environ.get("PB_DEEPSEEK_API_KEY", "").strip()
        or os.environ.get("DEEPSEEK_API_KEY", "").strip()
    )


class DeepSeekReasoningAdapter:
    """Default reasoning / ticket-evidence parsing for billing refill (replaces Vertex in pipeline)."""

    name = "deepseek"

    def read_balance(self) -> BalanceSnapshot:
        manual = os.environ.get("PB_DEEPSEEK_PREPAID_BALANCE_CENTS", "").strip()
        if manual.isdigit():
            return BalanceSnapshot(self.name, int(manual), "env_snapshot")
        path = os.environ.get("PB_DEEPSEEK_BALANCE_FILE", "").strip()
        if path and os.path.isfile(path):
            raw = open(path, encoding="utf-8").read().strip()  # noqa: SIM115
            if raw.isdigit():
                return BalanceSnapshot(self.name, int(raw), f"file:{path}")
        if _deepseek_api_key():
            return BalanceSnapshot(self.name, None, "api_key_present_no_balance_meter")
        return BalanceSnapshot(self.name, None, "no_key_or_snapshot")

    def parse_ticket_evidence(self, text: str) -> dict[str, object]:
        key = _deepseek_api_key()
        if not key:
            return {"backend": self.name, "skipped": True, "reason": "missing_api_key"}
        snippet = text.strip()
        if not snippet:
            return {"backend": self.name, "skipped": True, "reason": "empty_evidence"}
        model = deepseek_model()
        response = httpx.post(
            "https://api.deepseek.com/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Extract parking-ticket facts as compact JSON keys only: "
                            "issuer, amount_cents, violation_date, location."
                        ),
                    },
                    {"role": "user", "content": snippet[:12_000]},
                ],
                "response_format": {"type": "json_object"},
            },
            timeout=60,
            trust_env=False,
        )
        if response.status_code in (401, 403):
            raise SecurityRefillError(self.name, response.status_code, SECURITY_HINT)
        response.raise_for_status()
        payload = response.json()
        content = (
            payload.get("choices", [{}])[0].get("message", {}).get("content", "")
        )
        try:
            parsed = json.loads(content) if content else {}
        except json.JSONDecodeError:
            parsed = {"raw": content[:500]}
        return {"backend": self.name, "model": model, "parsed": parsed}


class VertexCreditWallet:
    name = "vertex_gcp"

    def read_balance(self) -> BalanceSnapshot:
        manual = os.environ.get("PB_VERTEX_CREDIT_BALANCE_CENTS", "").strip()
        if manual.isdigit():
            return BalanceSnapshot(self.name, int(manual), "env_snapshot")
        project = os.environ.get("PB_VERTEX_PROJECT", "neuraldraft-parkingbreaker").strip()
        try:
            proc = subprocess.run(
                [
                    "gcloud",
                    "billing",
                    "projects",
                    "describe",
                    project,
                    "--format=json(billingEnabled,billingAccountName)",
                ],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
                stdin=subprocess.DEVNULL,
            )
        except OSError:
            return BalanceSnapshot(self.name, None, "gcloud_unavailable")
        if proc.returncode != 0:
            if "403" in proc.stderr or "401" in proc.stderr:
                raise SecurityRefillError(self.name, 403, SECURITY_HINT)
            return BalanceSnapshot(self.name, None, "gcloud_billing_describe_failed")
        return BalanceSnapshot(self.name, None, "billing_linked_credit_not_metered_here")


class StripeFundingSource:
    """Placeholder funding rail. Swap for a bank ACH adapter with the same interface."""

    name = "stripe"

    def transfer(self, *, provider: str, cents: int, dry_run: bool, reason: str) -> TransferResult:
        if dry_run:
            return TransferResult(
                provider=provider,
                cents=cents,
                dry_run=True,
                executed=False,
                funding_source=self.name,
                detail=f"would_transfer:{reason}",
            )
        # No silent charges: live execution requires a future bank/Stripe implementation.
        return TransferResult(
            provider=provider,
            cents=cents,
            dry_run=False,
            executed=False,
            funding_source=self.name,
            detail="live_funding_not_wired_queue_operator_top_up",
        )


def default_reasoning_backend() -> TicketEvidenceReasoning | None:
    if reasoning_backend() == "deepseek":
        return DeepSeekReasoningAdapter()
    if reasoning_backend() == "gemini_dev":
        return GeminiPrepaidWallet()
    return None


def default_wallets() -> list[ProviderWallet]:
    wallets: list[ProviderWallet] = [LobWallet()]
    if reasoning_backend() == "deepseek":
        wallets.append(DeepSeekReasoningAdapter())
    else:
        wallets.append(GeminiPrepaidWallet())
    if vertex_billing_enabled():
        wallets.append(VertexCreditWallet())
    return wallets


def default_funding() -> FundingSource:
    return StripeFundingSource()


def pipeline_selection() -> dict[str, str | bool]:
    reasoning = default_reasoning_backend()
    return {
        "reasoning_backend": reasoning.name if reasoning else reasoning_backend(),
        "funding_source": default_funding().name,
        "vertex_billing_enabled": vertex_billing_enabled(),
    }