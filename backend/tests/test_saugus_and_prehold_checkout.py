"""Saugus FAQ + official PDF form and CustomerCheckout pre-hold regressions."""

from __future__ import annotations

import base64
import hashlib
import json
import socket
import sqlite3
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from contextlib import AsyncExitStack
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Literal, cast

import pytest
from httpx2 import ASGITransport, AsyncClient

from parkingbreaker.agencies import IssuerType
from parkingbreaker.api.app import create_app
from parkingbreaker.case_service import CaseServiceDeps, ResearchDeps
from parkingbreaker.case_state import CaseState, HardStop, StopFamily
from parkingbreaker.config import ProviderMode, Settings, build_services
from parkingbreaker.customer_checkout import CustomerCheckout
from parkingbreaker.json_types import JsonValue
from parkingbreaker.llm import LlmFailureKind, LlmProviderError, Usage
from parkingbreaker.llm_config import build_llm_client
from parkingbreaker.llm_gateway import CallLoggingLlmClient
from parkingbreaker.lob_fakes import FakeLobClient
from parkingbreaker.lob_submission import (
    VERIFIED_IDEMPOTENCY_WINDOW,
    LetterEvidence,
    LetterRequest,
    LobResponse,
    Uncertain,
)
from parkingbreaker.oplog.ai_journal import AiCallStatus, AiWorker
from parkingbreaker.payment_fakes import FakePaymentClient
from parkingbreaker.payment_records import PaymentOutcome
from parkingbreaker.payment_state import PaymentState
from parkingbreaker.research.extractor import (
    ExtractionResult,
    LlmExtractor,
    build_prompt,
    parse_findings,
)
from parkingbreaker.research.fakes import FakeFetcher, FakeLlmClient, FakeSearcher, html_response
from parkingbreaker.research.findings import (
    Finding,
    FindingStatus,
    apply_quote_guard,
    consolidate,
    finding_in_scope,
    normalize_whitespace,
)
from parkingbreaker.research.fulfilment import verified_findings
from parkingbreaker.research.issuer_assessment import (
    IssuerAssessment,
    IssuerQuote,
    IssuerResolution,
    LlmIssuerAssessor,
    resolve_issuer,
)
from parkingbreaker.research.jurisdiction import (
    DotGovRecord,
    DotGovSnapshot,
    IssuerCandidate,
    IssuerQuery,
)
from parkingbreaker.research.link_assessment import LlmLinkAssessor
from parkingbreaker.research.payment_effects import (
    PaymentAction,
    PaymentCondition,
    PaymentEffect,
)
from parkingbreaker.research.pdf_text import extract_pdf_text
from parkingbreaker.research.procedure import (
    SILENCE_KEYS,
    ProcedureAssessment,
    assessment_data,
    procedure_sections,
    quote_procedure_sections,
    quote_procedure_stage,
)
from parkingbreaker.research.questions import FactKey, Question, Ticket, build_questions
from parkingbreaker.research.search import SearchHit
from parkingbreaker.research.sources import (
    AuthorityClass,
    FetchResponse,
    SourceRecord,
    html_to_text,
)
from parkingbreaker.research.support import value_supported_by_quote
from parkingbreaker.research.veto_codes import VetoCode
from parkingbreaker.research_records import decode_research
from parkingbreaker.transaction_store import SqliteTransactionStore
from test_beta_admission import campaign
from test_case_service import ALICE, PNG_B64, WORKER

pytestmark = pytest.mark.anyio


@pytest.fixture(autouse=True)
def _public_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        socket,
        "getaddrinfo",
        lambda _host, port, *_a, **_k: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port or 443))
        ],
    )


ROOT = Path(__file__).resolve().parents[2]
BENCH_DIR = ROOT / "build-kit/evidence/bench-pages"

SAUGUS_FAQ_SHA = "c514380fb9ded25e85a2849c6a4b020176be9759dfee887139b1c64f78488279"
SAUGUS_FORM_SHA = "aa33522df2ed4d5ee26e399f097178d538368c416d6814a5a717f013aa15c70c"
WEST_COVINA_SHA = "4ed8fdadd2f54ad12cb6602bae405ff7e16ac4656a40ffe14064c67654f9f06e"

SAUGUS_URL = "https://www.saugus-ma.gov/m/faq?cat=21"
SAUGUS_FORM_LINK = "https://www.saugus-ma.gov/DocumentCenter/View/1497"
SAUGUS_FORM_URL = (
    "https://www.saugus-ma.gov/DocumentCenter/View/1497/town_of_saugus_parking_appeal_form_0?bidId="
)
SAUGUS_REFERRAL = (
    "Complete the required information below and your dispute will be forwarded "
    "to Town of Saugus, MA Parking Officer for review."
)
WEST_COVINA_URL = "https://www.westcovina.gov/m/faq?cat=19"

NOW = datetime(2026, 11, 27, 18, 0, tzinfo=UTC)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def _saugus_sources() -> tuple[bytes, str, bytes]:
    faq_raw = (BENCH_DIR / SAUGUS_FAQ_SHA).read_bytes()
    form_raw = (BENCH_DIR / SAUGUS_FORM_SHA).read_bytes()
    assert hashlib.sha256(faq_raw).hexdigest() == SAUGUS_FAQ_SHA
    assert hashlib.sha256(form_raw).hexdigest() == SAUGUS_FORM_SHA
    return faq_raw, html_to_text(faq_raw.decode()), form_raw


def _saugus_model_reply(
    doc: str, *, faq_sha: str = SAUGUS_FAQ_SHA
) -> tuple[dict[str, JsonValue], str]:
    authority = "MA:saugus-ma.gov"
    how_start = doc.index("You can mail your appeal letter")
    how = doc[how_start : doc.index("01906.", how_start) + len("01906.")]
    timing = "Your appeal must be received within 21 days of the ticket date."
    scope_start = doc.index("2 options for parking ticket appeals as shown in the following")
    scope = doc[scope_start : doc.index("Forms are available", scope_start)].strip()
    where: dict[str, JsonValue] = {
        "recipient": "Town of Saugus",
        "attention": "Parking Hearings Officer",
        "line1": "298 Central Street",
        "line2": "Suite 5",
        "city": "Saugus",
        "state": "MA",
        "zip_code": "01906",
    }
    claims: list[tuple[str, JsonValue, str]] = [
        ("MAIL_IN_ACCEPTED", True, how),
        ("MAILING_ADDRESS", where, how),
        ("DEADLINE_DAYS", 21, timing),
        ("DEADLINE_CLOCK_START", "ISSUE_DATE", timing),
        ("DEADLINE_RULE", "RECEIPT", timing),
        ("DEADLINE_ABSOLUTE", {"applicable": False, "date": None}, timing),
        ("REQUIRED_ITEMS", ["copy of your ticket"], how),
        ("TICKET_SPECIFIC_REQUIREMENTS", ["copy of your HP placard (if applicable)"], how),
    ]
    assessment = ProcedureAssessment(
        True,
        authority,
        "first-level review",
        "parking citation",
        faq_sha,
        doc,
        scope,
        how,
        how,
        timing,
        "Saugus publishes two initial appeal options and links its optional appeal form.",
    )
    findings: list[JsonValue] = [
        {
            "key": key,
            "value": val,
            "status": "CONFIRMED",
            "source_sha256s": [faq_sha],
            "verbatim_quote": quote,
            "stage": "first-level review",
            "jurisdiction": authority,
        }
        for key, val, quote in claims
    ]
    claimed_keys = {row[0] for row in claims}
    for silence_key in sorted(SILENCE_KEYS, key=lambda item: item.value):
        if silence_key.value not in claimed_keys:
            findings.append(
                {
                    "key": silence_key.value,
                    "value": [],
                    "status": "CONFIRMED",
                    "verbatim_quote": scope,
                    "source_sha256s": [faq_sha],
                    "stage": "first-level review",
                    "jurisdiction": authority,
                    "evidence_basis": "NONE_STATED_IN_OFFICIAL_PROCEDURE",
                    "procedure_assessment": cast(dict[str, JsonValue], assessment_data(assessment)),
                }
            )
    return {"payment_rules": [], "findings": findings}, how


def test_shared_saugus_assessment_preserves_the_entire_original() -> None:
    _, text, _ = _saugus_sources()
    reply, _ = _saugus_model_reply(text)
    expected = parse_findings(reply)
    items = cast(list[dict[str, JsonValue]], reply["findings"])
    assessed = [item for item in items if "procedure_assessment" in item]
    first, *rest = assessed
    assert len(rest) >= 2
    for item in rest:
        assert item.pop("procedure_assessment") == first["procedure_assessment"]
        item["procedure_assessment_from"] = first["key"]
    assert parse_findings(reply) == expected
    # Explicit null on procedure_assessment_from preserves the anchor and its shared users.
    first["procedure_assessment_from"] = None
    assert parse_findings(reply) == expected
    # A shared hash alone cannot supply missing model-authored page text.
    first.pop("procedure_assessment")
    assert all(f.procedure_assessment is None for f in parse_findings(reply))


@pytest.mark.parametrize(
    "problem",
    [
        "none",
        "missing-prefix",
        "wrong-bare-digest",
        "short-scope",
        "handwritten-how",
        "unverified-handwritten-how",
        "filing-paragraph",
        "different-ticket-heading",
        "intervening-topic",
        "separate-filing-anchor",
        "required-signed-form",
        "wrong-ref",
        "wrong-page",
        "redacted",
        "duplicate",
        "excerpt",
        "wrong-stage",
        "missing-form",
        "same-stage-scope",
        "ambiguous-anchors",
        "conflicting-reference",
    ],
)
def test_complete_visible_page_reference_is_bound_before_quote_guard(problem: str) -> None:
    _, faq_text, form_raw = _saugus_sources()
    form_text = extract_pdf_text(form_raw)
    assert form_text is not None
    original_reply, first_route = _saugus_model_reply(faq_text)
    second_start = faq_text.rindex("You can mail your appeal letter")
    second_route = faq_text[second_start : faq_text.index("01906.", second_start) + len("01906.")]
    assert first_route != second_route
    heading = "2 options for parking ticket appeals as shown in the following"
    if problem == "different-ticket-heading":
        faq_text = faq_text.replace(heading, "2 options for transit ticket appeals")
    elif problem == "intervening-topic":
        faq_text = faq_text.replace(heading, heading + "\n\nTransit ticket appeals")
    elif problem == "required-signed-form":
        assert "for review." in form_text
        form_text = form_text.replace(
            "for review.", "for review. You must submit the signed appeal form.", 1
        )
    if problem == "ambiguous-anchors":
        # Neither explicit scope nor route anchors can pick one of these two copies.
        (second_section,) = quote_procedure_sections(faq_text, second_route)
        faq_text += "\n\n" + second_section.text
    faq_hash = (
        hashlib.sha256(faq_text.encode()).hexdigest()
        if problem in {"ambiguous-anchors", "different-ticket-heading", "intervening-topic"}
        else SAUGUS_FAQ_SHA
    )
    faq = SourceRecord(
        SAUGUS_URL,
        SAUGUS_URL,
        NOW,
        200,
        faq_hash,
        "text/html",
        faq_text,
        AuthorityClass.OFFICIAL_PROCEDURE,
        linked_urls=(SAUGUS_FORM_LINK,),
    )
    form = SourceRecord(
        SAUGUS_FORM_LINK,
        SAUGUS_FORM_URL,
        NOW,
        200,
        hashlib.sha256(form_text.encode()).hexdigest()
        if problem == "required-signed-form"
        else SAUGUS_FORM_SHA,
        "application/pdf",
        form_text,
        AuthorityClass.OFFICIAL_FORM,
    )
    sources = [faq, form]
    questions = build_questions(Ticket("saugus", "meter", "Expired meter", NOW.date()))
    prompt = build_prompt(questions, sources)
    _, _, references = prompt.user.partition(
        "Positive requirement references copied from the pages above:"
    )
    assert FactKey.CONTEST_ELIGIBILITY.value in references
    assert form.sha256 in references
    assert "VEHICLE OWNER GIVING YOU PERMISSION" in references
    reference = next(
        line.split()[1]
        for line in prompt.user.splitlines()
        if line.startswith(faq.sha256 + " FULL_PAGE:")
    )
    items = cast(list[dict[str, JsonValue]], original_reply["findings"])
    assessed = [item for item in items if "procedure_assessment" in item]
    first, *others = assessed
    anchor = cast(dict[str, JsonValue], first["procedure_assessment"])
    anchor.update(procedure_text=reference, stage="SOURCE_SECTION")
    for item in items:
        item["stage"] = "SOURCE_SECTION"
        item["source_sha256s"] = [faq.sha256]
    anchor["source_sha256"] = faq.sha256
    for item in others:
        item.pop("procedure_assessment")
        item["procedure_assessment_from"] = first["key"]
    sensitive: tuple[str, ...] = ()
    if problem == "wrong-ref":
        anchor["procedure_text"] = "FULL_PAGE:" + "0" * 64
    elif problem == "missing-prefix":
        anchor["procedure_text"] = reference.removeprefix("FULL_PAGE:")
    elif problem == "wrong-bare-digest":
        anchor["procedure_text"] = "0" * 64
    elif problem == "short-scope":
        short_scope = "2 options for parking ticket appeals as shown in the following"
        assert len(quote_procedure_sections(faq_text, short_scope)) == 1
        anchor["scope_quote"] = short_scope
        for item in assessed:
            item["scope_quote"] = short_scope
            item["verbatim_quote"] = short_scope
    elif problem in {
        "filing-paragraph",
        "different-ticket-heading",
        "intervening-topic",
        "separate-filing-anchor",
        "required-signed-form",
    }:
        start = faq_text.index("In Writing - Mail Payments and Appeals to:")
        scope = faq_text[start : faq_text.index("\n\n", start)]
        anchor["how_quote"] = "You can make a hand written appeal."
        if problem == "separate-filing-anchor":
            scope = scope[: scope.index("Your appeal must be received")].rstrip()
        anchor["scope_quote"] = scope
        for item in assessed:
            item["scope_quote"] = item["verbatim_quote"] = scope
        for item in others:
            item.pop("evidence_basis")
    elif problem == "handwritten-how":
        anchor["how_quote"] = "You can make a hand written appeal."
    elif problem == "unverified-handwritten-how":
        anchor["how_quote"] = "You may make a hand written appeal."
    elif problem == "wrong-page":
        first["source_sha256s"] = [form.sha256]
    elif problem == "redacted":
        sensitive = ("Central Street",)
    elif problem == "duplicate":
        sources.append(replace(faq, text=faq.text + " Extra conditions."))
    elif problem == "excerpt":
        anchor["procedure_text"] = anchor["scope_quote"]
    elif problem == "wrong-stage":
        anchor["stage"] = "administrative hearing"
    elif problem == "missing-form":
        sources.remove(form)
    elif problem in {"same-stage-scope", "ambiguous-anchors", "conflicting-reference"}:
        anchor["how_quote"] = second_route
        anchor["where_quote"] = second_route
        for item in others:
            item.pop("evidence_basis")
            item.pop("stage")
        if problem == "conflicting-reference":
            # A dependent answer must not override the selected assessment's scope.
            conflicting = next(item for item in others if item["key"] == "MANDATORY_FORMS")
            conflicting["jurisdiction"] = "MA:other.gov"
    extracted = LlmExtractor(FakeLlmClient(original_reply), sensitive_strings=sensitive).extract(
        questions, sources
    )
    guarded = apply_quote_guard(extracted.findings, sources)
    mandatory = next(f for f in guarded if f.key is FactKey.MANDATORY_FORMS)
    if problem in {
        "none",
        "missing-prefix",
        "same-stage-scope",
        "short-scope",
        "handwritten-how",
        "filing-paragraph",
    }:
        assert mandatory.status is FindingStatus.CONFIRMED
        assert mandatory.procedure_assessment is not None
        assert mandatory.procedure_assessment.procedure_text == faq_text
        assert mandatory.stage == "first-level review"
        if problem == "filing-paragraph":
            assert mandatory.verbatim_quote is not None
            assert mandatory.verbatim_quote.startswith(heading)
            for item in assessed:
                finding = next(f for f in guarded if f.key.value == item["key"])
                assert finding.status is FindingStatus.CONFIRMED
                assert finding.value == []
        if problem == "same-stage-scope":
            assert mandatory.verbatim_quote is not None
            assert second_route in mandatory.verbatim_quote
            assert first_route not in mandatory.verbatim_quote
        assert any(
            f.key is FactKey.CONTEST_ELIGIBILITY and f.value and "VEHICLE OWNER" in str(f.value)
            for f in guarded
        )
    elif problem == "required-signed-form":
        final = {finding.key: finding for finding in consolidate(guarded)}
        for key in (FactKey.MANDATORY_FORMS, FactKey.SIGNATURE_REQUIREMENT):
            assert final[key].status is FindingStatus.CONFIRMED
            assert final[key].value == ["You must submit the signed appeal form."]
            assert final[key].source_sha256s == (form.sha256,)
    else:
        assert mandatory.status is FindingStatus.UNKNOWN
    if problem == "none":
        assert "Packet-item references copied from the pages above:" in prompt.user
        assert '"value": ["appeal letter", "a copy of your ticket"]' in prompt.user
    if problem == "redacted":
        redacted_prompt = build_prompt(questions, sources, sensitive_strings=sensitive)
        assert "Packet-item references copied from the pages above:" not in redacted_prompt.user


