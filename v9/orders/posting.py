"""Customer status receipts. Provider acceptance alone never creates a posting record.

V9-NO-OPERATOR-ADDRESS-ON-MAIL: this PDF is a customer download, never part of the
physical mail piece. It intentionally carries no operator/business address.
"""

import re
from datetime import datetime
from io import BytesIO

from django.conf import settings
from django.utils import timezone
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from .packets import LOCK
from .policy import PROFILES, SERVICES, service


def observe(o, d, status, tracking):
    stamp = timezone.now().isoformat()
    d.setdefault("accepted_at", stamp)
    if tracking and isinstance(tracking, str) and re.fullmatch(r"[A-Za-z0-9 -]{5,60}", tracking):
        d["tracking"] = tracking
    if status in {"in_transit", "delivered"} or settings.MODE == "demo":
        d.setdefault("posting", {"observed": stamp, "status": status, "proof": o.proof})


def available(o, d):
    event = d.get("posting", {})
    return bool(
        o.tier in ("P3000", "P2500")
        and o.step == "receipt"
        and o.mail in ("accepted", "delivered", "returned")
        and o.proof
        and event.get("proof") == o.proof
        and d.get("tracking")
        and d.get("accepted_at")
        and (event.get("status") in {"in_transit", "delivered"} or settings.MODE == "demo")
    )


def local_stamp(value):
    return timezone.localtime(datetime.fromisoformat(value)).strftime("%b %d, %Y   %I:%M %p %Z")


def record(o, d):
    if not available(o, d):
        raise ValueError("No posting record")
    sample = settings.MODE != "live"
    with LOCK:
        stream = BytesIO()
        pdf = canvas.Canvas(stream, pagesize=(612, 792), invariant=1)
        pdf.setTitle("Mailing status record")
        pdf.setAuthor("Parking Breaker LA")

        def line(y, label, size=11, font="Body", color="#152744"):
            pdf.setFillColor(color)
            pdf.setFont(font, size)
            pdf.drawString(52, y, label)

        def heading(y, label):
            line(y, label, 9, "Bold", "#2353be")

        line(733, "Parking Breaker LA", 15, "Bold")
        if sample:
            line(703, "SIMULATION ONLY • NO REAL MAIL", 11, "Bold", "#9f3700")
        line(653, "Mailing status record", 26, "Bold")
        line(625, f"Order {o.id}")
        line(605, "Corrected replacement" if o.replacement else "Original request")
        pdf.setStrokeColor("#bfc6d0")
        pdf.line(52, 580, 560, 580)
        heading(550, "DESTINATION")
        recipient = d.get("submitted_office", {}).get("recipient")
        if recipient:
            lines = [
                recipient["name"],
                recipient.get("line2"),
                recipient["line1"],
                f"{recipient['city']}, {recipient['state']} {recipient['postal_code']}",
            ]
        elif sample:
            lines = PROFILES[o.issuer]["mail"]["lines"]
        else:
            raise ValueError("Missing submitted destination")
        for i, row in enumerate(filter(None, lines)):
            line(526 - i * 18, row)
        heading(427, "SERVICE AND TRACKING")
        line(404, SERVICES[service(o.issuer, o.tier)])
        for i, row in enumerate(simpleSplit(d["tracking"], "Bold", 11, 505)):
            line(382 - i * 18, row, 11, "Bold")
        heading(319, "MAILING SERVICE ACCEPTANCE OBSERVED")
        line(296, local_stamp(d["accepted_at"]))
        heading(247, "FIRST POSTAL UPDATE OBSERVED")
        line(224, local_stamp(d["posting"]["observed"]))
        line(
            202,
            "Simulated handoff" if sample else d["posting"]["status"].replace("_", " ").capitalize(),
            11,
            "Bold",
        )
        pdf.line(52, 150, 560, 150)
        line(122, "These are observation times. This record does not establish a postmark,", 10)
        line(105, "timely receipt by the agency, or the result of a review.", 10)
        pdf.save()
        return stream.getvalue()
