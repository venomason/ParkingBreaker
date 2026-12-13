"""Provider modes: offline fake mode runs a whole transaction; keys are checked, never shown."""

from __future__ import annotations

import base64
import io
from collections.abc import AsyncIterator, Mapping
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx2 import ASGITransport, AsyncClient
from PIL import Image, ImageDraw

from parkingbreaker import llm_config
from parkingbreaker.api.app import create_app
from parkingbreaker.brave_search import BraveSearcher
from parkingbreaker.config import (
    ConfigError,
    ProviderMode,
    Settings,
    build_services,
    build_support_comms,
    launch_allowlist_from_settings,
    load_settings,
)
from parkingbreaker.llm import LlmClient
from parkingbreaker.llm_models import ModelPricing
from parkingbreaker.minimax_search import MiniMaxSearcher
from parkingbreaker.oplog.ai_journal import AiWorker
from parkingbreaker.support_comms import SupportCommsService
from parkingbreaker.ticket_ocr import RoutedTicketReader
from parkingbreaker.transaction_store import SqliteTransactionStore

pytestmark = pytest.mark.anyio
ALICE = {"Authorization": "Bearer fake-alice"}
SECRET = "worker-secret-0123456789"
WORKER = {"Authorization": f"Bearer {SECRET}"}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def png(ink: bool = False) -> str:
    image = Image.new("RGB", (120, 40), "white")
    if ink:
        ImageDraw.Draw(image).line((5, 30, 110, 8), fill="black", width=3)
    out = io.BytesIO()
    image.save(out, "PNG")
    return base64.b64encode(out.getvalue()).decode()


@pytest.fixture
async def fake_api(tmp_path: Path) -> AsyncIterator[AsyncClient]:
    settings = load_settings(
        {
            "PB_PROVIDER_MODE": "fake",
            "PB_WORKER_SECRET": SECRET,
            "PB_DATA_DIR": str(tmp_path),
            # Offline fixture only: the public path stays closed (empty allowlist).
            "PB_NATIONWIDE_INTAKE_OVERRIDE": "1",
        },
        tmp_path / "no.env",
    )
    assert settings.mode is ProviderMode.FAKE
    app = create_app(build_services(settings), worker_secret=settings.worker_secret)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://fake.test") as c:
        yield c


@pytest.mark.parametrize("mode", ["fake", "test"])
def test_real_service_compositions_use_nationwide_default(tmp_path: Path, mode: str) -> None:
    values = {"PB_PROVIDER_MODE": mode, "PB_WORKER_SECRET": SECRET, "PB_DATA_DIR": str(tmp_path)}
    if mode == "test":
        snapshot = tmp_path / "dotgov-2026-10-17.csv"
        snapshot.write_text(
            "Domain name,Domain type,Organization name,Suborganization name,City,State,"
            "Security contact email\n",
            encoding="utf-8",
        )
        values.update(
            {
                "STRIPE_SECRET_KEY": "sk_test_offline",
                "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": "pk_test_offline",
                "LOB_API_KEY": "test_offline",
                "STRIPE_WEBHOOK_SECRET": "whsec_offline",
                "LOB_WEBHOOK_SECRET": "lob-offline-secret",
                "OPENAI_API_KEY": "test-placeholder",
                "MINIMAX_API_KEY": "test-minimax-placeholder",
                "BRAVE_SEARCH_API_KEY": "test-placeholder",
                "PB_DOTGOV_SNAPSHOT": str(snapshot),
            }
        )
    settings = load_settings(values, tmp_path / "no.env")
    services = build_services(settings)
    assert services is not None
    # Offline modes keep their historical nationwide intake. The public/live path
    # is closed: an empty allowlist rejects every agency before any hold.
    assert services._deps.launch_allowlist is None  # type: ignore[attr-defined]


