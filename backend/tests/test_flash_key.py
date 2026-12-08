"""Targeted checks for the separate MiniMax Flash key: selection, storage, masking."""

import json
import stat
from collections.abc import Mapping
from pathlib import Path

import pytest

from parkingbreaker import flash_key, llm_config
from parkingbreaker.llm_models import MINIMAX_MODEL_ID
from parkingbreaker.research.fakes import FakeLlmClient

FAKE_FLASH = "fake-flash-key-0000"
FAKE_PLAN = "fake-plan-key-1111"


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(flash_key, "_keychain_tool", lambda: None)


def _capture_constructor(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    keys: list[str] = []

    def build(config: object, api_key: str) -> FakeLlmClient:
        keys.append(api_key)
        return FakeLlmClient({})

    monkeypatch.setattr(llm_config, "AnthropicLlmClient", build)
    return keys


def test_flash_preset_uses_flash_key_only_with_switch_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    keys = _capture_constructor(monkeypatch)
    llm_config.build_llm_client(
        "minimax-m3.1",
        {
            "MINIMAX_API_KEY": FAKE_PLAN,
            "MINIMAX_FLASH_API_KEY": FAKE_FLASH,
            "PB_USE_FLASH_KEY": "1",
        },
    )
    assert keys == [FAKE_FLASH]


@pytest.mark.parametrize("switch", [None, "", "0", "true", "yes"])
def test_flash_preset_keeps_plan_key_unless_switch_is_exactly_1(
    monkeypatch: pytest.MonkeyPatch, switch: str | None
) -> None:
    keys = _capture_constructor(monkeypatch)
    environ = {"MINIMAX_API_KEY": FAKE_PLAN, "MINIMAX_FLASH_API_KEY": FAKE_FLASH}
    if switch is not None:
        environ["PB_USE_FLASH_KEY"] = switch
    llm_config.build_llm_client("minimax-m3.1", environ)
    assert keys == [FAKE_PLAN]


def test_switch_on_without_flash_key_keeps_plan_key(monkeypatch: pytest.MonkeyPatch) -> None:
    keys = _capture_constructor(monkeypatch)
    llm_config.build_llm_client(
        "minimax-m3.1", {"MINIMAX_API_KEY": FAKE_PLAN, "PB_USE_FLASH_KEY": "1"}
    )
    assert keys == [FAKE_PLAN]


@pytest.mark.parametrize("flash", [None, "", "  "])
def test_flash_preset_falls_back_to_plan_key(
    monkeypatch: pytest.MonkeyPatch, flash: str | None
) -> None:
    keys = _capture_constructor(monkeypatch)
    environ = {"MINIMAX_API_KEY": FAKE_PLAN}
    if flash is not None:
        environ["MINIMAX_FLASH_API_KEY"] = flash
    llm_config.build_llm_client("minimax-m3.1", environ)
    assert keys == [FAKE_PLAN]


def test_invalid_flash_key_names_variable_only() -> None:
    with pytest.raises(ValueError, match="Invalid MINIMAX_FLASH_API_KEY") as failure:
        llm_config.build_llm_client(
            "minimax-m3.1",
            {
                "MINIMAX_API_KEY": FAKE_PLAN,
                "MINIMAX_FLASH_API_KEY": "bad flash\nkey",
                "PB_USE_FLASH_KEY": "1",
            },
        )
    assert str(failure.value) == "Invalid MINIMAX_FLASH_API_KEY"


def test_other_presets_ignore_flash_key(monkeypatch: pytest.MonkeyPatch) -> None:
    keys: list[str] = []

    def build(config: object, api_key: str) -> FakeLlmClient:
        keys.append(api_key)
        return FakeLlmClient({})

    monkeypatch.setattr(llm_config, "OpenAiLlmClient", build)
    llm_config.build_llm_client(
        "gpt-6-luna", {"OPENAI_API_KEY": "fake-openai", "MINIMAX_FLASH_API_KEY": FAKE_FLASH}
    )
    assert keys == ["fake-openai"]


def test_key_file_is_private_and_idempotent(tmp_path: Path) -> None:
    flash_key.store_flash_key(FAKE_FLASH, tmp_path)
    flash_key.store_flash_key("fake-flash-key-2222", tmp_path)
    path = flash_key.flash_key_file(tmp_path)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert path.read_text().count("MINIMAX_FLASH_API_KEY=") == 1
    assert flash_key.stored_flash_key(tmp_path) == "fake-flash-key-2222"
    assert not path.with_name(path.name + ".tmp").exists()


def test_environment_value_wins_over_stored_file(tmp_path: Path) -> None:
    flash_key.store_flash_key(FAKE_FLASH, tmp_path)
    merged = flash_key.with_flash_key({"MINIMAX_FLASH_API_KEY": "explicit"}, tmp_path)
    assert merged["MINIMAX_FLASH_API_KEY"] == "explicit"
    assert flash_key.with_flash_key({}, tmp_path)["MINIMAX_FLASH_API_KEY"] == FAKE_FLASH


def test_verify_sends_minimal_flash_call_and_hides_key(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    seen: list[tuple[str, Mapping[str, str], bytes]] = []

    def transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
        seen.append((url, headers, body))
        return 200

    flash_key.store_flash_key(FAKE_FLASH, tmp_path)
    code = flash_key.main(["verify"], transport=transport, repo_root=tmp_path, use_keychain=False)
    out = capsys.readouterr().out
    assert code == 0
    assert out == "Flash key OK\n"
    url, headers, body = seen[0]
    assert url == "https://api.minimax.io/anthropic/v1/messages"
    payload = json.loads(body)
    assert payload["model"] == MINIMAX_MODEL_ID
    assert payload["max_tokens"] == 16
    assert headers["x-api-key"] == FAKE_FLASH


def test_verify_failure_reports_status_without_key(
    capsys: pytest.CaptureFixture[str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("MINIMAX_FLASH_API_KEY", raising=False)

    def transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
        return 401

    flash_key.store_flash_key(FAKE_FLASH, tmp_path)
    code = flash_key.main(["verify"], transport=transport, repo_root=tmp_path, use_keychain=False)
    out = capsys.readouterr().out
    assert code == 1
    assert out == "Flash key FAILED: HTTP 401 unauthorized\n"
    assert FAKE_FLASH not in out


def test_verify_transport_exception_is_not_echoed() -> None:
    def transport(url: str, headers: Mapping[str, str], body: bytes, timeout: float) -> int:
        raise RuntimeError(f"boom {headers['x-api-key']}")

    ok, reason = flash_key.verify_flash_key(FAKE_FLASH, transport=transport)
    assert not ok
    assert FAKE_FLASH not in reason


def test_set_stores_prompted_key_without_printing_it(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    code = flash_key.main(
        ["set"], prompt=lambda _: FAKE_FLASH, repo_root=tmp_path, use_keychain=False
    )
    out = capsys.readouterr().out
    assert code == 0
    assert FAKE_FLASH not in out
    assert flash_key.stored_flash_key(tmp_path, use_keychain=False) == FAKE_FLASH


def test_set_writes_private_file_even_when_keychain_succeeds(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(flash_key, "_keychain_store", lambda key: True)
    where = flash_key.store_flash_key(FAKE_FLASH, tmp_path)
    path = flash_key.flash_key_file(tmp_path)
    assert where.startswith("OS keychain and ")
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert flash_key.stored_flash_key(tmp_path, use_keychain=False) == FAKE_FLASH
