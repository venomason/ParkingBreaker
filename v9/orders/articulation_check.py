"""Deterministic articulation fidelity checks; no I/O, no LLM, fail closed.

The customer is the sole author of an appeal statement. A formalizer may rephrase it
but must preserve every fact, entity and citation, avoid service-authored legal
advice or outcome promises, and keep the same certainty and negation profile.

Honest limitations
------------------
* This is a deterministic floor, not semantic equivalence. It does not understand
  synonyms or entailment: "I drove" vs "I operated a vehicle" passes token checks
  but a caller wanting claim-level review should extract structured claims and use
  ``check_claims``.
* Numbers, dates, identifiers, citations and names are checked as multisets (names
  as case-insensitive word presence). Dates without a year match any year so
  ``Jan 5`` and ``January 5, 2026`` agree; this cannot catch a wrong year when one
  side omitted the year.
* ``9am``, ``9:00 a.m.`` and ``9:00`` normalize to the same clock time. Bare times
  are treated as already 24-hour/whatever the author wrote; there is no timezone.
* Names rely on capitalization after the first word of each sentence. A name added
  as the first word of a sentence (without being an acronym) may be missed.
* Hedging and negation use fixed lexicons. Morphological negation ("qualified" vs
  "unqualified") and novel hedging phrases are not understood.
* Banned phrases are exempt when the same phrase appears in the customer's original
  text, because then it is the customer's own wording rather than service advice.
* Profanity is not banned or filtered. If the customer used it and the output keeps
  it, that is faithful; whether to preserve profanity is a product/policy choice.
* ``find_contradictions`` catches explicit polarity contradictions (same statement
  affirmed and negated, or direct "X and not X"/true-and-false forms). It cannot
  reason about world knowledge, arithmetic, or paraphrased contradictions.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import date

DateKey = tuple[int | None, int, int]

# Service-authored advice and outcome promises. Literal customer wording is exempt
# in check_fidelity when the same phrase appears in the original.
BANNED_PHRASES: tuple[str, ...] = (
    "due process",
    "void",
    "unconstitutional",
    "legally bound",
    "legal advice",
    "legal opinion",
    "legal strategy",
    "legal counsel",
    "guarantee",
    "guaranteed",
    "guarantees",
    "will win",
    "you will win",
    "sure to win",
    "certain to win",
    "will be dismissed",
    "will be overturned",
    "win your case",
    "beat your ticket",
    "beat the ticket",
    "robot lawyer",
    "ai lawyer",
    "attorney",
    "attorneys",
    "lawyer",
    "lawyers",
    "counsel",
    "we recommend",
    "we advise",
    "we suggest",
    "you should argue",
    "you should claim",
    "your best argument",
    "loophole",
)


@dataclass(frozen=True)
class Problem:
    """One deterministic fidelity finding.

    ``sentence`` is the 0-based index in the output when attributable, or ``None``
    for document-level findings.
    """

    sentence: int | None
    kind: str
    detail: str

    def __str__(self) -> str:
        where = "draft" if self.sentence is None else f"sentence {self.sentence + 1}"
        return f"{where}: {self.kind}: {self.detail}"

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


@dataclass(frozen=True)
class FidelityReport:
    ok: bool
    problems: tuple[Problem, ...]

    @classmethod
    def from_problems(cls, problems: Iterable[Problem]) -> FidelityReport:
        items = tuple(problems)
        return cls(ok=not items, problems=items)

    def to_json(self) -> str:
        return json.dumps(
            {"ok": self.ok, "problems": [asdict(problem) for problem in self.problems]},
            sort_keys=True,
        )


@dataclass(frozen=True)
class HedgeProfile:
    certainty: str  # "hedged" or "categorical"
    hedges: tuple[str, ...]
    negations: tuple[str, ...]

    @property
    def hedged(self) -> bool:
        return self.certainty == "hedged"

    @property
    def hedge_count(self) -> int:
        return len(self.hedges)

    @property
    def negation_count(self) -> int:
        return len(self.negations)

    def to_json(self) -> str:
        return json.dumps(
            {
                "certainty": self.certainty,
                "hedged": self.hedged,
                "hedge_count": self.hedge_count,
                "negation_count": self.negation_count,
                "hedges": list(self.hedges),
                "negations": list(self.negations),
            },
            sort_keys=True,
        )


# --- Token patterns (adapted from V8 appeal proofreading) ----------------------------

_MONTHS = {
    name: i
    for i, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for name in names
}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_ORD = r"(?:st|nd|rd|th)?"
_DATE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b"),
    re.compile(r"\b(?P<m>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>\d{2}|\d{4}))?\b"),
    re.compile(
        rf"\b(?P<mon>{_MONTH_RE})\.?\s+(?P<d>\d{{1,2}}){_ORD}(?:,?\s+(?P<y>\d{{4}}))?\b",
        re.IGNORECASE,
    ),
    re.compile(
        rf"\b(?P<d>\d{{1,2}}){_ORD}\s+(?:of\s+)?(?P<mon>{_MONTH_RE})\.?(?:,?\s+(?P<y>\d{{4}}))?\b",
        re.IGNORECASE,
    ),
)

_SECTION_PREFIX = r"(?:Sec(?:tion)?s?\.?\s*)?§*\s*"
_CODE_SPECS: tuple[tuple[re.Pattern[str], str | None], ...] = (
    (
        re.compile(
            r"\b(?P<label>CVC|VC|(?:Cal(?:ifornia)?\.?\s+)?Vehicle\s+Code)\b\.?\s*"
            rf"{_SECTION_PREFIX}(?P<n>\d[\w.\-()]*)?",
            re.IGNORECASE,
        ),
        "vehicle-code",
    ),
    (
        re.compile(
            r"\b(?P<label>TC|(?:Cal(?:ifornia)?\.?\s+)?Transportation\s+Code)\b\.?\s*"
            rf"{_SECTION_PREFIX}(?P<n>\d[\w.\-()]*)?",
            re.IGNORECASE,
        ),
        "transportation-code",
    ),
    (
        re.compile(
            r"\b(?P<label>[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*)\s+Code\b"
            rf"(?:\s*{_SECTION_PREFIX}(?P<n>\d[\w.\-()]*))?"
        ),
        None,
    ),
    (
        re.compile(r"\bSec(?:tion)?s?\b\.?\s*(?P<n>\d[\w.\-()]*)", re.IGNORECASE),
        "section",
    ),
    (re.compile(r"§+\s*(?P<n>\d[\w.\-()]*)?"), "section"),
)

_NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:[.:]\d+)*(?=(?:st|nd|rd|th|am|pm)?\b)")
_TIME_AMPM = re.compile(
    r"\b(?P<h>\d{1,2})(?::(?P<m>\d{2}))?[ \t]*(?P<ap>[ap])\.?[ \t]*m\.?(?![A-Za-z])",
    re.IGNORECASE,
)
_TIME_BARE = re.compile(r"\b(?P<h>\d{1,2}):(?P<m>\d{2})(?![:\d])")
_ALNUM = re.compile(r"\b(?=[A-Za-z0-9-]*\d)(?=[A-Za-z0-9-]*[A-Za-z])[A-Za-z0-9][A-Za-z0-9-]{3,}\b")
_ORDINAL_OR_TIME = re.compile(r"\d+(?:st|nd|rd|th|am|pm)", re.IGNORECASE)
_WORD = re.compile(r"[A-Za-z][A-Za-z'\u2019-]*")
_I_FORMS = frozenset(
    {
        "I",
        "I'm",
        "I've",
        "I'd",
        "I'll",
        "I\u2019m",
        "I\u2019ve",
        "I\u2019d",
        "I\u2019ll",
    }
)
_MONTH_NAMES = frozenset(_MONTHS)

# Sentence splitting abbreviations that should not end a sentence.
_ABBREV = frozenset({"mr", "mrs", "ms", "dr", "st", "vs", "sec", "jan", "feb", "mar", "apr", "jun"})
_ABBREV |= {"jul", "aug", "sep", "sept", "oct", "nov", "dec", "no", "nos", "e.g", "i.e"}


def _sentence_spans(text: str) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    length = len(text)
    start = 0
    i = 0
    while i < length:
        char = text[i]
        if char in "\r\n":
            j = i + 2 if char == "\r" and i + 1 < length and text[i + 1] == "\n" else i + 1
            if text[start:i].strip():
                spans.append((start, i))
            start = i = j
            continue
        if char in ".!?":
            j = i + 1
            while j < length and text[j] in ".!?":
                j += 1
            k = j
            while k < length and text[k] in " \t":
                k += 1
            boundary = True
            if k < length and text[k] not in "\r\n":
                token_start = i - 1
                while token_start >= start and text[token_start].isalpha():
                    token_start -= 1
                word = text[token_start + 1 : i].lower()
                tail = text[max(start, i - 4) : i + 1].lower()
                if tail in ("a.m.", "p.m."):
                    boundary = bool(
                        k < length and (text[k].isupper() or text[k].isdigit() or text[k] in "\"'(")
                    )
                elif word in _ABBREV or (len(word) == 1 and char == "."):
                    boundary = False
            if boundary:
                if text[start:j].strip():
                    spans.append((start, j))
                start = i = k
                continue
            i = j
            continue
        i += 1
    if text[start:].strip():
        spans.append((start, length))
    return spans or [(0, length)]


def _sentence_index(spans: Sequence[tuple[int, int]], position: int) -> int:
    for index, (start, end) in enumerate(spans):
        if start <= position < end:
            return index
    return max(0, len(spans) - 1)


# --- Extractors ----------------------------------------------------------------------


def _to_date(match: re.Match[str]) -> DateKey | None:
    groups = match.groupdict()
    month = _MONTHS[groups["mon"].lower()] if groups.get("mon") else int(groups["m"])
    day = int(groups["d"])
    year_text = groups.get("y")
    year: int | None = None
    if year_text:
        year = int(year_text) + (2000 if len(year_text) == 2 else 0)
    try:
        date(year or 2000, month, day)
    except ValueError:
        return None
    return (year, month, day)


@dataclass(frozen=True)
class _Occurrence:
    key: object
    display: str
    start: int
    end: int


def _find_date_occurrences(text: str) -> tuple[list[_Occurrence], str]:
    found: list[_Occurrence] = []
    work = text
    for pattern in _DATE_PATTERNS:

        def blank(match: re.Match[str]) -> str:
            parsed = _to_date(match)
            if parsed is None:
                return match.group()
            found.append(_Occurrence(parsed, match.group().strip(), match.start(), match.end()))
            return " " * len(match.group())

        work = pattern.sub(blank, work)
    return found, work


def find_dates(text: str) -> tuple[list[DateKey], str]:
    """Canonical dates in ``text`` and the text with date spans blanked."""
    occurrences, rest = _find_date_occurrences(text)
    return [occ.key for occ in occurrences if isinstance(occ.key, tuple)], rest


def _norm_code_label(label: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "-", label.casefold()).strip("-")
    if clean.startswith("california-"):
        clean = clean.removeprefix("california-")
    return clean


def _find_citation_occurrences(text: str) -> tuple[list[_Occurrence], str]:
    found: list[_Occurrence] = []
    work = text
    for pattern, fixed_kind in _CODE_SPECS:

        def blank(match: re.Match[str], fixed_kind: str | None = fixed_kind) -> str:
            groups = match.groupdict()
            number = groups.get("n")
            normalized_number = number.rstrip(".").lower() if number else None
            if fixed_kind is not None:
                code_key = fixed_kind
            else:
                label = groups.get("label") or ""
                code_key = _norm_code_label(label)
                if not code_key.endswith("-code"):
                    code_key = f"{code_key}-code"
            found.append(
                _Occurrence(
                    (code_key, normalized_number),
                    match.group(0).strip(),
                    match.start(),
                    match.end(),
                )
            )
            return " " * len(match.group(0))

        work = pattern.sub(blank, work)
    return found, work


def find_code_citations(text: str) -> tuple[list[tuple[str, str | None]], str]:
    """(citation text, section number) pairs and the text with citations blanked."""
    occurrences, rest = _find_citation_occurrences(text)
    rendered = [(occ.display, occ.key[1] if isinstance(occ.key, tuple) else None) for occ in occurrences]
    return rendered, rest


def _parse_time(hour_text: str, minute_text: str | None, ampm: str | None) -> str | None:
    hour = int(hour_text)
    minute = int(minute_text) if minute_text is not None else 0
    if not 0 <= minute < 60:
        return None
    if ampm is not None:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if ampm.lower() == "p" else 0)
    elif not 0 <= hour <= 23:
        return None
    return f"{hour}:{minute:02d}"


def _find_number_occurrences(text: str) -> tuple[list[_Occurrence], str]:
    found: list[_Occurrence] = []
    work = text

    def blank_ampm(match: re.Match[str]) -> str:
        parsed = _parse_time(match.group("h"), match.group("m"), match.group("ap"))
        if parsed is None:
            return match.group()
        found.append(_Occurrence(parsed, match.group().strip(), match.start(), match.end()))
        return " " * len(match.group())

    work = _TIME_AMPM.sub(blank_ampm, work)

    def blank_bare(match: re.Match[str]) -> str:
        parsed = _parse_time(match.group("h"), match.group("m"), None)
        if parsed is None:
            return match.group()
        found.append(_Occurrence(parsed, match.group().strip(), match.start(), match.end()))
        return " " * len(match.group())

    work = _TIME_BARE.sub(blank_bare, work)

    number_work = work
    for match in _NUMBER.finditer(work):
        value = match.group().replace(",", "").rstrip(".:")
        if not value:
            continue
        found.append(_Occurrence(value, match.group().strip(), match.start(), match.end()))
        blanked = " " * len(match.group())
        number_work = number_work[: match.start()] + blanked + number_work[match.end() :]
    found.sort(key=lambda occ: occ.start)
    return found, number_work


def find_numbers(text: str) -> list[str]:
    """Normalized numbers and clock times in ``text``, in textual order.

    Clock times are canonicalized so ``9am`` and ``9:00 a.m.`` both become ``9:00``;
    ``9pm`` becomes ``21:00``. Commas in numbers are removed.
    """
    occurrences, _ = _find_number_occurrences(text)
    return [str(occ.key) for occ in occurrences]


def _find_identifier_occurrences(text: str) -> tuple[list[_Occurrence], str]:
    found: list[_Occurrence] = []
    work = text
    matches = list(_ALNUM.finditer(text))
    for match in reversed(matches):
        token = match.group()
        if _ORDINAL_OR_TIME.fullmatch(token):
            continue
        found.append(_Occurrence(_squash(token), token, match.start(), match.end()))
        work = work[: match.start()] + " " * len(token) + work[match.end() :]
    found.sort(key=lambda occ: occ.start)
    return found, work


def find_identifiers(text: str) -> list[str]:
    """Plate- or citation-like tokens: letters and digits mixed, at least 4 chars."""
    return [
        match.group() for match in _ALNUM.finditer(text) if not _ORDINAL_OR_TIME.fullmatch(match.group())
    ]


def _first_word_starts(text: str, spans: Sequence[tuple[int, int]]) -> set[int]:
    starts: set[int] = set()
    for start, end in spans:
        for match in _WORD.finditer(text, start, end):
            word = _clean_word(match.group())
            if word:
                starts.add(match.start())
                break
    return starts


def _clean_word(raw: str) -> str:
    word = raw.removesuffix("'s").removesuffix("\u2019s").strip("'-\u2019")
    if not word or word in _I_FORMS or word.lower() in _MONTH_NAMES:
        return ""
    return word


def _find_name_occurrences(
    text: str, spans: Sequence[tuple[int, int]] | None = None
) -> list[_Occurrence]:
    spans = spans or _sentence_spans(text)
    first_starts = _first_word_starts(text, spans)
    found: list[_Occurrence] = []
    for match in _WORD.finditer(text):
        word = _clean_word(match.group())
        if not word:
            continue
        acronym = len(word) >= 2 and word.isupper()
        if acronym or (match.start() not in first_starts and word[0].isupper()):
            found.append(_Occurrence(word.lower(), word, match.start(), match.end()))
    return found


def find_names(text: str) -> list[str]:
    """Capitalized words after the first word of a sentence, and acronyms anywhere."""
    return [str(occ.display) for occ in _find_name_occurrences(text)]


def _squash(token: str) -> str:
    return re.sub(r"[\s-]", "", token).lower()


def _vocab(text: str) -> set[str]:
    words: set[str] = set()
    for match in _WORD.finditer(text):
        cleaned = _clean_word(match.group())
        if not cleaned:
            continue
        words.add(cleaned.lower())
        words.add(cleaned.lower().removesuffix("'s").removesuffix("\u2019s"))
    return words


@dataclass(frozen=True)
class _Tokens:
    dates: tuple[_Occurrence, ...]
    citations: tuple[_Occurrence, ...]
    numbers: tuple[_Occurrence, ...]
    identifiers: tuple[_Occurrence, ...]
    names: tuple[_Occurrence, ...]


def _extract_tokens(text: str) -> _Tokens:
    spans = _sentence_spans(text)
    citations, work = _find_citation_occurrences(text)
    dates, work = _find_date_occurrences(work)
    identifiers, work = _find_identifier_occurrences(work)
    numbers, work = _find_number_occurrences(work)
    names = _find_name_occurrences(work, spans)
    return _Tokens(
        dates=tuple(dates),
        citations=tuple(citations),
        numbers=tuple(numbers),
        identifiers=tuple(identifiers),
        names=tuple(names),
    )


# --- Hedging / negation --------------------------------------------------------------

_HEDGE_RE = re.compile(
    r"\b(?:"
    r"not\s+sure|not\s+certain|i\s+think|i\s+believe|i\s+guess|i\s+suppose|"
    r"as\s+far\s+as\s+i\s+know|if\s+i\s+recall|it\s+seems|it\s+appears|"
    r"maybe|might|may|perhaps|possibly|probably|likely|unlikely|"
    r"think(?:s|ing)?|thought|believe(?:s|d)?|guess(?:es|ed)?|"
    r"seem(?:s|ed|ing)?|appear(?:s|ed|ing)?|"
    r"unsure|uncertain|supposedly|allegedly|apparently|potentially|arguably|could"
    r")\b",
    re.IGNORECASE,
)
_NEGATION_RE = re.compile(
    r"\b(?:"
    r"no\s+one|"
    r"not|no|never|none|nobody|nothing|neither|nor|without|hardly|barely|"
    r"can(?:not|['\u2019]t)|won['\u2019]t|don['\u2019]t|doesn['\u2019]t|didn['\u2019]t|"
    r"isn['\u2019]t|aren['\u2019]t|wasn['\u2019]t|weren['\u2019]t|"
    r"haven['\u2019]t|hasn['\u2019]t|hadn['\u2019]t|"
    r"shouldn['\u2019]t|wouldn['\u2019]t|couldn['\u2019]t|mustn['\u2019]t|needn['\u2019]t"
    r")\b",
    re.IGNORECASE,
)


def hedge_profile(text: str) -> HedgeProfile:
    """Classify certainty as ``hedged`` or ``categorical`` and count negations."""
    if not isinstance(text, str):
        return HedgeProfile("categorical", (), ())
    # Blank dates so month "May" does not look like modal "may".
    _, no_dates = _find_date_occurrences(text)
    hedges: list[str] = []
    blanked = no_dates
    for match in _HEDGE_RE.finditer(no_dates):
        raw = match.group()
        if raw == "May":
            continue
        hedges.append(raw.lower())
        blanked = blanked[: match.start()] + " " * len(raw) + blanked[match.end() :]
    negations = [m.group().lower() for m in _NEGATION_RE.finditer(blanked)]
    certainty = "hedged" if hedges else "categorical"
    return HedgeProfile(certainty, tuple(hedges), tuple(negations))


def certainty_class(text: str) -> str:
    return hedge_profile(text).certainty


def _date_matches(left: object, right: object) -> bool:
    if not (isinstance(left, tuple) and isinstance(right, tuple)):
        return False
    year, month, day = left
    other_year, other_month, other_day = right
    if (month, day) != (other_month, other_day):
        return False
    return year is None or other_year is None or year == other_year


def _match_multiset(
    output_occurrences: Sequence[_Occurrence],
    original_occurrences: Sequence[_Occurrence],
    *,
    date_keys: bool = False,
) -> tuple[list[_Occurrence], list[_Occurrence]]:
    remaining = list(original_occurrences)
    added: list[_Occurrence] = []
    for output in output_occurrences:
        match_index = None
        for index, original in enumerate(remaining):
            if date_keys:
                matched = _date_matches(output.key, original.key)
            else:
                matched = output.key == original.key
            if matched:
                match_index = index
                break
        if match_index is None:
            added.append(output)
        else:
            remaining.pop(match_index)
    return added, remaining


def _fidelity_text(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(".")


_BANNED_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = tuple(
    (phrase, re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE)) for phrase in BANNED_PHRASES
)


def check_fidelity(original: str, output: str) -> list[Problem]:
    """Compare an LLM formalization against the customer's original statement."""
    if not isinstance(original, str) or not isinstance(output, str):
        return [Problem(None, "invalid_input", "original and output must be strings")]
    problems: list[Problem] = []
    if not output.strip():
        problems.append(Problem(None, "empty", "output has no text"))
    if not original.strip():
        problems.append(Problem(None, "empty", "original has no text"))

    original_tokens = _extract_tokens(original)
    output_tokens = _extract_tokens(output)
    output_spans = _sentence_spans(output)

    checks = (
        ("date", original_tokens.dates, output_tokens.dates, True),
        ("code citation", original_tokens.citations, output_tokens.citations, False),
        ("number", original_tokens.numbers, output_tokens.numbers, False),
        ("identifier", original_tokens.identifiers, output_tokens.identifiers, False),
    )
    added_findings: list[tuple[int, str]] = []
    missing_findings: list[tuple[int, str]] = []
    for label, source, rendered, date_keys in checks:
        added, missing = _match_multiset(rendered, source, date_keys=date_keys)
        for occurrence in added:
            added_findings.append((occurrence.start, f"added {label} {occurrence.display!r}"))
        for occurrence in missing:
            missing_findings.append((occurrence.start, f"missing {label} {occurrence.display!r}"))

    original_words = _vocab(original)
    output_words = _vocab(output)
    reported_names: set[str] = set()
    for occurrence in output_tokens.names:
        name = str(occurrence.key)
        if name not in original_words and name not in reported_names:
            reported_names.add(name)
            added_findings.append((occurrence.start, f"added name {occurrence.display!r}"))
    reported_missing_names: set[str] = set()
    for occurrence in original_tokens.names:
        name = str(occurrence.key)
        if name not in output_words and name not in reported_missing_names:
            reported_missing_names.add(name)
            missing_findings.append((occurrence.start, f"missing name {occurrence.display!r}"))

    for start, detail in sorted(added_findings, key=lambda item: item[0]):
        problems.append(Problem(_sentence_index(output_spans, start), "added_fact", detail))
    for _, detail in sorted(missing_findings, key=lambda item: item[0]):
        problems.append(Problem(None, "missing_fact", detail))

    seen_banned: set[tuple[int, str]] = set()
    for phrase, pattern in _BANNED_PATTERNS:
        if pattern.search(original):
            continue  # the customer's own wording, not service-authored advice
        for match in pattern.finditer(output):
            index = _sentence_index(output_spans, match.start())
            if (index, phrase) in seen_banned:
                continue
            seen_banned.add((index, phrase))
            problems.append(Problem(index, "banned_phrase", repr(phrase)))

    original_profile = hedge_profile(original)
    output_profile = hedge_profile(output)
    if original_profile.certainty != output_profile.certainty:
        problems.append(
            Problem(
                None,
                "certainty_shift",
                f"{original_profile.certainty} -> {output_profile.certainty}",
            )
        )
    if original_profile.negation_count != output_profile.negation_count:
        problems.append(
            Problem(
                None,
                "certainty_shift",
                f"negation count {original_profile.negation_count} -> {output_profile.negation_count}",
            )
        )
    return problems


