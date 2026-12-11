#!/usr/bin/env python3
"""One-shot audit indexer. Generates file-manifest.tsv + system-index.md. No prod code edits."""
from __future__ import annotations

import ast
import json
import re
import subprocess
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
OUT_DIR = Path(__file__).resolve().parent
HEAD = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=REPO, text=True).strip()
FILES = subprocess.check_output(["git", "ls-files"], cwd=REPO, text=True).strip().splitlines()

CLASSIFICATIONS = {
    "PROD_RUNTIME",
    "CONFIG_INFRA",
    "OPS_TOOLING",
    "TEST_SUITE",
    "VERIFICATION_ARTIFACT",
    "DOC_ACTIVE",
    "LEGACY_DEAD_CANDIDATE",
}

SYSTEMS = [
    "S1_INTAKE_OCR",
    "S2_JURISDICTION_LEGAL",
    "S3_WORKSPACE_STATE",
    "S4_PAYMENTS_LEDGER",
    "S5_FULFILLMENT_DISPATCH",
    "S6_OPS_OBSERVABILITY",
    "S7_SHARED_FOUNDATION",
    "S8_VERIFICATION_TESTS",
    "UNCLASSIFIED",
]

# Path-based classification (first match wins)
CLASS_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"^legacy/"), "LEGACY_DEAD_CANDIDATE"),
    (re.compile(r"^backend/tests/|^web/tests/|^tools/qualification/test_"), "TEST_SUITE"),
    (re.compile(r"^docs/verification/"), "VERIFICATION_ARTIFACT"),
    (re.compile(r"^build-kit/"), "VERIFICATION_ARTIFACT"),
    (re.compile(r"\.(md|rst)$|^HANDOFF|^README|^AGENTS|^CLAUDE"), "DOC_ACTIVE"),
    (re.compile(r"^docs/"), "DOC_ACTIVE"),
    (re.compile(r"^tools/qualification/"), "OPS_TOOLING"),
    (re.compile(r"^tools/"), "OPS_TOOLING"),
    (re.compile(r"Makefile|Dockerfile|docker-|\.github/|\.cursor/|\.vscode/|\.codex/|\.agents/"),
     "CONFIG_INFRA"),
    (re.compile(r"^web/"), "PROD_RUNTIME"),
    (re.compile(r"^backend/src/"), "PROD_RUNTIME"),
    (re.compile(r"^backend/"), "CONFIG_INFRA"),
]

SYSTEM_RULES: list[tuple[re.Pattern[str], str, str]] = [
    # pattern, system, runtime_role hint
    (re.compile(r"ticket_ocr|ticket_vision|ticket_intake|blob_store|ticket_fact"), "S1_INTAKE_OCR", "service"),
    (re.compile(r"web/components/Step1|TicketFactReview|ticket-reading"), "S1_INTAKE_OCR", "ui"),
    (re.compile(r"research/|mail_timing|service_policy|stop_reasons|appeal/|findings|filing_answers|agencies"), "S2_JURISDICTION_LEGAL", "service"),
    (re.compile(r"unserviceable|verify_city"), "S2_JURISDICTION_LEGAL", "data"),
    (re.compile(r"transaction_store|intake_store|case_service|case_hold|beta_store|workspace"), "S3_WORKSPACE_STATE", "persistence"),
    (re.compile(r"case_state|payment_state|case_trace"), "S3_WORKSPACE_STATE", "state"),
    (re.compile(r"stripe|payment_|paid_capture|intake.*authoriz"), "S4_PAYMENTS_LEDGER", "payment"),
    (re.compile(r"web/.*[Pp]ayment|CardField|tier"), "S4_PAYMENTS_LEDGER", "ui"),
    (re.compile(r"lob_|effect_dispatch|submission_|tracking_email|returned_mail|fulfillment"), "S5_FULFILLMENT_DISPATCH", "dispatch"),
    (re.compile(r"web/lib/fulfillment"), "S5_FULFILLMENT_DISPATCH", "ui"),
    (re.compile(r"health_|bench/|qualification/|cutover|uptime|overseer"), "S6_OPS_OBSERVABILITY", "ops"),
    (re.compile(r"api/|schemas\.py|web/lib/api|openapi|middleware|http_fetcher|llm_|config\.py"), "S7_SHARED_FOUNDATION", "contract"),
    (re.compile(r"web/components/|web/app/"), "S7_SHARED_FOUNDATION", "ui"),
    (re.compile(r"^backend/tests/|^web/tests/|ticket-scenarios|test_"), "S8_VERIFICATION_TESTS", "test"),
    (re.compile(r"^docs/verification"), "S8_VERIFICATION_TESTS", "receipt"),
]

