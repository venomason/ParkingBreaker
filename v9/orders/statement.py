"""Statement state helpers for the optional wording-cleanup flow.

The customer's raw statement always exists verbatim. Optional wording cleanup
produces a separate suggestion; the customer explicitly chooses which text is
printed. Nothing here trusts model output as adopted text.
"""

from __future__ import annotations

import hashlib

MAX_STATEMENT_CHARS = 3000
MIN_STATEMENT_CHARS = 15


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def blank_state(original: str) -> dict:
    return {
        "original": original,
        "original_sha256": sha256_text(original),
        "suggestion": "",
        "suggestion_sha256": "",
        "status": "none",
        "attempts": 0,
        "check": {},
        "choice": "",
        "chosen_text": "",
        "chosen_mode": "",
        "chosen_sha256": "",
    }


def ensure(data: dict) -> dict:
    state = data.get("statement")
    raw = (data.get("driver") or {}).get("statement", "")
    if not isinstance(state, dict):
        state = blank_state(raw)
        data["statement"] = state
        return state
    if state.get("original") != raw:
        # The customer edited their original wording: reset any suggestion/choice
        # but keep the per-order attempt counter.
        fresh = blank_state(raw)
        fresh["attempts"] = int(state.get("attempts", 0) or 0)
        data["statement"] = fresh
        return fresh
    return state


def sync_original(data: dict, original: str) -> dict:
    """Align statement state after the raw statement is saved from the details form."""
    state = data.get("statement")
    if not isinstance(state, dict):
        state = blank_state(original)
        data["statement"] = state
        return state
    if state.get("original") != original:
        attempts = int(state.get("attempts", 0) or 0)
        state = blank_state(original)
        state["attempts"] = attempts
        data["statement"] = state
    return state


def apply_outcome(data: dict, outcome) -> dict:
    state = ensure(data)
    status = getattr(outcome, "status", "error")
    suggestion = getattr(outcome, "suggestion", "") or ""
    check = getattr(outcome, "check", {}) or {}
    if status == "ok" and suggestion:
        state["suggestion"] = suggestion
        state["suggestion_sha256"] = sha256_text(suggestion)
        state["status"] = "ok"
        state["check"] = {
            "ok": True,
            "problem_counts": check.get("problem_counts", {}),
            "problem_count": check.get("problem_count", 0),
        }
    else:
        state["suggestion"] = ""
        state["suggestion_sha256"] = ""
        state["status"] = status if status != "ok" else "error"
        state["check"] = {
            "ok": False,
            "problem_counts": check.get("problem_counts", {}),
            "problem_count": check.get("problem_count", 0),
            "fallback": check.get("fallback") or status,
        }
    state["choice"] = ""
    state["chosen_text"] = ""
    state["chosen_mode"] = ""
    state["chosen_sha256"] = ""
    return state


def clear_choice(data: dict) -> dict:
    state = ensure(data)
    state["choice"] = ""
    state["chosen_text"] = ""
    state["chosen_mode"] = ""
    state["chosen_sha256"] = ""
    return state


def validate_clean_text(text: str) -> str:
    value = (text or "").strip()
    if len(value) < MIN_STATEMENT_CHARS or len(value) > MAX_STATEMENT_CHARS:
        raise ValueError(
            f"Your statement must be between {MIN_STATEMENT_CHARS} and {MAX_STATEMENT_CHARS} characters."
        )
    return value


def set_choice(data: dict, choice: str, edited_text: str = "") -> dict:
    """Record the customer's explicit statement choice before packet approval.

    mode values:
      verbatim         -> the customer's exact original wording
      cleaned_adopted  -> the suggested cleanup exactly as proposed
      cleaned_edited   -> the customer changed the suggested cleanup before adopting it
    """
    state = ensure(data)
    original = state["original"]
    suggestion = state.get("suggestion", "")
    if choice == "original":
        state["choice"] = "original"
        state["chosen_text"] = original
        state["chosen_mode"] = "verbatim"
    elif choice == "cleaned":
        if not suggestion:
            raise ValueError("No cleaned wording is available. Using your original wording.")
        value = validate_clean_text(edited_text if (edited_text or "").strip() else suggestion)
        state["choice"] = "cleaned"
        state["chosen_text"] = value
        state["chosen_mode"] = (
            "cleaned_adopted" if value == suggestion else "cleaned_edited"
        )
    else:
        raise ValueError("Choose your original wording or the cleaned-up wording.")
    state["chosen_sha256"] = sha256_text(state["chosen_text"])
    return state


def final_text(data: dict) -> str:
    """The text that may be printed/bound: explicitly chosen text, else original."""
    state = data.get("statement")
    if isinstance(state, dict):
        if state.get("chosen_text"):
            return state["chosen_text"]
        if state.get("original"):
            return state["original"]
    driver = data.get("driver") or {}
    return driver.get("statement", "")


def chosen_mode(data: dict) -> str:
    state = data.get("statement")
    if isinstance(state, dict) and state.get("chosen_mode"):
        return state["chosen_mode"]
    return "verbatim"


def binding_fields(data: dict) -> dict:
    """Statement fields bound into the approval digest."""
    state = ensure(data)
    return {
        "original_sha256": state.get("original_sha256", ""),
        "suggestion_sha256": state.get("suggestion_sha256", ""),
        "chosen_text": state.get("chosen_text", ""),
        "chosen_mode": state.get("chosen_mode", ""),
        "chosen_sha256": state.get("chosen_sha256", ""),
    }


def check_summary(data: dict) -> dict:
    state = ensure(data)
    return {
        "ok": bool((state.get("check") or {}).get("ok", False)),
        "problem_counts": dict((state.get("check") or {}).get("problem_counts", {})),
        "problem_count": int((state.get("check") or {}).get("problem_count", 0)),
        "cleanup_status": state.get("status", "none"),
    }
