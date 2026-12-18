"""Offline security tests for the pinned public-source fetcher."""

from unittest.mock import patch
from urllib.parse import urldefrag

import httpx
from django.test import SimpleTestCase

from orders import sources
from orders.policy import PROFILES, Stop

HTML_URL = next(url for url in PROFILES["santa_monica"]["review_sources"] if url.endswith("review.htm"))
PDF_URL = next(url for url in PROFILES["santa_monica"]["review_sources"] if url.endswith(".pdf"))


class FakeResponse:
    def __init__(self, status=200, headers=None, body=b"", chunks=None, error=None):
        self.status_code = status
        self.headers = headers or {}
        self._body = body
        self._chunks = chunks
        self._error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_raw(self, chunk_size=65536):
        if self._error is not None:
            raise self._error
        if self._chunks is not None:
            yield from self._chunks
        else:
            yield self._body


class SourceUrlSecurityTests(SimpleTestCase):
    def refused(self, url):
        with patch("orders.sources.httpx.stream") as stream, self.assertRaises(Stop) as exc:
            sources.download(url)
        self.assertEqual(exc.exception.code, "source")
        stream.assert_not_called()
        self.assertFalse(sources.is_allowed_url(url))

    def test_rejects_non_https_credentials_ports_and_unsafe_hosts(self):
        host = "prdwmq.etimspayments.com"
        path = "/santamonica/dev/review.htm"
        for url in (
            f"http://{host}{path}",
            f"https://user:pass@{host}{path}",
            f"https://{host}@evil.example{path}",
            f"https://{host}:8443{path}",
            f"https://{host}:443@{host}{path}",
            "https://127.0.0.1/",
            "https://[::1]/",
            "https://10.0.0.1/",
            "https://172.16.0.1/",
            "https://192.168.1.1/",
            "https://169.254.169.254/latest/meta-data/",
            "https://localhost/",
            "https://foo.localhost/",
            "https://printer.local/",
            "https://metadata.internal/",
            f"https://{host}/other.htm",
            "https://evil.example/santamonica/dev/review.htm",
            f"https://{host}{path.replace('dev/', 'dev/../')}",
            f"https://{host}{path}\n",
            f"https://ex\u00e4mple.com{path}",
        ):
            with self.subTest(url=url):
                self.refused(url)

    def test_accepts_pinned_url_and_disables_redirects_proxies(self):
        calls = []
        body = b"<html><body>public instructions</body></html>"

        def stream(method, url, **kwargs):
            calls.append((method, url, kwargs))
            return FakeResponse(headers={"content-type": "text/html; charset=utf-8"}, body=body)

        with patch("orders.sources.httpx.stream", side_effect=stream):
            self.assertEqual(sources.download(HTML_URL), body)
        self.assertEqual(len(calls), 1)
        method, url, kwargs = calls[0]
        self.assertEqual(method, "GET")
        self.assertEqual(url, urldefrag(HTML_URL)[0])
        self.assertFalse(kwargs["follow_redirects"])
        self.assertFalse(kwargs["trust_env"])
        self.assertEqual(kwargs["timeout"], sources.TIMEOUT)
        self.assertEqual(kwargs["headers"]["Accept-Encoding"], "identity")

    def test_rejects_redirect_to_unlisted_host_and_unlisted_path(self):
        for location in (
            "https://evil.example/steal",
            "//evil.example/steal",
            "https://prdwmq.etimspayments.com/santamonica/dev/other.htm",
            "http://prdwmq.etimspayments.com/santamonica/dev/review.htm",
            f"https://user@{HTML_URL.removeprefix('https://')}",
        ):
            calls = []

            def stream(method, url, _location=location, _calls=calls, **kwargs):
                _calls.append((method, url, kwargs))
                return FakeResponse(status=302, headers={"Location": _location})

            with (
                patch("orders.sources.httpx.stream", side_effect=stream),
                self.assertRaises(Stop),
            ):
                sources.download(HTML_URL)
            self.assertEqual(len(calls), 1)

    def test_redirect_without_location_rejected(self):
        with (
            patch(
                "orders.sources.httpx.stream",
                return_value=FakeResponse(status=302, headers={}),
            ),
            self.assertRaises(Stop),
        ):
            sources.download(HTML_URL)

    def test_allowed_redirect_is_followed_and_bounded(self):
        calls = []

        def redirect_to_pdf(method, url, **kwargs):
            calls.append(url)
            if len(calls) == 1:
                return FakeResponse(status=301, headers={"location": PDF_URL})
            return FakeResponse(headers={"content-type": "application/pdf"}, body=b"%PDF-1.4\n")

        with patch("orders.sources.httpx.stream", side_effect=redirect_to_pdf):
            self.assertEqual(sources.download(HTML_URL), b"%PDF-1.4\n")
        self.assertEqual(calls, [urldefrag(HTML_URL)[0], urldefrag(PDF_URL)[0]])

        calls.clear()

        def too_many(method, url, **kwargs):
            calls.append(url)
            return FakeResponse(status=307, headers={"location": HTML_URL})

        with patch("orders.sources.httpx.stream", side_effect=too_many), self.assertRaises(Stop):
            sources.download(HTML_URL)
        self.assertEqual(len(calls), sources.MAX_REDIRECTS + 1)

    def test_redirect_revalidated_each_hop(self):
        calls = []

        def stream(method, url, **kwargs):
            calls.append(url)
            if len(calls) == 1:
                return FakeResponse(status=302, headers={"location": PDF_URL})
            return FakeResponse(status=302, headers={"location": "https://evil.example/steal"})

        with patch("orders.sources.httpx.stream", side_effect=stream), self.assertRaises(Stop):
            sources.download(HTML_URL)
        self.assertEqual(len(calls), 2)

    def test_rejects_oversized_body_and_content_length(self):
        response = FakeResponse(headers={"content-type": "text/html"}, body=b"x" * 11)
        with (
            patch.object(sources, "LIMIT", 10),
            patch("orders.sources.httpx.stream", return_value=response),
            self.assertRaises(Stop),
        ):
            sources.download(HTML_URL)

        response = FakeResponse(headers={"content-type": "text/html", "content-length": "11"}, body=b"x")
        with (
            patch.object(sources, "LIMIT", 10),
            patch("orders.sources.httpx.stream", return_value=response),
            self.assertRaises(Stop),
        ):
            sources.download(HTML_URL)

        response = FakeResponse(headers={"content-type": "text/html"}, chunks=[b"123456", b"789012"])
        with (
            patch.object(sources, "LIMIT", 10),
            patch("orders.sources.httpx.stream", return_value=response),
            self.assertRaises(Stop),
        ):
            sources.download(HTML_URL)

    def test_rejects_timeout_and_wall_clock_expiry(self):
        for error in (httpx.ReadTimeout("slow"), TimeoutError()):
            with (
                patch(
                    "orders.sources.httpx.stream",
                    return_value=FakeResponse(headers={"content-type": "text/html"}, error=error),
                ),
                self.assertRaises(Stop),
            ):
                sources.download(HTML_URL)

        response = FakeResponse(headers={"content-type": "text/html"}, body=b"x")
        with (
            patch.object(sources, "monotonic", side_effect=[0.0, 100.0]),
            patch("orders.sources.httpx.stream", return_value=response),
            self.assertRaises(Stop),
        ):
            sources.download(HTML_URL)

    def test_content_type_pdf_sniffing_and_errors(self):
        cases = [
            (HTML_URL, {"content-type": "application/pdf"}, b"%PDF-1.4\n"),
            (HTML_URL, {"content-type": "text/html"}, b"%PDF-1.4\n"),
            (HTML_URL, {"content-type": "application/json"}, b"{}"),
            (PDF_URL, {"content-type": "text/html"}, b"<html></html>"),
            (PDF_URL, {"content-type": "application/pdf"}, b"not a pdf"),
            (
                PDF_URL,
                {"content-type": "application/pdf", "content-encoding": "gzip"},
                b"%PDF-1.4",
            ),
        ]
        for url, headers, body in cases:
            with (
                self.subTest(url=url, headers=headers),
                patch(
                    "orders.sources.httpx.stream",
                    return_value=FakeResponse(headers=headers, body=body),
                ),
                self.assertRaises(Stop),
            ):
                sources.download(url)

        response = FakeResponse(headers={"content-type": "application/octet-stream"}, body=b"%PDF-1.4\n")
        with patch("orders.sources.httpx.stream", return_value=response):
            self.assertEqual(sources.download(PDF_URL), b"%PDF-1.4\n")

        for status in (204, 404, 500):
            with (
                patch(
                    "orders.sources.httpx.stream",
                    return_value=FakeResponse(
                        status=status, headers={"content-type": "text/html"}, body=b"x"
                    ),
                ),
                self.assertRaises(Stop),
            ):
                sources.download(HTML_URL)