IO_KEYWORDS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"stripe|STRIPE"), "STRIPE"),
    (re.compile(r"lob_|LOB_"), "MAIL_CARRIER"),
    (re.compile(r"llm_|gemini|anthropic|LlmProvider|ticket_reading|ticket_review"), "OCR_LLM"),
    (re.compile(r"sqlite|pb_|transaction_store|intake_store|execute\("), "DB_READ/WRITE"),
    (re.compile(r"resend|smtp|email"), "EMAIL/SUPPORT"),
    (re.compile(r"blob_store|upload|s3|gcs|FILESYSTEM"), "FILESYSTEM/S3"),
    (re.compile(r"http_fetcher|requests\.|httpx"), "MUNICIPAL_PORTAL"),
]


def loc(path: Path) -> int:
    try:
        data = path.read_bytes()
        if b"\0" in data[:8192]:
            return 0
        return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
    except OSError:
        return 0


def classify(path: str) -> str:
    for pat, cl in CLASS_RULES:
        if pat.search(path):
            return cl
    if path.endswith((".py", ".ts", ".tsx", ".js", ".cjs")):
        return "PROD_RUNTIME"
    if path.endswith((".json", ".yaml", ".yml", ".toml", ".env.example")):
        return "CONFIG_INFRA"
    return "DOC_ACTIVE"


def primary_system(path: str, classification: str) -> str:
    if classification in ("TEST_SUITE", "VERIFICATION_ARTIFACT"):
        return "S8_VERIFICATION_TESTS"
    if classification == "LEGACY_DEAD_CANDIDATE":
        return "UNCLASSIFIED"
    if classification == "DOC_ACTIVE":
        return "UNCLASSIFIED"
    if classification == "OPS_TOOLING":
        return "S6_OPS_OBSERVABILITY"
    if classification == "CONFIG_INFRA":
        return "S7_SHARED_FOUNDATION"
    for pat, sys, _ in SYSTEM_RULES:
        if pat.search(path):
            return sys
    return "UNCLASSIFIED"


def runtime_role(path: str, classification: str, system: str) -> str:
    if classification == "TEST_SUITE":
        return "test"
    if classification == "VERIFICATION_ARTIFACT":
        return "receipt"
    if classification == "DOC_ACTIVE":
        return "doc"
    if classification == "OPS_TOOLING":
        return "cli"
    if classification == "CONFIG_INFRA":
        return "config"
    if "api/app.py" in path:
        return "http_entrypoint"
    if path.endswith("worker.py") or "dispatch" in path:
        return "worker"
    for pat, _, role in SYSTEM_RULES:
        if pat.search(path):
            return role
    if path.startswith("web/app/"):
        return "page"
    if path.startswith("web/components/"):
        return "component"
    if path.startswith("backend/src/"):
        return "module"
    return "asset"


def external_io(path: Path, text: str | None) -> str:
    if text is None:
        return "NONE"
    hits = []
    for pat, label in IO_KEYWORDS:
        if pat.search(text):
            hits.append(label)
    return ";".join(sorted(set(hits))) if hits else "NONE"


