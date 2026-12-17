"""Map durable records to customer-visible facts without exposing provider payloads."""

from datetime import datetime

from .vault import read


def dispatch_state(order, now):
    if (
        order.environment != "live"
        or order.closed
        or order.step not in ("processing", "hold")
        or order.payment not in ("authorized", "captured")
        or (order.mail != "none" and not (order.replacement and order.mail == "returned"))
    ):
        return ""
    window = read(order).get("dispatch_window", {})
    if not window.get("dispatch_due") or now > datetime.fromisoformat(window["dispatch_due"]):
        return "overdue"
    if now > datetime.fromisoformat(window["dispatch_target"]):
        return "past_target"
    return "on_time"


PAYMENTS = {
    "none": "No charge",
    "needs_card": "Waiting for your card",
    "authorizing": "Checking your card",
    "authorized": "Temporary hold",
    "captured": "Charged",
    "canceled": "Hold released",
    "unknown": "Checking payment",
    "refunded": "Refunded",
}
MAILING = {
    "none": "Not submitted",
    "pending": "Checking submission",
    "submitted": "Awaiting acceptance",
    "accepted": "Accepted for mailing",
    "delivered": "Delivery reported",
    "returned": "Returned",
}
EVENTS = {
    "approved": "You approved the packet",
    "replacement_approved": "You approved the replacement",
    "authorize_authorized": "Card hold confirmed",
    "verify_authorized": "Card hold confirmed",
    "lookup_authorize_authorized": "Card hold confirmed",
    "capture_captured": "Service fee charged",
    "confirmed_captured": "Service fee charged",
    "confirmed_canceled": "Unused card hold released",
    "cancel_canceled": "Unused card hold released",
    "refund_refunded": "Refund confirmed",
    "confirmed_refunded": "Refund confirmed",
    "replacement_opened": "A corrected packet is available to prepare",
    "staff_refund": "Refund requested",
}

POSTAL = {
    "submitted": "Submitted to the mailing service",
    "accepted": "Accepted by the mailing service",
    "in_transit": "Postal transit reported",
    "delivered": "Delivery reported",
    "returned": "Returned to sender",
}
for prefix in ("send_", "lookup_send_", "track_"):
    EVENTS.update({prefix + state: label for state, label in POSTAL.items()})


def customer_status(order, data):
    history = []
    seen = set()
    for code, at in (
        order.events.filter(code__in=EVENTS).order_by("created", "id").values_list("code", "created")
    ):
        if code == "replacement_approved":
            seen.clear()
        title = EVENTS[code]
        if title not in seen:
            history.append({"title": title, "at": at})
            seen.add(title)
    postal = MAILING.get(order.mail, "Checking mailing")
    if order.mail == "accepted" and data.get("posting", {}).get("status") == "in_transit":
        postal = "In transit"
    return {
        "history": history,
        "payment_label": PAYMENTS.get(order.payment, "Checking payment"),
        "mail_label": postal,
    }
