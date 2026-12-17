"""Synthetic citation / notice PNG fixtures (TEST ONLY)."""

from __future__ import annotations

import io
from typing import Final

from PIL import Image, ImageDraw, ImageFont

_AGENCY_NAMES: Final[dict[str, str]] = {
    "santa_monica": "City of Santa Monica Parking Services",
    "lasd": "Los Angeles County Sheriff — Parking Enforcement",
    "beverly_hills": "City of Beverly Hills Parking Violations",
    "pasadena": "City of Pasadena Transportation Department",
    "ladot": "Los Angeles Department of Transportation (LADOT)",
    "torrance": "City of Torrance Parking Enforcement",
}

_WIDTH = 1200
_HEIGHT = 1600
_MARGIN = 60


def _agency_label(issuer: str) -> str:
    name = _AGENCY_NAMES.get(issuer)
    if name is None:
        name = f"Unknown Agency ({issuer})"
    return name


def sample_mark_png() -> bytes:
    """A transparent, plainly synthetic mark for the signature slot."""
    image = Image.new("RGBA", (720, 180), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)
    draw.text((30, 34), "TEST ONLY", fill="#243b72", font=_load_font(92))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def sample_receipt_png(issued: str, plate: str) -> bytes:
    """Supporting document for the fictional driver's paid parking statement."""
    image = Image.new("RGB", (1152, 1300), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((24, 24, 1127, 1275), outline="#415064", width=4)
    draw.text((90, 115), "TEST ONLY    /    SAMPLE RECEIPT", fill="#a22c23", font=_load_font(40))
    draw.text((90, 240), "Parking session", fill="#203449", font=_load_font(80))
    rows = [
        ("Date", issued),
        ("License plate", plate),
        ("Start", "9:00 AM"),
        ("End", "11:00 AM"),
        ("Paid", "$4.00"),
    ]
    for i, (label, value) in enumerate(rows):
        y = 465 + 125 * i
        draw.text((90, y), label, fill="#43516c", font=_load_font(44))
        draw.text((1060, y), value, fill="#142834", font=_load_font(44), anchor="ra")
    draw.text((90, 1150), "Fictional data for print testing", fill="#43516c", font=_load_font(34))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def _load_font(size: int) -> ImageFont.ImageFont:
    for path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def ticket_png(
    issuer: str,
    issued: str,
    number: str,
    amount: str,
    *,
    notice_date: str = "",
    second_agency: str = "",
    reader_trial: bool = False,
) -> bytes:
    """Return PNG bytes for a synthetic citation or first delinquency notice."""
    is_notice = bool(notice_date)
    agency = _agency_label(issuer)
    second_line = _agency_label(second_agency) if second_agency else ""

    img = Image.new("RGB", (_WIDTH, _HEIGHT), "white")
    draw = ImageDraw.Draw(img)

    title_font = _load_font(52)
    head_font = _load_font(36)
    body_font = _load_font(40)
    small_font = _load_font(28)

    y = _MARGIN
    draw.rectangle([0, 0, _WIDTH, 120], fill="#b00020")
    draw.text(
        (_MARGIN, 28),
        "SYNTHETIC TEST ONLY — NOT A REAL CITATION",
        fill="white",
        font=head_font,
    )

    y = 150
    doc_title = "FIRST DELINQUENCY NOTICE" if is_notice else "PARKING CITATION"
    draw.text((_MARGIN, y), doc_title, fill="black", font=title_font)
    y += 80

    line = f"Agency ID: {issuer}"
    if reader_trial:
        # No machine routing hints in reader qualification images.
        line = "CA   /   Original issue   /   Initial review"
        if issuer == "lasd":
            line += "   /   Processed by the Sheriff"
    draw.text((_MARGIN, y), line, fill="#333333", font=small_font)
    y += 40
    draw.text((_MARGIN, y), agency, fill="black", font=head_font)
    y += 56

    if second_line:
        draw.text((_MARGIN, y), second_line, fill="black", font=head_font)
        y += 52

    fields = [
        ("Citation number", number),
        ("Plate", "TEST001"),
        ("Violation code", "123"),
        ("Date issued", issued),
        ("Amount due", amount),
    ]
    if is_notice:
        fields.append(("First notice mailed", notice_date))

    for label, value in fields:
        draw.text((_MARGIN, y), f"{label}:", fill="#555555", font=small_font)
        draw.text((_MARGIN + 280, y), str(value), fill="black", font=body_font)
        y += 64

    draw.rectangle([_MARGIN, y + 20, _WIDTH - _MARGIN, y + 120], outline="#b00020", width=4)
    draw.text(
        (_MARGIN + 20, y + 42),
        "FOR QA / MATRIX TESTING ONLY",
        fill="#b00020",
        font=head_font,
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