@pytest.mark.parametrize("problem", ["forward", "duplicate", "different-source", "chain", "mixed"])
def test_unbound_procedure_assessment_is_unusable(problem: str) -> None:
    _, text, _ = _saugus_sources()
    reply, _ = _saugus_model_reply(text)
    items = cast(list[dict[str, JsonValue]], reply["findings"])
    first, second, third, *_ = [item for item in items if "procedure_assessment" in item]
    third.pop("procedure_assessment")
    third["procedure_assessment_from"] = first["key"]
    if problem == "forward":
        items.remove(first)
        items.append(first)
    elif problem == "duplicate":
        items.append(dict(first))
    elif problem == "different-source":
        third["source_sha256s"] = [SAUGUS_FORM_SHA]
    elif problem == "chain":
        second.pop("procedure_assessment")
        second["procedure_assessment_from"] = first["key"]
        third["procedure_assessment_from"] = second["key"]
    else:
        third["procedure_assessment"] = first["procedure_assessment"]
    answered = next(f for f in parse_findings(reply) if f.key.value == third["key"])
    assert answered.procedure_assessment is None


def _build_saugus_checkout(
    tmp_path: Path,
    *,
    clock_ref: list[datetime] | None = None,
    paid_cohort_cap: int | None = None,
    city: str = "Saugus",
    payment_rule_quote: str | None = None,
    payment_rule_action: PaymentAction = PaymentAction.FINE_PAYMENT,
    directory_only: bool = False,
    issuer_from_form: bool = False,
    issuer_name: str = "Town of Saugus",
    form_refetch: FetchResponse | None = None,
) -> tuple[CustomerCheckout, FakePaymentClient, FakeLobClient]:
    now_box = clock_ref if clock_ref is not None else [NOW]
    settings = Settings(
        ProviderMode.FAKE,
        tmp_path / "data",
        "worker-secret-0123456789",
        {
            # Offline fixture only: the public path stays closed (empty allowlist).
            "PB_NATIONWIDE_INTAKE_OVERRIDE": "1",
            **({"PB_PAID_COHORT_CAP": str(paid_cohort_cap)} if paid_cohort_cap is not None else {}),
        },
    )
    base_svc = build_services(settings)
    assert isinstance(base_svc, CustomerCheckout)
    assert base_svc._deps.prehold is not None
    payments = FakePaymentClient()
    lob = FakeLobClient(
        script=[
            LobResponse(status=200, letter_id="ltr_saugus_01", evidence=LetterEvidence.PRODUCTION)
        ]
    )

    urls: tuple[str, ...]
    if city == "Saugus":
        faq_raw, doc, form_raw = _saugus_sources()
        faq_sha = SAUGUS_FAQ_SHA
        reply, how = _saugus_model_reply(doc, faq_sha=faq_sha)
        extra_responses: dict[str, FetchResponse] = {}
        extra_urls: tuple[str, ...] = ()
        if payment_rule_quote:
            policy_url = "https://www.saugus-ma.gov/parking/conditions"
            is_deposit = payment_rule_action is PaymentAction.HEARING_DEPOSIT
            policy_html = (
                "<h1>Saugus MA Parking Hearings Officer Initial Review.</h1>"
                f"<p>{payment_rule_quote}</p>"
            )
            policy_sha = hashlib.sha256(policy_html.encode()).hexdigest()
            extra_responses[policy_url] = html_response(policy_url, policy_html)
            extra_urls = (policy_url,)
            reply["payment_rules"] = [
                {
                    "action": payment_rule_action.value,
                    "effect": (
                        PaymentEffect.REQUIRED_DEPOSIT.value
                        if is_deposit
                        else PaymentEffect.EXPLICIT_REVIEW_BAR.value
                    ),
                    "condition": (
                        PaymentCondition.ACTION_REQUIRED.value
                        if is_deposit
                        else PaymentCondition.ACTION_OCCURRED.value
                    ),
                    "scope": {
                        "issuer": "MA:saugus-ma.gov",
                        "deciding_body": "Parking Hearings Officer",
                        "stage": "first-level review",
                    },
                    "verbatim_quote": payment_rule_quote,
                    "scope_quote": html_to_text(policy_html),
                    "source_sha256s": [policy_sha],
                    "status": "CONFIRMED",
                }
            ]
        if directory_only:
            root = "https://saugus-ma.gov/"
            town = "https://www.saugus-ma.gov/"
            extra_responses[root] = FetchResponse(
                root, 301, {"location": "http://www.saugus-ma.gov"}, b""
            )
            for path, html in (
                ("", '<a href="/departments">Departments</a>'),
                ("departments", '<a href="/collector">Treasurer / Collector</a>'),
                ("collector", f'Parking violations. <a href="{SAUGUS_URL}">View all FAQs</a>'),
            ):
                extra_responses[town + path] = html_response(town + path, html)
        fetcher = FakeFetcher(
            {
                SAUGUS_URL: html_response(SAUGUS_URL, faq_raw.decode()),
                SAUGUS_FORM_LINK: FetchResponse(
                    SAUGUS_FORM_LINK, 302, {"location": SAUGUS_FORM_URL}, b""
                ),
                SAUGUS_FORM_URL: FetchResponse(
                    SAUGUS_FORM_URL, 200, {"content-type": "application/pdf"}, form_raw
                ),
                **extra_responses,
            }
        )
        urls = () if directory_only else (SAUGUS_URL, SAUGUS_FORM_LINK, *extra_urls)
        snapshot = DotGovSnapshot(
            snapshot_date=date(2026, 11, 26),
            records=(
                DotGovRecord(
                    domain="saugus-ma.gov",
                    domain_type="City",
                    organization="Town of Saugus",
                    suborganization=None,
                    city="Saugus",
                    state="MA",
                ),
            ),
            skipped_counts={},
            content_sha256="a" * 64,
        )
        issuer_reply: JsonValue = {
            "candidate_index": 1,
            "issuer_name": issuer_name,
            "issuer_type": "MUNICIPAL",
            "deciding_body": "Parking Officer" if issuer_from_form else "Parking Hearings Officer",
            "violation_state": "MA",
            "is_private_operator": False,
            "conflicted": False,
            "issuer_evidence": {"verbatim_quote": "Town of Saugus", "source_sha256": faq_sha},
            "issuer_type_evidence": {"verbatim_quote": "Town of Saugus", "source_sha256": faq_sha},
            "deciding_body_evidence": {
                "verbatim_quote": SAUGUS_REFERRAL if issuer_from_form else how,
                "source_sha256": SAUGUS_FORM_SHA if issuer_from_form else faq_sha,
            },
        }
    else:
        wc_raw = (BENCH_DIR / WEST_COVINA_SHA).read_bytes()
        wc_doc = html_to_text(wc_raw.decode())
        fetcher = FakeFetcher({WEST_COVINA_URL: html_response(WEST_COVINA_URL, wc_raw.decode())})
        urls = (WEST_COVINA_URL,)
        snapshot = DotGovSnapshot(
            snapshot_date=date(2026, 11, 26),
            records=(
                DotGovRecord(
                    domain="westcovina.gov",
                    domain_type="City",
                    organization="City of West Covina",
                    suborganization=None,
                    city="West Covina",
                    state="CA",
                ),
            ),
            skipped_counts={},
            content_sha256="b" * 64,
        )
        how = wc_doc[
            wc_doc.index(
                "If you feel you have been issued a parking citation in error"
            ) : wc_doc.index("why you feel the citation was issued in error.")
            + len("why you feel the citation was issued in error.")
        ]
        passage = wc_doc[
            wc_doc.index("A review of the citation is made by") : wc_doc.index("employee.")
            + len("employee.")
        ]
        span = next(
            line
            for line in wc_doc.splitlines()
            if "Reviews must be requested in writing within 21 days of the violation" in line
        )
        issuer_reply = {
            "candidate_index": 1,
            "issuer_name": "City of West Covina",
            "issuer_type": "MUNICIPAL",
            "deciding_body": "City of West Covina Police Department",
            "violation_state": "CA",
            "is_private_operator": False,
            "conflicted": False,
            "issuer_evidence": {
                "verbatim_quote": "City of West Covina",
                "source_sha256": WEST_COVINA_SHA,
            },
            "issuer_type_evidence": {
                "verbatim_quote": "City of West Covina",
                "source_sha256": WEST_COVINA_SHA,
            },
            "deciding_body_evidence": {
                "verbatim_quote": passage,
                "source_sha256": WEST_COVINA_SHA,
            },
        }
        wc_claims: list[tuple[str, JsonValue, str]] = [
            ("MAIL_IN_ACCEPTED", True, how),
            (
                "MAILING_ADDRESS",
                {
                    "recipient": "City of West Covina",
                    "attention": "Adjudication Services",
                    "line1": "P.O. Box 2081",
                    "line2": None,
                    "city": "Tustin",
                    "state": "CA",
                    "zip_code": "92781-2081",
                },
                how,
            ),
            ("DEADLINE_DAYS", 21, span),
            ("DEADLINE_CLOCK_START", "ISSUE_DATE", span),
            ("DEADLINE_RULE", "POSTMARK", span),
        ]
        reply = {
            "payment_rules": [],
            "findings": [
                {
                    "key": k,
                    "value": v,
                    "status": "CONFIRMED",
                    "source_sha256s": [WEST_COVINA_SHA],
                    "verbatim_quote": q,
                    "stage": "first-level review",
                    "jurisdiction": "CA:westcovina.gov",
                }
                for k, v, q in wc_claims
            ],
        }

    search = FakeSearcher(lambda _: tuple(SearchHit(u) for u in urls))
    pre = replace(
        base_svc._deps.prehold,
        clock=lambda: now_box[0],
        snapshot=snapshot,
        fetcher=fetcher,
        searcher=search,
        issuer_assessor=LlmIssuerAssessor(FakeLlmClient(issuer_reply)),
        link_assessor=LlmLinkAssessor(FakeLlmClient({"links": []})),
        candidate_urls=urls,
    )
    research_fetcher = (
        fetcher
        if form_refetch is None
        else FakeFetcher({**fetcher.responses, SAUGUS_FORM_LINK: form_refetch})
    )
    research = ResearchDeps(
        fetcher=research_fetcher,
        extractor=LlmExtractor(FakeLlmClient(reply)),
        searcher=search,
        wait=lambda _: None,
        known_records=tuple({"status": "active", "online_appeal_url": u} for u in urls),
    )
    deps: CaseServiceDeps = replace(
        base_svc._deps,
        clock=lambda: now_box[0],
        payments=payments,
        lob=lob,
        prehold=pre,
        prehold_for_subject=None,
        research=research,
        research_for_subject=None,
        paid_cohort_cap=paid_cohort_cap,
    )
    return CustomerCheckout(deps), payments, lob


def _saugus_intake(
    photo_ref: str,
    *,
    citation_number: str = "SAU-2026-1127",
    violation_code: str = "METER",
    violation_description: str = "Meter expired",
    city: str = "Saugus",
    stage: str = "first-level review",
) -> dict[str, JsonValue]:
    is_saugus = city == "Saugus"
    return {
        "rental_company_paid": "NOT_RENTAL",
        "ticket": {
            "citation_number": citation_number,
            "license_plate": "SIM273",
            "license_plate_state": "MA" if is_saugus else "CA",
            "issuer_hint": "Town of Saugus" if is_saugus else "City of West Covina",
            "issuer_kind": "GOVERNMENT",
            "issued_city": city,
            "issued_state": "MA" if is_saugus else "CA",
            "violation_code": violation_code,
            "violation_description": violation_description,
            "issue_date": "2026-11-27",
            "stage": stage,
        },
        "customer_position": {
            "statement": "The meter display showed time remaining when I returned to my vehicle."
        },
        "contact": {
            "name": "Jordan Sample",
            "phone": "781-555-0114",
            "email": "jordan.saugus@example.test",
            "mailing_address": {
                "line1": "10 Central Street",
                "line2": "",
                "city": "Saugus",
                "state": "MA",
                "zip_code": "01906",
            },
        },
        "citation_photo_ref": photo_ref,
        "photo_refs": [],
    }