def py_exports_and_imports(path: Path) -> tuple[str, set[str]]:
    """Returns (entrypoints summary, set of imported parkingbreaker modules)."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError:
        return "", set()
    imports: set[str] = set()
    eps: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            if node.module.startswith("parkingbreaker"):
                imports.add(node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("parkingbreaker"):
                    imports.add(alias.name)
    if path.name == "app.py":
        eps.append("FastAPI_app_factory")
    for node in tree.body:
        if isinstance(node, ast.FunctionDef) and node.name in ("main", "cli", "run"):
            eps.append(f"fn:{node.name}")
        if isinstance(node, ast.FunctionDef) and node.decorator_list:
            for dec in node.decorator_list:
                if isinstance(dec, ast.Attribute) and dec.attr in ("get", "post", "put", "patch", "delete"):
                    eps.append(f"route_handler:{node.name}")
    return ",".join(eps[:5]), imports


def ts_exports(path: Path) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    if path.name == "api.ts":
        return "api_client"
    m = re.findall(r"export (?:async )?function (\w+)", text)
    return ",".join(m[:8]) if m else ""


def test_counterpart(path: str) -> str:
    name = Path(path).name
    if name.startswith("test_") and name.endswith(".py"):
        mod = name[5:-3]
        return f"backend/tests/test_{mod}.py" if not path.startswith("backend/tests/") else path
    if path.startswith("backend/src/parkingbreaker/") and path.endswith(".py"):
        stem = Path(path).stem
        cand = f"backend/tests/test_{stem}.py"
        if (REPO / cand).exists():
            return cand
        # fuzzy
        for t in FILES:
            if t.startswith("backend/tests/test_") and stem in t:
                return t
    if path.startswith("web/components/") or path.startswith("web/lib/"):
        base = Path(path).stem
        for t in FILES:
            if t.startswith("web/tests/") and base in t:
                return t
    if classification := classify(path):
        if classification == "TEST_SUITE":
            return ""
    return ""


@dataclass
class Row:
    path: str
    loc: int
    classification: str
    primary_system: str
    runtime_role: str
    exports_or_entrypoints: str
    external_io: str
    test_counterparts: str


def build_import_graph() -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """module path -> who imports it, module -> what it imports."""
    inbound: dict[str, set[str]] = defaultdict(set)
    outbound: dict[str, set[str]] = defaultdict(set)
    for f in FILES:
        if not f.endswith(".py") or not f.startswith("backend/src/parkingbreaker/"):
            continue
        p = REPO / f
        _, imps = py_exports_and_imports(p)
        mod = f.replace("backend/src/", "").replace("/", ".").replace(".py", "")
        outbound[mod] = imps
        for imp in imps:
            inbound[imp].add(mod)
    return dict(inbound), dict(outbound)


def extract_routes() -> list[tuple[str, str, str]]:
    routes: list[tuple[str, str, str]] = []
    for src in ["backend/src/parkingbreaker/api/app.py", "backend/src/parkingbreaker/api/customer_auth.py"]:
        text = (REPO / src).read_text(encoding="utf-8", errors="replace")
        for m in re.finditer(
            r'@\w+\.(get|post|put|patch|delete)\(\s*"([^"]+)"',
            text,
            re.I,
        ):
            routes.append((m.group(1).upper(), m.group(2), src))
    return routes


def extract_api_ts_paths() -> set[str]:
    text = (REPO / "web/lib/api.ts").read_text(encoding="utf-8", errors="replace")
    paths: set[str] = set()
    for m in re.finditer(r'call<[^>]*>\(\s*"(GET|POST|PUT|PATCH|DELETE)"\s*,\s*`([^`]+)`', text):
        paths.add(re.sub(r"\$\{[^}]+\}", "{param}", m.group(2).split("?")[0]))
    for m in re.finditer(r'call<[^>]*>\(\s*"(GET|POST|PUT|PATCH|DELETE)"\s*,\s*"([^"]+)"', text):
        paths.add(m.group(2).split("?")[0])
    return paths


def normalize_openapi_path(p: str) -> str:
    return re.sub(r"\{[^}]+\}", "{param}", p)


def extract_tables() -> list[str]:
    tables: set[str] = set()
    for f in FILES:
        if f.endswith(".py"):
            text = (REPO / f).read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"CREATE TABLE (?:IF NOT EXISTS )?([a-z_][a-z0-9_]*)", text, re.I):
                tables.add(m.group(1))
            for m in re.finditer(r'"pb_[a-z_]+"', text):
                if "CREATE" in text[max(0, m.start() - 80) : m.start()] or "TABLE" in text[
                    max(0, m.start() - 40) : m.start()
                ]:
                    tables.add(m.group(0).strip('"'))
    return sorted(tables)


def state_mutators() -> list[str]:
    patterns = [
        r"payment_state\s*=",
        r"\.apply\(Stopped",
        r"start_case\(",
        r"record_confirmation",
        r"begin_authorization",
        r"_case_stop\(",
        r"SubmissionCoordinator",
        r"effect_dispatch",
    ]
    hits: list[str] = []
    for f in FILES:
        if not f.endswith(".py") or not f.startswith("backend/src/"):
            continue
        text = (REPO / f).read_text(encoding="utf-8", errors="replace")
        if any(re.search(p, text) for p in patterns):
            hits.append(f)
    return sorted(hits)


def third_party_boundaries() -> dict[str, list[str]]:
    mapping = {
        "STRIPE": ["stripe_payment.py", "api/app.py webhooks/stripe"],
        "LOB": ["lob_client.py", "lob_submission.py", "webhooks/lob"],
        "LLM_GEMINI": ["llm_gemini.py", "ticket_vision.py", "ticket_ocr.py"],
        "LLM_ANTHROPIC": ["llm_anthropic.py", "research/extractor.py"],
        "HTTP_FETCH": ["http_fetcher.py", "research/sources.py"],
        "RESEND": ["tracking_email.py"],
    }
    out: dict[str, list[str]] = {}
    for k, needles in mapping.items():
        out[k] = sorted(
            f for f in FILES if any(n in f for n in needles)
        )[:15]
    return out


def main() -> None:
    rows: list[Row] = []
    prod_py: list[str] = []

    for rel in FILES:
        p = REPO / rel
        classification = classify(rel)
        system = primary_system(rel, classification)
        role = runtime_role(rel, classification, system)
        nloc = loc(p) if p.is_file() else 0
        text = None
        if p.is_file() and p.stat().st_size < 2_000_000:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                text = None
        eps = ""
        if rel.endswith(".py") and "backend/src/" in rel:
            eps, _ = py_exports_and_imports(p)
        elif rel.endswith((".ts", ".tsx")) and (REPO / rel).is_file():
            eps = ts_exports(p) if rel.endswith(".ts") else "react_component"
        elif "Makefile" in rel or rel.endswith("Dockerfile"):
            eps = "build_target"
        io = external_io(p, text) if p.is_file() else "NONE"
        tc = ""
        if classification == "PROD_RUNTIME":
            tc = test_counterpart(rel)
            if rel.endswith(".py") and rel.startswith("backend/src/parkingbreaker/"):
                prod_py.append(rel)
        rows.append(
            Row(rel, nloc, classification, system, role, eps, io, tc)
        )

    # TSV
    tsv_path = OUT_DIR / "file-manifest.tsv"
    with tsv_path.open("w", encoding="utf-8") as out:
        out.write(
            "path\tloc\tclassification\tprimary_system\truntime_role\texports_or_entrypoints\texternal_io\ttest_counterparts\n"
        )
        for r in rows:
            out.write(
                f"{r.path}\t{r.loc}\t{r.classification}\t{r.primary_system}\t{r.runtime_role}\t"
                f"{r.exports_or_entrypoints}\t{r.external_io}\t{r.test_counterparts}\n"
            )

    inbound, _ = build_import_graph()
    orphans = []
    for f in prod_py:
        mod = f.replace("backend/src/", "").replace("/", ".").replace(".py", "")
        if mod.endswith("__init__"):
            continue
        if len(inbound.get(mod, set())) == 0 and mod not in (
            "parkingbreaker.api.app",
            "parkingbreaker.config",
        ):
            orphans.append(f)

    routes = extract_routes()
    openapi = json.loads((REPO / "web/lib/openapi.json").read_text())
    oa_paths = {normalize_openapi_path(p) for p in openapi.get("paths", {})}
    fe_paths = {normalize_openapi_path(p) for p in extract_api_ts_paths()}
    be_paths = {normalize_openapi_path(p) for _, p, _ in routes}

    missing_oa = sorted(be_paths - oa_paths)
    missing_fe = sorted(be_paths - fe_paths)
    fe_only = sorted(fe_paths - be_paths)

    stats = Counter(r.classification for r in rows)
    sys_stats = Counter(r.primary_system for r in rows if r.classification == "PROD_RUNTIME")

    prod_without_test = [
        r.path
        for r in rows
        if r.classification == "PROD_RUNTIME"
        and r.path.startswith(("backend/src/", "web/"))
        and not r.test_counterparts
        and not r.path.endswith("__init__.py")
    ][:80]

    tables = extract_tables()
    mutators = state_mutators()
    tparty = third_party_boundaries()

    # Per-system core files (compact)
    by_sys: dict[str, list[str]] = defaultdict(list)
    for r in rows:
        if r.classification == "PROD_RUNTIME":
            by_sys[r.primary_system].append(r.path)

    def tree_block(sys_id: str, limit: int = 35) -> str:
        files = sorted(by_sys.get(sys_id, []))[:limit]
        return "\n".join(f"- `{f}`" for f in files)

    md = f"""# ParkingBreaker System & File Architecture Index