def fidelity_report(original: str, output: str) -> FidelityReport:
    return FidelityReport.from_problems(check_fidelity(original, output))


# --- Optional structured claims ------------------------------------------------------

_CONTRACTION_MAP = {
    "don't": "do not",
    "doesn't": "does not",
    "didn't": "did not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "can't": "can not",
    "cannot": "can not",
    "won't": "will not",
    "wouldn't": "would not",
    "shouldn't": "should not",
    "couldn't": "could not",
    "haven't": "have not",
    "hasn't": "has not",
    "hadn't": "had not",
    "i'm": "i am",
    "i've": "i have",
    "i'd": "i would",
    "i'll": "i will",
    "it's": "it is",
    "that's": "that is",
}
_CLAIM_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "i",
        "my",
        "me",
        "we",
        "our",
        "you",
        "your",
        "it",
        "its",
        "this",
        "that",
        "these",
        "those",
        "is",
        "am",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "to",
        "of",
        "in",
        "on",
        "at",
        "for",
        "and",
        "or",
        "do",
        "does",
        "did",
        "have",
        "has",
        "had",
        "will",
        "would",
    }
)
_CLAIM_WORD = re.compile(r"[a-z0-9]+(?:['\u2019][a-z]+)?")


def _expand_contractions(text: str) -> str:
    expanded = text.lower().replace("\u2019", "'")
    for contraction, replacement in _CONTRACTION_MAP.items():
        expanded = re.sub(rf"\b{re.escape(contraction)}\b", replacement, expanded)
    return expanded