def test_initial_issuer_referral_on_captured_saugus_form() -> None:
    faq, faq_text, pdf = _saugus_sources()
    form = extract_pdf_text(pdf)
    assert form is not None
    issuer, body = "Town of Saugus", "Parking Officer"
    referral = SAUGUS_REFERRAL
    record = DotGovRecord("saugus-ma.gov", "City", issuer, None, "Saugus", "MA")
    candidate = IssuerCandidate(record, IssuerType.MUNICIPAL, 30, (), (record.domain,))
    query = IssuerQuery("Town of Saugus", "Saugus", "MA")
    identity = IssuerQuote(issuer, hashlib.sha256(faq).hexdigest())
    faq_page = SourceRecord(
        SAUGUS_URL,
        SAUGUS_URL,
        NOW,
        200,
        SAUGUS_FAQ_SHA,
        "text/html",
        faq_text,
        AuthorityClass.OFFICIAL_PROCEDURE,
    )
    form_page = SourceRecord(
        SAUGUS_FORM_URL,
        SAUGUS_FORM_URL,
        NOW,
        200,
        SAUGUS_FORM_SHA,
        "application/pdf",
        form,
        AuthorityClass.OFFICIAL_PROCEDURE,
    )
    assessment = IssuerAssessment(
        1,
        issuer,
        IssuerType.MUNICIPAL,
        body,
        "MA",
        False,
        identity,
        IssuerQuote(referral, SAUGUS_FORM_SHA),
        identity,
    )

    def check(
        stage: str, page: SourceRecord = form_page, proposed: IssuerAssessment = assessment
    ) -> IssuerResolution:
        return resolve_issuer(query, (candidate,), (faq_page, page), proposed, stage)

    assert check("Initial appeal").agency is not None
    assert check("initial appeal").code is VetoCode.STAGE_MISMATCH
    assert check("Second level review").code is VetoCode.STAGE_MISMATCH
    assert check("Judicial review").code is VetoCode.STAGE_MISMATCH
    # Even an identical form on another directory authority earns no Saugus alias.
    other_domain = "example-ma.gov"
    other = replace(candidate, record=replace(record, domain=other_domain), domains=(other_domain,))
    copies = tuple(
        replace(
            page,
            url=page.url.replace(record.domain, other_domain),
            final_url=page.final_url.replace(record.domain, other_domain),
        )
        for page in (faq_page, form_page)
    )
    assert (
        resolve_issuer(query, (other,), copies, assessment, "Initial appeal").code
        is VetoCode.STAGE_MISMATCH
    )
    assert (
        resolve_issuer(query, (other,), copies, assessment, "first-level review").agency is not None
    )
    assert (
        check("Initial appeal", replace(form_page, content_type="text/html")).code
        is VetoCode.STAGE_MISMATCH
    )
    for changed in (
        f"Administrative hearing\n{referral}",
        form + "\nAdministrative hearing\n" + referral,
        form + "\n" + referral,
        form.replace("Parking Ticket Appeal Form", "Judicial Review Petition"),
        form.replace("forwarded to Town", "forwarded to a contractor and then Town"),
    ):
        assert changed != form
        digest = hashlib.sha256(changed.encode()).hexdigest()
        quote = (
            referral
            if "a contractor" not in changed
            else referral.replace("to Town", "to a contractor and then Town")
        )
        result = check(
            "Initial appeal",
            replace(form_page, text=changed, sha256=digest),
            replace(assessment, deciding_body_evidence=IssuerQuote(quote, digest)),
        )
        assert result.agency is None
        assert result.stop is HardStop.S7


@pytest.mark.parametrize(
    ("ticket_issuer", "finding_issuer", "other_label", "accepted"),
    [
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "first-level review", True),
        ("CA:westcovina.gov", "CA:westcovina.gov", "first-level review", False),
        ("MA:saugus-ma.gov", "CA:westcovina.gov", "first-level review", False),
        ("CA:westcovina.gov", "MA:saugus-ma.gov", "first-level review", False),
        ("MA:saugus-ma.gov.example", "MA:saugus-ma.gov.example", "first-level review", False),
        (None, "MA:saugus-ma.gov", "first-level review", False),
        ("MA:saugus-ma.gov", None, "first-level review", False),
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "First-Level Review", False),
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "first-level review decision", False),
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "administrative hearing", False),
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "second-level review", False),
        ("MA:saugus-ma.gov", "MA:saugus-ma.gov", "Judicial review", False),
    ],
)
def test_exact_saugus_finding_stage(
    ticket_issuer: str | None, finding_issuer: str | None, other_label: str, accepted: bool
) -> None:
    ticket = Ticket("Saugus MA", "METER", "Meter expired", NOW.date(), ticket_issuer)
    finding = Finding(
        FactKey.MAIL_IN_ACCEPTED,
        True,
        FindingStatus.CONFIRMED,
        None,
        (),
        jurisdiction=finding_issuer,
    )
    for printed, source in (("Initial appeal", other_label), (other_label, "Initial appeal")):
        assert (
            finding_in_scope(replace(finding, stage=source), replace(ticket, stage=printed))
            is accepted
        )


def _saugus_address_layouts() -> tuple[Finding, Finding, SourceRecord]:
    _, text, _ = _saugus_sources()
    reply, _ = _saugus_model_reply(text)
    split = next(f for f in parse_findings(reply) if f.key is FactKey.MAILING_ADDRESS)
    assert isinstance(split.value, dict)
    combined = replace(
        split,
        value={
            **split.value,
            "recipient": "Town of Saugus, Parking Hearings Officer",
            "attention": None,
        },
    )
    page = SourceRecord(
        SAUGUS_URL,
        SAUGUS_URL,
        NOW,
        200,
        SAUGUS_FAQ_SHA,
        "text/html",
        text,
        AuthorityClass.OFFICIAL_PROCEDURE,
    )
    return combined, split, page


@pytest.mark.parametrize("reverse", [False, True])
def test_saugus_address_layouts_recheck_originals(reverse: bool) -> None:
    combined, split, page = _saugus_address_layouts()
    pair = (split, combined) if reverse else (combined, split)
    ticket = Ticket(
        "Saugus MA", "METER", "Expired", NOW.date(), "MA:saugus-ma.gov", "Initial appeal"
    )
    # The model and historical records may carry a conflict before official source validation.
    raw = consolidate(pair)
    assert raw[0].status is FindingStatus.CONFLICTED
    for inputs in (pair, raw):
        (address,) = verified_findings(inputs, (page,), ticket)
        assert address.value == split.value
        assert address.evidence == pair
        assert verified_findings((address,), (page,), ticket) == (address,)
        assert not verified_findings((address,), (), ticket)
        assert not verified_findings((address,), (replace(page, text="obsolete listing"),), ticket)
        assert not verified_findings((address,), (page,), replace(ticket, stage="Judicial review"))
        assert not verified_findings(
            (address,), (page,), replace(ticket, jurisdiction="MA:boston.gov")
        )


@pytest.mark.parametrize(
    "difference",
    [
        "source",
        "not_official_faq",
        "source_owner",
        "http_error",
        "later_stage",
        "issuer",
        "suite",
        "office",
        "payment",
        "explicit_conflict",
    ],
)
def test_saugus_layout_exception_requires_exact_source_scope_and_destination(
    difference: str,
) -> None:
    combined, split, page = _saugus_address_layouts()
    pages: tuple[SourceRecord, ...] = (page,)
    inputs: tuple[Finding, ...] = (combined, split)
    if difference == "source":
        raw, _, _ = _saugus_sources()
        second = replace(page, sha256=hashlib.sha256(raw + b"\n").hexdigest())
        pages = (page, second)
        inputs = (combined, replace(split, source_sha256s=(second.sha256,)))
    elif difference == "not_official_faq":
        pages = (replace(page, final_url="https://example.org/m/faq?cat=21"),)
    elif difference == "source_owner":
        pages = (replace(page, jurisdiction="MA:boston.gov"),)
    elif difference == "http_error":
        pages = (replace(page, http_status=404),)
    elif difference == "later_stage":
        inputs = tuple(replace(f, stage="judicial review") for f in inputs)
    elif difference == "issuer":
        inputs = tuple(replace(f, jurisdiction="MA:boston.gov") for f in inputs)
    elif difference in {"suite", "office", "payment"}:
        old, new = {
            "suite": ("Suite 5", "Suite 50"),
            "office": ("Parking Hearings Officer", "Treasurer"),
            "payment": ("mail your appeal letter", "mail your payment"),
        }[difference]
        raw, _, _ = _saugus_sources()
        altered = raw.replace(old.encode(), new.encode())
        assert altered != raw
        changed = replace(
            page, text=html_to_text(altered.decode()), sha256=hashlib.sha256(altered).hexdigest()
        )
        pages = (changed,)
        modified = []
        for f in inputs:
            assert isinstance(f.value, dict)
            assert f.verbatim_quote
            value = {
                k: v.replace(old, new) if isinstance(v, str) else v for k, v in f.value.items()
            }
            modified.append(
                replace(
                    f,
                    value=value,
                    verbatim_quote=f.verbatim_quote.replace(old, new),
                    source_sha256s=(changed.sha256,),
                )
            )
        inputs = (modified[0], modified[1])
    else:
        inputs = (combined, split, replace(split, value=None, status=FindingStatus.CONFLICTED))
    (address,) = consolidate(apply_quote_guard(inputs, pages))
    assert address.status is not FindingStatus.CONFIRMED


def test_saugus_faq_and_form_quote_guard_and_negative_controls() -> None:
    _faq_raw, faq_text, form_raw = _saugus_sources()
    form_text = extract_pdf_text(form_raw)
    assert form_text is not None
    assert "".join(s.text for s in procedure_sections(faq_text)) == faq_text
    assert "".join(s.text for s in procedure_sections(form_text)) == form_text

    deadline_quote = "Your appeal must be received within 21 days of the ticket date."
    repeated = quote_procedure_sections(faq_text, deadline_quote)
    assert len(repeated) == 2
    assert quote_procedure_stage(faq_text, deadline_quote) == "first-level review"
    other_office = repeated[1].text.replace("298 Central Street", "299 Central Street")
    assert (
        quote_procedure_stage(faq_text.replace(repeated[1].text, other_office), deadline_quote)
        is None
    )

    # Payment-mixed sentence is never accepted as a contest mail route or contest address.
    mixed = (
        "In Writing - Mail Payments and Appeals to: Town of Saugus - "
        "298 Central Street, Suite 5, Saugus, MA 01906 - You can make a hand written appeal."
    )
    assert not value_supported_by_quote(FactKey.MAIL_IN_ACCEPTED, True, mixed)
    assert not value_supported_by_quote(
        FactKey.MAILING_ADDRESS,
        {
            "recipient": "Town of Saugus",
            "attention": None,
            "line1": "298 Central Street",
            "line2": "Suite 5",
            "city": "Saugus",
            "state": "MA",
            "zip_code": "01906",
        },
        mixed,
    )

    # Post-decision Essex Superior Court Judicial Review blocks stay out of first-level review.
    court_faq = (
        "If you are not satisfied with your appeal result, you must request a Judicial Court "
        "Review at the Essex Superior Court to further appeal."
    )
    court_form = "Once this has been reviewed, and a judgement issued"
    assert quote_procedure_stage(faq_text, court_faq) == "administrative hearing"
    assert quote_procedure_stage(form_text, court_form) == "administrative hearing"

    # Without the linked OFFICIAL_FORM fetched, the multi-topic FAQ cannot establish silence.
    faq_source = SourceRecord(
        SAUGUS_URL,
        SAUGUS_URL,
        NOW,
        200,
        SAUGUS_FAQ_SHA,
        "text/html",
        faq_text,
        AuthorityClass.OFFICIAL_PROCEDURE,
        linked_urls=(SAUGUS_FORM_LINK,),
    )
    reply, _how = _saugus_model_reply(faq_text)
    parsed = parse_findings(reply)
    without_form = apply_quote_guard(parsed, (faq_source,))
    assert (
        next(f for f in without_form if f.key is FactKey.MANDATORY_FORMS).status
        is FindingStatus.UNKNOWN
    )


@pytest.mark.parametrize(
    "location", [None, "http://www.saugus-ma.gov/form", "https://elsewhere.example/form"]
)
async def test_changed_form_refetch_stops_before_an_offer_or_hold(
    tmp_path: Path, location: str | None
) -> None:
    response = (
        FetchResponse(SAUGUS_FORM_LINK, 302, {"location": location}, b"")
        if location
        else FetchResponse(SAUGUS_FORM_LINK, 404, {}, b"")
    )
    svc, payments, _ = _build_saugus_checkout(tmp_path, directory_only=True, form_refetch=response)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://saugus.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": "Source changed"})).json()[
                "workspace_id"
            ]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            submitted = await api.post(f"/workspaces/{ws}/intake", json=_saugus_intake(photo))
            assert submitted.status_code == 200
            case_id = submitted.json()["case_id"]
            decision = (await api.get(f"/cases/{case_id}/pre-hold")).json()
            assert (decision["kind"], decision["reason_key"]) == (
                "stop",
                "filing_evidence_unverified",
            )
            denied = await api.post(
                f"/cases/{case_id}/authorization",
                json={"terms_accepted": True, "payment_method_id": "pm_control"},
            )
            assert denied.status_code == 409
            assert not payments.authorizations
            assert svc._deps.research is not None
            fetched = svc._deps.research.fetcher
            assert isinstance(fetched, FakeFetcher)
            assert SAUGUS_FORM_LINK in fetched.calls
            assert location not in fetched.calls
    finally:
        svc._store.close()


