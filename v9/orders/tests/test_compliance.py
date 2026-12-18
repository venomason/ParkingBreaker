"""Public compliance pages, disclosure footer and privacy-signal checks."""

import re

from django.test import Client, TestCase

from .test_journey import setup_packet

BANNED = re.compile(r"\b(lawyer|guaranteed|win|beat|dismissed)\b", re.IGNORECASE)
TRACKERS = (
    "googletagmanager",
    "google-analytics",
    "googlesyndication",
    "doubleclick",
    "googleadservices",
    "facebook.net",
    "connect.facebook",
    "fbevents",
    "hotjar",
    "segment.io",
    "segment.com",
    "mixpanel",
    "amplitude",
    "clarity.ms",
    "analytics.tiktok",
    "tiktok",
    "bat.bing",
    "snap.licdn",
    "fullstory",
    "heap.io",
    "posthog",
    "criteo",
    "taboola",
    "outbrain",
)
PAGES = ("/terms/", "/privacy/", "/refunds/")


def text_of(html):
    body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.DOTALL | re.IGNORECASE)
    return re.sub(r"<[^>]+>", " ", body)


class CompliancePages(TestCase):
    def test_pages_are_public_and_carry_the_disclosure(self):
        client = Client()
        for path in PAGES:
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 200)
                html = response.content.decode()
                text = text_of(html)
                self.assertRegex(text, r"not a law firm")
                self.assertRegex(text, r"do not provide legal advice")
                self.assertIn("Neural Draft LLC", text)
                self.assertIn("Clerical Service Notice", text)
                self.assertIn("support@parkingbreaker.com", html)
                self.assertIsNone(BANNED.search(text))

    def test_footer_links_operator_support_and_notice_on_every_page(self):
        client = Client()
        for path in ("/", *PAGES):
            with self.subTest(path=path):
                html = client.get(path).content.decode()
                for link in ('href="/terms/"', 'href="/privacy/"', 'href="/refunds/"'):
                    self.assertIn(link, html)
                self.assertIn("Neural Draft LLC", html)
                self.assertIn("support@parkingbreaker.com", html)
                self.assertIn("Clerical Service Notice", html)

    def test_global_privacy_control_and_zero_third_party_trackers_on_checkout(self):
        client = Client()
        signal = client.get("/", HTTP_SEC_GPC="1")
        self.assertEqual(signal.status_code, 200)
        self.assertIn("Sec-GPC", signal.headers.get("Vary", ""))

        routes = [(client, path) for path in ("/", "/start/", "/recover/", *PAGES)]
        created = client.post("/orders/", {"sample": "santa_monica"})
        self.assertEqual(created.status_code, 302)
        routes.append((client, created.url))
        preview = Client()
        url, _order = setup_packet(preview, "santa_monica")
        routes.append((preview, url))

        for browser, path in routes:
            with self.subTest(path=path):
                response = browser.get(path, HTTP_SEC_GPC="1")
                self.assertEqual(response.status_code, 200)
                self.assertIn("Sec-GPC", response.headers.get("Vary", ""))
                csp = response.headers.get("Content-Security-Policy", "")
                self.assertIn("default-src 'self'", csp)
                self.assertIn("script-src 'self' https://js.stripe.com", csp)
                html = response.content.decode()
                lowered = html.lower()
                for host in TRACKERS:
                    self.assertNotIn(host, lowered)
                for source in re.findall(r'<(?:script|iframe)[^>]+src="([^"]+)"', html, re.IGNORECASE):
                    if source.startswith("https://"):
                        self.assertTrue(source.startswith("https://js.stripe.com/"), source)