**Generated:** programmatic index (AST + ripgrep-style rules). **Do not treat as runtime authority.**

| | |
|---|---|
| Git HEAD | `{HEAD}` |
| Tracked files | {len(FILES)} |
| Manifest | [`file-manifest.tsv`](file-manifest.tsv) |

## Summary stats

| classification | count |
|---|---|
"""
    for k, v in sorted(stats.items()):
        md += f"| {k} | {v} |\n"

    md += "\n| primary_system (PROD_RUNTIME only) | count |\n|---|---|\n"
    for k, v in sorted(sys_stats.items(), key=lambda x: -x[1]):
        md += f"| {k} | {v} |\n"

    md += """
## 1. System-by-system file tree & dataflow

### S1_INTAKE_OCR
**Spine:** upload → `blob_store` → `ticket_intake_service` / `ticket_ocr` / `ticket_vision` → workspace ticket-reading APIs → `web` Step 1 / `TicketFactReview`.

**Entrypoints:** `POST /workspaces/{{id}}/photos`, `GET|POST /workspaces/{{id}}/ticket-reading`, `ticket-review`, `ticket-confirmation` ([`api/app.py`](../../backend/src/parkingbreaker/api/app.py)).

**Core files:**
"""
    md += tree_block("S1_INTAKE_OCR")
    md += """

