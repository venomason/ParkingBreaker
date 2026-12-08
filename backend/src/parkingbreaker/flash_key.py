"""Separate MiniMax pay-as-you-go key for MiniMax-M3.1-Flash (MINIMAX_FLASH_API_KEY).

The existing MINIMAX_API_KEY (M Plan key) is never read or changed here. The key is stored in
the OS keychain when one is usable, otherwise in the gitignored repo-root ``.env.flash.local``
with mode 0600. Nothing in this module prints, logs or returns key material in messages.
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
import stat
import subprocess
import sys
import urllib.error
import urllib.request
import warnings
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from parkingbreaker.llm_models import MINIMAX_BASE_URL, MINIMAX_MODEL_ID
from parkingbreaker.provider_credentials import valid_header_credential

FLASH_KEY_VARIABLE = "MINIMAX_FLASH_API_KEY"
FLASH_SWITCH_VARIABLE = "PB_USE_FLASH_KEY"
FLASH_KEY_FILE_NAME = ".env.flash.local"
REPO_ROOT = Path(__file__).resolve().parents[3]
KEYCHAIN_SERVICE = "parkingbreaker"
KEYCHAIN_ACCOUNT = "minimax-flash-api-key"
FLASH_MESSAGES_URL = MINIMAX_BASE_URL + "/v1/messages"
VERIFY_MAX_TOKENS = 16
VERIFY_TIMEOUT_S = 20.0

Transport = Callable[[str, Mapping[str, str], bytes, float], int]


def flash_key_file(repo_root: Path = REPO_ROOT) -> Path:
    return repo_root / FLASH_KEY_FILE_NAME


def _valid(value: str) -> bool:
    return bool(value) and valid_header_credential(value)


def _keychain_tool() -> str | None:
    if sys.platform == "darwin" and shutil.which("security"):
        return "security"
    if sys.platform.startswith("linux") and shutil.which("secret-tool"):
        return "secret-tool"
    return None


def _keychain_lookup() -> str:
    tool = _keychain_tool()
    if tool is None:
        return ""
    command = (
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", KEYCHAIN_ACCOUNT, "-w"]
        if tool == "security"
        else ["secret-tool", "lookup", "service", KEYCHAIN_SERVICE, "account", KEYCHAIN_ACCOUNT]
    )
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    if done.returncode != 0:
        return ""
    value = done.stdout.rstrip("\n")
    return value if _valid(value) else ""


def _keychain_store(key: str) -> bool:
    """Store through stdin only, so the key never appears in a process argument list."""
    tool = _keychain_tool()
    try:
        if tool == "secret-tool":
            done = subprocess.run(
                [
                    "secret-tool",
                    "store",
                    "--label=ParkingBreaker MiniMax Flash API key",
                    "service",
                    KEYCHAIN_SERVICE,
                    "account",
                    KEYCHAIN_ACCOUNT,
                ],
                input=key,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            return done.returncode == 0
        if tool == "security":
            # ``security -i`` reads the command from stdin; -U updates an existing item.
            if '"' in key or "\\" in key:
                return False  # cannot quote safely for ``security -i``; use the key file
            line = (
                f'add-generic-password -U -s {KEYCHAIN_SERVICE} -a {KEYCHAIN_ACCOUNT} -w "{key}"\n'
            )
            done = subprocess.run(
                ["security", "-i"],
                input=line,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            return done.returncode == 0 and _keychain_lookup() == key
    except (OSError, subprocess.SubprocessError):
        return False
    return False


def _read_key_file(path: Path) -> str:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return ""
    for line in lines:
        name, separator, raw = line.partition("=")
        if separator and name.strip() == FLASH_KEY_VARIABLE:
            value = raw.strip()
            return value if _valid(value) else ""
    return ""


def _write_key_file(path: Path, key: str) -> None:
    """Atomically replace the file, created with mode 0600 and never wider."""
    temporary = path.with_name(path.name + ".tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(f"{FLASH_KEY_VARIABLE}={key}\n")
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    os.replace(temporary, path)
    os.chmod(path, 0o600)


def stored_flash_key(repo_root: Path = REPO_ROOT, *, use_keychain: bool = True) -> str:
    """Key from the OS keychain, else the gitignored key file, else ""."""
    if use_keychain:
        value = _keychain_lookup()
        if value:
            return value
    return _read_key_file(flash_key_file(repo_root))


def with_flash_key(
    environ: Mapping[str, str],
    repo_root: Path = REPO_ROOT,
    *,
    use_keychain: bool = True,
) -> dict[str, str]:
    """Copy of ``environ``; fills MINIMAX_FLASH_API_KEY from storage only when not set."""
    values = dict(environ)
    if values.get(FLASH_KEY_VARIABLE, "").strip():
        return values
    stored = stored_flash_key(repo_root, use_keychain=use_keychain)
    if stored:
        values[FLASH_KEY_VARIABLE] = stored
    return values


def store_flash_key(key: str, repo_root: Path = REPO_ROOT, *, use_keychain: bool = True) -> str:
    """Store the key (idempotent). Returns a description of where, never the key."""
    if not _valid(key):
        raise ValueError(f"{FLASH_KEY_VARIABLE} must be a nonempty token without spaces")
    in_keychain = use_keychain and _keychain_store(key)
    path = flash_key_file(repo_root)
    _write_key_file(path, key)
    mode = stat.S_IMODE(path.stat().st_mode)
    file_note = f"{path} (mode {mode:04o})"
    return f"OS keychain and {file_note}" if in_keychain else file_note


def _urllib_transport(url: str, headers: Mapping[str, str], body: bytes, timeout_s: float) -> int:
    request = urllib.request.Request(url, data=body, headers=dict(headers), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout_s) as response:
            response.read(65536)
            return int(response.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)


def verify_flash_key(key: str, *, transport: Transport = _urllib_transport) -> tuple[bool, str]:
    """One minimal Flash call. The message never contains the key or response body."""
    if not key:
        return False, f"{FLASH_KEY_VARIABLE} is not set or stored"
    if not _valid(key):
        return False, f"{FLASH_KEY_VARIABLE} has an invalid format"
    body = json.dumps(
        {
            "model": MINIMAX_MODEL_ID,
            "max_tokens": VERIFY_MAX_TOKENS,
            "messages": [{"role": "user", "content": "ping"}],
        }
    ).encode()
    headers = {
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    try:
        status = transport(FLASH_MESSAGES_URL, headers, body, VERIFY_TIMEOUT_S)
    except (TimeoutError, urllib.error.URLError, OSError):
        return False, "network error reaching MiniMax"
    except Exception:
        return False, "request failed"
    if status == 200:
        return True, ""
    reasons = {
        400: "bad request",
        401: "unauthorized",
        403: "forbidden",
        404: "endpoint or model not found",
        429: "rate or usage limit",
    }
    return False, f"HTTP {status} {reasons.get(status, 'unexpected status')}"


def _prompt_hidden(prompt: str) -> str:
    with warnings.catch_warnings():
        # getpass warns (and falls back to echoed stdin) when there is no terminal; refuse instead.
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except getpass.GetPassWarning:
            raise ValueError("no terminal for hidden input; run this in a terminal") from None


def main(
    argv: Sequence[str] | None = None,
    *,
    prompt: Callable[[str], str] = _prompt_hidden,
    transport: Transport = _urllib_transport,
    repo_root: Path = REPO_ROOT,
    use_keychain: bool = True,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if len(args) == 1 else ""
    if command == "set":
        try:
            key = prompt("Paste the MiniMax pay-as-you-go Flash API key (hidden): ").strip()
            where = store_flash_key(key, repo_root, use_keychain=use_keychain)
        except (EOFError, KeyboardInterrupt):
            print("Flash key not stored: cancelled")
            return 1
        except (ValueError, OSError) as exc:
            reason = str(exc) if isinstance(exc, ValueError) else "could not write key file"
            print(f"Flash key not stored: {reason}")
            return 1
        print(f"Flash key stored in {where}")
        return 0
    if command == "verify":
        key = with_flash_key(os.environ, repo_root, use_keychain=use_keychain).get(
            FLASH_KEY_VARIABLE, ""
        )
        ok, reason = verify_flash_key(key.strip(), transport=transport)
        print("Flash key OK" if ok else f"Flash key FAILED: {reason}")
        return 0 if ok else 1
    print("usage: python -m parkingbreaker.flash_key set|verify")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
