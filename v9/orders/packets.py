"""Non-executable, paginated statement and evidence copies. Originals stay encrypted."""

import io
import threading
import warnings
from pathlib import Path

import pillow_heif
import pypdfium2 as pdfium
from django.conf import settings
from PIL import Image, ImageOps
from reportlab.lib.utils import ImageReader, simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from .policy import NAMES, PROFILES
from .vault import contents

pillow_heif.register_heif_opener()
LOCK = threading.RLock()
MAX_FILE = 12 * 1024**2
MAX_PIXELS = 26_000_000
FONT_ROOT = Path("/usr/share/fonts/truetype/dejavu")
for font, suffix in (("Body", ""), ("Bold", "-Bold")):
    pdfmetrics.registerFont(TTFont(font, str(FONT_ROOT / f"DejaVuSans{suffix}.ttf")))


class InvalidFile(ValueError):
    pass


def image_bytes(img, fmt="PNG"):
    out = io.BytesIO()
    img.save(out, fmt, quality=94)
    return out.getvalue()


def clean_image(im):
    if im.width * im.height > MAX_PIXELS or min(im.size) < 24:
        raise InvalidFile("Choose a readable image up to 26 megapixels.")
    im = ImageOps.exif_transpose(im)
    if "A" in im.getbands() or "transparency" in im.info:
        layer = im.convert("RGBA")
        white = Image.new("RGB", layer.size, "white")
        white.paste(layer, mask=layer.getchannel("A"))
        return white
    return im.convert("RGB")


def pages(raw, *, thumb=False, page=None, limit=6):
    """Decode the bytes themselves. PDFs are rasterized before display or printing."""
    try:
        if raw[:5] == b"%PDF-":
            with LOCK, pdfium.PdfDocument(raw) as doc:
                if not 1 <= len(doc) <= limit:
                    raise InvalidFile(f"Choose a PDF with 1 to {limit} pages.")
                imgs = []
                for i in range(len(doc)) if page is None else [page]:
                    p = doc[i]
                    w, h = p.get_size()
                    if not (48 <= min(w, h) and max(w, h) <= 2000):
                        raise InvalidFile("Choose standard PDF pages.")
                    bitmap = p.render(
                        scale=min(1200 if thumb else 2000, 3 * max(w, h)) / max(w, h), draw_annots=True
                    )
                    imgs.append(bitmap.to_pil().convert("RGB"))
                    bitmap.close()
                    p.close()
                return imgs, "application/pdf"
        with (
            warnings.catch_warnings(),
            Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "HEIF"]) as im,
        ):
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            if getattr(im, "n_frames", 1) != 1:
                raise InvalidFile("Choose a single still image.")
            return [clean_image(im)], {"JPEG": "image/jpeg", "PNG": "image/png", "HEIF": "image/heic"}[
                im.format
            ]
    except InvalidFile:
        raise
    except Exception as exc:
        raise InvalidFile(
            "We couldn’t open that file. Use a clear JPG, PNG, HEIC or unlocked PDF."
        ) from exc


def validate_file(upload, limit=6, *, signature=False):
    if not 0 < upload.size <= MAX_FILE:
        raise InvalidFile("Each file must be under 12 MB.")
    raw = upload.read(MAX_FILE + 1)
    images, mime = pages(raw, limit=limit)
    if signature:
        if mime == "application/pdf":
            raise InvalidFile("Use an image of your signature.")
        if all(low == high for low, high in images[0].getextrema()):
            raise InvalidFile("The signature image is blank. Choose an image with a visible signature.")
    return raw, mime, len(images)


def preview(raw, num):
    imgs, mime = pages(raw, thumb=True, page=num - 1, limit=20)
    if mime != "application/pdf" and num != 1:
        raise InvalidFile
    im = imgs[0]
    im.thumbnail((1200, 1600))
    return image_bytes(im, "JPEG")


def printable(s):
    face = pdfmetrics.getFont("Body").face.charToGlyph
    if any(ord(c) not in face for c in s if not c.isspace()):
        raise InvalidFile(
            "Some characters won’t print with the letter font. Remove emoji or contact support."
        )
    return s


