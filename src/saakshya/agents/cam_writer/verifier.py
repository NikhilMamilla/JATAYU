"""CAM citation verifier core (D6). Pure. Imports only the standard library.

Owner: Saket. Status: IMPLEMENTED (Week 1). This is a SAFETY CONTROL: never loosen a check to
make a test pass; fix the cause.

A CAM sentence is `text_with_placeholders` such as "Average balance is {{ABB}}, which is steady."
`check_sentence` runs every check below and returns ALL failing reason codes. Any failure means the
sentence is deleted by the caller.

V1 maps to at least one claim id, and every claim id exists
V2 sentence ev ids are a subset of the union of its claims' ev ids (no extra citations); non-empty
   unless every claim is a MISSING-basis claim
V3 every cited ev id resolves inside THIS case (resolver); a resolver error counts as failure
V4 placeholders used are declared by the claims; every declared one appears exactly once
V5 no numerals, number words, currency, percent or date words outside placeholders
V6 no unknown or malformed braces
V7 non-empty, bounded length, only allowed characters, no decision words outside the allow-list
V8 no markup or links (HTML, markdown, URLs) in LLM-origin text
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Final, Literal

from saakshya.agents.cam_writer import lexicon

PLACEHOLDER_RE: Final = re.compile(r"\{\{([^{}]*)\}\}")
PLACEHOLDER_NAME_RE: Final = re.compile(r"^[A-Z][A-Z0-9_]{0,39}$")
_WORD_RE: Final = re.compile(r"[a-z0-9]+")
_URL_RE: Final = re.compile(r"(https?:|www\.|javascript:|data:|mailto:|ftp:)", re.IGNORECASE)
_ENTITY_RE: Final = re.compile(r"&#?[a-z0-9]+;", re.IGNORECASE)
_MD_LINK_RE: Final = re.compile(r"\]\s*\(")
_MARKUP_CHARS: Final = frozenset("<>`[]|\\")

Origin = Literal["TEMPLATE", "LLM"]


class ReasonCode(StrEnum):
    V1_NO_CLAIM = "V1_NO_CLAIM"
    V1_UNKNOWN_CLAIM = "V1_UNKNOWN_CLAIM"
    V2_EV_NOT_SUBSET = "V2_EV_NOT_SUBSET"
    V2_EV_EMPTY = "V2_EV_EMPTY"
    V3_UNRESOLVED_EV = "V3_UNRESOLVED_EV"
    V3_RESOLVER_ERROR = "V3_RESOLVER_ERROR"
    V4_UNDECLARED_PLACEHOLDER = "V4_UNDECLARED_PLACEHOLDER"
    V4_MISSING_PLACEHOLDER = "V4_MISSING_PLACEHOLDER"
    V4_DUPLICATE_PLACEHOLDER = "V4_DUPLICATE_PLACEHOLDER"
    V5_NUMERAL = "V5_NUMERAL"
    V5_NUMBER_WORD = "V5_NUMBER_WORD"
    V5_CURRENCY = "V5_CURRENCY"
    V5_PERCENT = "V5_PERCENT"
    V5_DATE_WORD = "V5_DATE_WORD"
    V6_STRAY_BRACES = "V6_STRAY_BRACES"
    V7_EMPTY = "V7_EMPTY"
    V7_TOO_LONG = "V7_TOO_LONG"
    V7_DISALLOWED_CHARS = "V7_DISALLOWED_CHARS"
    V7_DECISION_WORD = "V7_DECISION_WORD"
    V8_MARKUP = "V8_MARKUP"


@dataclass(frozen=True)
class VerifyResult:
    ok: bool
    reasons: tuple[ReasonCode, ...]


class RenderError(ValueError):
    """Rendering failed (unknown placeholder or an unsafe value). The sentence must be deleted."""


def _skeleton(text: str) -> str:
    """The text with every `{{...}}` token replaced by a space: only prose is left to inspect."""
    return PLACEHOLDER_RE.sub(" ", text)


def _normalise(text: str) -> str:
    """NFKC (full-width digits become ASCII), drop invisible format characters, lower-case."""
    folded = unicodedata.normalize("NFKC", text)
    visible = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    return visible.casefold()


def _has_numeral(text: str) -> bool:
    """True if any character is a digit of any script, a numeric symbol or a numeral letter."""
    return any(
        ch.isdigit() or ch.isnumeric() or unicodedata.category(ch) in {"Nd", "Nl", "No"}
        for ch in text
    )


def _check_numbers(prose: str) -> list[ReasonCode]:
    reasons: list[ReasonCode] = []
    norm = _normalise(prose)
    if _has_numeral(prose) or _has_numeral(unicodedata.normalize("NFKC", prose)):
        reasons.append(ReasonCode.V5_NUMERAL)
    words = set(_WORD_RE.findall(norm))
    if words & lexicon.NUMBER_WORDS:
        reasons.append(ReasonCode.V5_NUMBER_WORD)
    if (set(norm) & lexicon.CURRENCY_SYMBOLS) or (words & lexicon.CURRENCY_WORDS):
        reasons.append(ReasonCode.V5_CURRENCY)
    if (
        (set(norm) & lexicon.PERCENT_SYMBOLS)
        or (words & lexicon.PERCENT_WORDS)
        or "per cent" in norm
    ):
        reasons.append(ReasonCode.V5_PERCENT)
    if words & lexicon.DATE_WORDS:
        reasons.append(ReasonCode.V5_DATE_WORD)
    return reasons


def _check_prose(prose: str, *, allow_decision_words: bool, origin: Origin) -> list[ReasonCode]:
    reasons: list[ReasonCode] = []
    stripped = prose.strip()
    if not stripped:
        reasons.append(ReasonCode.V7_EMPTY)
    folded = unicodedata.normalize("NFKC", prose)
    if not all(
        ch.isascii() and (ch.isalnum() or ch in lexicon.ALLOWED_PUNCTUATION) for ch in prose
    ):
        reasons.append(ReasonCode.V7_DISALLOWED_CHARS)
    norm = _normalise(prose)
    words = _WORD_RE.findall(norm)
    has_decision_word = any(w.startswith(lexicon.DECISION_STEMS) for w in words)
    if has_decision_word and not (allow_decision_words and lexicon.RECOMMEND_STEM in norm):
        reasons.append(ReasonCode.V7_DECISION_WORD)
    if origin == "LLM" and (
        _MARKUP_CHARS & set(folded)
        or _URL_RE.search(folded)
        or _ENTITY_RE.search(folded)
        or _MD_LINK_RE.search(folded)
    ):
        reasons.append(ReasonCode.V8_MARKUP)
    return reasons


def check_sentence(
    text_with_placeholders: str,
    claim_placeholders: Mapping[str, str],
    claim_ids: Sequence[str],
    sentence_ev_ids: Sequence[str],
    claim_ev_ids_by_claim: Mapping[str, frozenset[str]],
    resolver: Callable[[str], bool],
    *,
    missing_basis_claim_ids: frozenset[str] = frozenset(),
    allow_decision_words: bool = False,
    origin: Origin = "LLM",
) -> VerifyResult:
    """Run checks V1..V8. `ok` is True only if no check failed. Never raises.

    `claim_placeholders` holds the placeholders of the mapped claims (name -> code-formatted
    value); every one of them is required exactly once. `missing_basis_claim_ids` marks claims
    whose basis is MISSING (they may have no evidence). `allow_decision_words` is set by the
    caller only when a mapped claim code is in `lexicon.DECISION_ALLOWED_CLAIM_CODES`.
    `origin` defaults to the strictest value, so markup is checked unless the caller says
    TEMPLATE.
    """
    reasons: list[ReasonCode] = []

    # V1
    if not claim_ids:
        reasons.append(ReasonCode.V1_NO_CLAIM)
    unknown_claims = [c for c in claim_ids if c not in claim_ev_ids_by_claim]
    if unknown_claims:
        reasons.append(ReasonCode.V1_UNKNOWN_CLAIM)

    # V2
    allowed_ev: set[str] = set()
    for cid in claim_ids:
        allowed_ev |= claim_ev_ids_by_claim.get(cid, frozenset())
    if not set(sentence_ev_ids) <= allowed_ev:
        reasons.append(ReasonCode.V2_EV_NOT_SUBSET)
    only_missing = bool(claim_ids) and all(c in missing_basis_claim_ids for c in claim_ids)
    if not sentence_ev_ids and not only_missing:
        reasons.append(ReasonCode.V2_EV_EMPTY)

    # V3
    for ev_id in sentence_ev_ids:
        try:
            resolved = resolver(ev_id)
        except Exception:  # resolver failure must fail closed, never crash the CAM run
            reasons.append(ReasonCode.V3_RESOLVER_ERROR)
            break
        if not resolved:
            reasons.append(ReasonCode.V3_UNRESOLVED_EV)
            break

    # V4 and V6
    used = PLACEHOLDER_RE.findall(text_with_placeholders)
    if any(
        not PLACEHOLDER_NAME_RE.fullmatch(name) or name not in claim_placeholders for name in used
    ):
        reasons.append(ReasonCode.V4_UNDECLARED_PLACEHOLDER)
    for name in claim_placeholders:
        count = used.count(name)
        if count == 0:
            reasons.append(ReasonCode.V4_MISSING_PLACEHOLDER)
            break
    if any(used.count(name) > 1 for name in claim_placeholders):
        reasons.append(ReasonCode.V4_DUPLICATE_PLACEHOLDER)
    prose = _skeleton(text_with_placeholders)
    if "{" in prose or "}" in prose:
        reasons.append(ReasonCode.V6_STRAY_BRACES)

    # V5, V7, V8
    reasons.extend(_check_numbers(prose))
    if len(text_with_placeholders) > lexicon.MAX_SENTENCE_CHARS:
        reasons.append(ReasonCode.V7_TOO_LONG)
    reasons.extend(_check_prose(prose, allow_decision_words=allow_decision_words, origin=origin))

    unique = tuple(dict.fromkeys(reasons))
    return VerifyResult(ok=not unique, reasons=unique)


def render(text_with_placeholders: str, claim_placeholders: Mapping[str, str]) -> str:
    """Fill `{{NAME}}` tokens from code-formatted values. Raises `RenderError` on any problem.

    Single pass: inserted values are never re-scanned. A value containing braces is refused, so
    the output can never contain a placeholder or a stray brace, and rendering twice is a no-op.
    """

    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in claim_placeholders:
            raise RenderError(f"unknown placeholder {name!r}")
        value = claim_placeholders[name]
        if "{" in value or "}" in value:
            raise RenderError(f"value for {name!r} contains braces")
        return value

    rendered = PLACEHOLDER_RE.sub(fill, text_with_placeholders)
    if "{" in rendered or "}" in rendered:
        raise RenderError("stray braces after rendering")
    return rendered