def test_nationwide_override_is_refused_in_live_mode(tmp_path: Path) -> None:
    """Live mode can never be widened to nationwide by an environment value."""
    values = {
        "PB_PROVIDER_MODE": "live",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_NATIONWIDE_INTAKE_OVERRIDE": "1",
        "PB_ALLOW_LIVE": "1",
        "PB_SERVICE_PHASE": "paid",
        "STRIPE_SECRET_KEY": "sk_live_offline",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": "pk_live_offline",
        "LOB_API_KEY": "live_offline",
        "STRIPE_WEBHOOK_SECRET": "whsec_offline",
        "LOB_WEBHOOK_SECRET": "lob-offline-secret",
    }
    settings = load_settings(values, tmp_path / "no.env")
    # Live mode stays closed even when the override is present.
    assert launch_allowlist_from_settings(settings.values, mode=settings.mode) == frozenset()


def test_live_allowlist_needs_an_explicit_live_override(tmp_path: Path) -> None:
    """Naming launch hosts in live mode needs a second, explicit confirmation."""
    base = {
        "PB_PROVIDER_MODE": "live",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_SERVICE_PHASE": "paid",
        "PB_ALLOW_LIVE": "1",
        "STRIPE_SECRET_KEY": "sk_live_offline",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": "pk_live_offline",
        "LOB_API_KEY": "live_offline",
        "STRIPE_WEBHOOK_SECRET": "whsec_offline",
        "LOB_WEBHOOK_SECRET": "lob-offline-secret",
        "PB_LAUNCH_ALLOWLIST": "boston.gov,chicago.gov",
    }
    with pytest.raises(ConfigError, match="PB_LIVE_ALLOWLIST_OVERRIDE"):
        load_settings(dict(base), tmp_path / "no.env")
    values = dict(base)
    values["PB_LIVE_ALLOWLIST_OVERRIDE"] = "1"
    settings = load_settings(values, tmp_path / "no.env")
    assert launch_allowlist_from_settings(settings.values, mode=settings.mode) == frozenset(
        {"boston.gov", "chicago.gov"}
    )


def test_explicit_launch_allowlist_narrows_paid_intake(tmp_path: Path) -> None:
    """An explicit PB_LAUNCH_ALLOWLIST is honored, not ignored."""
    values = {
        "PB_PROVIDER_MODE": "fake",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_LAUNCH_ALLOWLIST": "boston.gov,cityofboston.gov,chicago.gov",
    }
    settings = load_settings(values, tmp_path / "no.env")
    services = build_services(settings)
    assert services is not None
    assert services._deps.launch_allowlist == frozenset(  # type: ignore[attr-defined]
        {"boston.gov", "cityofboston.gov", "chicago.gov"}
    )


@pytest.mark.parametrize(
    "raw", ["*.boston.gov", "boston.gov,", "boston.gov, .chicago.gov", "https://boston.gov"]
)
def test_malformed_launch_allowlist_is_refused(tmp_path: Path, raw: str) -> None:
    values = {
        "PB_PROVIDER_MODE": "fake",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_LAUNCH_ALLOWLIST": raw,
    }
    with pytest.raises(ConfigError):
        load_settings(values, tmp_path / "no.env")


def _test_mode_values(tmp_path: Path) -> dict[str, str]:
    snapshot = tmp_path / "dotgov-2026-10-19.csv"
    snapshot.write_text(
        "Domain name,Domain type,Organization name,Suborganization name,City,State,"
        "Security contact email\n",
        encoding="utf-8",
    )
    return {
        "PB_PROVIDER_MODE": "test",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "STRIPE_SECRET_KEY": "sk_test_offline",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": "pk_test_offline",
        "LOB_API_KEY": "test_offline",
        "STRIPE_WEBHOOK_SECRET": "whsec_offline",
        "LOB_WEBHOOK_SECRET": "lob-offline-secret",
        "OPENAI_API_KEY": "test-openai-placeholder",
        "MINIMAX_API_KEY": "test-minimax-placeholder",
        "ANTHROPIC_API_KEY": "test-anthropic-placeholder",
        "BRAVE_SEARCH_API_KEY": "test-brave-placeholder",
        "PB_DOTGOV_SNAPSHOT": str(snapshot),
    }


