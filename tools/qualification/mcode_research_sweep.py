"""Local read-only multi-city qualification sweep using MiniMax Code (`mcode`) OAuth.

Drives ParkingBreaker's real `run_research` + `LlmExtractor` + frozen quote-guard
through `mcode exec --model minimax/MiniMax-M3.1-Flash` on the local Go tier
subscription. Zero Stripe, Lob, deployment, or live customer billing effects.
Records `billing_mode="minimax_subscription_quota"` and `billed_cost_usd=None`.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import time
from dataclasses import replace
from datetime import UTC, date, datetime
from unittest.mock import patch
from urllib.parse import urljoin, urlsplit

from parkingbreaker.agencies import IssuerType, ResolvedAgency
from parkingbreaker.customer_checkout import _advance_unasked_questions
from parkingbreaker.dotgov_source import load_dotgov_snapshot
from parkingbreaker.http_fetcher import HttpFetcher
from parkingbreaker.json_types import JsonValue
from parkingbreaker.llm import ImageAttachment, Usage, parse_json_text, schema_json
from parkingbreaker.research.extractor import LlmExtractor
from parkingbreaker.research.questions import CRITICAL_KEYS, Ticket
from parkingbreaker.research.resolution import VehicleRelationship
from parkingbreaker.research.run import SeedUrl, run_research
from parkingbreaker.research.sources import AuthorityClass, FetchError
from parkingbreaker.research_records import decode_answers, decode_research

DEFAULT_DOTGOV = pathlib.Path(
    "/home/ghostmonday/Vault/Ops/runs/pb-private-261215c.xwUFjK/dotgov-2026-11-26.csv"
)
DEFAULT_SAUGUS_DIR = pathlib.Path(
    "/home/ghostmonday/Vault/Ops/runs/pb-launch-next-20261203.Rn527Qjt/"
    "component-replacement-02/after-action"
)


class McodeQuotaStop(RuntimeError):
    """Raised when mcode reports rate limiting or Go tier quota exhaustion."""


class McodeQualificationClient:
    """LlmClient backed by local `mcode exec` for read-only qualification sweeps."""

    def __init__(
        self,
        label: str,
        *,
        model: str = "minimax/MiniMax-M3.1-Flash",
        effort: str | None = None,
        timeout_s: int = 210,
    ) -> None:
        self.label = label
        self.model = model
        self.effort = effort
        self.timeout_s = timeout_s
        self.last_meta: dict[str, object] = {}

    def complete_json(
        self,
        system: str,
        user: str,
        schema: dict[str, JsonValue] | object,
        *,
        max_cost_cents: int | None = None,
        images: tuple[ImageAttachment, ...] | list[ImageAttachment] | None = None,
    ) -> tuple[JsonValue, Usage]:
        del max_cost_cents
        if images:
            raise ValueError("McodeQualificationClient is text-only")
        # Pass the full extractor SYSTEM_PROMPT + task input via stdin so
        # `mcode exec --mode lightweight` cannot drop `--system-prompt-file`.
        combined = (
            "SYSTEM INSTRUCTIONS (FOLLOW EVERY RULE STRICTLY):\n"
            + system
            + "\n\n---\n\nTASK INPUT:\n"
            + user
            + "\n\nReply with JSON only matching this schema: "
            + schema_json(schema)  # type: ignore[arg-type]
        )
        reply_file = pathlib.Path(f"/tmp/pb-mcode-{self.label}.txt")
        cmd = [
            "mcode",
            "exec",
            "--model",
            self.model,
            "--mode",
            "lightweight",
            "--no-ptc",
            "--permission",
            "off",
            "--max-steps",
            "1",
            "--timeout",
            f"{self.timeout_s}s",
            "--input",
            "-",
            "--output-format",
            "json",
            "-o",
            str(reply_file),
        ]
        if self.effort:
            cmd.extend(["--effort", self.effort])
        proc = subprocess.run(
            cmd,
            input=combined,
            text=True,
            capture_output=True,
            timeout=self.timeout_s + 20,
            check=False,
        )
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "")[:300]
            lowered = err.lower()
            if "429" in err or "quota" in lowered or "rate limit" in lowered:
                raise McodeQuotaStop(err)
            raise RuntimeError(f"mcode exited {proc.returncode}: {err}")
        meta = json.loads(proc.stdout)
        self.last_meta = meta
        raw = reply_file.read_text(encoding="utf-8")
        parsed = parse_json_text(raw)
        usage_raw = meta.get("usage") if isinstance(meta, dict) else {}
        if not isinstance(usage_raw, dict):
            usage_raw = {}
        return parsed, Usage(
            input_tokens=int(usage_raw.get("inputTokens", 0)),
            output_tokens=int(usage_raw.get("outputTokens", 0)),
            cost_cents=0,
        )


def _fetch_final_url(
    url: str, fetcher: HttpFetcher, max_hops: int = 4
) -> tuple[str, bool, int]:
    cur = url
    for _ in range(max_hops + 1):
        resp = fetcher.get(cur)
        if resp.status in (301, 302, 303, 307, 308) and resp.headers.get("location"):
            cur = urljoin(cur, resp.headers["location"])
            continue
        return cur, (200 <= resp.status < 300 and len(resp.body) > 200), resp.status
    return cur, False, 0


def run_saugus_control(model: str, effort: str | None) -> dict[str, object]:
    data = json.loads(
        (
            DEFAULT_SAUGUS_DIR.parent / "synthetic-filing-replay.private.json"
        ).read_bytes()
    )
    saved = decode_research(json.dumps(data["research"]))
    answers = decode_answers(json.dumps(data["answers"]))
    sources = {s.url: s for s in saved.sources}
    (intake,) = json.loads(
        (DEFAULT_SAUGUS_DIR.parent / "durable-final.json").read_bytes()
    )["intakes"]
    agency = ResolvedAgency(
        saved.ticket.jurisdiction,
        intake["issuer"],
        "MA",
        ("saugus-ma.gov",),
        IssuerType.MUNICIPAL,
        intake["deciding_body"],
        "MA",
    )
    client = McodeQualificationClient("saugus-control", model=model, effort=effort)
    t0 = time.monotonic()
    with patch(
        "parkingbreaker.research.run.fetch_source",
        side_effect=lambda url, *_: sources[url],
    ):
        out = run_research(
            saved.ticket,
            agency,
            [SeedUrl(s.url, s.authority_class, frozenset()) for s in saved.sources],
            None,  # type: ignore[arg-type]
            LlmExtractor(client),  # type: ignore[arg-type]
            lambda: saved.finished_at,
            searcher=None,
            recovery=None,
            wait=lambda _: None,
            max_cost_cents=100,
            stage=saved.ticket.stage,
            verified_requirements=saved.verified_requirements,
            customer_position=saved.customer_position,
            packet_plan=saved.packet_plan,
        )
    owners = out.resolve(_advance_unasked_questions(out, answers))
    nonowners = out.resolve(
        _advance_unasked_questions(
            out,
            replace(answers, vehicle_relationship=VehicleRelationship.DRIVER_NOT_OWNER),
        )
    )
    confirmed = sum(1 for f in out.findings if f.status.value == "CONFIRMED")
    perm = bool(
        len(nonowners.stops) == 1
        and nonowners.stops[0].reason.value == "REQUIREMENT_UNFULFILLABLE"
        and "giving you permission" in str(nonowners.stops[0].official_quote).lower()
    )
    owner_ok = bool(
        owners.research_complete
        and not owners.stops
        and owners.deadline
        and owners.deadline.official == date(2026, 12, 23)
    )
    return {
        "city_id": "us-ma-saugus",
        "name": "Saugus, MA (Control)",
        "sec": round(time.monotonic() - t0, 1),
        "confirmed": f"{confirmed}/{len(out.findings)}",
        "owner_passed": owner_ok,
        "nonowner_permission_refusal": perm,
        "both_controls_passed": bool(owner_ok and perm),
        "unknown_keys": [
            f"{f.key.value}:{f.unknown_reason}"
            for f in out.findings
            if f.status.value != "CONFIRMED"
        ],
        "usage": client.last_meta.get("usage", {}),
    }


def run_city(
    cid: str,
    dotgov_domains: set[str],
    fetcher: HttpFetcher,
    model: str,
    effort: str | None,
) -> dict[str, object]:
    rec = json.loads(
        pathlib.Path(f"backend/data/cities_2x/{cid}.json").read_text(encoding="utf-8")
    )
    mp = rec.get("mail_acceptance_policy") or {}
    raw_urls = [
        u
        for u in (mp.get("official_source_url"), rec.get("online_appeal_url"))
        if isinstance(u, str) and u.startswith("https://")
    ]
    ok_urls: list[str] = []
    for u in raw_urls:
        try:
            final_url, ok, _ = _fetch_final_url(u, fetcher)
        except (FetchError, OSError, ValueError):
            ok = False
            final_url = u
        host = (urlsplit(final_url).hostname or "").lower().removeprefix("www.")
        if (
            ok
            and any(host == dom or host.endswith("." + dom) for dom in dotgov_domains)
            and final_url not in ok_urls
        ):
            ok_urls.append(final_url)
    city_name = str(rec.get("name", cid))
    if not ok_urls:
        return {
            "city_id": cid,
            "name": city_name,
            "skipped": "no_reachable_dotgov_seed",
        }
    state_code = cid.split("-")[1].upper()
    hosts = tuple(
        sorted(
            {(urlsplit(u).hostname or "").lower().removeprefix("www.") for u in ok_urls}
        )
    )
    juris = f"{state_code}:{hosts[0]}"
    agency = ResolvedAgency(
        juris, city_name, state_code, hosts, IssuerType.MUNICIPAL, city_name, state_code
    )
    ticket = Ticket(
        city_id=cid,
        violation_code="SYNTHETIC-METER",
        violation_description="Expired meter",
        issue_date=date(2026, 12, 1),
        jurisdiction=juris,
        stage="first-level review",
    )
    seeds = [
        SeedUrl(u, AuthorityClass.OFFICIAL_PROCEDURE, CRITICAL_KEYS) for u in ok_urls
    ]
    client = McodeQualificationClient(cid, model=model, effort=effort)
    t0 = time.monotonic()
    out = run_research(
        ticket,
        agency,
        seeds,
        fetcher,
        LlmExtractor(client),  # type: ignore[arg-type]
        lambda: datetime.now(UTC),
        searcher=None,
        recovery=None,
        wait=lambda _: None,
        max_cost_cents=100,
        stage="first-level review",
    )
    confirmed = sum(1 for f in out.findings if f.status.value == "CONFIRMED")
    mail_f = next((f for f in out.findings if f.key.value == "MAIL_IN_ACCEPTED"), None)
    addr_f = next((f for f in out.findings if f.key.value == "MAILING_ADDRESS"), None)
    days_f = next((f for f in out.findings if f.key.value == "DEADLINE_DAYS"), None)
    return {
        "city_id": cid,
        "name": city_name,
        "sec": round(time.monotonic() - t0, 1),
        "sources_fetched": len(out.sources),
        "confirmed": f"{confirmed}/{len(out.findings)}",
        "mail_in_accepted": mail_f.value
        if mail_f and mail_f.status.value == "CONFIRMED"
        else None,
        "mailing_address": addr_f.value
        if addr_f and addr_f.status.value == "CONFIRMED"
        else None,
        "deadline_days": days_f.value
        if days_f and days_f.status.value == "CONFIRMED"
        else None,
        "unknown_keys": [
            f"{f.key.value}:{f.unknown_reason}"
            for f in out.findings
            if f.status.value != "CONFIRMED"
        ],
        "usage": client.last_meta.get("usage", {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="minimax/MiniMax-M3.1-Flash")
    parser.add_argument("--effort", default=None)
    parser.add_argument(
        "--saugus", action="store_true", help="Run Saugus 14-check control first"
    )
    parser.add_argument(
        "--cities", nargs="*", default=[], help="City IDs from backend/data/cities_2x"
    )
    parser.add_argument("--dotgov", type=pathlib.Path, default=DEFAULT_DOTGOV)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()

    results: dict[str, object] = {
        "started_utc": datetime.now(UTC).isoformat(),
        "model": args.model,
        "effort": args.effort,
        "billing_mode": "minimax_subscription_quota",
        "billed_cost_usd": None,
        "cities": [],
    }
    cities_out: list[dict[str, object]] = results["cities"]  # type: ignore[assignment]

    def save() -> None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    if args.saugus:
        print("[saugus] running 14-check control...", flush=True)
        entry = run_saugus_control(args.model, args.effort)
        cities_out.append(entry)
        save()
        print(
            f"  -> saugus: {entry['confirmed']} | both={entry['both_controls_passed']} | {entry['sec']}s",
            flush=True,
        )

    if args.cities:
        snap = load_dotgov_snapshot(args.dotgov)
        dotgov_domains = {r.domain.lower() for r in snap.records}
        fetcher = HttpFetcher(timeout_s=15.0)
        for cid in args.cities:
            print(f"[{cid}] running live .gov extraction...", flush=True)
            try:
                entry = run_city(cid, dotgov_domains, fetcher, args.model, args.effort)
            except McodeQuotaStop as exc:
                entry = {"city_id": cid, "error": f"QUOTA_STOP: {exc}"}
                cities_out.append(entry)
                save()
                print(f"  -> {cid}: QUOTA_STOP", flush=True)
                break
            except (RuntimeError, OSError, ValueError, FetchError) as exc:
                entry = {
                    "city_id": cid,
                    "error": f"{type(exc).__name__}: {str(exc)[:200]}",
                }
            cities_out.append(entry)
            save()
            print(
                f"  -> {cid}: {entry.get('confirmed', entry.get('skipped', entry.get('error')))} "
                f"| mail={entry.get('mail_in_accepted')} | days={entry.get('deadline_days')} | {entry.get('sec')}s",
                flush=True,
            )

    results["finished_utc"] = datetime.now(UTC).isoformat()
    save()
    print("DONE ->", args.out, flush=True)


if __name__ == "__main__":
    main()
