"""Test-only Stripe SDK transport using an existing, authenticated Stripe CLI profile."""

import json
import os
import re
import subprocess
from urllib.parse import parse_qsl, urlsplit

import stripe


class SandboxError(RuntimeError):
    pass


class SandboxCLI(stripe.HTTPClient):
    name = "stripe-cli-test"

    def __init__(self):
        super().__init__()
        self.calls = []
        self.checked = False

    def run(self, verb, path, options):
        command = [
            "stripe",
            verb,
            path,
            "--project-name",
            "parkingbreaker-v9",
            "--color",
            "off",
            *options,
        ]
        env = {
            k: v
            for k, v in os.environ.items()
            if k
            in ("HOME", "PATH", "LANG", "DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME")
        }
        process = subprocess.run(
            command, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False
        )
        if process.returncode:
            raise SandboxError(
                "Stripe CLI request refused. Check the parkingbreaker-v9 sandbox session."
            )
        data = json.loads(process.stdout)
        if "error" in data:
            code = data["error"].get("code", "request_failed")
            if re.fullmatch(r"[a-z_]{1,60}", code or ""):
                print("Sandbox API error", code)
            raise SandboxError("Stripe declined a test request.")
        if path == "/v1/refunds" and data.get("object") == "refund" and "livemode" not in data:
            return data
        if data.get("livemode") is not False:
            raise SandboxError("Expected a Stripe test object.")
        return data

    def connect(self):
        response = self.run("get", "/v1/balance", [])
        if response.get("object") != "balance":
            raise SandboxError("No test profile.")
        self.checked = True

    def request(self, method, url, headers, post_data=None, **kwargs):
        u = urlsplit(url)
        verb = method.lower()
        if (
            not self.checked
            or u.scheme != "https"
            or u.netloc != "api.stripe.com"
            or verb not in ("get", "post")
        ):
            raise SandboxError("Unapproved transport.")
        match = re.fullmatch(
            r"/v1/(payment_intents(?:/pi_[a-zA-Z0-9]+(?:/(?:confirm|capture|cancel))?)?|refunds)", u.path
        )
        if not match:
            raise SandboxError("Unexpected resource.")
        options = []
        if headers.get("Stripe-Version"):
            options += ["--stripe-version", headers["Stripe-Version"]]
        if verb == "post":
            key = headers.get("Idempotency-Key")
            if not key or not re.fullmatch(r"[0-9a-f-]{36}", key):
                raise SandboxError("Required operation ID missing.")
            options += ["--idempotency", key]
        fields = parse_qsl(u.query) + parse_qsl(post_data or "")
        for name, value in fields:
            if not re.fullmatch(
                r"amount|currency|capture_method|payment_method|payment_method_types\[0\]|metadata\[(?:order|revision|proof|operation)\]|expand\[0\]|amount_to_capture|payment_intent",
                name,
            ):
                raise SandboxError("Unexpected parameter.")
            if name == "payment_method" and value != "pm_card_visa":
                raise SandboxError("Only the Stripe test fixture is allowed.")
            options.extend(["-d", name + "=" + value])
        self.calls.append((verb, u.path.split("/")[-1] if verb == "post" else "read"))
        data = self.run(verb, u.path, options)
        return json.dumps(data).encode(), 200, {}
