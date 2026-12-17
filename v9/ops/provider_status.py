"""Operator-only read-only preflight. No keys, personal information, IDs or raw responses in output."""

import argparse
import json
import os
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx

PROJECT = "neuraldraft-parkingbreaker"
ROOT = "parkingbreaker.com"
PAUSE = Path.home() / "Vault/Ops/STOP"
LABELS = {
    "stripe": "stripe-secret-key",
    "stripe_public": "stripe-publishable-key",
    "lob": "lob-api-key",
    "gemini": "gemini-api-key",
    "resend": "resend-api-key",
}


def key(service):
    if PAUSE.exists():
        raise SystemExit("Paused")
    value = (
        subprocess.run(
            [
                "gcloud",
                "secrets",
                "versions",
                "access",
                "latest",
                "--quiet",
                "--project",
                PROJECT,
                "--secret",
                "parkingbreaker-" + LABELS[service],
            ],
            capture_output=True,
            check=True,
            timeout=30,
            stdin=subprocess.DEVNULL,
        )
        .stdout.decode("ascii")
        .strip()
    )
    if not re.fullmatch("[A-Za-z0-9._-]{14,256}", value):
        raise ValueError
    return value


def get(url, token, scheme="bearer"):
    if PAUSE.exists():
        raise SystemExit("Paused")
    options = {"headers": {"Authorization": "Bearer " + token}}
    if scheme == "lob":
        options = {"auth": (token, "")}
    if scheme == "google":
        options = {"headers": {"x-goog-api-key": token}}
    with httpx.Client(timeout=10, follow_redirects=False, trust_env=False) as client:
        result = client.get(url, **options)
        if result.status_code != 200:
            try:
                restricted = result.json().get("name") == "restricted_api_key"
            except (ValueError, AttributeError):
                restricted = False
            return {"code": result.status_code, "restricted": restricted}
        return result.json()


def hook_present(items, service):
    for item in items:
        uri = urlsplit(item.get("url") or item.get("endpoint") or "")
        if (
            uri.scheme == "https"
            and (uri.hostname == ROOT or (uri.hostname or "").endswith("." + ROOT))
            and uri.path == "/events/" + service + "/"
            and item.get("status") == "enabled"
        ):
            return True
    return False


def check(name):
    token = key(name)
    if name == "stripe":
        mode = (
            "test"
            if token.startswith("sk_test_")
            else "live"
            if token.startswith("sk_live_")
            else "unknown"
        )
        if mode == "unknown":
            return {"key_mode": mode}
        report = {
            "key_mode": mode,
            "public_mode_matches": key("stripe_public").startswith("pk_" + mode + "_"),
        }
        data = get("https://api.stripe.com/v1/account", token)
        if data.get("object") != "account":
            return {**report, "http": data.get("code")}
        for field in ("charges_enabled", "payouts_enabled", "details_submitted"):
            report[field] = data.get(field) is True
        report["requirements_due"] = len((data.get("requirements") or {}).get("currently_due") or [])
        hooks = get("https://api.stripe.com/v1/webhook_endpoints?limit=100", token)
        report["v9_hook_observed"] = hook_present(hooks["data"], name) if "data" in hooks else None
        return report
    if name == "lob":
        mode = next((m for m in ["live", "test"] if token.startswith(m + "_")), "unknown")
        if mode == "unknown":
            return {"key_mode": mode}
        # A templates query does not retrieve any customer letters or addresses.
        result = get("https://api.lob.com/v1/templates?limit=1", token, "lob")
        return {
            "key_mode": mode,
            "template_read_ok": isinstance(result.get("data"), list),
            "http": result.get("code", 200),
        }
    if name == "resend":
        if not token.startswith("re_"):
            raise ValueError
        data = get("https://api.resend.com/domains", token)
        rows = [d for d in data.get("data", []) if (d["name"] == ROOT or d["name"].endswith("." + ROOT))]
        hooks = get("https://api.resend.com/webhooks", token)
        return {
            "domain_read_http": data.get("code", 200),
            "restricted_key": bool(data.get("restricted") or hooks.get("restricted")),
            "verified_senders": None
            if "data" not in data
            else sum(
                d.get("status") == "verified" and d.get("capabilities", {}).get("sending") == "enabled"
                for d in rows
            ),
            "receiving_domains": None
            if "data" not in data
            else sum(
                d.get("status") == "verified" and d.get("capabilities", {}).get("receiving") == "enabled"
                for d in rows
            ),
            "v9_hook_observed": hook_present(hooks["data"], name) if "data" in hooks else None,
            "hook_read_http": hooks.get("code", 200),
        }
    data = get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=100", token, "google")
    models = [
        x["name"]
        for x in data.get("models", [])
        if "generateContent" in x.get("supportedGenerationMethods", [])
    ]
    return {
        "model_listing_http": data.get("code", 200),
        "flash_models": [m for m in models if re.fullmatch(r"models/gemini-[0-9.]+-flash(-lite)?", m)],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--read-only", action="store_true", required=True)
    parser.parse_args()
    if os.getenv("PB_MODE", "demo") != "demo" or os.getenv("PB_HOSTED"):
        raise SystemExit("Run locally")
    results = {}
    for service in ("resend", "stripe", "lob", "gemini"):
        try:
            results[service] = check(service)
        except Exception as exc:  # noqa: BLE001 - never log API errors or secret contents
            results[service] = {"inconclusive": type(exc).__name__}
    print(
        json.dumps(
            {
                "checked": datetime.now(UTC).isoformat(),
                "scope": "Account settings only, no test delivery or production authorization",
                "providers": results,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