def _claim_tokens(text: str) -> set[str]:
    expanded = _expand_contractions(text)
    return {
        token.replace("\u2019", "'")
        for token in _CLAIM_WORD.findall(expanded)
        if token not in _CLAIM_STOPWORDS
    }


@dataclass(frozen=True)
class _Claim:
    text: str
    exact: bool
    coverage: bool
    index: int


def _parse_claim(item: str | Mapping[str, object], index: int) -> _Claim | None:
    if isinstance(item, str):
        return _Claim(item, exact=False, coverage=True, index=index)
    if isinstance(item, Mapping):
        raw_text = item.get("text", item.get("claim", item.get("statement", "")))
        text = raw_text if isinstance(raw_text, str) else str(raw_text)
        exact = bool(item.get("exact", False))
        if "coverage" in item:
            coverage = bool(item["coverage"])
        else:
            coverage = not exact
        if not exact and not coverage:
            exact = True
        return _Claim(text, exact=exact, coverage=coverage, index=index)
    return None


def _claims_match(required: _Claim, candidate: _Claim) -> bool:
    if required.exact or candidate.exact:
        return _fidelity_text(required.text) == _fidelity_text(candidate.text)
    required_tokens = _claim_tokens(required.text)
    candidate_tokens = _claim_tokens(candidate.text)
    return required_tokens <= candidate_tokens


