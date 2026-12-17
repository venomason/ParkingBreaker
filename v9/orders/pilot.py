"""Reserve capacity before the first payment effect and before each re-mail."""

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone

from .models import PilotReservation
from .policy import LA, PILOT_MAX_CONCURRENT, PILOT_MAX_LOB_CENTS, PILOT_MAX_ORDER_POSTAGE_CENTS, Stop

LIMITS = {
    "orders": 5,
    "unresolved": PILOT_MAX_CONCURRENT,
    "daily_cents": 5000,
    "aggregate_cents": PILOT_MAX_LOB_CENTS,
    "order_cents": PILOT_MAX_ORDER_POSTAGE_CENTS,
}


def economics(price, base, postage, costs):
    """Integer cents, round upward for each fee. Never compound prior price changes."""
    if (
        not all(type(n) is int and n > 0 for n in (price, base, postage))
        or abs(price - base) * 100 > 10 * base
    ):
        raise Stop("service")

    def portion(amount, bps):
        return (amount * bps + 9999) // 10000

    required = ("card_bps", "card_fixed", "operating", "acquisition", "refund_bps", "reprint_bps")
    if not all(type(costs.get(k)) is int and costs[k] >= 0 for k in required):
        raise Stop("service")
    fees = portion(price, costs["card_bps"]) + costs["card_fixed"]
    reserve = portion(price, costs["refund_bps"]) + portion(postage, costs["reprint_bps"])
    contribution = price - postage - fees - reserve - costs["operating"] - costs["acquisition"]
    if contribution * 100 < 30 * price:
        raise Stop("service")
    return {
        "price": price,
        "postage": postage,
        "fees": fees,
        "reserve": reserve,
        "contribution": contribution,
        "target_met": contribution * 100 >= 40 * price,
        "inputs": costs,
    }


@transaction.atomic
def reserve(o, cents, calculation, *, dispatch=False):
    if settings.MODE != "live":
        return
    if o.environment != "live" or type(cents) is not int or not 0 < cents <= LIMITS["order_cents"]:
        raise Stop("capacity")
    # One short transaction across all approval and dispatch workers. No remote I/O.
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(917031, 9)")
    day = timezone.now().astimezone(LA).date()
    prior = None
    total = daily = 0
    orders = set()
    unresolved = set()
    for row in PilotReservation.objects.filter(order__environment="live").select_related("order"):
        if row.order_id == o.pk and row.revision == o.revision:
            prior = row
            continue
        total += row.cents
        if row.day == day:
            daily += row.cents
        orders.add(row.order_id)
        if row.order.alert or row.order.step not in ("receipt", "expired"):
            unresolved.add(row.order_id)
    if (
        len(orders | {o.pk}) > LIMITS["orders"]
        or len(unresolved | {o.pk}) > LIMITS["unresolved"]
        or total + cents > LIMITS["aggregate_cents"]
        or daily + cents > LIMITS["daily_cents"]
        or (o.replacement and o.pk not in orders)
    ):
        raise Stop("capacity")
    if prior:
        if prior.cents != cents or prior.proof != o.proof or prior.replacement != o.replacement:
            raise Stop("service")
        if dispatch and prior.day != day:
            prior.day = day
            prior.save(update_fields=["day"])
    elif dispatch:
        raise Stop("service")
    else:
        PilotReservation.objects.create(
            order=o,
            revision=o.revision,
            proof=o.proof,
            cents=cents,
            replacement=o.replacement,
            day=day,
            economics=calculation,
        )
