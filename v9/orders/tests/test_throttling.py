"""Proxy-safe client addressing and dedicated upload/OCR abuse throttles."""

import os
from unittest.mock import patch

from django.contrib.sessions.middleware import SessionMiddleware
from django.test import Client, RequestFactory, TestCase, override_settings

from orders.access import client_address, throttle
from orders.models import Order
from orders.policy import Stop

from .test_journey import attachment, drain


def client_request(remote="127.0.0.1", forwarded=None, session_key=None):
    extra = {"REMOTE_ADDR": remote}
    if forwarded is not None:
        extra["HTTP_X_FORWARDED_FOR"] = forwarded
    request = RequestFactory().get("/", **extra)
    SessionMiddleware(lambda req: None).process_request(request)
    if session_key is not None:
        request.session.session_key = session_key
    return request


class ProxyClientAddressTests(TestCase):
    def test_proxied_distinct_client_ips_do_not_share_loopback_bucket(self):
        with patch.dict(os.environ, {"PB_TRUST_TLS_PROXY": "yes"}):
            first = client_request(forwarded="203.0.113.10")
            second = client_request(forwarded="203.0.113.11")
            ipv6_proxy = client_request(remote="::1", forwarded="203.0.113.12")
            self.assertEqual(client_address(first), "203.0.113.10")
            self.assertEqual(client_address(second), "203.0.113.11")
            self.assertTrue(throttle(first, "proxy-check", 1, 600))
            self.assertTrue(throttle(second, "proxy-check", 1, 600))
            self.assertTrue(throttle(ipv6_proxy, "proxy-check", 1, 600))
            self.assertFalse(throttle(first, "proxy-check", 1, 600))

    def test_spoofed_forwarded_header_from_non_proxy_is_ignored(self):
        with patch.dict(os.environ, {"PB_TRUST_TLS_PROXY": "yes"}):
            first = client_request(remote="198.51.100.7", forwarded="203.0.113.1")
            second = client_request(remote="198.51.100.7", forwarded="203.0.113.2")
            self.assertEqual(client_address(first), "198.51.100.7")
            self.assertEqual(client_address(second), "198.51.100.7")
            self.assertTrue(throttle(first, "spoof-check", 1, 600))
            self.assertFalse(throttle(second, "spoof-check", 1, 600))

    def test_untrusted_or_malformed_forwarding_falls_back_to_remote_address(self):
        first = client_request(forwarded="203.0.113.1")
        second = client_request(forwarded="203.0.113.2")
        self.assertEqual(client_address(first), "127.0.0.1")
        self.assertTrue(throttle(first, "untrusted-check", 1, 600))
        self.assertFalse(throttle(second, "untrusted-check", 1, 600))
        with patch.dict(os.environ, {"PB_TRUST_TLS_PROXY": "yes"}):
            spoof_chain = client_request(forwarded="203.0.113.1, 198.51.100.7")
            self.assertEqual(client_address(spoof_chain), "127.0.0.1")


