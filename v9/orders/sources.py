"""Read only pinned, public instructions. No order data ever enters the request."""

import ipaddress
import re
from html.parser import HTMLParser
from time import monotonic
from urllib.parse import urldefrag, urljoin, urlsplit

import httpx
import pypdfium2 as pdfium

from .packets import LOCK
from .policy import PROFILES, Stop, digest

LIMIT = 5_000_000
MAX_REDIRECTS = 5
TIMEOUT = 6
WALL_LIMIT = 14
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa")
_PDF_TYPES = frozenset({"application/pdf", "application/octet-stream", "binary/octet-stream", ""})
_HTML_TYPES = frozenset({"text/html", "application/xhtml+xml"})


def _allowed_urls():
    return frozenset(
        urldefrag(url)[0] for profile in PROFILES.values() for url in profile.get("review_sources", ())
    )


ALLOWED_URLS = _allowed_urls()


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


def _unsafe_text(value):
    return (
        not isinstance(value, str)
        or not value
        or not value.isascii()
        or any(c.isspace() or c == "\\" or not c.isprintable() for c in value)
    )


def _valid_hostname(host):
    """Plain ASCII LDH hostname; never an IP literal, loopback or local name."""
    if not host or len(host) > 253 or not host.isascii() or host.endswith("."):
        return False
    if host == "localhost" or host.endswith(_BLOCKED_HOST_SUFFIXES):
        return False
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        return False
    labels = host.split(".")
    if len(labels) < 2 or labels[-1].isdigit():
        return False
    return all(_LABEL.fullmatch(label) and not label.startswith("xn--") for label in labels)


def _unsafe_path(path):
    return any(part in path for part in ("%", "//", "/./", "/../")) or path.endswith(("/..", "/."))


def _target(url):
    """Return the fragment-free request URL if it is structurally safe and pinned."""
    if _unsafe_text(url):
        raise Stop("source")
    try:
        target, _ = urldefrag(url)
    except ValueError:
        raise Stop("source") from None
    if _unsafe_text(target):
        raise Stop("source")
    try:
        parts = urlsplit(target)
        port = parts.port
    except ValueError:
        raise Stop("source") from None
    if parts.scheme != "https" or not parts.netloc:
        raise Stop("source")
    if "@" in parts.netloc or parts.username is not None or parts.password is not None:
        raise Stop("source")
    if port not in (None, 443):
        raise Stop("source")
    host = parts.hostname or ""
    if not _valid_hostname(host):
        raise Stop("source")
    if parts.netloc.lower() not in (host, f"{host}:443"):
        raise Stop("source")
    if _unsafe_path(parts.path):
        raise Stop("source")
    if target not in ALLOWED_URLS:
        raise Stop("source")
    return target


def is_allowed_url(url):
    try:
        _target(url)
    except Stop:
        return False
    return True


def _redirect_target(current, location):
    if _unsafe_text(location):
        raise Stop("source")
    try:
        target, _ = urldefrag(urljoin(current, location))
    except ValueError:
        raise Stop("source") from None
    return _target(target)


def _header(headers, name):
    if headers is None:
        return None
    try:
        value = headers.get(name)
    except Exception:  # noqa: BLE001 - tolerate minimal test seams
        value = None
    if value is not None:
        return value
    lower = name.lower()
    try:
        items = headers.items()
    except Exception:  # noqa: BLE001
        return None
    for key, val in items:
        if str(key).lower() == lower:
            return val
    return None


def _media_type(value):
    return (value or "").split(";")[0].strip().lower()


def download(url):
    target = _target(url)
    start = monotonic()
    current = target
    for hop in range(MAX_REDIRECTS + 1):
        current = _target(current)
        try:
            with httpx.stream(
                "GET",
                current,
                follow_redirects=False,
                timeout=TIMEOUT,
                trust_env=False,
                headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"},
            ) as res:
                status = getattr(res, "status_code", None)
                headers = getattr(res, "headers", {}) or {}
                if status in REDIRECT_STATUSES:
                    if hop >= MAX_REDIRECTS:
                        raise Stop("source")
                    location = _header(headers, "location")
                    if not location:
                        raise Stop("source")
                    current = _redirect_target(current, location)
                    continue
                if status != 200:
                    raise Stop("source")
                expected = (
                    "application/pdf" if urlsplit(current).path.lower().endswith(".pdf") else "text/html"
                )
                media = _media_type(_header(headers, "content-type"))
                allowed_types = _PDF_TYPES if expected == "application/pdf" else _HTML_TYPES
                if media not in allowed_types:
                    raise Stop("source")
                encoding = _header(headers, "content-encoding")
                if encoding is not None and encoding.strip().lower() != "identity":
                    raise Stop("source")
                length = _header(headers, "content-length")
                if length is not None:
                    try:
                        if int(length) < 0 or int(length) > LIMIT:
                            raise Stop("source")
                    except (TypeError, ValueError):
                        raise Stop("source") from None
                raw = bytearray()
                for piece in res.iter_raw(chunk_size=65536):
                    if not isinstance(piece, (bytes, bytearray)):
                        raise Stop("source")
                    if len(raw) + len(piece) > LIMIT or monotonic() - start > WALL_LIMIT:
                        raise Stop("source")
                    raw.extend(piece)
                body = bytes(raw)
                if expected == "application/pdf":
                    if not body.startswith(b"%PDF"):
                        raise Stop("source")
                elif body.startswith(b"%PDF"):
                    raise Stop("source")
                return body
        except (httpx.HTTPError, TimeoutError, OSError) as exc:
            raise Stop("source") from exc
    raise Stop("source")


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