@pytest.mark.parametrize("failure_call", [1, 2, "truncated"])
async def test_prehold_provider_failure_saves_evidence_and_replays_without_io(
    tmp_path: Path, failure_call: int | str, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc, payments, lob = _build_saugus_checkout(tmp_path, directory_only=True)
    research = svc._deps.research
    assert research is not None
    baseline = research.extractor
    calls = 0

    class FailingExtractor:
        def extract(
            self,
            questions: Sequence[Question],
            sources: Sequence[SourceRecord],
            *,
            max_cost_cents: int | None = None,
        ) -> ExtractionResult:
            nonlocal calls
            calls += 1
            if calls == failure_call:
                raise LlmProviderError(
                    "private diagnostic detail",
                    retryable=True,
                    kind=LlmFailureKind.HTTP_ERROR,
                    http_status=503,
                )
            result = baseline.extract(questions, sources, max_cost_cents=max_cost_cents)
            return replace(
                result,
                findings=tuple(
                    replace(finding, verbatim_quote="Unsupported deadline evidence.")
                    if finding.key is FactKey.DEADLINE_DAYS
                    else finding
                    for finding in result.findings
                ),
            )

    if failure_call == "truncated":

        class TruncatedTransport:
            def create(self, payload: Mapping[str, object]) -> object:
                nonlocal calls
                calls += 1
                return SimpleNamespace(
                    choices=[SimpleNamespace(finish_reason="length")],
                    usage=SimpleNamespace(
                        prompt_tokens=18868, completion_tokens=8188, total_tokens=27056
                    ),
                )

        monkeypatch.setattr(
            "parkingbreaker.llm_gemini._SdkChatTransport", lambda _key: TruncatedTransport()
        )
        gemini = build_llm_client(
            "gemini-3.5-flash-lite", {"GEMINI_API_KEY": "fixture"}, worker=AiWorker.RESEARCH
        )

        def scoped_research(case_id: str) -> ResearchDeps:
            gateway = CallLoggingLlmClient(
                gemini,
                case_id,
                AiWorker.RESEARCH,
                "gemini-3.5-flash-lite",
                svc._store.try_append_ai_call,
                lambda: NOW,
                spend=svc._store,
                cap_cents=50,
            )
            return replace(research, extractor=LlmExtractor(gateway), budget_cents=50)

        svc._deps = replace(svc._deps, research_for_subject=scoped_research)
    else:
        svc._deps = replace(svc._deps, research=replace(research, extractor=FailingExtractor()))
    expected_calls = 1 if failure_call == "truncated" else failure_call
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://saugus.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": ""})).json()["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            form = await api.put(
                f"/workspaces/{ws}/intake-form",
                json={"expected_revision": 1, "form": {"ticket_photo_ref": photo, "step": 2}},
            )
            assert form.status_code == 200
            path = f"/workspaces/{ws}/intake"
            ticket = _saugus_intake(photo)
            response = await api.post(path, json=ticket)
            assert response.status_code == 200, response.text
            receipt = response.json()
            case_id = receipt["case_id"]
            assert receipt["state"] == CaseState.STOPPED_NO_CHARGE.value
            saved = svc._store.get_research(case_id)
            assert saved is not None
            assert "private diagnostic detail" not in saved.research_json
            result = decode_research(saved.research_json)
            assert result.required_extraction_failed
            assert not result.decision.ok
            assert {source.sha256 for source in result.sources} >= {SAUGUS_FAQ_SHA, SAUGUS_FORM_SHA}
            if failure_call == "truncated":
                assert result.attempts[-1].error == (
                    "unusable_response:output_limit; input_tokens=18868; "
                    f"output_tokens=8188; cost_cents=3; pages={len(result.sources)}"
                )
                assert not any(
                    a.stage in {"broadened_search", "re_extract"} for a in result.attempts
                )
                assert (result.cost.input_tokens, result.cost.output_tokens) == (18868, 8188)
            else:
                assert result.attempts[-1].error == "http_error; http=503; retryable=True"
            assert not result.resolve().research_complete
            assert not result.reassess().decision.ok
            assert not result.evidence_current_at(NOW)
            assert not result.reusable_across(result.ticket, NOW)
            assert bool(result.candidates) is (failure_call == 2)
            assert calls == expected_calls

            replayed = await api.post(path, json=ticket)
            assert replayed.status_code == 200
            assert replayed.json() == receipt
            decision = (await api.get(f"/cases/{case_id}/pre-hold")).json()
            assert decision["no_charge"]
            assert decision["reason_key"] == "filing_evidence_unverified"
            auth = await api.post(
                f"/cases/{case_id}/authorization",
                json={"terms_accepted": True, "payment_method_id": "pm_control"},
            )
            assert auth.status_code == 409
            assert svc._store.get_research(case_id) == saved
            restarted = await api.post("/workspaces", json={"notes": ""})
            assert restarted.status_code == 201
            assert restarted.json()["workspace_id"] != ws
            assert restarted.json()["intake_form"]["ticket_photo_ref"] == photo
            assert calls == expected_calls
            assert not payments.authorizations
            assert not lob.calls
            if failure_call == "truncated":
                with sqlite3.connect(tmp_path / "data/parkingbreaker.sqlite") as db:
                    assert db.execute(
                        "SELECT reserved_cents, settled_cents FROM pb_ai_spend "
                        "WHERE subject_token=? AND worker='RESEARCH'",
                        (case_id,),
                    ).fetchall() == [(50, 3)]
                    ((call_json,),) = db.execute(
                        "SELECT entry_json FROM pb_ai_calls WHERE subject_token=?", (case_id,)
                    ).fetchall()
                    call = json.loads(call_json)
                    assert call["status"] == AiCallStatus.FALLBACK_AFTER_FAILURE.value
                    assert (call["input_tokens"], call["output_tokens"], call["cost_cents"]) == (
                        18868,
                        8188,
                        3,
                    )
                    assert db.execute(
                        "SELECT COUNT(*) FROM pb_intake_authorization_attempts"
                    ).fetchone() == (0,)
                snapshot = json.loads(
                    subprocess.run(
                        [
                            sys.executable,
                            str(ROOT / "tools/qualification/saugus-teardown.py"),
                            "0" * 40,
                            str(tmp_path / "data/parkingbreaker.sqlite"),
                        ],
                        input="",
                        capture_output=True,
                        text=True,
                        check=True,
                    ).stdout
                )
                assert snapshot["rows"]["pb_intake_research"][0][
                    "required_extraction_failures"
                ] == [result.attempts[-1].error]
                assert snapshot["rows"]["pb_ai_spend"][0]["settled_cents"] == 3
    finally:
        svc._store.close()


@pytest.mark.parametrize(
    ("printed_stage", "assessed_issuer", "expected_veto"),
    [
        ("Judicial appeal", "Town of Saugus", "stage_mismatch"),
        ("Second level review", "Town of Saugus", "stage_mismatch"),
        ("Administrative hearing", "Town of Saugus", "stage_mismatch"),
        ("Initial appeal", "Town of Saugus Ticket Authority Jordan Sample SIM273", "name_mismatch"),
    ],
)
async def test_denied_issuer_emits_only_evidence_fingerprints(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    printed_stage: str,
    assessed_issuer: str,
    expected_veto: str,
) -> None:
    svc, payments, lob = _build_saugus_checkout(
        tmp_path, directory_only=True, issuer_from_form=True, issuer_name=assessed_issuer
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)),
            base_url="http://saugus.test",
            headers=ALICE,
        ) as api:
            ws = (await api.post("/workspaces", json={"notes": ""})).json()["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            receipt = await api.post(
                f"/workspaces/{ws}/intake", json=_saugus_intake(photo, stage=printed_stage)
            )
            assert receipt.status_code == 200
            case_id = receipt.json()["case_id"]
            decision = (await api.get(f"/cases/{case_id}/pre-hold")).json()
            assert decision["no_charge"]
            assert decision["reason_key"].endswith(f".s7.{expected_veto}")
            assert not payments.authorizations
            assert not lob.calls
            case_hash = hashlib.sha256(case_id.encode()).hexdigest()
            quote_hash = hashlib.sha256(SAUGUS_REFERRAL.encode()).hexdigest()
            if expected_veto == "stage_mismatch":
                expected = (
                    f"issuer_stage_mismatch case_sha256={case_hash} "
                    f"source_sha256={SAUGUS_FORM_SHA} "
                    f"quote_sha256={quote_hash}"
                )
            else:
                expected = (
                    f"issuer_name_mismatch case_sha256={case_hash} "
                    "reason=AI issuer name is not established by its own cited quote. "
                    f"source_sha256s={SAUGUS_FAQ_SHA},{SAUGUS_FORM_SHA},{SAUGUS_FAQ_SHA}"
                )
                assert assessed_issuer not in caplog.text
                assert "Jordan Sample" not in caplog.text
                assert "SIM273" not in caplog.text
                assert "Ticket Authority" not in json.dumps(decision) + receipt.text
                record = svc._store.get_intake(case_id)
                assert record is not None
                assert record.agency_json is None
                with sqlite3.connect(tmp_path / "data/parkingbreaker.sqlite") as db:
                    (raw,) = db.execute(
                        "SELECT agency_json FROM pb_intake_records WHERE intake_id=?", (case_id,)
                    ).fetchone()
                diagnostic = json.loads(raw)["issuer_name_mismatch"]
                assert diagnostic["directory_name"] == "Town of Saugus"
                assert diagnostic["issuer_name"].startswith("Town of Saugus Ticket Authority")
                assert diagnostic["deciding_body"] == "Parking Officer"
                assert "Jordan Sample" not in raw
                assert "SIM273" not in raw
                citation = next(
                    item for item in diagnostic["citations"] if item["claim"] == "deciding_body"
                )
                assert citation["source_sha256"] == SAUGUS_FORM_SHA
                assert citation["quote_sha256"] == quote_hash
                _, _, form_raw = _saugus_sources()
                form_text = extract_pdf_text(form_raw)
                assert form_text is not None
                assert (
                    normalize_whitespace(form_text)[
                        citation["normalized_text_start"] : citation["normalized_text_end"]
                    ]
                    == SAUGUS_REFERRAL
                )
            assert [m for m in caplog.messages if m.startswith(f"issuer_{expected_veto}")] == [
                expected
            ]
    finally:
        svc._store.close()


@pytest.mark.parametrize(
    ("answer", "reason"), [(True, "appeal_already_filed"), (None, "prior_filing_uncertain")]
)
async def test_prior_saugus_filing_survives_restart_before_any_hold(
    tmp_path: Path, answer: bool | None, reason: str
) -> None:
    svc, payments, lob = _build_saugus_checkout(tmp_path)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://test"
        ) as api:
            ws = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
                "workspace_id"
            ]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    headers=ALICE,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            case = (
                await api.post(
                    f"/workspaces/{ws}/intake", headers=ALICE, json=_saugus_intake(photo)
                )
            ).json()["case_id"]
            path = f"/cases/{case}"
            prompt = (
                await api.post(
                    path + "/answers",
                    headers=ALICE,
                    json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
                )
            ).json()
            assert prompt["question"]["question_id"] == "PRIOR_APPEAL_SUBMITTED"
            assert prompt["question"]["choices"] == [True, False, None]
            assert "first appeal" in prompt["research"]["duplicate_filing_notice"]
            assert (
                await api.post(
                    path + "/authorization",
                    headers=ALICE,
                    json={"terms_accepted": True, "payment_method_id": "pm_no_prior_answer"},
                )
            ).status_code == 409
            stopped = (
                await api.post(
                    path + "/answers",
                    headers=ALICE,
                    json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": answer},
                )
            ).json()
            assert stopped["stop"]["reason_key"] == reason
            assert stopped["stop"]["official_url"] == SAUGUS_URL
            assert stopped["stop"]["no_charge"]
            assert not payments.calls
            assert not lob.calls
        svc._store.close()
        svc, payments, lob = _build_saugus_checkout(tmp_path)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://test"
        ) as api:
            assert (await api.get(path + "/pre-hold", headers=ALICE)).json() == stopped["stop"]
            assert (
                await api.post(
                    path + "/answers",
                    headers=ALICE,
                    json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": False},
                )
            ).status_code == 409
            assert (
                await api.put(path + "/tier", headers=ALICE, json={"tier": "CERTIFIED"})
            ).status_code == 409
            assert (
                await api.post(
                    path + "/authorization",
                    headers=ALICE,
                    json={"terms_accepted": True, "payment_method_id": "pm_after_stop"},
                )
            ).status_code == 409
            assert not svc._store.has_active_authorization_attempt(case)
            assert not payments.calls
            assert not lob.calls
    finally:
        svc._store.close()


@pytest.mark.parametrize(
    ("directory_only", "issuer_from_form"),
    [(False, False), (True, False), (True, True)],
    ids=["supplied-leads", "from-directory", "initial-form-referral"],
)
async def test_saugus_customer_checkout_end_to_end_and_backup_parity(
    tmp_path: Path, directory_only: bool, issuer_from_form: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    options = frozenset({"lost_acceptance"}) if directory_only else frozenset()
    await _assert_saugus_dispatch(tmp_path, directory_only, issuer_from_form, monkeypatch, options)


_JOURNEYS = json.loads((ROOT / "docs/verification/ticket-scenarios/journeys.json").read_text())[
    "cases"
]


@pytest.mark.parametrize(
    "options",
    [
        pytest.param(frozenset(name for name, on in row["fixture"].items() if on), id=row["id"])
        for row in _JOURNEYS
    ],
)
async def test_saugus_variations_through_dispatch(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    options: frozenset[str],
    record_property: Callable[[str, str], None],
) -> None:
    referral = "directory_referral" in options
    observation = await _assert_saugus_dispatch(
        tmp_path, referral, referral, monkeypatch, options, now=NOW + timedelta(days=1)
    )
    record_property("observed", json.dumps(observation))


@pytest.mark.parametrize(
    ("payment_answer", "payment_action", "options"),
    [
        ("paid", PaymentAction.FINE_PAYMENT, frozenset()),
        ("unknown", PaymentAction.FINE_PAYMENT, frozenset()),
        ("unknown", PaymentAction.HEARING_DEPOSIT, frozenset()),
        ("unknown", PaymentAction.PLAN_ENROLLMENT, frozenset()),
        ("unpaid", PaymentAction.FINE_PAYMENT, frozenset()),
        ("unpaid", PaymentAction.FINE_PAYMENT, frozenset({"lost_acceptance"})),
    ],
    ids=[
        "paid-bar",
        "unknown-bar",
        "unknown-deposit",
        "unknown-plan",
        "unpaid-sends",
        "unpaid-original-recovers",
    ],
)
async def test_saugus_app_prior_payment_answer_controls_first_mailing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    record_property: Callable[[str, str], None],
    payment_answer: Literal["paid", "unknown", "unpaid"],
    payment_action: PaymentAction,
    options: frozenset[str],
) -> None:
    # A paid or unknown answer cannot reach the printer or lose its response.
    observation = await _assert_saugus_dispatch(
        tmp_path,
        False,
        False,
        monkeypatch,
        options,
        payment_answer=payment_answer,
        payment_action=payment_action,
    )
    record_property("observed", json.dumps(observation, sort_keys=True))