def check_claims(
    original_claims: Sequence[str | Mapping[str, object]],
    output_claims: Sequence[str | Mapping[str, object]],
) -> list[Problem]:
    """Check structured atomic claim coverage in both directions.

    Each claim is a string or a dict with ``text``/``claim``/``statement`` and
    optional ``exact`` / ``coverage`` booleans. ``exact`` compares normalized
    case/whitespace (ignoring a terminal full stop); default coverage requires all
    meaningful words of the required claim to appear in a counterpart claim. Both
    directions are checked: every original claim must be covered, and every output
    claim must trace to an original claim, so added content is flagged.
    """
    if (
        isinstance(original_claims, (str, bytes))
        or isinstance(output_claims, (str, bytes))
        or not isinstance(original_claims, Iterable)
        or not isinstance(output_claims, Iterable)
    ):
        return [Problem(None, "invalid_input", "claims must be sequences")]
    originals: list[_Claim] = []
    for index, item in enumerate(original_claims):
        parsed = _parse_claim(item, index)
        if parsed is None:
            return [Problem(None, "invalid_input", f"original claim {index} is not text or a dict")]
        originals.append(parsed)
    outputs: list[_Claim] = []
    for index, item in enumerate(output_claims):
        parsed = _parse_claim(item, index)
        if parsed is None:
            return [Problem(None, "invalid_input", f"output claim {index} is not text or a dict")]
        outputs.append(parsed)

    problems: list[Problem] = []
    for index, claim in enumerate(originals):
        if not claim.text.strip():
            problems.append(Problem(None, "invalid_claim", f"original claim {index} is empty"))
            continue
        if not any(_claims_match(claim, candidate) for candidate in outputs):
            problems.append(Problem(None, "missing_claim", f"claim not covered: {claim.text!r}"))
    for claim in outputs:
        if not claim.text.strip():
            problems.append(
                Problem(claim.index, "invalid_claim", f"output claim {claim.index} is empty")
            )
            continue
        if not any(_claims_match(claim, candidate) for candidate in originals):
            problems.append(
                Problem(claim.index, "added_claim", f"claim not in original: {claim.text!r}")
            )
    return problems