@pytest.mark.parametrize(
    ("explicit_preset", "expected_preset"),
    [(None, "minimax-m3.1"), ("gpt-6-luna", "gpt-6-luna"), ("sonnet-5.5", "sonnet-5.5")],
)
def test_test_mode_uses_minimax_default_and_native_minimax_search(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    explicit_preset: str | None,
    expected_preset: str,
) -> None:
    values = _test_mode_values(tmp_path)
    if explicit_preset is not None:
        values["PB_LLM_PRESET"] = explicit_preset
    settings = load_settings(values, tmp_path / "no.env")
    seen: list[str] = []
    original = llm_config.build_llm_client

    def observe(
        preset: str,
        environ: Mapping[str, str],
        *,
        minimax_pricing: ModelPricing | None = None,
    ) -> LlmClient:
        seen.append(preset)
        return original(preset, environ, minimax_pricing=minimax_pricing)

    monkeypatch.setattr(llm_config, "build_llm_client", observe)
    services = build_services(settings)
    assert seen == [expected_preset]
    assert services is not None
    if expected_preset == "minimax-m3.1":
        assert isinstance(services._deps.prehold.searcher, MiniMaxSearcher)  # type: ignore[attr-defined]
    else:
        assert isinstance(services._deps.prehold.searcher, BraveSearcher)  # type: ignore[attr-defined]


@pytest.mark.parametrize(
    ("missing_key", "expected_error", "extra"),
    [
        ("MINIMAX_API_KEY", "Missing MINIMAX_API_KEY", {}),
        (
            "BRAVE_SEARCH_API_KEY",
            "Missing BRAVE_SEARCH_API_KEY",
            {
                "PB_LLM_ROLE_ROUTING": "1",
                "PB_LLM_RESEARCH_PRESET": "deepseek-v4-pro",
                "DEEPSEEK_API_KEY": "test-deepseek-placeholder",
            },
        ),
    ],
)
def test_provider_absence_fails_closed_without_a_fallback(
    tmp_path: Path, missing_key: str, expected_error: str, extra: dict[str, str]
) -> None:
    values = _test_mode_values(tmp_path)
    values.update(extra)
    values.pop(missing_key)
    settings = load_settings(values, tmp_path / "no.env")
    with pytest.raises(ValueError, match=expected_error):
        build_services(settings)


@pytest.mark.parametrize("ocr_preset", ["deepseek-flash", "minimax-m3.1", "gemini-3.8-flash"])
@pytest.mark.parametrize("google_available", [False, True])
def test_ocr_switch_is_independent_and_google_escalation_is_optional(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ocr_preset: str, google_available: bool
) -> None:
    values = _test_mode_values(tmp_path)
    values.update({"PB_TICKET_OCR_PRESET": ocr_preset, "DEEPSEEK_API_KEY": "test-placeholder"})
    if google_available or ocr_preset.startswith("gemini-"):
        values["GEMINI_API_KEY"] = "test-placeholder"
    seen: list[str] = []
    original = llm_config.build_llm_client

    def observe(
        preset: str, environ: Mapping[str, str], *, minimax_pricing: ModelPricing | None = None
    ) -> LlmClient:
        seen.append(preset)
        return original(preset, environ, minimax_pricing=minimax_pricing)

    monkeypatch.setattr(llm_config, "build_llm_client", observe)
    services = build_services(load_settings(values, tmp_path / "no.env"))
    assert services is not None
    coordinator = services._deps.ticket_intake  # type: ignore[attr-defined]
    reader = coordinator._deps.reader_for_subject("synthetic-ocr-switch")
    assert isinstance(reader, RoutedTicketReader)
    assert reader._primary_model == ocr_preset
    expected = ["minimax-m3.1"]
    if ocr_preset != "minimax-m3.1":
        expected.append(ocr_preset)
    escalate = google_available and not ocr_preset.startswith("gemini-")
    if escalate:
        expected.append("gemini-3.8-flash")
    assert seen == expected
    assert (reader._secondary is not None) == escalate


