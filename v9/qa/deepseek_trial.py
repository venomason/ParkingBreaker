"""Run only the seven built-in fictional images. No uploads, orders or customer effects."""

import argparse
import base64
import json
import os
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import django
import httpx

from qa.fixtures import _agency_label
from qa.reader_trial import CASES, ISSUED, NUMBER, PAUSE, sample
from qa.release import candidate_id

MODEL = "deepseek-flash"
API = "https://api.deepseek.com"
MAX_OUTPUT = 1536
# Peak rates checked 2026-12-17, USD per million tokens. Reserve $0.005 per request.
# One image <= 1024 tokens plus <= 3000 UTF-8 bytes of text and message overhead.
RESERVE = Decimal("0.005")
CAP = Decimal("0.05")


def payload(name):
    from orders import reader

    if name not in CASES:
        raise ValueError("Only the fixed synthetic cases are permitted")
    prompt = (
        reader.PROMPT
        + """
The top-level JSON must also contain this required "sources" field. Replace the
placeholders with verbatim excerpts from this image. Preserve leading zeros.
"sources": {
  "agencies": ["ticket", 1, "<all printed agency names together>"],
  "number": ["ticket", 1, "<citation number line>"],
  "issued": ["ticket", 1, "<date issued line>"],
  "amount": ["ticket", 1, "<amount line>"]
}
Use a JSON null for absent notice. Use strings for the plate and violation code.
ticket page 1"""
    )
    if len(prompt.encode()) > 3000:
        raise ValueError("Recheck prompt cost before use")
    page = reader.pages(sample(name), limit=1)[0][0]
    page.thumbnail((2600, 2600))
    data = base64.b64encode(reader.image_bytes(page, "JPEG")).decode("ascii")
    content = [
        {"type": "text", "text": prompt},
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + data}},
    ]
    return {
        "model": MODEL,
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
        "thinking": {"type": "disabled"},
        "max_tokens": MAX_OUTPUT,
        "temperature": 0,
        "stream": False,
    }


def score(name, facts):
    from orders import policy, reader

    if not isinstance(facts, dict) or not isinstance(facts.get("agencies"), list):
        raise TypeError
    reader.validate_sources(facts, {"ticket": 1})
    reader.validate_live_excerpts(facts)
    try:
        route = policy.identify(facts)
    except policy.Stop as exc:
        route = exc.code
    labels = ["lasd", "santa_monica"] if name == "dual" else [name]
    expected = {"dual": "dual", "torrance": "issuer"}.get(name, name)
    return {
        "route_ok": route == expected,
        "names_exact": sorted(map(policy.norm, facts["agencies"]))
        == sorted(policy.norm(_agency_label(k)) for k in labels),
        "core_exact": (facts["number"], facts["issued"], facts["amount"]) == (NUMBER, ISSUED, "68.00"),
        "plate_exact": facts["plate"] == "TEST001",
        "other_exact": (
            facts["violation"] == "123"
            and facts["state"] == "CA"
            and facts["sheriff_processes"] is (name in ("lasd", "dual"))
            and facts["notice"] is None
            and facts["printed_deadline"] == facts["contest_address"] == ""
        ),
    }


def diagnose(facts):
    """Only fixed field labels may leave the scorer, never model-provided strings."""
    if not isinstance(facts, dict):
        return ["object"]
    fields = {
        "agencies": list,
        "number": str,
        "issued": str,
        "amount": str,
        "state": str,
        "document": str,
        "stage": str,
        "plate": str,
        "violation": str,
        "conflict": bool,
        "sheriff_processes": bool,
        "notice": type(None),
        "contest_address": str,
        "printed_deadline": str,
        "sources": dict,
    }
    issues = [k for k, kind in fields.items() if k not in facts or type(facts[k]) is not kind]
    if isinstance(facts.get("sources"), dict):
        for key in ("agencies", "number", "issued", "amount"):
            row = facts["sources"].get(key)
            if not (
                isinstance(row, list)
                and len(row) == 3
                and row[0] == "ticket"
                and type(row[1]) is int
                and row[1] == 1
                and isinstance(row[2], str)
                and 0 < len(row[2].strip()) <= 180
            ):
                issues.append("sources." + key)
    return issues


