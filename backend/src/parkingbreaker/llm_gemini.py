"""Offline Google Gemini Paid Standard Chat Completions boundary.

The API endpoint is fixed by the model config:
https://generativelanguage.googleapis.com/v1beta/openai/
This adapter uses OpenAI SDK Chat Completions targeting Gemini with json_object
response format and multimodal image_url support.
Paid Standard terms exclude prompts/responses from training data.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping, Sequence
from typing import Protocol, cast

import openai

from parkingbreaker.json_types import JsonValue
from parkingbreaker.llm import (
    ImageAttachment,
    LlmFailureKind,
    LlmProviderError,
    LlmUnusableResponse,
    Usage,
    neutralise,
    parse_json_text,
    schema_json,
)
from parkingbreaker.llm_input_budget import (
    MIN_TOKENS_PER_IMAGE,
    SCHEMA_INSTRUCTION,
    UnboundableRequestError,
    ensure_request_fits_context,
    image_attachment_tokens,
    text_request_tokens,
)
from parkingbreaker.llm_models import (
    GEMINI_BASE_URL,
    GEMINI_CONTEXT_TOKENS,
    LlmModelConfig,
    ModelPricing,
    request_output_tokens,
    usage_cost_cents,
)
from parkingbreaker.provider_credentials import valid_header_credential

MAX_TEXT_BYTES = 1_048_576
MAX_INLINE_REQUEST_BYTES = 20_000_000


class ChatTransport(Protocol):
    """Injected seam receiving the exact Chat Completions wire payload."""

    def create(self, payload: Mapping[str, object]) -> object: ...


class _ChatCompletionsApi(Protocol):
    def create(self, **kwargs: object) -> object: ...


class _SdkChatTransport:
    """Standard OpenAI SDK client targeting Gemini's OpenAI-compatible endpoint."""

    def __init__(self, api_key: str) -> None:
        self._client = openai.OpenAI(
            api_key=api_key,
            base_url=GEMINI_BASE_URL,
            max_retries=0,
            timeout=25.0,
        )

    def create(self, payload: Mapping[str, object]) -> object:
        api = cast(_ChatCompletionsApi, self._client.chat.completions)
        return api.create(**payload)


def _provider_error(exc: openai.APIError) -> LlmProviderError:
    if isinstance(exc, openai.APIConnectionError):
        return LlmProviderError(
            "Gemini provider request failed",
            retryable=True,
            kind=LlmFailureKind.CONNECTION_ERROR,
        )
    if isinstance(exc, openai.APIStatusError):
        return LlmProviderError(
            "Gemini provider request failed",
            retryable=exc.status_code == 429 or exc.status_code >= 500,
            kind=LlmFailureKind.HTTP_ERROR,
            http_status=exc.status_code,
        )
    if isinstance(exc, openai.APIResponseValidationError):
        return LlmProviderError(
            "Gemini response could not be decoded",
            kind=LlmFailureKind.UNUSABLE_RESPONSE,
            http_status=exc.status_code,
        )
    return LlmProviderError("Gemini provider request failed")


def _count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("invalid token count")
    return value


def _optional_count(holder: object, attribute: str) -> int | None:
    if holder is None:
        return None
    value = getattr(holder, attribute, None)
    if value is None:
        return None
    return _count(value)


def _read_usage(raw: object, pricing: ModelPricing) -> Usage:
    prompt = _count(getattr(raw, "prompt_tokens", None))
    completion = _count(getattr(raw, "completion_tokens", None))
    total = getattr(raw, "total_tokens", None)
    if total is not None:
        total_n = _count(total)
        if total_n < prompt + completion:
            raise ValueError("inconsistent total token count")
        if total_n > prompt + completion:
            surplus = total_n - prompt - completion
            reasoning = _optional_count(
                getattr(raw, "completion_tokens_details", None), "reasoning_tokens"
            )
            if reasoning is not None and (reasoning < 0 or reasoning > surplus):
                raise ValueError("inconsistent reasoning token count")
            completion = completion + surplus
    cached = _optional_count(getattr(raw, "prompt_tokens_details", None), "cached_tokens")
    if cached is not None and cached > prompt:
        raise ValueError("inconsistent cached token count")
    if cached is None:
        if pricing.cached_input_cents_per_mtok > pricing.input_cents_per_mtok:
            ordinary, charged_cached = 0, prompt
        else:
            ordinary, charged_cached = prompt, 0
    else:
        ordinary, charged_cached = prompt - cached, cached
    cost_cents = usage_cost_cents(pricing, ordinary, charged_cached, completion)
    return Usage(prompt, completion, cost_cents)


def _unusable_contents(message: object) -> str | None:
    text = getattr(message, "content", None)
    if not isinstance(text, str) or not text.strip():
        return None
    try:
        size = len(text.encode("utf-8"))
    except UnicodeEncodeError:
        return None
    return None if size > MAX_TEXT_BYTES else text


