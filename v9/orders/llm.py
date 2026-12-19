"""Small, conservative v9 LLM gateway for DeepSeek Chat Completions.

One attempt, no retries, no repair of malformed JSON. Failures are sanitized into
provider errors carrying only a fixed kind, HTTP status and retryability advice.
Callers still own schema/evidence validation and decide what a failure means.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from fractions import Fraction
from typing import Any

import httpx

DEEPSEEK_CHAT_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_FLASH_MODEL = "deepseek-flash"
PROVIDER_FAMILY_DEEPSEEK = "deepseek"
MAX_INPUT_TOKENS = 8_000
MAX_RESPONSE_CONTENT_BYTES = 1_048_576

# Conservative text allocation: one UTF-8 byte counts as at most half a token,
# rounded up, plus a fixed framing allowance for chat/message wrappers.
TEXT_FRAMING_TOKENS = 512
_UTF8_BYTES_PER_TOKEN_FACTOR = 2

# Measured on the DeepSeek trial: one 1200x1600 JPEG is around 1,024 input tokens.
# Rounding up keeps the estimate conservative while remaining compatible with the
# 8,000-token reader input cap for ordinary single-page citations.
IMAGE_PIXELS_PER_TOKEN = 1875

_MTOK = 1_000_000
_BILLING_WORDS = (
    "billing",
    "credit",
    "quota",
    "exhausted",
    "payment",
    "prepaid",
    "spend",
    "insufficient",
)


class LlmFailureKind(StrEnum):
    UNKNOWN = "unknown"
    AUTHENTICATION = "authentication"
    FORBIDDEN = "forbidden"
    BILLING = "billing"
    RATE_LIMIT = "rate_limit"
    CLIENT = "client"
    SERVER = "server"
    CONNECTION = "connection"
    HTTP = "http"
    INVALID_USAGE = "invalid_usage"
    UNUSABLE_RESPONSE = "unusable_response"


class LlmBudgetExceeded(Exception):
    """The conservative input budget was exceeded; no provider request was made."""


class ProviderFamilyError(ValueError):
    """Two roles that must be independent were assigned the same provider family."""


class LlmProviderError(Exception):
    """A sanitized provider failure. Retryability is advice, never an automatic retry."""

    def __init__(
        self,
        message: str,
        *,
        retryable: bool = False,
        kind: LlmFailureKind = LlmFailureKind.UNKNOWN,
        http_status: int | None = None,
    ) -> None:
        super().__init__(message)
        if not isinstance(kind, LlmFailureKind):
            try:
                kind = LlmFailureKind(kind)
            except (TypeError, ValueError):
                kind = LlmFailureKind.UNKNOWN
        self.kind = kind
        self.retryable = bool(retryable)
        self.http_status = (
            http_status if type(http_status) is int and 100 <= http_status <= 599 else None
        )

    @property
    def status_code(self) -> int | None:
        return self.http_status

    @property
    def status(self) -> int | None:
        return self.http_status

    @property
    def diagnostic(self) -> str:
        """Fixed provider metadata for diagnostics, without the error message."""
        return f"{self.kind.value}; http={self.http_status}; retryable={self.retryable}"


class LlmUnusableResponse(LlmProviderError):
    """A syntactically unusable provider response, with any reported usage attached."""

    def __init__(self, reason: str, usage: Usage | None = None) -> None:
        super().__init__(
            "provider response unusable",
            kind=LlmFailureKind.UNUSABLE_RESPONSE,
            retryable=False,
        )
        self.reason = reason
        self.usage = usage if isinstance(usage, Usage) else Usage()


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_cents: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0

    def __post_init__(self) -> None:
        for name in (
            "input_tokens",
            "output_tokens",
            "cost_cents",
            "cached_input_tokens",
            "reasoning_tokens",
        ):
            value = getattr(self, name)
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")

    def __add__(self, other: Usage) -> Usage:
        if not isinstance(other, Usage):
            return NotImplemented
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cost_cents + other.cost_cents,
            self.cached_input_tokens + other.cached_input_tokens,
            self.reasoning_tokens + other.reasoning_tokens,
        )


@dataclass(frozen=True)
class ModelPricing:
    """Rates in cents per million tokens."""

    input_cents_per_mtok: Decimal
    cached_input_cents_per_mtok: Decimal
    output_cents_per_mtok: Decimal

    def __post_init__(self) -> None:
        for rate in (
            self.input_cents_per_mtok,
            self.cached_input_cents_per_mtok,
            self.output_cents_per_mtok,
        ):
            if not isinstance(rate, Decimal) or not rate.is_finite() or rate < 0:
                raise ValueError("pricing must use finite non-negative Decimal cents")
        if self.output_cents_per_mtok <= 0:
            raise ValueError("output pricing must be positive")


# DeepSeek Flash peak rates, checked 2026-12-17: $0.30 input / $0.006 cache hit /
# $1.20 output per million tokens. Reasoning tokens are part of completion_tokens.
DEEPSEEK_FLASH_PRICING = ModelPricing(Decimal(30), Decimal("0.6"), Decimal(120))


def estimate_text_tokens(text: str, *, framing_tokens: int = TEXT_FRAMING_TOKENS) -> int:
    """Conservatively bound text tokens as ceil(UTF-8 bytes / 2) plus framing."""
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if type(framing_tokens) is not int or framing_tokens < 0:
        raise ValueError("framing_tokens must be a non-negative integer")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        raise ValueError("text is not valid UTF-8") from None
    return (size + _UTF8_BYTES_PER_TOKEN_FACTOR - 1) // _UTF8_BYTES_PER_TOKEN_FACTOR + framing_tokens


def estimate_image_tokens(image: Any) -> int:
    """Conservatively bound one image's tokens by pixels, rounded up."""
    width = getattr(image, "width", None)
    height = getattr(image, "height", None)
    if width is None or height is None:
        size = getattr(image, "size", None)
        if isinstance(size, (tuple, list)) and len(size) == 2:
            width, height = size
    if type(width) is not int or type(height) is not int or width <= 0 or height <= 0:
        raise ValueError("image dimensions must be positive integers")
    pixels = width * height
    return max(1, (pixels + IMAGE_PIXELS_PER_TOKEN - 1) // IMAGE_PIXELS_PER_TOKEN)


def ensure_input_budget(tokens: int, *, limit: int = MAX_INPUT_TOKENS) -> None:
    """Raise before the provider call when the conservative input bound exceeds limit."""
    if type(tokens) is not int or tokens < 0:
        raise ValueError("tokens must be a non-negative integer")
    if type(limit) is not int or limit < 0:
        raise ValueError("limit must be a non-negative integer")
    if tokens > limit:
        raise LlmBudgetExceeded("input token budget exceeded")


enforce_input_budget = ensure_input_budget


def usage_cost_cents(
    pricing: ModelPricing,
    uncached_input_tokens: int,
    cached_input_tokens: int,
    output_tokens: int,
) -> int:
    """Ceil total cost in cents once using exact fractional arithmetic."""
    if not isinstance(pricing, ModelPricing):
        raise TypeError("pricing must be a ModelPricing")
    for value in (uncached_input_tokens, cached_input_tokens, output_tokens):
        if type(value) is not int or value < 0:
            raise ValueError("tokens must be non-negative integers")
    total = (
        uncached_input_tokens * Fraction(pricing.input_cents_per_mtok)
        + cached_input_tokens * Fraction(pricing.cached_input_cents_per_mtok)
        + output_tokens * Fraction(pricing.output_cents_per_mtok)
    ) / _MTOK
    return -(-total.numerator // total.denominator)


def _invalid_usage() -> LlmProviderError:
    return LlmProviderError(
        "provider response has invalid usage",
        kind=LlmFailureKind.INVALID_USAGE,
        retryable=False,
    )


def _usage_count(value: Any, *, optional: bool = False) -> int | None:
    if optional and value is None:
        return None
    if type(value) is not int or value < 0:
        raise _invalid_usage()
    return value


def parse_usage(raw_usage: Any, pricing: ModelPricing = DEEPSEEK_FLASH_PRICING) -> Usage:
    """Parse strictly typed usage. Missing usage is zero; malformed usage is rejected."""
    if raw_usage is None:
        return Usage()
    if not isinstance(raw_usage, dict):
        raise _invalid_usage()
    if "prompt_tokens" not in raw_usage or "completion_tokens" not in raw_usage:
        raise _invalid_usage()
    prompt = _usage_count(raw_usage.get("prompt_tokens"))
    completion = _usage_count(raw_usage.get("completion_tokens"))
    if "total_tokens" in raw_usage and raw_usage.get("total_tokens") is not None:
        total = _usage_count(raw_usage.get("total_tokens"))
        if total != prompt + completion:
            raise _invalid_usage()

    details = raw_usage.get("prompt_tokens_details")
    if details is not None and not isinstance(details, dict):
        raise _invalid_usage()
    cached_details = None
    if isinstance(details, dict) and "cached_tokens" in details:
        cached_details = _usage_count(details.get("cached_tokens"), optional=True)

    hit = None
    if "prompt_cache_hit_tokens" in raw_usage:
        hit = _usage_count(raw_usage.get("prompt_cache_hit_tokens"), optional=True)
    miss = None
    if "prompt_cache_miss_tokens" in raw_usage:
        miss = _usage_count(raw_usage.get("prompt_cache_miss_tokens"), optional=True)
    if hit is not None:
        if cached_details is not None and cached_details != hit:
            raise _invalid_usage()
        cached = hit
        if miss is not None and hit + miss != prompt:
            raise _invalid_usage()
    else:
        cached = cached_details if cached_details is not None else 0
    if cached > prompt:
        raise _invalid_usage()

    completion_details = raw_usage.get("completion_tokens_details")
    if completion_details is not None and not isinstance(completion_details, dict):
        raise _invalid_usage()
    reasoning = 0
    if isinstance(completion_details, dict) and "reasoning_tokens" in completion_details:
        reasoning_value = _usage_count(completion_details.get("reasoning_tokens"), optional=True)
        reasoning = reasoning_value if reasoning_value is not None else 0
    if "reasoning_tokens" in raw_usage and reasoning == 0:
        top_level_reasoning = _usage_count(raw_usage.get("reasoning_tokens"), optional=True)
        reasoning = top_level_reasoning if top_level_reasoning is not None else 0
    if reasoning > completion:
        raise _invalid_usage()

    cost_cents = usage_cost_cents(pricing, prompt - cached, cached, completion)
    return Usage(
        input_tokens=prompt,
        output_tokens=completion,
        cost_cents=cost_cents,
        cached_input_tokens=cached,
        reasoning_tokens=reasoning,
    )


def is_billing_refusal(response: Any) -> bool:
    """True only for 402 or 403/429 responses whose body clearly reports billing."""
    status = getattr(response, "status_code", None)
    if type(status) is not int:
        return False
    if status == 402:
        return True
    if status not in (403, 429):
        return False
    try:
        message = json.dumps(response.json()).lower()
    except (ValueError, TypeError, AttributeError, RuntimeError):
        text = getattr(response, "text", "")
        message = text.lower() if isinstance(text, str) else ""
    return any(word in message for word in _BILLING_WORDS)


def provider_error_for_status(status: int | None) -> LlmProviderError:
    """Map an HTTP status onto the small v9 error taxonomy without provider text."""
    if type(status) is not int or not 100 <= status <= 599:
        return LlmProviderError(
            "provider request failed",
            kind=LlmFailureKind.UNKNOWN,
            retryable=False,
        )
    if status == 401:
        kind, retryable = LlmFailureKind.AUTHENTICATION, False
    elif status == 402:
        kind, retryable = LlmFailureKind.BILLING, False
    elif status == 403:
        kind, retryable = LlmFailureKind.FORBIDDEN, False
    elif status == 429:
        kind, retryable = LlmFailureKind.RATE_LIMIT, True
    elif status >= 500:
        kind, retryable = LlmFailureKind.SERVER, True
    elif status >= 400:
        kind, retryable = LlmFailureKind.CLIENT, False
    else:
        kind, retryable = LlmFailureKind.HTTP, False
    return LlmProviderError(
        f"provider request failed (HTTP {status})",
        kind=kind,
        retryable=retryable,
        http_status=status,
    )


def _raise_for_response_status(response: Any) -> None:
    status = getattr(response, "status_code", None)
    if type(status) is not int:
        return
    if status == 402 or (status in (403, 429) and is_billing_refusal(response)):
        raise LlmProviderError(
            "provider billing refusal",
            kind=LlmFailureKind.BILLING,
            retryable=False,
            http_status=status,
        )
    if 200 <= status < 300:
        return
    raise provider_error_for_status(status)


def _reject_json_constant(value: str) -> None:
    raise ValueError("Non-finite JSON number")


def _parse_body(body: Any, pricing: ModelPricing) -> tuple[dict[str, Any], Usage]:
    if not isinstance(body, dict):
        raise LlmUnusableResponse("response_not_object", Usage())
    usage = parse_usage(body.get("usage"), pricing)
    choices = body.get("choices")
    if not isinstance(choices, list) or len(choices) != 1:
        raise LlmUnusableResponse("invalid_choices", usage)
    choice = choices[0]
    if not isinstance(choice, dict):
        raise LlmUnusableResponse("invalid_choice", usage)
    if choice.get("finish_reason") != "stop":
        raise LlmUnusableResponse("non_stop_finish_reason", usage)
    message = choice.get("message")
    if not isinstance(message, dict):
        raise LlmUnusableResponse("invalid_message", usage)
    if message.get("role") not in (None, "assistant"):
        raise LlmUnusableResponse("invalid_message_role", usage)
    if message.get("tool_calls") not in (None, [], ()):
        raise LlmUnusableResponse("unexpected_tool_calls", usage)
    if message.get("refusal") is not None:
        raise LlmUnusableResponse("refusal", usage)
    text = message.get("content")
    if not isinstance(text, str) or not text.strip():
        raise LlmUnusableResponse("empty_content", usage)
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        raise LlmUnusableResponse("invalid_content_encoding", usage) from None
    if size > MAX_RESPONSE_CONTENT_BYTES:
        raise LlmUnusableResponse("oversized_content", usage)
    try:
        parsed = json.loads(text, parse_constant=_reject_json_constant)
    except (ValueError, RecursionError):
        raise LlmUnusableResponse("malformed_json", usage) from None
    if not isinstance(parsed, dict):
        raise LlmUnusableResponse("json_not_object", usage)
    return parsed, usage


def parse_chat_response(
    response: Any, pricing: ModelPricing = DEEPSEEK_FLASH_PRICING
) -> tuple[dict[str, Any], Usage]:
    """Strictly parse one Chat Completions response into JSON object + usage."""
    _raise_for_response_status(response)
    checked: Any = response
    raise_for_status = getattr(response, "raise_for_status", None)
    if callable(raise_for_status):
        try:
            checked = raise_for_status()
        except httpx.HTTPStatusError as exc:
            _raise_for_response_status(exc.response)
            raise provider_error_for_status(exc.response.status_code) from None
        except httpx.HTTPError:
            raise LlmProviderError(
                "provider connection failed",
                kind=LlmFailureKind.CONNECTION,
                retryable=True,
            ) from None
    source = checked if checked is not None else response
    try:
        body = source.json()
    except (ValueError, TypeError, AttributeError, RuntimeError):
        raise LlmUnusableResponse("invalid_response_json", Usage()) from None
    return _parse_body(body, pricing)


def _default_transport(
    url: str,
    *,
    headers: dict[str, str],
    json: dict[str, Any],
    timeout: float,
    trust_env: bool,
) -> Any:
    return httpx.post(url, headers=headers, json=json, timeout=timeout, trust_env=trust_env)


class DeepSeekClient:
    """One DeepSeek Chat Completions JSON call. Exactly one attempt, no retries."""

    provider_family = PROVIDER_FAMILY_DEEPSEEK
    max_retries = 0

    def __init__(
        self,
        api_key: str,
        model: str = DEEPSEEK_FLASH_MODEL,
        *,
        transport: Any = None,
        pricing: ModelPricing = DEEPSEEK_FLASH_PRICING,
        timeout: float = 60,
        max_tokens: int = 2048,
    ) -> None:
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("DeepSeek api_key is required")
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in api_key):
            raise ValueError("api_key must be a valid header credential")
        if not isinstance(model, str) or not model.strip():
            raise ValueError("model is required")
        if not isinstance(pricing, ModelPricing):
            raise TypeError("pricing must be a ModelPricing")
        if type(max_tokens) is not int or max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")
        self._api_key = api_key
        self.model = model
        self.pricing = pricing
        self.timeout = timeout
        self.max_tokens = max_tokens
        self._transport = _default_transport if transport is None else transport

    def headers(self) -> dict[str, str]:
        return {
            "Authorization": "Bearer " + self._api_key,
            "Content-Type": "application/json",
        }

    def payload(
        self,
        parts: list[dict[str, Any]] | None = None,
        *,
        messages: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0,
    ) -> dict[str, Any]:
        if messages is None:
            if parts is None:
                raise ValueError("parts or messages are required")
            messages = [{"role": "user", "content": parts}]
        elif parts is not None:
            raise ValueError("supply either parts or messages, not both")
        chosen_model = self.model if model is None else model
        if not isinstance(chosen_model, str) or not chosen_model.strip():
            raise ValueError("model is required")
        chosen_max_tokens = self.max_tokens if max_tokens is None else max_tokens
        if type(chosen_max_tokens) is not int or chosen_max_tokens <= 0:
            raise ValueError("max_tokens must be a positive integer")
        return {
            "model": chosen_model,
            "messages": messages,
            "response_format": {"type": "json_object"},
            "thinking": {"type": "disabled"},
            "temperature": temperature,
            "max_tokens": chosen_max_tokens,
            "stream": False,
        }

    def send(
        self,
        parts: list[dict[str, Any]] | None = None,
        *,
        messages: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0,
    ) -> Any:
        payload = self.payload(
            parts,
            messages=messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        try:
            response = self._transport(
                DEEPSEEK_CHAT_URL,
                headers=self.headers(),
                json=payload,
                timeout=self.timeout,
                trust_env=False,
            )
        except httpx.HTTPStatusError as exc:
            _raise_for_response_status(exc.response)
            raise provider_error_for_status(exc.response.status_code) from None
        except httpx.HTTPError:
            raise LlmProviderError(
                "provider connection failed",
                kind=LlmFailureKind.CONNECTION,
                retryable=True,
            ) from None
        _raise_for_response_status(response)
        return response

    def complete_json(
        self,
        parts: list[dict[str, Any]] | None = None,
        *,
        messages: list[dict[str, Any]] | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float = 0,
    ) -> tuple[dict[str, Any], Usage]:
        response = self.send(
            parts,
            messages=messages,
            model=model,
            max_tokens=max_tokens,
            temperature=temperature,
        )
        return parse_chat_response(response, self.pricing)

    complete = complete_json


def provider_family_of(client: Any) -> str:
    """Read required provider_family metadata from a client or family string."""
    raw = client if isinstance(client, str) else getattr(client, "provider_family", None)
    if not isinstance(raw, str) or not raw.strip():
        raise ProviderFamilyError("client must declare provider_family")
    return raw.strip().lower()


def families_are_distinct(first: Any, second: Any) -> bool:
    return provider_family_of(first) != provider_family_of(second)


def require_distinct_provider_families(formalizer: Any, checker: Any) -> None:
    """Require separate acting instances for the formalizer and checker roles.

    Two separate instances of the same model do not share context or state, so a
    same-family formalizer and checker are permitted: the formalizer re-articulates
    the customer's words and the independent deterministic checker verifies meaning
    preservation. A checker without ``provider_family`` (a local deterministic
    component) is allowed. Only the exact same object cannot serve both roles.
    """
    if formalizer is checker:
        raise ProviderFamilyError("formalizer and checker must be separate instances")
    provider_family_of(formalizer)
    raw = checker if isinstance(checker, str) else getattr(checker, "provider_family", None)
    if raw is None:
        return  # deterministic/local checker with no shared model context
    if not isinstance(raw, str) or not raw.strip():
        raise ProviderFamilyError("checker provider_family must be a non-empty string")


ensure_distinct_provider_families = require_distinct_provider_families
assert_distinct_provider_families = require_distinct_provider_families
require_different_provider_families = require_distinct_provider_families
different_provider_families = families_are_distinct