def test_fake_ocr_never_constructs_real_provider_even_with_keys(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> LlmClient:
        raise AssertionError("fake mode attempted a real provider")

    monkeypatch.setattr(llm_config, "build_llm_client", forbidden)
    values = {
        "PB_PROVIDER_MODE": "fake",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_TICKET_READING_PREVIEW": "1",
        "PB_TICKET_OCR_PRESET": "minimax-m3.1",
        "GEMINI_API_KEY": "test-placeholder",
    }
    services = build_services(load_settings(values, tmp_path / "no.env"))
    assert services is not None
    coordinator = services._deps.ticket_intake  # type: ignore[attr-defined]
    reader = coordinator._deps.reader_for_subject("synthetic-offline")
    assert not isinstance(reader, RoutedTicketReader)


async def ok(response: Any, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json()


async def held_case(c: AsyncClient, *, tier: str = "CERTIFIED") -> str:
    """Intake through the card hold at the customer's assigned price, in fake mode."""
    workspace = (
        await ok(await c.post("/workspaces", headers=ALICE, json={"notes": "Meter broken."}), 201)
    )["workspace_id"]
    photo = {"content_type": "image/png", "data_base64": png()}
    ref = (
        await ok(await c.post(f"/workspaces/{workspace}/photos", headers=ALICE, json=photo), 201)
    )["photo_ref"]
    issued = (date.today() - timedelta(days=3)).isoformat()
    intake = {
        "rental_company_paid": "NOT_RENTAL",
        "ticket": {
            "citation_number": "SYN-0001",
            "license_plate": "SYN123",
            "license_plate_state": "CA",
            "issuer_hint": "San Francisco Municipal Transportation Agency",
            "issued_city": "San Francisco",
            "issued_state": "CA",
            "violation_code": "SYN-METER",
            "violation_description": "Meter expired",
            "issue_date": issued,
            "stage": "first-level review",  # the synthetic fixture's wording
        },
        "customer_position": {"statement": "The meter was broken when I parked."},
        "contact": {
            "name": "Alex Example",
            "phone": "415-555-0100",
            "email": "alex@example.test",
            "mailing_address": {
                "line1": "123 Example Street",
                "city": "San Francisco",
                "state": "CA",
                "zip_code": "94103",
            },
        },
        "citation_photo_ref": ref,
        "photo_refs": [ref],
    }
    case = (await ok(await c.post(f"/workspaces/{workspace}/intake", headers=ALICE, json=intake)))[
        "case_id"
    ]
    offer = await ok(await c.get(f"/cases/{case}/pre-hold", headers=ALICE))
    assert offer["kind"] == "offer", offer
    await ok(await c.put(f"/cases/{case}/tier", headers=ALICE, json={"tier": tier}))
    hold = await ok(
        await c.post(
            f"/cases/{case}/authorization",
            headers=ALICE,
            json={"terms_accepted": True, "payment_method_id": "pm_card_visa"},
        )
    )
    assert hold["status"] == "authorized"
    return str(case)


async def test_fake_mode_runs_one_transaction_offline(fake_api: AsyncClient) -> None:
    c = fake_api
    case = await held_case(c)
    workspace = (await ok(await c.get(f"/cases/{case}/status", headers=ALICE)))["workspace_id"]
    status = await ok(
        await c.post(f"/internal/cases/{case}/step", headers=WORKER, json={"step_id": "research"})
    )
    if status["state"] == "NEEDS_CUSTOMER":
        status = await ok(
            await c.post(
                f"/cases/{case}/answers",
                headers=ALICE,
                json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
            )
        )
    assert status["state"] == "DRAFTING"
    await ok(
        await c.post(f"/internal/cases/{case}/step", headers=WORKER, json={"step_id": "draft"})
    )
    draft = await ok(await c.get(f"/cases/{case}/draft", headers=ALICE))
    await ok(
        await c.post(
            f"/cases/{case}/adoption",
            headers=ALICE,
            json={"text": draft["text"], "text_sha256": draft["text_sha256"]},
        )
    )
    signature = {"content_type": "image/png", "data_base64": png(ink=True)}
    sig = (
        await ok(
            await c.post(f"/workspaces/{workspace}/photos", headers=ALICE, json=signature), 201
        )
    )["photo_ref"]
    preview = await ok(
        await c.post(
            f"/cases/{case}/packet-preview",
            headers=ALICE,
            json={"adopted_sha256": draft["text_sha256"], "signature_ref": sig},
        )
    )
    frozen = await ok(
        await c.post(
            f"/cases/{case}/approval",
            headers=ALICE,
            json={
                "adopted_sha256": draft["text_sha256"],
                "signature_ref": sig,
                "packet_sha256": preview["packet_sha256"],
                "envelope_sha256": preview["envelope_sha256"],
            },
        )
    )
    assert frozen["state"] == "FROZEN", frozen
    for _ in range(4):
        await ok(
            await c.post(
                f"/internal/cases/{case}/step", headers=WORKER, json={"step_id": "dispatch"}
            )
        )
    final = await ok(await c.get(f"/cases/{case}/status", headers=ALICE))
    assert final["payment_state"] == "CAPTURED", final
    tracking = await ok(await c.get(f"/cases/{case}/tracking", headers=ALICE))
    assert tracking


async def test_worker_routes_refuse_a_wrong_secret(fake_api: AsyncClient) -> None:
    response = await fake_api.post(
        "/internal/dispatch", headers={"Authorization": "Bearer nope"}, json={}
    )
    assert response.status_code == 401


@pytest.mark.parametrize(
    ("values", "variable"),
    [
        (
            {
                "PB_PROVIDER_MODE": "test",
                "STRIPE_SECRET_KEY": "sk_live_SECRETVALUE",
                "LOB_API_KEY": "test_x",
            },
            "STRIPE_SECRET_KEY",
        ),
        (
            {
                "PB_PROVIDER_MODE": "live",
                "STRIPE_SECRET_KEY": "sk_live_SECRETVALUE",
                "LOB_API_KEY": "live_x",
            },
            "PB_ALLOW_LIVE",
        ),
        (
            {
                "PB_PROVIDER_MODE": "live",
                "PB_ALLOW_LIVE": "1",
                "STRIPE_SECRET_KEY": "sk_live_SECRETVALUE",
                "LOB_API_KEY": "test_SECRETVALUE",
            },
            "LOB_API_KEY",
        ),
        ({"PB_PROVIDER_MODE": "fake"}, "PB_WORKER_SECRET"),
        ({"PB_PROVIDER_MODE": "bogus"}, "PB_PROVIDER_MODE"),
    ],
)
def test_bad_configuration_names_the_variable_never_the_value(
    tmp_path: Path, values: dict[str, str], variable: str
) -> None:
    values = {"PB_WORKER_SECRET": SECRET, **values} if variable != "PB_WORKER_SECRET" else values
    with pytest.raises(ConfigError) as error:
        load_settings(values, tmp_path / "no.env")
    assert variable in str(error.value)
    assert "SECRETVALUE" not in str(error.value)


async def test_scheduler_sweep_alone_carries_a_case_to_capture(fake_api: AsyncClient) -> None:
    c = fake_api
    case = await held_case(c)
    sweep = {"Authorization": f"Bearer {SECRET}"}
    await ok(await c.post("/internal/dispatch", headers=sweep))
    status = await ok(await c.get(f"/cases/{case}/status", headers=ALICE))
    if status["state"] == "NEEDS_CUSTOMER":
        await ok(
            await c.post(
                f"/cases/{case}/answers",
                headers=ALICE,
                json={"question_id": "VEHICLE_RELATIONSHIP", "answer": "REGISTERED_OWNER"},
            )
        )
        await ok(await c.post("/internal/dispatch", headers=sweep))
    draft = await ok(await c.get(f"/cases/{case}/draft", headers=ALICE))
    await ok(
        await c.post(
            f"/cases/{case}/adoption",
            headers=ALICE,
            json={"text": draft["text"], "text_sha256": draft["text_sha256"]},
        )
    )
    preview = await ok(
        await c.post(
            f"/cases/{case}/packet-preview",
            headers=ALICE,
            json={"adopted_sha256": draft["text_sha256"]},
        )
    )
    await ok(
        await c.post(
            f"/cases/{case}/approval",
            headers=ALICE,
            json={
                "adopted_sha256": draft["text_sha256"],
                "packet_sha256": preview["packet_sha256"],
                "envelope_sha256": preview["envelope_sha256"],
            },
        )
    )
    for _ in range(3):
        await ok(await c.post("/internal/dispatch", headers=sweep))
    final = await ok(await c.get(f"/cases/{case}/status", headers=ALICE))
    assert final["payment_state"] == "CAPTURED", final


@pytest.mark.parametrize("mode", ["test", "live"])
@pytest.mark.parametrize(
    "key", ["", "pk_test_", "pk_live_", "pk_test_private ", "pk_live_private\n", "pk_test_privateé"]
)
def test_missing_or_mixed_browser_payment_key_refused_before_io(
    tmp_path: Path, mode: str, key: str
) -> None:
    values = {
        "PB_PROVIDER_MODE": mode,
        "PB_WORKER_SECRET": SECRET,
        "PB_ALLOW_LIVE": "1",
        "STRIPE_SECRET_KEY": f"sk_{mode}_synthetic",
        "LOB_API_KEY": f"{mode}_synthetic",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": key,
    }
    with pytest.raises(ConfigError, match="NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY") as error:
        load_settings(values, tmp_path / "missing.env")
    if key:
        assert key not in str(error.value)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("mode", ["test", "live"])
@pytest.mark.parametrize(
    "secret",
    [
        "local-worker-secret-0123456789",
        "dev-worker-secret-0123456789",
        " a-long-private-worker-value",
        "private-worker-value\n",
        "private-worker-🔑-value",
    ],
)
def test_public_or_malformed_worker_secret_refused(tmp_path: Path, mode: str, secret: str) -> None:
    values = {
        "PB_PROVIDER_MODE": mode,
        "PB_WORKER_SECRET": secret,
        "PB_ALLOW_LIVE": "1",
        "STRIPE_SECRET_KEY": f"sk_{mode}_synthetic",
        "LOB_API_KEY": f"{mode}_synthetic",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": f"pk_{mode}_synthetic",
    }
    with pytest.raises(ConfigError, match="PB_WORKER_SECRET") as error:
        load_settings(values, tmp_path / "missing.env")
    assert secret not in str(error.value)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("mode", ["test", "live"])
def test_valid_customer_mode_configuration_uses_one_matching_browser_key(
    tmp_path: Path, mode: str
) -> None:
    values = {
        "PB_PROVIDER_MODE": mode,
        "PB_WORKER_SECRET": SECRET,
        "PB_ALLOW_LIVE": "1",
        "PB_SERVICE_PHASE": "paid",
        "STRIPE_SECRET_KEY": f"sk_{mode}_synthetic",
        "LOB_API_KEY": f"{mode}_synthetic",
        "NEXT_PUBLIC_STRIPE_PUBLISHABLE_KEY": f"pk_{mode}_synthetic",
        "STRIPE_WEBHOOK_SECRET": "whsec_synthetic",
        "LOB_WEBHOOK_SECRET": "lob-synthetic-secret",
    }
    assert load_settings(values, tmp_path / "missing.env").mode.value == mode
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("missing", "bad"),
    [
        ("STRIPE_WEBHOOK_SECRET", ""),
        ("STRIPE_WEBHOOK_SECRET", "whsec_"),
        ("STRIPE_WEBHOOK_SECRET", "SECRETVALUE"),
        ("LOB_WEBHOOK_SECRET", ""),
        ("LOB_WEBHOOK_SECRET", "SECRET VALUE"),
    ],
)
def test_test_mode_refuses_to_start_without_webhook_secrets(
    tmp_path: Path, missing: str, bad: str
) -> None:
    values = _test_mode_values(tmp_path) | {missing: bad}
    with pytest.raises(ConfigError) as error:
        load_settings(values, tmp_path / "no.env")
    assert missing in str(error.value)
    assert "SECRET" not in str(error.value).replace(missing, "")


def test_role_routing_composes_dedicated_providers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = _test_mode_values(tmp_path)
    values.update(
        {
            "PB_LLM_ROLE_ROUTING": "1",
            "DEEPSEEK_API_KEY": "test-deepseek-key",
        }
    )
    settings = load_settings(values, tmp_path / "no.env")
    seen_presets: list[str] = []
    original_builder = llm_config.build_llm_client

    def observe(
        preset: str,
        environ: Mapping[str, str],
        *,
        minimax_pricing: ModelPricing | None = None,
        mimo_model_config: Any = None,
        worker: AiWorker | None = None,
    ) -> LlmClient:
        seen_presets.append(preset)
        return original_builder(
            preset,
            environ,
            minimax_pricing=minimax_pricing,
            mimo_model_config=mimo_model_config,
            worker=worker,
        )

    monkeypatch.setattr(llm_config, "build_llm_client", observe)
    services = build_services(settings)
    assert services is not None
    # Customer-authored drafting composes no drafting provider: only the reading and
    # research roles route to a model now.
    assert seen_presets == ["deepseek-flash", "deepseek-v4-pro"]
    from parkingbreaker.appeal.drafting import CustomerTextDrafter
    from parkingbreaker.case_service import CaseService

    assert isinstance(services, CaseService)
    assert isinstance(services._deps.drafter, CustomerTextDrafter)


SUPPORT_INTAKE = "support-intake-secret-012345"
LINK_KEY = base64.urlsafe_b64encode(b"\x01" * 32).decode().rstrip("=")


def _support_values(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "PB_PROVIDER_MODE": "fake",
        "PB_WORKER_SECRET": SECRET,
        "PB_DATA_DIR": str(tmp_path),
        "PB_SUPPORT_INTAKE_SECRET": SUPPORT_INTAKE,
        "PB_AUTH_LINK_KEY": LINK_KEY,
        "PB_PUBLIC_ORIGIN": "https://portal.example.test",
        "PB_SUPPORT_PHONE": "(800) 555-0100",
        "RESEND_FROM_EMAIL": "support@example.test",
        **extra,
    }


def test_support_intake_composes_distinct_service_and_enables_case_codes(tmp_path: Path) -> None:
    settings = load_settings(_support_values(tmp_path), tmp_path / "no.env")
    with SqliteTransactionStore(tmp_path / "db.sqlite") as store:
        service, secret = build_support_comms(settings, store)
        assert secret == SUPPORT_INTAKE
        assert isinstance(service, SupportCommsService)
        built = build_services(settings, store=store)
        from parkingbreaker.case_service import CaseService

        assert isinstance(built, CaseService)
        assert built._deps.support_codes_enabled is True


@pytest.mark.parametrize(
    ("values", "match"),
    [
        ({"PB_SUPPORT_INTAKE_SECRET": SECRET}, "distinct from PB_WORKER_SECRET"),
        (
            {
                "PB_SUPPORT_INTAKE_SECRET": SUPPORT_INTAKE,
                "PB_OVERSEER_FEED_SECRET": SUPPORT_INTAKE,
            },
            "distinct from PB_OVERSEER_FEED_SECRET",
        ),
        ({"PB_SUPPORT_INTAKE_SECRET": SUPPORT_INTAKE, "PB_SUPPORT_PHONE": ""}, "PB_SUPPORT_PHONE"),
    ],
)
def test_support_intake_refuses_unsafe_configuration(
    tmp_path: Path, values: dict[str, str], match: str
) -> None:
    merged = _support_values(tmp_path) | values
    settings = Settings(
        ProviderMode.FAKE,
        tmp_path,
        merged["PB_WORKER_SECRET"],
        merged,
    )
    with (
        SqliteTransactionStore(tmp_path / "db.sqlite") as store,
        pytest.raises(ConfigError, match=match),
    ):
        build_support_comms(settings, store)