def render(order, data):
    with LOCK:
        return _render(order, data)


def _render(order, data):
    f = data["facts"]
    fields = data["driver"]
    address = PROFILES[order.issuer]["mail"]["lines"]
    out = io.BytesIO()
    pdf = canvas.Canvas(out, pagesize=(612, 792), invariant=1, pageCompression=1)
    pdf.setTitle("Initial parking review request")
    pdf.setAuthor("Requesting driver")
    simulated = settings.MODE != "live"
    number = f["number"]
    title = (
        "Administrative Review Request"
        if order.issuer == "beverly_hills"
        else "Request for initial review"
    )
    serial = 0

    def next_page():
        nonlocal serial
        if serial:
            pdf.showPage()
        serial += 1
        pdf.setFillColorRGB(0.12, 0.15, 0.20)
        pdf.setFont("Bold", 9)
        if simulated:
            pdf.drawString(50, 763, "TEST COPY    /    DO NOT MAIL")
        pdf.setFont("Body", 9)
        pdf.drawString(50, 26, f"Parking citation {number}")
        pdf.drawRightString(562, 26, f"Page {serial}")
        pdf.line(50, 40, 562, 40)

    next_page()
    y = 735

    def line(s, size=11, font="Body", gap=16):
        nonlocal y
        for row in simpleSplit(printable(str(s)), font, size, 505) or [""]:
            if pdfmetrics.stringWidth(row, font, size) > 510:
                raise InvalidFile("A long word runs past the edge of the page. Please add spaces.")
            if y < 75:
                next_page()
                y = 735
            pdf.setFont(font, size)
            pdf.drawString(50, y, row)
            y -= gap

    line(title, 18, "Bold", 28)
    line(data["request_date"])
    y -= 6
    for row in address:
        line(row)
    y -= 9
    line(f"Re: {NAMES[order.issuer]}  /  {number}", 12, "Bold", 19)
    line(f"Issued {f['issued']}     Amount on citation \u0024{f['amount']}")
    for key, label in (
        ("plate", "License plate"),
        ("violation", "Violation code"),
        ("telephone", "Telephone"),
    ):
        if fields.get(key):
            line(f"{label}: {fields[key]}")
    y -= 12
    line("Please review this parking citation. My statement follows.", 11, "Bold", 22)
    for para in fields["statement"].splitlines():
        line(para)
    y -= 16
    if y < 170:
        next_page()
        y = 735
    line("Please send the decision to", 10, "Bold")
    for s in [
        fields["name"],
        fields["street"],
        fields["unit"],
        f"{fields['city']}, {fields['state']} {fields['zip']}",
    ]:
        if s:
            line(s)
    if order.issuer == "beverly_hills":
        if y < 155:
            next_page()
            y = 735
        line("Customer signature", 10, "Bold")
        signature = order.files.get(role="signature")
        sign = pages(contents(signature), limit=1)[0][0]
        pdf.drawImage(
            ImageReader(sign), 50, y - 65, width=210, height=66, preserveAspectRatio=True, anchor="w"
        )
        line_pos = y - 55
        pdf.drawString(310, line_pos, data["request_date"])
        y -= 85
    for i, art in enumerate(order.files.filter(role="evidence"), 1):
        imgs, _ = pages(contents(art))
        for j, im in enumerate(imgs, 1):
            next_page()
            pdf.setFont("Bold", 10)
            pdf.drawString(50, 737, f"Supporting document {i}   /   {j} of {len(imgs)}")
            # Fit the whole image, preserving proportions. No OCR overlay or crop.
            pdf.drawImage(
                ImageReader(im), 42, 53, width=528, height=665, preserveAspectRatio=True, anchor="c"
            )
    pdf.save()
    if serial > 16 or len(out.getvalue()) > 23 * 1024**2:
        raise InvalidFile("The print packet is too large. Please reduce the supporting pages.")
    return out.getvalue(), serial