class GeminiLlmClient:
    """One Gemini Paid Standard Chat Completions JSON call; supports vision."""

    def __init__(
        self,
        config: LlmModelConfig,
        api_key: str,
        *,
        transport: ChatTransport | None = None,
        fail_on_unusable_json: bool = False,
    ) -> None:
        if config.provider != "gemini" or config.base_url != GEMINI_BASE_URL:
            raise ValueError("Gemini client requires an explicit gemini config")
        if not api_key.strip() or not valid_header_credential(api_key):
            raise ValueError("api_key must be a valid non-empty header credential")
        self._config = config
        self._fail_on_unusable_json = fail_on_unusable_json
        self._transport: ChatTransport = (
            transport if transport is not None else _SdkChatTransport(api_key)
        )

    def _unusable_json(self, reason: str, usage: Usage) -> tuple[JsonValue, Usage]:
        logging.getLogger(__name__).warning(
            "Gemini JSON unavailable: reason=%s input_tokens=%d output_tokens=%d",
            reason,
            usage.input_tokens,
            usage.output_tokens,
        )
        if self._fail_on_unusable_json:
            raise LlmUnusableResponse(reason, usage)
        return {}, usage

    def complete_json(
        self,
        system: str,
        user: str,
        schema: Mapping[str, JsonValue],
        *,
        max_cost_cents: int | None = None,
        images: Sequence[ImageAttachment] | None = None,
    ) -> tuple[JsonValue, Usage]:
        schema_text = schema_json(schema)
        input_tokens = text_request_tokens(system, user, schema_text)
        if images:
            inline_chars = 0
            for image in images:
                if not isinstance(image, ImageAttachment) or not isinstance(image.data_base64, str):
                    raise UnboundableRequestError("invalid Gemini image attachment")
                inline_chars += len(image.data_base64)
            if inline_chars > MAX_INLINE_REQUEST_BYTES:
                raise UnboundableRequestError("Gemini inline request exceeds the size limit")
            # Validate the original files. Gemini 3 uses about 1120 tokens per default
            # image (2240 at ultra-high resolution). Reserve 8192 per image for framing
            # and headroom. https://ai.google.dev/gemini-api/docs/media-resolution
            image_attachment_tokens(images)
            input_tokens += len(images) * MIN_TOKENS_PER_IMAGE
        output_tokens = request_output_tokens(self._config, input_tokens, max_cost_cents)
        ensure_request_fits_context(input_tokens, output_tokens, GEMINI_CONTEXT_TOKENS)
        instructions = SCHEMA_INSTRUCTION + schema_text

        if images:
            user_content: object = [
                {"type": "text", "text": neutralise(user)},
                *[
                    {
                        "type": "image_url",
                        "image_url": {"url": img.data_url()},
                    }
                    for img in images
                ],
            ]
        else:
            user_content = neutralise(user)

        payload: dict[str, object] = {
            "model": self._config.model_id,
            "messages": [
                {"role": "system", "content": system + "\n" + instructions},
                {"role": "user", "content": user_content},
            ],
            "response_format": {"type": "json_object"},
            "max_completion_tokens": output_tokens,
            "stream": False,
        }
        if images and len(json.dumps(payload, ensure_ascii=True)) > MAX_INLINE_REQUEST_BYTES:
            raise UnboundableRequestError("Gemini inline request exceeds the size limit")
        try:
            response = self._transport.create(payload)
        except openai.APIError as exc:
            raise _provider_error(exc) from None
        except json.JSONDecodeError:
            raise LlmProviderError(
                "Gemini response could not be decoded", kind=LlmFailureKind.UNUSABLE_RESPONSE
            ) from None

        raw_usage = getattr(response, "usage", None)
        if raw_usage is None:
            raise LlmProviderError(
                "Gemini response missing usage", kind=LlmFailureKind.UNUSABLE_RESPONSE
            )
        try:
            usage = _read_usage(raw_usage, self._config.pricing)
        except Exception:
            raise LlmProviderError(
                "Gemini response has invalid usage", kind=LlmFailureKind.UNUSABLE_RESPONSE
            ) from None

        choices = getattr(response, "choices", None)
        if not isinstance(choices, list) or len(choices) != 1:
            return self._unusable_json("invalid_choices", usage)
        choice = choices[0]
        finish = getattr(choice, "finish_reason", None)
        if finish not in ("stop", None):
            return self._unusable_json(
                "output_limit" if finish == "length" else "unfinished", usage
            )
        message = getattr(choice, "message", None)
        if message is None or getattr(message, "role", None) != "assistant":
            return self._unusable_json("invalid_message", usage)
        if getattr(message, "tool_calls", None) not in (None, [], ()):
            return self._unusable_json("tool_call", usage)
        if getattr(message, "refusal", None) is not None:
            return self._unusable_json("refusal", usage)
        text = _unusable_contents(message)
        if text is None:
            return self._unusable_json("unusable_content", usage)
        parsed = parse_json_text(text)
        if parsed == {}:
            return self._unusable_json("empty_or_invalid_json", usage)
        return parsed, usage
