"""Fingerprint the three ParkingBreaker policy documents for the owner activation packet."""

import argparse
import hashlib
import json
import re
from html.parser import HTMLParser
from urllib.request import Request, urlopen

PUBLIC_ORIGIN = "https://parkingbreaker.com"
DOCUMENTS = {
    "/terms": "Terms of Service",
    "/privacy": "Privacy Policy",
    "/refund-policy": "Refund Policy",
}
_MAX_BYTES = 1024 * 1024
_BLOCKS = {"br", "section", "ul", "ol", "p", "li", "h1", "h2", "h3", "h4", "h5", "h6"}
_INERT = {"script", "style", "template", "noscript"}


class PolicyDocument(HTMLParser):
    """Read document text and link targets from the server-rendered main element."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.inside = False
        self.mains = 0
        self.inert = []
        self.text = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        if self.inert:
            if tag in _INERT:
                self.inert.append(tag)
            return
        if tag == "main":
            self.mains += 1
            self.inside = True
        if not self.inside:
            return
        if tag in _INERT:
            self.inert.append(tag)
        if tag in _BLOCKS:
            self.text.append(" ")
        if tag == "a":
            self.links.append(dict(attrs).get("href"))

    def handle_endtag(self, tag):
        if self.inert:
            if tag == self.inert[-1]:
                self.inert.pop()
            return
        if not self.inside:
            return
        if tag in _BLOCKS:
            self.text.append(" ")
        if tag == "main":
            self.inside = False

    def handle_data(self, data):
        if self.inside and not self.inert:
            self.text.append(data)


def fingerprint(html, heading):
    page = PolicyDocument()
    page.feed(html)
    page.close()
    text = " ".join("".join(page.text).split())
    if page.mains != 1 or page.inside or not text.startswith(heading + " "):
        raise ValueError("Expected the complete server-rendered policy document.")
    content = json.dumps([text, page.links], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(content.encode()).hexdigest()


def capture(origin):
    hashes = {}
    for path, heading in DOCUMENTS.items():
        url = origin + path
        request = Request(
            url, headers={"Accept": "text/html", "Cache-Control": "no-cache"}
        )
        with urlopen(request, timeout=12) as response:
            if response.geturl() != url or response.status != 200:
                raise ValueError(f"Unexpected response for {path}.")
            if response.headers.get_content_type() != "text/html":
                raise ValueError(f"Expected a web document at {path}.")
            content = response.read(_MAX_BYTES + 1)
        if len(content) > _MAX_BYTES:
            raise ValueError(f"Policy document exceeds the read limit at {path}.")
        hashes[path] = fingerprint(content.decode("utf-8"), heading)
    return hashes


def valid_hashes(value):
    return (
        isinstance(value, dict)
        and set(value) == set(DOCUMENTS)
        and all(
            isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest)
            for digest in value.values()
        )
    )


def verify_public(expected):
    try:
        observed = capture(PUBLIC_ORIGIN)
    except (OSError, ValueError) as exc:
        raise RuntimeError(
            "The public policy documents could not be verified."
        ) from exc
    differences = [path for path in DOCUMENTS if observed[path] != expected[path]]
    if differences:
        raise RuntimeError(
            "Published policy differs from the owner-approved copy at "
            + ", ".join(differences)
        )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--local-port", type=int, help="Read from this loopback port")
    args = cli.parse_args()
    if args.local_port is not None and not 1 <= args.local_port <= 65535:
        cli.error("Invalid loopback port.")
    origin = f"http://127.0.0.1:{args.local_port}" if args.local_port else PUBLIC_ORIGIN
    print(json.dumps(capture(origin), indent=2))


if __name__ == "__main__":
    main()