async def _assert_saugus_dispatch(
    tmp_path: Path,
    directory_only: bool,
    issuer_from_form: bool,
    monkeypatch: pytest.MonkeyPatch,
    options: frozenset[str],
    *,
    now: datetime = NOW,
    payment_answer: Literal["paid", "unknown", "unpaid"] | None = None,
    payment_action: PaymentAction = PaymentAction.FINE_PAYMENT,
) -> dict[str, object]:
    clock = [now]
    question, payment_bar, next_step = {
        PaymentAction.FINE_PAYMENT: (
            "PAID_FINE",
            "Paying the fine waives your right to request an initial review.",
            "We could not confirm whether you already paid this ticket. "
            "Check your payment receipt or ask the issuer before continuing.",
        ),
        PaymentAction.HEARING_DEPOSIT: (
            "PAID_HEARING_DEPOSIT",
            "A hearing deposit is required to request an initial review.",
            "We could not confirm whether you paid the hearing deposit. "
            "Check your deposit receipt or ask the issuer before continuing.",
        ),
        PaymentAction.PLAN_ENROLLMENT: (
            "ENTERED_PLAN",
            "Entering a payment plan waives your right to request an initial review.",
            "We could not confirm whether you enrolled in a payment plan for this ticket. "
            "Check your plan confirmation or ask the issuer before continuing.",
        ),
    }[payment_action]
    svc, payments, lob = _build_saugus_checkout(
        tmp_path,
        directory_only=directory_only,
        issuer_from_form=issuer_from_form,
        clock_ref=clock,
        payment_rule_quote=payment_bar if payment_answer is not None else None,
        payment_rule_action=payment_action,
    )
    live_db = tmp_path / "data/parkingbreaker.sqlite"
    try:
        async with AsyncExitStack() as sessions:
            api = await sessions.enter_async_context(
                AsyncClient(
                    transport=ASGITransport(app=create_app(svc)), base_url="http://saugus.test"
                )
            )
            ws = (await api.post("/workspaces", headers=ALICE, json={"notes": "Meter note"})).json()
            ws_id = ws["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws_id}/photos",
                    headers=ALICE,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]

            body = _saugus_intake(
                photo, stage="Initial appeal" if issuer_from_form else "first-level review"
            )
            ticket = body["ticket"]
            contact = body["contact"]
            assert isinstance(ticket, dict)
            assert isinstance(contact, dict)
            address = contact["mailing_address"]
            assert isinstance(address, dict)
            if "out_of_state_plate" in options:
                ticket["license_plate_state"] = "RI"
            if "matching_printed" in options:
                ticket["printed_deadline"] = "2026-12-18"
            if "separate_notice" in options:
                ticket["notice_date"] = "2026-11-28"
            if "address_unit" in options:
                address["line2"] = "Unit 2"
            if "alternate_statement" in options:
                body["customer_position"] = {"statement": "I photographed the meter display."}
            submitted = await api.post(
                f"/workspaces/{ws_id}/intake",
                headers=ALICE,
                json=body,
            )
            assert submitted.status_code == 200, submitted.text
            receipt = submitted.json()
            case_id = receipt["case_id"]
            # Saugus's official PDF form asks WAS THIS YOUR VEHICLE? before payment.
            assert receipt["state"] == CaseState.NEEDS_CUSTOMER.value

            status_before = (await api.get(f"/cases/{case_id}/status", headers=ALICE)).json()
            assert status_before["state"] == CaseState.NEEDS_CUSTOMER.value
            assert status_before["question"]["question_id"] == "VEHICLE_RELATIONSHIP"

            # Attempting card authorization before answering is refused with zero holds.
            premature = await api.post(
                f"/cases/{case_id}/authorization",
                headers=ALICE,
                json={"terms_accepted": True, "payment_method_id": "pm_saugus_early"},
            )
            assert premature.status_code == 409
            assert premature.json()["detail"] == "case_stopped"
            assert len(payments.authorizations) == 0

            # Answering REGISTERED_OWNER unlocks the pre-hold paid offer.
            answered = await api.post(
                f"/cases/{case_id}/answers",
                headers=ALICE,
                json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
            )
            assert answered.status_code == 200, answered.text
            answer_view = answered.json()
            if payment_answer is not None:
                assert answer_view["state"] == CaseState.NEEDS_CUSTOMER.value
                assert answer_view["question"]["question_id"] == question
                answer_value = {"paid": True, "unpaid": False, "unknown": None}[payment_answer]
                filing_answer = await api.post(
                    f"/cases/{case_id}/answers",
                    headers=ALICE,
                    json={"question_id": question, "answer": answer_value},
                )
                assert filing_answer.status_code == 200, filing_answer.text
                answer_view = filing_answer.json()
                if payment_answer != "unpaid":
                    assert answer_view["state"] == CaseState.STOPPED_NO_CHARGE.value
                    assert answer_view["payment_state"] is None
                    assert answer_view["stop"]["no_charge"]
                    assert answer_view["stop"]["work_preserved"]
                    if payment_answer == "unknown":
                        assert answer_view["stop"]["message"] == (
                            next_step + " Your work is saved. No card hold was placed."
                        )
                    quoted = payment_bar if payment_answer == "paid" else None
                    assert answer_view["stop"]["official_quote"] == quoted
                    assert answer_view["stop"]["official_url"].startswith(
                        "https://www.saugus-ma.gov/"
                    )
                    svc._store.close()
                    svc = CustomerCheckout(
                        replace(svc._deps, store=SqliteTransactionStore(live_db))
                    )
                    api = await sessions.enter_async_context(
                        AsyncClient(
                            transport=ASGITransport(app=create_app(svc)),
                            base_url="http://saugus.test",
                        )
                    )
                    stop = await api.get(f"/cases/{case_id}/pre-hold", headers=ALICE)
                    assert stop.status_code == 200
                    assert stop.json() == answer_view["stop"]
                    for _ in range(2):
                        choose = await api.put(
                            f"/cases/{case_id}/tier", headers=ALICE, json={"tier": "CERTIFIED"}
                        )
                        assert choose.status_code == 409
                        denied = await api.post(
                            f"/cases/{case_id}/authorization",
                            headers=ALICE,
                            json={"terms_accepted": True, "payment_method_id": "pm_fictional"},
                        )
                        assert denied.status_code == 409
                        assert svc.dispatch(case_id) == 0
                    blocked = svc._store.get_intake(case_id)
                    assert blocked is not None
                    assert blocked.case_token is None
                    if payment_answer == "unknown" and payment_action == PaymentAction.FINE_PAYMENT:
                        clock[0] += timedelta(hours=24)
                        stale = await api.get(f"/cases/{case_id}/pre-hold", headers=ALICE)
                        assert stale.status_code == 200
                        assert stale.json()["kind"] == "stop"
                        assert stale.json()["no_charge"]
                        assert next_step not in stale.json()["message"]
                    assert not payments.calls
                    assert not lob.calls
                    return {
                        "customer_state": answer_view["state"],
                        "stop_reason": stop.json()["reason_key"],
                        "stop_message": stop.json()["message"],
                        "source_quote_present": quoted is not None,
                        "authorizations": 0,
                        "captures": 0,
                        "letter_creates": 0,
                    }
            assert answer_view["question"]["question_id"] == "PRIOR_APPEAL_SUBMITTED"
            answer_view = (
                await api.post(
                    f"/cases/{case_id}/answers",
                    headers=ALICE,
                    json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": False},
                )
            ).json()
            assert answer_view["state"] == CaseState.INTAKE.value
            assert answer_view["payment_state"] is None
            assert answer_view.get("authorization_pending") is not True

            offer = (await api.get(f"/cases/{case_id}/pre-hold", headers=ALICE)).json()
            assert offer["kind"] == "offer", offer
            assert offer["issuer"]["issuer_name"] == "Town of Saugus"
            assert offer["issuer"]["deciding_body"] == (
                "Parking Officer" if issuer_from_form else "Parking Hearings Officer"
            )
            assert any(tier["tier"] == "CERTIFIED" for tier in offer["tiers"])

            if "reload_offer" in options:
                assert (await api.get(f"/cases/{case_id}/pre-hold", headers=ALICE)).json() == offer
            chosen = await api.put(
                f"/cases/{case_id}/tier", headers=ALICE, json={"tier": "CERTIFIED"}
            )
            assert chosen.status_code == 200, chosen.text
            authorized = await api.post(
                f"/cases/{case_id}/authorization",
                headers=ALICE,
                json={"terms_accepted": True, "payment_method_id": "pm_saugus_ok"},
            )
            assert authorized.status_code == 200, authorized.text
            assert len(payments.authorizations) == 1

            if "retry_authorization" in options:
                retry = await api.post(
                    f"/cases/{case_id}/authorization",
                    headers=ALICE,
                    json={"terms_accepted": True, "payment_method_id": "pm_saugus_ok"},
                )
                assert retry.json() == authorized.json()

            # Post-hold research reuses the saved answer and transitions straight to DRAFTING.
            step_res = await api.post(
                f"/internal/cases/{case_id}/step",
                headers=WORKER,
                json={"step_id": "research"},
            )
            assert step_res.status_code == 200, step_res.text
            assert step_res.json()["state"] == CaseState.DRAFTING.value

            step_draft = await api.post(
                f"/internal/cases/{case_id}/step",
                headers=WORKER,
                json={"step_id": "draft"},
            )
            assert step_draft.status_code == 200, step_draft.text
            assert step_draft.json()["state"] == CaseState.AWAITING_ADOPTION.value

            draft = (await api.get(f"/cases/{case_id}/draft", headers=ALICE)).json()
            adopted = await api.post(
                f"/cases/{case_id}/adoption",
                headers=ALICE,
                json={"text": draft["text"], "text_sha256": draft["text_sha256"]},
            )
            assert adopted.status_code == 200, adopted.text

            preview = (
                await api.post(
                    f"/cases/{case_id}/packet-preview",
                    headers=ALICE,
                    json={"adopted_sha256": draft["text_sha256"]},
                )
            ).json()
            pdf_bytes = base64.b64decode(preview["pdf_base64"])
            assert hashlib.sha256(pdf_bytes).hexdigest() == preview["packet_sha256"]

            if "reinspect_packet" in options:
                repeated = await api.post(
                    f"/cases/{case_id}/packet-preview",
                    headers=ALICE,
                    json={"adopted_sha256": draft["text_sha256"]},
                )
                for key in ("pdf_base64", "packet_sha256", "envelope_sha256"):
                    assert repeated.json()[key] == preview[key]
            approved = await api.post(
                f"/cases/{case_id}/approval",
                headers=ALICE,
                json={
                    "adopted_sha256": draft["text_sha256"],
                    "packet_sha256": preview["packet_sha256"],
                    "envelope_sha256": preview["envelope_sha256"],
                    "affirmations": [],
                },
            )
            assert approved.status_code == 200, approved.text

            if "lost_acceptance" in options:
                # Lose the create response after the provider has durably accepted the letter.
                create = lob.create_letter

                def interrupted(request: LetterRequest, key: str) -> LobResponse:
                    accepted = create(request, key)
                    assert accepted.letter_id == "ltr_saugus_01"
                    raise SystemExit("worker interrupted after Lob accepted")

                with monkeypatch.context() as fault:
                    fault.setattr(lob, "create_letter", interrupted)
                    with pytest.raises(SystemExit, match="worker interrupted"):
                        svc.dispatch(case_id)
                record = svc._store.get_intake(case_id)
                assert record is not None
                assert record.case_token is not None
                cursor = svc._store.submission_cursor(record.case_token, 1)
                assert cursor is not None
                assert isinstance(cursor.outcome, Uncertain)
                assert payments.captures == 0
                assert len(lob.letters) == 1
                svc._store.close()

                # Recovery past the verified create window must look up the original,
                # even though no provider letter ID was committed before the restart.
                clock[0] += VERIFIED_IDEMPOTENCY_WINDOW
                svc = CustomerCheckout(replace(svc._deps, store=SqliteTransactionStore(live_db)))
                api = await sessions.enter_async_context(
                    AsyncClient(
                        transport=ASGITransport(app=create_app(svc)), base_url="http://saugus.test"
                    )
                )

            final_status = (
                await api.post(
                    f"/internal/cases/{case_id}/step",
                    headers=WORKER,
                    json={"step_id": "dispatch"},
                )
            ).json()
            if final_status["payment_state"] == PaymentState.CAPTURE_PENDING.value:
                final_status = (
                    await api.post(
                        f"/internal/cases/{case_id}/step",
                        headers=WORKER,
                        json={"step_id": "dispatch"},
                    )
                ).json()
            assert "first appeal" in final_status["research"]["duplicate_filing_notice"]
            assert final_status["state"] == CaseState.IN_TRANSIT.value
            assert final_status["payment_state"] == PaymentState.CAPTURED.value
            assert len(payments.authorizations) == 1
            assert payments.captures == 1
            assert len(lob.calls) == 1
            assert len(lob.letters) == 1
            assert lob.calls[0][1].pdf == pdf_bytes
            if "lost_acceptance" in options:
                assert lob.lookups == [lob.calls[0][1].submission_token]
                assert lob.letters[lob.lookups[0]] == "ltr_saugus_01"
            recipient = lob.calls[0][1].recipient
            assert recipient.recipient == "Town of Saugus"
            assert recipient.attention == "Parking Hearings Officer"
            assert recipient.line1 == "298 Central Street"
            assert recipient.line2 == "Suite 5"
            assert recipient.city == "Saugus"
            assert recipient.state == "MA"
            assert recipient.zip_code == "01906"

        # Backup + reopen parity check: zero duplicate captures or letters on replay.
        backup_db = tmp_path / "backup.sqlite"
        with (
            sqlite3.connect(live_db) as src_conn,
            sqlite3.connect(backup_db) as dst_conn,
        ):
            src_conn.backup(dst_conn)
            assert dst_conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        with SqliteTransactionStore(backup_db) as restored:
            intake_rec = restored.get_intake(case_id)
            assert intake_rec is not None
            assert intake_rec.case_token is not None
            restored_case = restored.get_case(intake_rec.case_token)
            assert restored_case is not None
            assert restored_case.letter_state is CaseState.IN_TRANSIT
            assert restored_case.payment_state is PaymentState.CAPTURED
            approved_manifest = restored.get_approval_manifest(intake_rec.case_token, 1)
            assert approved_manifest is not None
            assert approved_manifest.packet_pdf_sha256 == preview["packet_sha256"]
            assert approved_manifest.envelope_sha256 == preview["envelope_sha256"]
        return {
            "customer_state": final_status["state"],
            "payment_state": final_status["payment_state"],
            "restored_letter_state": restored_case.letter_state.value,
            "authorizations": len(payments.authorizations),
            "captures": payments.captures,
            "letter_creates": len(lob.calls),
            "letters": len(lob.letters),
            "original_lookups": len(lob.lookups),
            "office": recipient.recipient,
            "attention": recipient.attention,
            "envelope_verified": approved.status_code == 200,
        }
    finally:
        svc._store.close()


