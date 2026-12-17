"""Read only pinned, public instructions. No order data ever enters the request."""

from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urldefrag

import httpx
import pypdfium2 as pdfium

from .packets import LOCK
from .policy import PROFILES, Stop, digest

LIMIT = 5_000_000


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "template", "noscript"):
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script", "template", "noscript"):
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def download(url):
    target, _ = urldefrag(url)
    if not target.startswith("https://"):
        raise Stop("source")
    raw = bytearray()
    start = monotonic()
    with httpx.stream(
        "GET",
        target,
        follow_redirects=False,
        timeout=6,
        trust_env=False,
        headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"},
    ) as res:
        expected = "application/pdf" if target.endswith(".pdf") else "text/html"
        if (
            res.status_code != 200
            or res.headers.get("content-type", "").split(";")[0].strip().lower() != expected
            or res.headers.get("content-encoding", "identity") != "identity"
        ):
            raise Stop("source")
        for piece in res.iter_raw(chunk_size=65536):
            if len(raw) + len(piece) > LIMIT or monotonic() - start > 14:
                raise Stop("source")
            raw.extend(piece)
    return bytes(raw)


def extract(url, raw):
    target, fragment = urldefrag(url)
    if target.endswith(".pdf"):
        if not raw.startswith(b"%PDF"):
            raise Stop("source")
        with LOCK, pdfium.PdfDocument(raw) as doc:
            if len(doc) != (2 if fragment == "page=2" else 1):
                raise Stop("source")
            page = doc[1 if fragment == "page=2" else 0]
            text = page.get_textpage().get_text_bounded()
    else:
        parser = Visible()
        parser.feed(raw.decode("utf-8", errors="replace"))
        parser.close()
        text = " ".join(parser.parts)
    return " ".join(text.split())


def source_text(issuer):
    for url in PROFILES[issuer]["review_sources"]:
        raw = download(url)
        yield url, digest(raw), extract(url, raw)