@override_settings(MODE="test", INTAKE=True, AUTHORIZATIONS=True, DISPATCH=True)
class UploadAndOcrThrottleTests(TestCase):
    def start_order(self, client, ip="203.0.113.20"):
        response = client.post("/orders/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR=ip)
        self.assertEqual(response.status_code, 302)
        url = response.url
        upload = client.post(
            url + "upload/",
            {"revision": 1, "ticket": attachment()},
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_FORWARDED_FOR=ip,
        )
        self.assertEqual(upload.status_code, 302)
        return url, Order.objects.get(pk=url.split("/")[2]), ip

    def post_order(self, client, url, op, data, ip):
        return client.post(url + op + "/", data, REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR=ip)

    def test_upload_per_session_and_per_ip_caps(self):
        with patch.dict(
            os.environ,
            {"PB_TRUST_TLS_PROXY": "yes", "PB_UPLOAD_SESSION_MAX": "1", "PB_UPLOAD_IP_MAX": "1"},
        ):
            url, order, ip = self.start_order(self.client, ip="203.0.113.30")
            # Restarting keeps the same session but clears the previous upload step.
            restart = self.post_order(self.client, url, "restart", {"revision": order.revision}, ip)
            self.assertEqual(restart.status_code, 302)
            order.refresh_from_db()
            blocked = self.post_order(
                self.client,
                url,
                "upload",
                {"revision": order.revision, "ticket": attachment()},
                ip,
            )
            self.assertEqual(blocked.status_code, 429)
            self.assertContains(blocked, "Too many ticket uploads", status_code=429)
            # A second session from the same client IP is also blocked by the IP bucket.
            other = Client()
            url2 = other.post("/orders/", REMOTE_ADDR="127.0.0.1", HTTP_X_FORWARDED_FOR=ip).url
            blocked_ip = other.post(
                url2 + "upload/",
                {"revision": 1, "ticket": attachment()},
                REMOTE_ADDR="127.0.0.1",
                HTTP_X_FORWARDED_FOR=ip,
            )
            self.assertEqual(blocked_ip.status_code, 429)
            self.assertContains(blocked_ip, "Too many ticket uploads", status_code=429)

    @patch("orders.reader.extract", side_effect=Stop("reader"))
    def test_read_per_session_cap_returns_customer_safe_429(self, extract):
        with patch.dict(
            os.environ,
            {
                "PB_TRUST_TLS_PROXY": "yes",
                "PB_READ_IP_MAX": "10",
                "PB_READ_SESSION_MAX": "1",
                "PB_OCR_GLOBAL_HOURLY": "100",
                "PB_OCR_GLOBAL_DAILY": "100",
            },
        ):
            url, order, ip = self.start_order(self.client, ip="203.0.113.31")
            first = self.post_order(
                self.client, url, "read", {"revision": order.revision, "consent": "yes"}, ip
            )
            self.assertEqual(first.status_code, 302)
            drain()
            order.refresh_from_db()
            self.assertEqual(extract.call_count, 1)
            second = self.post_order(
                self.client, url, "read", {"revision": order.revision, "consent": "yes"}, ip
            )
            self.assertEqual(second.status_code, 429)
            self.assertContains(second, "Too many ticket reads", status_code=429)
            self.assertNotContains(second, "203.0.113.31", status_code=429)
            self.assertNotContains(second, "DeepSeek", status_code=429)
            self.assertEqual(extract.call_count, 1)

    def test_read_per_ip_cap_applies_across_sessions(self):
        with patch.dict(
            os.environ,
            {
                "PB_TRUST_TLS_PROXY": "yes",
                "PB_READ_IP_MAX": "1",
                "PB_READ_SESSION_MAX": "10",
                "PB_OCR_GLOBAL_HOURLY": "100",
                "PB_OCR_GLOBAL_DAILY": "100",
            },
        ):
            ip = "203.0.113.32"
            first_client = Client()
            second_client = Client()
            url1, order1, _ = self.start_order(first_client, ip=ip)
            url2, order2, _ = self.start_order(second_client, ip=ip)
            first = self.post_order(
                first_client, url1, "read", {"revision": order1.revision, "consent": "yes"}, ip
            )
            self.assertEqual(first.status_code, 302)
            second = self.post_order(
                second_client, url2, "read", {"revision": order2.revision, "consent": "yes"}, ip
            )
            self.assertEqual(second.status_code, 429)
            self.assertContains(second, "Too many ticket reads", status_code=429)

    def test_global_ocr_cap_applies_across_distinct_clients(self):
        with patch.dict(
            os.environ,
            {
                "PB_TRUST_TLS_PROXY": "yes",
                "PB_READ_IP_MAX": "10",
                "PB_READ_SESSION_MAX": "10",
                "PB_OCR_GLOBAL_HOURLY": "1",
                "PB_OCR_GLOBAL_DAILY": "10",
            },
        ):
            first_client = Client()
            second_client = Client()
            url1, order1, ip1 = self.start_order(first_client, ip="203.0.113.33")
            url2, order2, ip2 = self.start_order(second_client, ip="203.0.113.34")
            first = self.post_order(
                first_client, url1, "read", {"revision": order1.revision, "consent": "yes"}, ip1
            )
            self.assertEqual(first.status_code, 302)
            second = self.post_order(
                second_client, url2, "read", {"revision": order2.revision, "consent": "yes"}, ip2
            )
            self.assertEqual(second.status_code, 429)
            self.assertContains(second, "Too many ticket reads", status_code=429)