### S2_JURISDICTION_LEGAL
**Spine:** intake → `prehold` / `research/*` / `service_policy` / `mail_timing` → `customer_checkout` pre-hold → packet `appeal/*`.

**Entrypoints:** `GET /cases/{{id}}/pre-hold`, research-driven stops via `stop_reasons.py`.

**Core files:**
"""
    md += tree_block("S2_JURISDICTION_LEGAL")
    md += """

### S3_WORKSPACE_STATE
**Spine:** `transaction_store` + `intake_store` SQLite → `case_service` state machine → `CaseStatus` API.

**Entrypoints:** workspaces CRUD, `POST /workspaces/{{id}}/intake`, `GET /cases/{{id}}/status`.

**Core files:**
"""
    md += tree_block("S3_WORKSPACE_STATE")
    md += """

### S4_PAYMENTS_LEDGER
**Spine:** `begin_authorization_attempt` → `stripe_payment` → webhooks → `payment_state` / `payment_coordinator`.

**Entrypoints:** `POST /cases/{{id}}/authorization`, `POST /webhooks/stripe`.

**Core files:**
"""
    md += tree_block("S4_PAYMENTS_LEDGER")
    md += """

### S5_FULFILLMENT_DISPATCH
**Spine:** approval → `submission_coordinator` / `lob_submission` / `effect_dispatch` → Lob webhook → tracking.

**Entrypoints:** `POST /cases/{{id}}/approval`, `POST /webhooks/lob`, `GET /cases/{{id}}/tracking`.

**Core files:**
"""
    md += tree_block("S5_FULFILLMENT_DISPATCH")
    md += """

### S6_OPS_OBSERVABILITY
**Spine:** `health_service`, `bench/`, `tools/qualification/*`, internal `/internal/*` routes (fake/dev gated).

**Core files:**
"""
    md += tree_block("S6_OPS_OBSERVABILITY")
    md += """