@pytest.mark.parametrize("printed_case", [False, True], ids=["faq", "printed-stage-form"])
async def test_saugus_non_owner_and_hp_violation_stop_without_charge_and_allow_restart(
    tmp_path: Path, printed_case: bool
) -> None:
    svc, payments, lob = _build_saugus_checkout(
        tmp_path, directory_only=printed_case, issuer_from_form=printed_case
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://saugus-neg.test"
        ) as api:
            ws1 = (
                await api.post("/workspaces", headers=ALICE, json={"notes": "Keep my story"})
            ).json()["workspace_id"]
            photo = (
                await api.post(
                    f"/workspaces/{ws1}/photos",
                    headers=ALICE,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            await api.put(
                f"/workspaces/{ws1}/intake-form",
                headers=ALICE,
                json={
                    "expected_revision": 1,
                    "form": {"ticket_photo_ref": photo, "step": 2},
                },
            )
            sub1 = (
                await api.post(
                    f"/workspaces/{ws1}/intake",
                    headers=ALICE,
                    json=_saugus_intake(
                        photo,
                        citation_number="SAU-NONOWNER-1",
                        stage="Initial appeal" if printed_case else "first-level review",
                    ),
                )
            ).json()
            case1 = sub1["case_id"]
            assert sub1["state"] == CaseState.NEEDS_CUSTOMER.value

            # Non-owner triggers Saugus's owner permission-letter requirement -> stops pre-hold.
            ans = await api.post(
                f"/cases/{case1}/answers",
                headers=ALICE,
                json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "DRIVER_NOT_OWNER"},
            )
            assert ans.status_code == 200, ans.text
            stopped = ans.json()
            assert stopped["state"] == CaseState.STOPPED_NO_CHARGE.value
            assert stopped["stop"]["family"] == StopFamily.PROCESS_INCOMPATIBLE.value
            assert stopped["stop"]["hard_stop"] == HardStop.S3.value
            assert "VEHICLE OWNER GIVING YOU PERMISSION" in stopped["stop"]["official_quote"]
            assert stopped["stop"]["official_url"] == SAUGUS_URL
            assert not payments.authorizations
            assert not lob.calls

            # Assisted restart ("Update my details" / POST /workspaces) unlocks and carries photo.
            restarted = await api.post("/workspaces", headers=ALICE, json={"notes": ""})
            assert restarted.status_code == 201, restarted.text
            ws2 = restarted.json()
            assert ws2["workspace_id"] != ws1
            assert ws2["notes"] == "Keep my story"
            assert ws2["intake_form"]["ticket_photo_ref"] == photo

            # On the restarted workspace, an HP/handicap violation cannot skip the HP placard copy.
            sub_hp = (
                await api.post(
                    f"/workspaces/{ws2['workspace_id']}/intake",
                    headers=ALICE,
                    json=_saugus_intake(
                        photo,
                        citation_number="SAU-HP-2",
                        violation_code="HP PARKING",
                        violation_description="Handicap accessible space without placard",
                    ),
                )
            ).json()
            assert sub_hp["state"] == CaseState.STOPPED_NO_CHARGE.value
            pre_hp = (await api.get(f"/cases/{sub_hp['case_id']}/pre-hold", headers=ALICE)).json()
            assert pre_hp["kind"] == "stop"
            assert pre_hp["family"] == StopFamily.PROCESS_INCOMPATIBLE.value
            assert pre_hp["hard_stop"] == HardStop.S3.value
            assert "HP placard" in pre_hp["official_quote"]
            assert not payments.authorizations
    finally:
        svc._store.close()


@pytest.mark.parametrize("scenario", ["baseline", "fault-replay", "hosted-address-layouts"])
async def test_saugus_filing_pair_with_closed_sandbox_admission(
    tmp_path: Path,
    scenario: str,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    svc, payments, lob = _build_saugus_checkout(
        tmp_path, paid_cohort_cap=0, directory_only=True, issuer_from_form=True
    )
    if scenario == "hosted-address-layouts":
        combined, _, faq = _saugus_address_layouts()
        reply, _ = _saugus_model_reply(faq.text)
        claims = cast(list[dict[str, JsonValue]], reply["findings"])
        split_claim = next(c for c in claims if c["key"] == "MAILING_ADDRESS")
        claims.insert(0, {**split_claim, "value": combined.value})
        research = svc._deps.research
        assert research is not None
        svc._deps = replace(
            svc._deps, research=replace(research, extractor=LlmExtractor(FakeLlmClient(reply)))
        )
    provider_faults = scenario == "fault-replay"
    case_ids: dict[str, str] = {}
    calls = []
    if provider_faults:
        prehold = svc._deps.prehold
        research = svc._deps.research
        assert prehold is not None
        assert research is not None
        _, faq_text, _ = _saugus_sources()
        baseline, _ = _saugus_model_reply(faq_text)
        deadline_keys = {
            FactKey.DEADLINE_DAYS,
            FactKey.DEADLINE_CLOCK_START,
            FactKey.DEADLINE_RULE,
            FactKey.DEADLINE_ABSOLUTE,
        }
        link_client = FakeLlmClient(None)

        def link_failure(*_args: object, **_kwargs: object) -> None:
            raise LlmProviderError(
                "private provider detail", retryable=True, kind=LlmFailureKind.CONNECTION_ERROR
            )

        def scoped_research(case_id: str) -> ResearchDeps:
            client = FakeLlmClient(None)
            call_count = 0

            def complete_json(
                _system: str,
                user: str,
                _schema: Mapping[str, JsonValue],
                *,
                max_cost_cents: int | None = None,
            ) -> tuple[JsonValue, Usage]:
                nonlocal call_count
                call_count += 1
                calls.append((case_id, call_count))
                reply = deepcopy(baseline)
                items = reply["findings"]
                assert isinstance(items, list)
                for item in items:
                    assert isinstance(item, dict)
                    if item["key"] not in deadline_keys:
                        continue
                    if call_count == 1:
                        item["scope_quote"] = "Unverified first-level deadline context."
                    else:
                        block = user.split("Deadline references copied from the pages above:\n", 1)[
                            1
                        ]
                        reference = next(
                            json.loads(line)
                            for line in block.splitlines()
                            if json.loads(line)["verbatim_quote"] == item["verbatim_quote"]
                        )
                        assert reference["source_sha256"] == SAUGUS_FAQ_SHA
                        assert reference["source_stage"] == "first-level review"
                        if item["key"] == FactKey.DEADLINE_ABSOLUTE:
                            assert reference["explicit_day_period"] is True
                        item["scope_quote"] = reference["scope_quote"]
                return reply, Usage()

            monkeypatch.setattr(client, "complete_json", complete_json)
            return replace(research, extractor=LlmExtractor(client))

        monkeypatch.setattr(link_client, "complete_json", link_failure)
        svc._deps = replace(
            svc._deps,
            prehold=replace(prehold, link_assessor=LlmLinkAssessor(link_client)),
            research_for_subject=scoped_research,
        )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://saugus-closed.test"
        ) as api:
            for bearer, answer, expected in (
                (ALICE, "REGISTERED_OWNER", "paid_cohort_full"),
                ({"Authorization": "Bearer fake-bob"}, "DRIVER_NOT_OWNER", None),
            ):
                ws = (await api.post("/workspaces", headers=bearer, json={"notes": ""})).json()[
                    "workspace_id"
                ]
                upload = await api.post(
                    f"/workspaces/{ws}/photos",
                    headers=bearer,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
                assert upload.status_code == 201, upload.text
                submitted = await api.post(
                    f"/workspaces/{ws}/intake",
                    headers=bearer,
                    json=_saugus_intake(
                        upload.json()["photo_ref"],
                        citation_number=f"SAU-{answer}",
                        stage="Initial appeal",
                    ),
                )
                assert submitted.status_code == 200, submitted.text
                assert submitted.json()["state"] == CaseState.NEEDS_CUSTOMER.value
                case = submitted.json()["case_id"]
                case_ids[answer] = case
                answered = await api.post(
                    f"/cases/{case}/answers",
                    headers=bearer,
                    json={"question_id": "VEHICLE_RELATIONSHIP", "answer": answer},
                )
                assert answered.status_code == 200, answered.text
                status = answered.json()
                if answer == "REGISTERED_OWNER":
                    assert status["question"]["question_id"] == "PRIOR_APPEAL_SUBMITTED"
                    status = (
                        await api.post(
                            f"/cases/{case}/answers",
                            headers=bearer,
                            json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": False},
                        )
                    ).json()
                assert status["state"] == CaseState.STOPPED_NO_CHARGE.value
                assert status["payment_state"] is None
                assert status.get("authorization_pending") is None
                if expected:
                    assert status["stop"]["reason_key"] == expected
                else:
                    assert status["stop"]["hard_stop"] == HardStop.S3.value
                    assert "VEHICLE OWNER GIVING YOU PERMISSION" in status["stop"]["official_quote"]
                authorization = await api.post(
                    f"/cases/{case}/authorization",
                    headers=bearer,
                    json={"payment_method_id": "pm_closed_sandbox", "terms_accepted": True},
                )
                assert authorization.status_code == 409, authorization.text
                assert svc._store.get_research(case) is not None
                assert svc._store.pending_authorization_attempt(case) is None
                if provider_faults:
                    assert [index for subject, index in calls if subject == case] == [1, 2]
                    digest = hashlib.sha256(case.encode()).hexdigest()
                    assert (
                        f"issuer_provider_failure case_sha256={digest} operation=link_assessment "
                        "connection_error; http=None; retryable=True"
                    ) in caplog.messages
        assert "private provider detail" not in caplog.text
        assert not payments.authorizations
        assert not lob.calls

        owner_case = case_ids["REGISTERED_OWNER"]
        non_owner_case = case_ids["DRIVER_NOT_OWNER"]
        saved_refusal = svc._store.get_research(non_owner_case)
        assert saved_refusal is not None
        svc._store.close()
        svc, payments, lob = _build_saugus_checkout(
            tmp_path, paid_cohort_cap=1, directory_only=True, issuer_from_form=True
        )
        svc._deps = replace(svc._deps, paid_intake_id=owner_case)
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://saugus-bound.test"
        ) as api:
            owner = await api.get(f"/cases/{owner_case}/pre-hold", headers=ALICE)
            assert owner.status_code == 200, owner.text
            assert owner.json()["kind"] == "offer"

            bob = {"Authorization": "Bearer fake-bob"}
            reopened = await api.get(f"/cases/{non_owner_case}/status", headers=bob)
            assert reopened.status_code == 200, reopened.text
            assert reopened.json()["state"] == CaseState.STOPPED_NO_CHARGE.value
            stop = reopened.json()["stop"]
            assert stop["hard_stop"] == HardStop.S3.value
            assert "VEHICLE OWNER GIVING YOU PERMISSION" in stop["official_quote"]
            authorization = await api.post(
                f"/cases/{non_owner_case}/authorization",
                headers=bob,
                json={"payment_method_id": "pm_wrong_intake", "terms_accepted": True},
            )
            assert authorization.status_code == 409, authorization.text
            assert svc._store.get_research(non_owner_case) == saved_refusal
            assert svc._store.pending_authorization_attempt(non_owner_case) is None
            svc._deps = replace(svc._deps, clock=lambda: NOW + timedelta(hours=24))
            stale = await api.get(f"/cases/{non_owner_case}/pre-hold", headers=bob)
            assert stale.status_code == 200, stale.text
            assert stale.json()["reason_key"] == "paid_cohort_full"
            assert svc._store.get_research(non_owner_case) == saved_refusal
        assert not payments.authorizations
        assert not lob.calls
    finally:
        svc._store.close()


async def test_prehold_payment_question_refusal_precedence_restart_and_recovery(
    tmp_path: Path,
) -> None:
    # 1. West Covina stops pre-hold with official_url AND unlocks assisted restart (2.3).
    wc_svc, wc_pay, wc_lob = _build_saugus_checkout(tmp_path / "wc", city="West Covina")
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(wc_svc)), base_url="http://wc.test"
        ) as api:
            ws = (await api.post("/workspaces", headers=ALICE, json={"notes": "WC note"})).json()[
                "workspace_id"
            ]
            photo = (
                await api.post(
                    f"/workspaces/{ws}/photos",
                    headers=ALICE,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            sub = (
                await api.post(
                    f"/workspaces/{ws}/intake",
                    headers=ALICE,
                    json=_saugus_intake(photo, city="West Covina"),
                )
            ).json()
            wc_case = sub["case_id"]
            assert sub["state"] == CaseState.STOPPED_NO_CHARGE.value
            stop_view = (await api.get(f"/cases/{wc_case}/pre-hold", headers=ALICE)).json()
            assert stop_view["kind"] == "stop"
            assert stop_view["reason_key"] == "filing_evidence_unverified"
            assert stop_view["official_url"] == WEST_COVINA_URL

            # Repeated tier/authorization retries create zero payment or mail calls (2.1).
            for _ in range(2):
                choose_refused = await api.put(
                    f"/cases/{wc_case}/tier", headers=ALICE, json={"tier": "CERTIFIED"}
                )
                assert choose_refused.status_code == 409
                assert choose_refused.json()["detail"] == "pre_hold_stopped"
                auth_refused = await api.post(
                    f"/cases/{wc_case}/authorization",
                    headers=ALICE,
                    json={"terms_accepted": True, "payment_method_id": "pm_wc_blocked"},
                )
                assert auth_refused.status_code == 409
                assert auth_refused.json()["detail"] == "case_stopped"
            assert not wc_pay.authorizations
            assert not wc_lob.calls

            # Assisted restart works after filing_evidence_unverified stop.
            restarted = await api.post("/workspaces", headers=ALICE, json={"notes": ""})
            assert restarted.status_code == 201, restarted.text
            assert restarted.json()["workspace_id"] != ws
            assert restarted.json()["notes"] == "WC note"
    finally:
        wc_svc._store.close()

    # 2. Pre-hold PAID_FINE question (2.4), refusal precedence (2.1), and recovery (2.2).
    clock_box = [NOW]
    rule_quote = "Paying the fine waives your right to request an initial review."
    svc, payments, _lob = _build_saugus_checkout(
        tmp_path / "payq",
        clock_ref=clock_box,
        paid_cohort_cap=1,
        payment_rule_quote=rule_quote,
    )
    try:
        async with AsyncClient(
            transport=ASGITransport(app=create_app(svc)), base_url="http://payq.test"
        ) as api:
            # First customer answers REGISTERED_OWNER + PAID_FINE=True -> stops pre-hold.
            ws_stop = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
                "workspace_id"
            ]
            photo = (
                await api.post(
                    f"/workspaces/{ws_stop}/photos",
                    headers=ALICE,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            case_stop = (
                await api.post(
                    f"/workspaces/{ws_stop}/intake",
                    headers=ALICE,
                    json=_saugus_intake(photo, citation_number="SAU-PAID-STOP"),
                )
            ).json()["case_id"]
            ans1 = (
                await api.post(
                    f"/cases/{case_stop}/answers",
                    headers=ALICE,
                    json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
                )
            ).json()
            assert ans1["state"] == CaseState.NEEDS_CUSTOMER.value
            assert ans1["question"]["question_id"] == "PAID_FINE"

            ans2 = (
                await api.post(
                    f"/cases/{case_stop}/answers",
                    headers=ALICE,
                    json={"question_id": "PAID_FINE", "answer": True},
                )
            ).json()
            assert ans2["state"] == CaseState.STOPPED_NO_CHARGE.value
            assert ans2["stop"]["family"] == StopFamily.PROCESS_INCOMPATIBLE.value
            assert not payments.authorizations

            # Restarted workspace answers REGISTERED_OWNER + PAID_FINE=False -> Offer unlocked!
            ws_live = (await api.post("/workspaces", headers=ALICE, json={"notes": ""})).json()[
                "workspace_id"
            ]
            assert ws_live != ws_stop
            case_live = (
                await api.post(
                    f"/workspaces/{ws_live}/intake",
                    headers=ALICE,
                    json=_saugus_intake(photo, citation_number="SAU-PAID-OK"),
                )
            ).json()["case_id"]
            await api.post(
                f"/cases/{case_live}/answers",
                headers=ALICE,
                json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
            )
            ready = (
                await api.post(
                    f"/cases/{case_live}/answers",
                    headers=ALICE,
                    json={"question_id": "PAID_FINE", "answer": False},
                )
            ).json()
            assert ready["question"]["question_id"] == "PRIOR_APPEAL_SUBMITTED"
            ready = (
                await api.post(
                    f"/cases/{case_live}/answers",
                    headers=ALICE,
                    json={"question_id": "PRIOR_APPEAL_SUBMITTED", "answer": False},
                )
            ).json()
            assert ready["state"] == CaseState.INTAKE.value
            assert (await api.get(f"/cases/{case_live}/pre-hold", headers=ALICE)).json()[
                "kind"
            ] == ("offer")
            await api.put(f"/cases/{case_live}/tier", headers=ALICE, json={"tier": "CERTIFIED"})

            # Simulate an interrupted/uncertain first card authorization call, then advance time
            # past the filing deadline and verify /authorization/recovery still resolves the
            # original attempt idempotently without creating a second hold (2.2).
            real_authorize = payments.authorize
            seen_keys: list[str] = []

            def flaky_authorize(
                amount_cents: int,
                payment_method_id: str,
                key: str,
                metadata: Mapping[str, str],
            ) -> PaymentOutcome:
                seen_keys.append(key)
                res = real_authorize(amount_cents, payment_method_id, key, metadata)
                if len(seen_keys) == 1:
                    return PaymentOutcome("uncertain", res.authorization_ref, amount_cents)
                return res

            payments.authorize = flaky_authorize  # type: ignore[method-assign]
            uncertain = await api.post(
                f"/cases/{case_live}/authorization",
                headers=ALICE,
                json={"terms_accepted": True, "payment_method_id": "pm_recover_1"},
            )
            assert uncertain.status_code == 409
            assert uncertain.json()["detail"] == "authorization_outcome_unresolved"
            assert len(seen_keys) == 1

            # Advance clock 25 days so a new intake would fail deadline_feasible, yet the
            # pending attempt recovers using its original idempotency key.
            clock_box[0] = NOW + timedelta(days=25)
            recovered = await api.post(f"/cases/{case_live}/authorization/recovery", headers=ALICE)
            assert recovered.status_code == 200, recovered.text
            assert recovered.json()["payment_state"] == PaymentState.AUTHORIZED.value
            assert len(seen_keys) == 1
            assert len(payments.authorizations) == 1

            # Second customer ("bob") hits paid_cohort_full precedence (cap == 1) AND
            # paid_cohort_full does NOT mark bob's live offer finished (2.1 & 2.3).
            clock_box[0] = NOW
            bob = {"Authorization": "Bearer fake-bob"}
            ws_bob = (await api.post("/workspaces", headers=bob, json={"notes": "Bob"})).json()[
                "workspace_id"
            ]
            photo_bob = (
                await api.post(
                    f"/workspaces/{ws_bob}/photos",
                    headers=bob,
                    json={"content_type": "image/png", "data_base64": PNG_B64},
                )
            ).json()["photo_ref"]
            case_bob = (
                await api.post(
                    f"/workspaces/{ws_bob}/intake",
                    headers=bob,
                    json=_saugus_intake(photo_bob, citation_number="SAU-COHORT-FULL"),
                )
            ).json()["case_id"]
            cohort_stop = (await api.get(f"/cases/{case_bob}/pre-hold", headers=bob)).json()
            assert cohort_stop["reason_key"] == "paid_cohort_full"
            cohort_auth = await api.post(
                f"/cases/{case_bob}/authorization",
                headers=bob,
                json={"terms_accepted": True, "payment_method_id": "pm_bob"},
            )
            assert cohort_auth.status_code == 409
            assert cohort_auth.json()["detail"] == "paid_cohort_full"
            # Re-POSTing /workspaces replays ws_bob instead of forking it.
            assert (await api.post("/workspaces", headers=bob, json={"notes": "Bob"})).json()[
                "workspace_id"
            ] == ws_bob

            # Beta entitlement takes top precedence ("beta_no_payment_required") on authorize,
            # even when the paid cohort cap is full and service_phase returns to PAID.
            campaign(svc._store)
            qual_digest = "c" * 64
            svc._store.bind_beta_jurisdiction(
                "beta-1", "MA:saugus-ma.gov", "jur-saugus", qual_digest, NOW
            )
            svc._store.qualify_beta_candidate(
                "beta-1", case_bob, qual_digest, NOW + timedelta(days=1), NOW
            )
            svc._store.select_beta_batch("beta-1", "batch-1", "approval-1", NOW)
            assert svc._store.beta_entitlement(case_bob) is not None
            beta_auth = await api.post(
                f"/cases/{case_bob}/authorization",
                headers=bob,
                json={"terms_accepted": True, "payment_method_id": "pm_bob"},
            )
            assert beta_auth.status_code == 409
            assert beta_auth.json()["detail"] == "beta_no_payment_required"
            assert len(payments.authorizations) == 1
    finally:
        svc._store.close()


def test_saugus_teardown_captures_sanitized_access_logs_and_drops_unsafe_lines(
    tmp_path: Path,
) -> None:
    prefix = "INFO:parkingbreaker.api.access:"
    issuer_failure = (
        f"issuer_provider_failure case_sha256={'a' * 64} operation=link_assessment "
        "connection_error; http=None; retryable=True"
    )
    log_input = "\n".join(
        [
            prefix
            + '{"method": "POST", "route": "/auth/appeals", "status": 503, "duration_ms": 12004.5}',
            prefix
            + '{"method": "GET", "route": "/auth/appeal", "status": 500, "duration_ms": 41.2}',
            prefix
            + '{"method": "POST", "route": "/workspaces/{workspace_id}/intake",'
            + ' "status": 200, "duration_ms": 121627.1}',
            prefix
            + '{"method": "GET", "route": "/auth/appeal?w=secret_ws",'
            + ' "status": 200, "duration_ms": 2.0}',
            prefix
            + '{"method": "GET", "route": "/auth/appeal", "status": 200,'
            + ' "duration_ms": 2.0, "extra": "token_leak"}',
            "WARNING:parkingbreaker.case_service:" + issuer_failure,
            "WARNING:parkingbreaker.case_service:" + issuer_failure + " private provider detail",
        ]
    )
    snapshot = json.loads(
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/qualification/saugus-teardown.py"),
                "3" * 40,
                str(tmp_path / "missing.sqlite"),
                "--api-never-created",
            ],
            input=log_input,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    )
    assert snapshot["database_state"] == "api_never_created"
    assert snapshot["access_logs"] == [
        {"method": "POST", "route": "/auth/appeals", "status": 503, "duration_ms": 12004.5},
        {"method": "GET", "route": "/auth/appeal", "status": 500, "duration_ms": 41.2},
        {
            "method": "POST",
            "route": "/workspaces/{workspace_id}/intake",
            "status": 200,
            "duration_ms": 121627.1,
        },
    ]
    assert "secret_ws" not in json.dumps(snapshot)
    assert "token_leak" not in json.dumps(snapshot)
    assert snapshot["warnings"] == [issuer_failure]


def test_saugus_teardown_refuses_absent_database_without_explicit_assertion(
    tmp_path: Path,
) -> None:
    """An absent database is only expected when the caller asserts it.

    Regression: this path used to reach sqlite3 as an unhandled
    OperationalError, which the interpreter excepthook turned into an apport
    crash report on every affected qualification run. It must now refuse with
    a controlled non-zero exit and no stdout, so a harness cannot mistake
    incomplete evidence for a successful read.
    """
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/qualification/saugus-teardown.py"),
            "3" * 40,
            str(tmp_path / "missing.sqlite"),
        ],
        input="",
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 3
    assert completed.stdout == ""
    assert "database not found" in completed.stderr
    assert "Traceback" not in completed.stderr
    # The assertion flag must still turn the same absent database into a
    # successful api_never_created snapshot.
    allowed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/qualification/saugus-teardown.py"),
            "3" * 40,
            str(tmp_path / "missing.sqlite"),
            "--api-never-created",
        ],
        input="",
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(allowed.stdout)["database_state"] == "api_never_created"


