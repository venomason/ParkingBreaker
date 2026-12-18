"""Operator-tunable defaults. Override with PB_BILLING_REFILL_JSON when needed."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from orders.policy import PILOT_MAX_ORDER_POSTAGE_CENTS

_DEFAULT_DEEPSEEK_MODEL = "deepseek-flash"


def deepseek_model() -> str:
    return (
        os.environ.get("PB_DEEPSEEK_MODEL", _DEFAULT_DEEPSEEK_MODEL).strip()
        or _DEFAULT_DEEPSEEK_MODEL
    )


@dataclass(frozen=True)
class ProviderPolicy:
    name: str
    floor_cents: int
    increment_cents: int
    monthly_cap_cents: int
    cadence_hours: int = 6


def _base_policies() -> dict[str, ProviderPolicy]:
    # Fixed increments and predictable cadence; floors scale with pilot postage assumptions.
    batch_buffer = 2_000
    lob_floor = 2 * PILOT_MAX_ORDER_POSTAGE_CENTS + batch_buffer
    ocr_floor = 500  # ~10 DeepSeek Flash scans at ~$0.05 without live metering
    return {
        "lob": ProviderPolicy(
            name="lob",
            floor_cents=lob_floor,
            increment_cents=5_000,
            monthly_cap_cents=20_000,
            cadence_hours=6,
        ),
        "deepseek": ProviderPolicy(
            name="deepseek",
            floor_cents=ocr_floor,
            increment_cents=2_500,
            monthly_cap_cents=5_000,
            cadence_hours=12,
        ),
    }


def load_policies() -> dict[str, ProviderPolicy]:
    raw = os.environ.get("PB_BILLING_REFILL_JSON", "").strip()
    base = _base_policies()
    if not raw:
        return base
    patch = json.loads(raw)
    out = dict(base)
    for key, row in patch.items():
        if key not in out:
            continue
        current = out[key]
        out[key] = ProviderPolicy(
            name=current.name,
            floor_cents=int(row.get("floor_cents", current.floor_cents)),
            increment_cents=int(row.get("increment_cents", current.increment_cents)),
            monthly_cap_cents=int(row.get("monthly_cap_cents", current.monthly_cap_cents)),
            cadence_hours=int(row.get("cadence_hours", current.cadence_hours)),
        )
    return out