### S7_SHARED_FOUNDATION
**Spine:** [`api/app.py`](../../backend/src/parkingbreaker/api/app.py), [`schemas.py`](../../backend/src/parkingbreaker/api/schemas.py), [`web/lib/api.ts`](../../web/lib/api.ts), [`openapi.json`](../../web/lib/openapi.json), `config.py`.

**Core files:**
"""
    md += tree_block("S7_SHARED_FOUNDATION")
    md += """

## 2. State machine & persistence map

**SQLite tables (from CREATE TABLE / DDL strings across backend):**
"""
    md += ", ".join(f"`{t}`" for t in tables[:40])
    if len(tables) > 40:
        md += f", … (+{len(tables)-40} more)"
    md += """

**Case / payment enums:** `case_state.py` (`CaseState`, `StopReason`, `StopFamily`), `payment_state.py`.

**Files with state/payment mutation signals (regex scan):**
"""
    md += "\n".join(f"- `{f}`" for f in mutators[:45])
    if len(mutators) > 45:
        md += f"\n- … (+{len(mutators)-45} more)"
    md += """

**Background / sweep:** `effect_dispatch.py` (pending effects), qualification timers in user systemd (outside repo runtime), `health_service.py` case holds.

## 3. API & wire contract map

| Method | Path | Backend source |
|---|---|---|
"""
    for method, path, src in sorted(routes, key=lambda x: x[1]):
        md += f"| {method} | `{path}` | `{src}` |\n"

    md += f"""
**OpenAPI paths:** {len(oa_paths)} · **Backend decorated paths (normalized):** {len(be_paths)} · **Frontend `api.ts` paths:** {len(fe_paths)}

**Backend routes missing from OpenAPI (normalized):**
"""
    md += "\n".join(f"- `{p}`" for p in missing_oa[:30]) or "- *(none in scan)*"
    md += """

**Backend routes missing from `web/lib/api.ts` (customer client):**
"""
    md += "\n".join(f"- `{p}`" for p in missing_fe[:30]) or "- *(none)*"
    md += """

**Frontend-only paths (may be internal/observability):**
"""
    md += "\n".join(f"- `{p}`" for p in fe_only[:25]) or "- *(none)*"

    md += """

## 4. External dependency & failure-boundary inventory

| Boundary | Primary modules |
|---|---|
"""
    for k, files in tparty.items():
        md += f"| {k} | {', '.join('`'+Path(f).name+'`' for f in files[:8])} |\n"

    md += """
**Idempotency / retry hotspots:** `intake_store.begin_authorization_attempt`, `submission_coordinator`, `effect_dispatch`, Stripe/Lob webhook handlers in `api/app.py`, LLM `llm_gateway` budgets in `ticket_intake_service`.

## 5. Orphan, duplicate & legacy candidates

**Zero inbound `parkingbreaker.*` import (backend prod modules, heuristic):**
"""
    md += "\n".join(f"- `{f}`" for f in sorted(orphans)[:40])
    if len(orphans) > 40:
        md += f"\n- … (+{len(orphans)-40} more)"

    md += """

**`legacy/` tree:** classified `LEGACY_DEAD_CANDIDATE` in manifest — do not wire into v1 spine without explicit audit.

**Saugus-only / launch pin coupling (manual audit flags):** `customer_checkout.py` prior-appeal branches, `tools/qualification/saugus_*`, `build-kit/` receipts — see manifest `primary_system` + `docs/plans/gate-01-filing.md`.

## 6. Test coverage gap signal

**PROD_RUNTIME backend/web files with no detected `test_counterparts` (first 80):**
"""
    md += "\n".join(f"- `{p}`" for p in prod_without_test)

    md += """

---

*Regenerate: `python3 docs/audit/_build_system_index.py` from repo root.*
"""

    (OUT_DIR / "system-index.md").write_text(md, encoding="utf-8")
    print(f"Wrote {tsv_path} ({len(rows)} rows)")
    print(f"Wrote {OUT_DIR / 'system-index.md'}")
    print(f"Orphans: {len(orphans)}, missing_oa: {len(missing_oa)}, prod_no_test sample: {len(prod_without_test)}")


if __name__ == "__main__":
    main()