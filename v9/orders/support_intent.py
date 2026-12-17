"""Route customer support text to read-only intents. No replies, providers, or side effects."""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Literal

Intent = Literal[
    "tracking",
    "access",
    "billing",
    "returned",
    "deadline",
    "privacy",
    "review",
]

_TOPICS = {
    "tracking": "track tracking shipped shipping mail mailing mailed delivery delivered transit carrier usps progress shipment status letter envelope",
    "access": "access login log password account portal sign link private",
    "billing": "bill billing charge charged payment pay paid receipt invoice fee hold authorization authorized card price cost",
    "returned": "returned undeliverable rts",
    "deadline": "deadline due expire expiration expires late",
    "privacy": "privacy data personal gdpr ccpa",
}
READ_ONLY = frozenset(_TOPICS)
_WORD = re.compile(r"[a-z]+")
_HINTS = {k: frozenset(v.split()) for k, v in _TOPICS.items()}
TOPIC_WORDS = frozenset({"where", "when", "how"}).union(*_HINTS.values())

_INJECTION = re.compile(
    r"(?:"
    r"ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions"
    r"|disregard\s+(?:the\s+)?(?:above|prior)"
    r"|system\s+prompt"
    r"|you\s+are\s+now"
    r"|<\s*/?\s*script"
    r"|jailbreak"
    r")",
    re.IGNORECASE,
)

_LEGAL = re.compile(
    r"\b(?:"
    r"lawyer|attorney|sue|suing|lawsuit|legal\s+action|"
    r"court|subpoena|ftc|ag\s+office|district\s+attorney"
    r")\b",
    re.IGNORECASE,
)

_THREAT = re.compile(
    r"\b(?:"
    r"report\s+you\s+to|bbb|better\s+business|"
    r"social\s+media|news\s+station|chargeback"
    r")\b",
    re.IGNORECASE,
)

_ACTION = re.compile(
    r"(?:"
    r"\b(?:refund|reimburse|money\s+back)\b"
    r"|\b(?:cancel|cancell?ation)\b.{0,30}\b(?:order|payment|charge|mailing)\b"
    r"|\b(?:change|update|correct|edit|modify)\b.{0,30}\b(?:address|name|details|card|info)\b"
    r"|\b(?:delete|remove|erase)\b.{0,24}\b(?:account|my\s+data|everything)\b"
    r"|\b(?:stop|halt)\b.{0,20}\b(?:payment|charge|mailing)\b"
    r"|\b(?:want|need|please)\b.{0,16}\b(?:refund|cancel|change|update)\b"
    r"|\bfile\s+(?:a\s+)?complaint\b"
    r"|\b(?:speak|talk)\s+to\s+(?:a\s+)?(?:manager|supervisor)\b"
    r")",
    re.IGNORECASE,
)

_EMAIL = re.compile(r"[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}", re.IGNORECASE)
_SENSITIVE = re.compile(
    r"\b(?:ssn|social\s+security|credit\s+card|cvv|passport)\b",
    re.IGNORECASE,
)


def classify(
    text: str,
    *,
    model: Callable[[tuple[str, ...]], str | None] | None = None,
) -> Intent:
    """Classify support text into a single routing intent, defaulting to human review."""
    if not isinstance(text, str) or len(text) > 4000:
        return "review"
    clean = " ".join(_EMAIL.sub(" ", text).lower().split())
    if any(p.search(clean) for p in (_INJECTION, _LEGAL, _THREAT, _ACTION, _SENSITIVE)):
        return "review"
    words = _WORD.findall(clean)
    tokens = set(words)
    hits = {k for k, hints in _HINTS.items() if tokens & hints}
    if "returned" in hits:
        hits.discard("tracking")
    if len(hits) != 1:
        return "review"
    topic = hits.pop()
    # Model advice can confirm only a single low-risk candidate. Customer prose never leaves.
    if len(words) < 4 or "@" in text:
        if not model:
            return "review"
        hints = tuple(dict.fromkeys(w for w in words if w in TOPIC_WORDS))[:16]
        try:
            if model(hints) != topic:
                return "review"
        except Exception:  # noqa: BLE001 - model failure is always routed to review
            return "review"
    return topic