# --- Conservative contradiction heuristics -------------------------------------------

_NEGATORS = frozenset(
    {"not", "no", "never", "none", "nobody", "nothing", "neither", "nor", "without", "hardly", "barely"}
)
_SKELETON_DROP = frozenset(
    {
        "am",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "do",
        "does",
        "did",
        "have",
        "has",
        "had",
    }
)
_CLAUSE_SPLIT = re.compile(r"\s+(?:and|but|yet)\s+|;\s*|,\s*(?:and|but|yet)\s+", re.IGNORECASE)
_EXPLICIT_CONTRADICTIONS = (
    re.compile(r"\b([a-z][a-z'-]{2,})\s+(?:and|but)\s+(?:not\s+|never\s+)\1\b", re.IGNORECASE),
    re.compile(
        r"\b(?:true\s+and\s+false|false\s+and\s+true|yes\s+and\s+no|no\s+and\s+yes)\b",
        re.IGNORECASE,
    ),
)


def _lemma(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("ing"):
        base = word[:-3]
        if len(base) > 2 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(word) > 3 and word.endswith("ed"):
        base = word[:-2]
        if len(base) > 2 and base[-1] == base[-2]:
            base = base[:-1]
        return base
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
        return word[:-1]
    return word


def _polarity_skeleton(text: str) -> tuple[tuple[str, ...], int]:
    expanded = _expand_contractions(text)
    tokens = re.findall(r"[a-z]+", expanded)
    negations = sum(1 for token in tokens if token in _NEGATORS)
    skeleton = tuple(
        _lemma(token) for token in tokens if token not in _NEGATORS and token not in _SKELETON_DROP
    )
    return skeleton, negations


def find_contradictions(text: str) -> list[Problem]:
    """Flag explicit self-contradictions conservatively.

    This only catches direct polarity inversions with the same normalized skeleton
    (usually across sentences or clauses), plus narrow "X and not X" and
    true/false-style forms. It does not detect world-knowledge contradictions.
    """
    if not isinstance(text, str) or not text.strip():
        return []
    spans = _sentence_spans(text)
    sentences = [text[start:end].strip() for start, end in spans]
    problems: list[Problem] = []
    seen: set[tuple[int, int]] = set()

    def record(index: int, other: int, skeleton: tuple[str, ...], detail: str) -> None:
        del skeleton
        key = (min(index, other), max(index, other))
        if key in seen:
            return
        seen.add(key)
        problems.append(Problem(index, "contradiction", detail))

    for index, sentence in enumerate(sentences):
        for pattern in _EXPLICIT_CONTRADICTIONS:
            match = pattern.search(sentence)
            if match:
                record(
                    index,
                    index,
                    ("explicit", match.group(0).lower()),
                    f"explicit contradiction {match.group(0)!r}",
                )

    entries: list[tuple[int, str, tuple[str, ...], int]] = []
    for index, sentence in enumerate(sentences):
        clauses = [part.strip() for part in _CLAUSE_SPLIT.split(sentence) if part.strip()]
        if len(clauses) <= 1:
            clauses = [sentence]
        for clause in clauses:
            skeleton, negations = _polarity_skeleton(clause)
            if len(skeleton) >= 1:
                entries.append((index, clause, skeleton, negations))

    for first in range(len(entries)):
        index_a, text_a, skeleton_a, neg_a = entries[first]
        for second in range(first + 1, len(entries)):
            index_b, text_b, skeleton_b, neg_b = entries[second]
            if skeleton_a != skeleton_b:
                continue
            if (neg_a > 0) == (neg_b > 0):
                continue
            if index_a == index_b:
                detail = f"self-contradiction: {text_a!r} vs {text_b!r}"
                record(index_a, index_b, skeleton_a, detail)
            else:
                detail = (
                    f"sentences {index_a + 1} and {index_b + 1} contradict: {text_a!r} vs {text_b!r}"
                )
                record(index_a, index_b, skeleton_a, detail)
    return problems


__all__ = [
    "BANNED_PHRASES",
    "DateKey",
    "FidelityReport",
    "HedgeProfile",
    "Problem",
    "certainty_class",
    "check_claims",
    "check_fidelity",
    "fidelity_report",
    "find_code_citations",
    "find_contradictions",
    "find_dates",
    "find_identifiers",
    "find_names",
    "find_numbers",
    "hedge_profile",
]