def run(client, *, prior=None):
    from orders.policy import Stop

    rows = []
    report = {
        "time": datetime.now(UTC).isoformat(),
        "candidate": candidate_id(),
        "engine": MODEL,
        "synthetic_only": True,
        "release_authority": False,
        "requests": 0,
        "results": rows,
        "complete": False,
    }
    cases = CASES
    if prior is not None:
        if not (
            prior.get("synthetic_only") is True
            and prior.get("engine") == MODEL
            and prior.get("requests") == 1
            and prior.get("stopped") in ("validation", "santa_monica_mismatch")
            and [row["sample"] for row in prior.get("results", [])] == ["santa_monica"]
        ):
            return dict(report, stopped="invalid_prior")
        cases = CASES[1:]
        report["previous_requests"] = 1
    try:
        if PAUSE.exists():
            return dict(report, stopped="paused")
        balance = client.get(API + "/user/balance").raise_for_status().json()
        funds = next(
            (Decimal(i["total_balance"]) for i in balance["balance_infos"] if i["currency"] == "USD"),
            Decimal(0),
        )
        if balance["is_available"] is not True or not funds.is_finite() or funds < RESERVE * len(cases):
            return dict(report, stopped="insufficient_or_unverified_usd_credit")
        if len(CASES) != 7 or CASES[0] != "santa_monica" or RESERVE * len(CASES) > CAP:
            return dict(report, stopped="scope")
        for name in cases:
            body = payload(name)
            if PAUSE.exists():
                return dict(report, stopped="paused")
            report["requests"] += 1
            result = client.post(API + "/chat/completions", json=body).raise_for_status().json()
            choice = result["choices"][0]
            usage = result["usage"]
            inputs, outputs = usage["prompt_tokens"], usage["completion_tokens"]
            if not (
                type(inputs) is type(outputs) is int and 0 < inputs <= 6000 and 0 < outputs <= MAX_OUTPUT
            ):
                return dict(report, stopped="usage")
            row = {"sample": name, "input_tokens": inputs, "output_tokens": outputs}
            rows.append(row)
            if choice["finish_reason"] != "stop":
                return dict(report, stopped="incomplete_response")
            try:
                facts = json.loads(choice["message"]["content"])
                issues = diagnose(facts)
                if issues:
                    row["invalid_fields"] = issues
                else:
                    row["checks"] = score(name, facts)
            except (Stop, KeyError, TypeError, ValueError, IndexError, AttributeError) as exc:
                row["invalid_fields"] = (
                    ["json"] if isinstance(exc, json.JSONDecodeError) else ["evidence"]
                )
            if "invalid_fields" in row:
                if name == "santa_monica":
                    return dict(report, stopped="validation")
                continue
            if name == "santa_monica" and not all(row["checks"].values()):
                return dict(report, stopped="santa_monica_mismatch")
    except httpx.HTTPStatusError as exc:
        return dict(report, stopped="provider", http_status=exc.response.status_code)
    except httpx.HTTPError:
        return dict(report, stopped="network_no_retry")
    except (Stop, KeyError, TypeError, ValueError, InvalidOperation, IndexError, AttributeError):
        return dict(report, stopped="validation")
    report["passed"] = sum("checks" in row and all(row["checks"].values()) for row in rows)
    report["complete"] = report["passed"] == len(CASES)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--approved-seven", action="store_true", required=True)
    parser.add_argument("--resume-after-santa-monica", type=Path, metavar="RECEIPT")
    args = parser.parse_args()
    if os.getenv("PB_MODE", "demo") != "demo" or os.getenv("PB_HOSTED") or PAUSE.exists():
        raise SystemExit("Local demo only")
    token = os.getenv("DEEPSEEK_API_KEY", "").strip()
    if not token or not token.isascii() or not token.isprintable():
        raise SystemExit("Missing or invalid local DeepSeek credential")
    os.environ["DJANGO_SETTINGS_MODULE"] = "pb.settings"
    django.setup()
    with httpx.Client(
        headers={"Authorization": "Bearer " + token}, timeout=35, trust_env=False, follow_redirects=False
    ) as client:
        prior = args.resume_after_santa_monica
        report = run(client, prior=json.loads(prior.read_text()) if prior else None)
    print(json.dumps(report, indent=2))
    raise SystemExit(int(not report["complete"]))


if __name__ == "__main__":
    main()