def test_saugus_teardown_refuses_unreadable_database_without_traceback(
    tmp_path: Path,
) -> None:
    """A corrupt database must refuse cleanly rather than raise."""
    corrupt = tmp_path / "corrupt.sqlite"
    corrupt.write_bytes(b"not a sqlite database" * 512)
    completed = subprocess.run(
        [
            sys.executable,
            str(ROOT / "tools/qualification/saugus-teardown.py"),
            "3" * 40,
            str(corrupt),
        ],
        input="",
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 3
    assert completed.stdout == ""
    assert "cannot read database" in completed.stderr
    assert "Traceback" not in completed.stderr


def test_saugus_browser_runner_records_auth_failures_and_enforces_mandatory_photo_gate(
    tmp_path: Path,
) -> None:
    import http.server
    import ssl
    import threading

    fixture_dir = tmp_path / "fixture"
    subprocess.run(
        [sys.executable, str(ROOT / "tools/qualification/saugus_ticket.py"), str(fixture_dir)],
        check=True,
        capture_output=True,
        text=True,
    )
    cert_path = tmp_path / "cert.pem"
    key_path = tmp_path / "key.pem"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-keyout",
            str(key_path),
            "-out",
            str(cert_path),
            "-days",
            "1",
            "-nodes",
            "-subj",
            "/CN=qual.saugus.test",
            "-addext",
            "subjectAltName=DNS:qual.saugus.test",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    revision = "3" * 40
    owner_cookie = "owner_secret_cookie_val"
    second_cookie = "second_secret_cookie_val"
    access_log_lines: list[str] = []
    mode_state: dict[str, object] = {
        "scenario": "owner_init",
        "owner_started": False,
        "started": False,
        "front": False,
        "back": False,
        "back_attempted": False,
        "reading_calls": 0,
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, _format: str, *_args: object) -> None:
            return

        def _is_owner(self) -> bool:
            cookie = self.headers.get("Cookie") or ""
            return f"__Host-pb_session={owner_cookie}" in cookie

        def _is_second(self) -> bool:
            cookie = self.headers.get("Cookie") or ""
            return f"__Host-pb_session={second_cookie}" in cookie

        def _record_access(self, method: str, route: str, status: int, ms: float = 4.2) -> None:
            entry = json.dumps(
                {"method": method, "route": route, "status": status, "duration_ms": ms}
            )
            access_log_lines.append(f"INFO:parkingbreaker.api.access:{entry}")

        def _json(
            self,
            code: int,
            payload: object,
            *,
            route: str | None = None,
            set_cookie: str | None = None,
        ) -> None:
            raw = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            if set_cookie is not None:
                self.send_header(
                    "Set-Cookie",
                    f"__Host-pb_session={set_cookie}; Path=/; Secure; HttpOnly; SameSite=Lax",
                )
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            if route is not None:
                self._record_access(self.command, route, code)

        def _html(self, body: str) -> None:
            raw = body.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            import time

            scenario = str(mode_state["scenario"])
            clean_path = self.path.split("?", 1)[0]
            if clean_path == "/api/health":
                self._json(
                    200,
                    {"status": "ok", "mode": "test", "build_commit": revision},
                    route="/health",
                )
                return
            if clean_path == "/api/auth/session":
                if (self._is_owner() and bool(mode_state["owner_started"])) or (
                    self._is_second() and bool(mode_state["started"])
                ):
                    self._json(200, {"authenticated": True}, route="/auth/session")
                else:
                    self._json(401, {"detail": "authentication_required"}, route="/auth/session")
                return
            if clean_path == "/api/auth/appeal":
                if self._is_owner() and bool(mode_state["owner_started"]):
                    self._json(
                        200,
                        {
                            "workspace_id": "ws_owner_open",
                            "customer_name": "Jordan Sample",
                            "intake_form": {
                                "ticket_photo_ref": "owner_front",
                                "ticket_back_photo_ref": "owner_back",
                            },
                        },
                        route="/auth/appeal",
                    )
                    return
                if not (self._is_second() and bool(mode_state["started"])):
                    self._json(401, {"detail": "authentication_required"}, route="/auth/appeal")
                    return
                if scenario == "appeal_funding_abort":
                    time.sleep(0.25)
                    return
                if scenario == "appeal_funding_503":
                    self._json(
                        503,
                        {"detail": "request_unavailable", "raw_debug": "raw_secret_body_503"},
                        route="/auth/appeal",
                    )
                    return
                if scenario == "missing_back_photo" and bool(mode_state["back_attempted"]):
                    self._json(
                        503,
                        {"detail": "request_unavailable", "raw_debug": "back_save_failed"},
                        route="/auth/appeal",
                    )
                    return
                self._json(
                    200,
                    {
                        "workspace_id": "ws_sim",
                        "customer_name": "Jordan Sample",
                        "intake_form": {
                            "ticket_photo_ref": "photo_f" if mode_state["front"] else None,
                            "ticket_back_photo_ref": "photo_b" if mode_state["back"] else None,
                        },
                    },
                    route="/auth/appeal",
                )
                return
            disabled_attr = "" if scenario == "bypass_photo_gate" else "disabled"
            funding_abort_js = "true" if scenario == "appeal_funding_abort" else "false"
            appeals_abort_js = "true" if scenario == "appeals_abort" else "false"
            self._html(
                """<!doctype html><html><body>
                <button id="startBtn" type="button">Start an appeal</button>
                <div id="sessionArea"></div>
                <div id="gateArea"></div>
                <script>
                (async () => {
                  const s = await fetch('/api/auth/session?q=secret_query_leak');
                  if (s.status === 200) {
                    const sa = document.getElementById('sessionArea');
                    sa.innerHTML = '<button type="button">Close private access</button>';
                    const ga = document.getElementById('gateArea');
                    const actrl = new AbortController();
                    if ("""
                + funding_abort_js
                + """) {
                      setTimeout(() => actrl.abort(), 50);
                    }
                    try {
                      const a = await fetch('/api/auth/appeal?q=secret_query_leak', {
                        signal: actrl.signal,
                      });
                      if (!a.ok) {
                        throw new Error('funding_error');
                      }
                    } catch {
                      ga.innerHTML =
                        '<h1>We couldn\\u2019t confirm this appeal\\u2019s funding</h1>';
                      return;
                    }
                    ga.innerHTML =
                      '<button id="snapBtn" type="button">Add ticket photo \\u2192</button>';
                    document.getElementById('snapBtn').onclick = () => {
                      ga.innerHTML = `
                        <section id="ticketVision">
                          <label>Choose front photo
                            <input type="file" aria-label="Choose front photo" id="upFront">
                          </label>
                          <label>Choose back photo
                            <input type="file" aria-label="Choose back photo" id="upBack">
                          </label>
                          <button id="visionReadBtn" type="button" """
                + disabled_attr
                + """>Read my ticket photos \\u2192</button>
                        </section>`;
                      document.getElementById('upFront').onchange = async () => {
                        await fetch('/sim/upload/front', { method: 'POST' });
                        document.getElementById('visionReadBtn').disabled = false;
                      };
                      document.getElementById('upBack').onchange = async () => {
                        await fetch('/sim/upload/back', { method: 'POST' });
                      };
                      document.getElementById('visionReadBtn').onclick = async () => {
                        await fetch('/api/workspaces/ws_sim/ticket-reading', { method: 'POST' });
                      };
                    };
                  }
                })();
                document.getElementById('startBtn').onclick = async () => {
                  const ctrl = new AbortController();
                  if ("""
                + appeals_abort_js
                + """) {
                    setTimeout(() => ctrl.abort(), 50);
                  }
                  try {
                    const opts = { method: 'POST', signal: ctrl.signal };
                    const r = await fetch('/api/auth/appeals?q=secret_query_leak', opts);
                    if (!r.ok) {
                      throw new Error('http_error');
                    }
                    window.location.replace('/');
                  } catch {
                    const p = document.createElement('span');
                    p.textContent = 'We couldn\\u2019t change appeal access. '
                      + 'Check your connection and try again.';
                    document.body.appendChild(p);
                  }
                };
                </script></body></html>"""
            )

        def do_POST(self) -> None:
            import time

            scenario = str(mode_state["scenario"])
            clean_path = self.path.split("?", 1)[0]
            if clean_path == "/api/auth/appeals":
                if scenario == "owner_init":
                    mode_state["owner_started"] = True
                    self._json(
                        201,
                        {"authenticated": True},
                        route="/auth/appeals",
                        set_cookie=owner_cookie,
                    )
                    return
                if scenario == "appeals_abort":
                    time.sleep(0.25)
                    return
                if scenario == "appeals_503":
                    self._json(
                        503,
                        {"detail": "request_unavailable", "raw_debug": "raw_secret_body_503"},
                        route="/auth/appeals",
                    )
                    return
                mode_state["started"] = True
                self._json(
                    201,
                    {"authenticated": True},
                    route="/auth/appeals",
                    set_cookie=second_cookie,
                )
                return
            if clean_path == "/sim/upload/front":
                mode_state["front"] = True
                self._json(200, {"ok": True})
                return
            if clean_path == "/sim/upload/back":
                mode_state["back_attempted"] = True
                if scenario != "missing_back_photo":
                    mode_state["back"] = True
                self._json(200, {"ok": True})
                return
            if clean_path.endswith("/ticket-reading"):
                mode_state["reading_calls"] = cast(int, mode_state["reading_calls"]) + 1
                self._json(
                    503,
                    {"detail": "ticket_reading_provider_unavailable"},
                    route="/workspaces/{workspace_id}/ticket-reading",
                )
                return
            self._json(404, {"detail": "not_found"})

    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.socket = context.wrap_socket(server.socket, server_side=True)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    owner_script = tmp_path / "hold_owner.cjs"
    owner_script.write_text(
        """const { createHash, X509Certificate } = require('node:crypto');
const fs = require('node:fs');
const readline = require('node:readline');
const { chromium } = require("""
        + json.dumps(str(ROOT / "web/node_modules/playwright"))
        + """);
(async () => {
  const [port, certFile] = process.argv.slice(2);
  const cert = new X509Certificate(fs.readFileSync(certFile));
  const pin = createHash('sha256')
    .update(cert.publicKey.export({ type: 'spki', format: 'der' }))
    .digest('base64');
  const browser = await chromium.launch({
    channel: 'chrome',
    headless: true,
    args: [
      '--no-proxy-server',
      `--host-resolver-rules=MAP qual.saugus.test 127.0.0.1:${port}`,
      `--ignore-certificate-errors-spki-list=${pin}`,
    ],
  });
  try {
    const page = await browser.newPage({ serviceWorkers: 'block' });
    await page.goto('https://qual.saugus.test');
    await page.getByRole('button', { name: 'Start an appeal', exact: true }).click();
    await page.getByRole('button', { name: 'Close private access', exact: true }).waitFor();
    await page.getByRole('button', { name: 'Add ticket photo \\u2192' }).waitFor();
    console.log('OWNER_OPEN_AT_HANDOFF');
    const rl = readline.createInterface({ input: process.stdin });
    for await (const line of rl) {
      if (line.trim() === 'CHECK_AND_CLOSE') {
        const ws = await page.evaluate(async () => {
          const r = await fetch('/api/auth/appeal');
          return (await r.json()).workspace_id;
        });
        console.log('OWNER_WS:' + ws);
        rl.close();
        break;
      }
    }
  } finally {
    await browser.close();
  }
})();
"""
    )
    owner_proc = subprocess.Popen(
        ["node", str(owner_script), str(port), str(cert_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert owner_proc.stdout is not None
        assert owner_proc.stdin is not None
        ready_line = owner_proc.stdout.readline().strip()
        assert ready_line == "OWNER_OPEN_AT_HANDOFF"
        assert owner_proc.poll() is None

        def as_obj(val: JsonValue) -> dict[str, JsonValue]:
            assert isinstance(val, dict)
            return val

        def as_list(val: JsonValue) -> list[dict[str, JsonValue]]:
            assert isinstance(val, list)
            return [as_obj(item) for item in val]

        def assert_no_leaks(blob: str) -> None:
            for forbidden in (
                owner_cookie,
                second_cookie,
                "secret_query_leak",
                "Jordan Sample",
                "raw_secret_body_503",
                "back_save_failed",
                "__Host-pb_session",
            ):
                assert forbidden not in blob

        def run_case(name: str) -> tuple[int, dict[str, JsonValue]]:
            assert owner_proc.poll() is None
            mode_state.update(
                {
                    "scenario": name,
                    "started": False,
                    "front": False,
                    "back": False,
                    "back_attempted": False,
                }
            )
            out = tmp_path / f"{name}.json"
            proc = subprocess.run(
                [
                    "node",
                    str(ROOT / "tools/qualification/saugus-browser.cjs"),
                    "https://qual.saugus.test",
                    revision,
                    str(fixture_dir),
                    str(out),
                    str(port),
                    str(cert_path),
                ],
                capture_output=True,
                text=True,
            )
            raw_text = out.read_text()
            assert_no_leaks(raw_text)
            parsed = cast(JsonValue, json.loads(raw_text))
            return proc.returncode, as_obj(parsed)

        code_abort, receipt_abort = run_case("appeals_abort")
        assert code_abort != 0
        inc_abort = as_list(receipt_abort["events"])[-1]
        assert inc_abort["event"] == "incomplete"
        assert inc_abort["ticket_uploaded"] is False
        resp_abort = as_obj(inc_abort["response"])
        assert resp_abort["endpoint"] == "/api/auth/appeals"
        assert resp_abort["http"] is None
        assert resp_abort["failure"] == "aborted"
        assert isinstance(resp_abort["duration_ms"], int)
        assert as_obj(inc_abort["ui_banners"])["access_error_banner_visible"] is True
        assert any(
            e["endpoint"] == "/api/auth/appeals"
            and e.get("failure") == "aborted"
            and isinstance(e.get("duration_ms"), int)
            for e in as_list(inc_abort["auth_trace"])
        )

        code_a, receipt_a = run_case("appeals_503")
        assert code_a != 0
        inc_a = as_list(receipt_a["events"])[-1]
        assert inc_a["event"] == "incomplete"
        assert inc_a["ticket_uploaded"] is False
        resp_a = as_obj(inc_a["response"])
        assert resp_a["endpoint"] == "/api/auth/appeals"
        assert resp_a["http"] == 503
        assert resp_a["code"] == "request_unavailable"
        assert isinstance(resp_a["response_sha256"], str)
        assert len(resp_a["response_sha256"]) == 64
        assert isinstance(resp_a["duration_ms"], int)
        assert as_obj(inc_a["ui_banners"])["access_error_banner_visible"] is True
        assert any(
            e["endpoint"] == "/api/auth/appeals"
            and e["http"] == 503
            and isinstance(e.get("duration_ms"), int)
            for e in as_list(inc_a["auth_trace"])
        )

        code_fa, receipt_fa = run_case("appeal_funding_abort")
        assert code_fa != 0
        inc_fa = as_list(receipt_fa["events"])[-1]
        assert inc_fa["event"] == "incomplete"
        assert inc_fa["ticket_uploaded"] is False
        assert as_obj(inc_fa["ui_banners"])["funding_unconfirmed_visible"] is True
        assert any(
            e["endpoint"] == "/api/auth/appeal"
            and e.get("failure") == "aborted"
            and isinstance(e.get("duration_ms"), int)
            for e in as_list(inc_fa["auth_trace"])
        )

        code_b, receipt_b = run_case("appeal_funding_503")
        assert code_b != 0
        inc_b = as_list(receipt_b["events"])[-1]
        assert inc_b["event"] == "incomplete"
        assert inc_b["ticket_uploaded"] is False
        assert as_obj(inc_b["ui_banners"])["funding_unconfirmed_visible"] is True
        assert any(
            e["endpoint"] == "/api/auth/appeal"
            and e["http"] == 503
            and e["code"] == "request_unavailable"
            and isinstance(e.get("duration_ms"), int)
            for e in as_list(inc_b["auth_trace"])
        )

        code_c, receipt_c = run_case("bypass_photo_gate")
        assert code_c != 0
        inc_c = as_list(receipt_c["events"])[-1]
        assert inc_c["event"] == "incomplete"
        assert inc_c["ticket_uploaded"] is False
        assert not any(e["event"] == "both-uploads-saved" for e in as_list(receipt_c["events"]))

        code_mb, receipt_mb = run_case("missing_back_photo")
        assert code_mb != 0
        inc_mb = as_list(receipt_mb["events"])[-1]
        assert inc_mb["event"] == "incomplete"
        assert inc_mb["ticket_uploaded"] is False
        assert not any(e["event"] == "both-uploads-saved" for e in as_list(receipt_mb["events"]))
        assert cast(int, mode_state["reading_calls"]) == 0

        code_d, receipt_d = run_case("enforced_photo_gate")
        assert code_d != 0
        uploads_event = next(
            e for e in as_list(receipt_d["events"]) if e["event"] == "both-uploads-saved"
        )
        assert uploads_event["mandatory_photo_gate_verified"] is True
        inc_d = as_list(receipt_d["events"])[-1]
        assert inc_d["ticket_uploaded"] is True
        assert as_obj(inc_d["response"])["code"] == "ticket_reading_provider_unavailable"
        assert cast(int, mode_state["reading_calls"]) == 1
        for ok_ev in as_list(inc_d["auth_trace"]):
            http_val = ok_ev.get("http")
            if isinstance(http_val, int) and http_val < 400:
                assert ok_ev["code"] is None
                assert ok_ev["response_sha256"] is None

        owner_proc.stdin.write("CHECK_AND_CLOSE\n")
        owner_proc.stdin.flush()
        owner_proc.stdin.close()
        owner_check = owner_proc.stdout.readline().strip()
        assert owner_check == "OWNER_WS:ws_owner_open"
        assert owner_proc.wait(timeout=15) == 0

        teardown_raw = subprocess.run(
            [
                sys.executable,
                str(ROOT / "tools/qualification/saugus-teardown.py"),
                revision,
                str(tmp_path / "missing.sqlite"),
                "--api-never-created",
            ],
            input="\n".join(access_log_lines),
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        assert_no_leaks(teardown_raw)
        teardown_obj = as_obj(cast(JsonValue, json.loads(teardown_raw)))
        backend_logs = as_list(teardown_obj["access_logs"])
        assert any(
            row["method"] == "POST" and row["route"] == "/auth/appeals" and row["status"] == 503
            for row in backend_logs
        )
        assert any(
            row["method"] == "GET" and row["route"] == "/auth/appeal" and row["status"] == 503
            for row in backend_logs
        )
    finally:
        if owner_proc.poll() is None:
            owner_proc.kill()
            owner_proc.wait()
        server.shutdown()
        server.server_close()
