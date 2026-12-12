"""Launch mailing prices: $25 certified, $15 standard first-class."""

CERTIFIED_CENTS = 2500
STANDARD_CENTS = 1500
PRICE_ARMS: dict[str, int] = {"P2500": 2500, "P1500": 1500}
ALLOWED_PRICE_CENTS: frozenset[int] = frozenset(PRICE_ARMS.values())
PRICE_EXPERIMENT_ID = "launch-two-tier-2026-12"
_ASSIGNMENT_SALT = PRICE_EXPERIMENT_ID


def assigned_price(customer_id: str) -> int:
    """Default certified price before an explicit tier choice at authorization."""
    if not isinstance(customer_id, str) or not customer_id.strip():
        raise ValueError("customer id required")
    return CERTIFIED_CENTS


def price_arm(amount_cents: int) -> str:
    """The arm label recorded with a case's amount."""
    for arm, cents in PRICE_ARMS.items():
        if cents == amount_cents:
            return arm
    raise ValueError("not a price-test amount")
