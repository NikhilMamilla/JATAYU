"""Rule-based document-type classifier (design note section 7; W3-HK-03). Pure: text in, scores out.

Input is the VISIBLE text of the first pages, one string per page. The caller must leave out any text the scanner
found hidden: this module cannot tell, so a hidden "Statement of Account" would steer it if it were passed in
(T-CLS-08 passes only the visible text, as the caller will). Matching is case-insensitive on NFKC-normalised text
with zero-width characters removed. Digits are `[0-9]` only. No LLM, no float, nothing logged, no file name.

Scores are integer points per `DocType`: one strong cue (+40, at most one counted), supporting cues (+15 each) and
structural cues (+15 each), capped at 100. A result is ACCEPTED when the top score is at least 80 and leads the
second by at least 20 (`ACCEPT_SCORE`, `ACCEPT_MARGIN`; both PROVISIONAL, they move to config with the `scan:` block).
`decide` then compares with the officer's slot: a rule result that differs is always uncertain (the officer
confirms), and a result that is not confident is uncertain (the LLM tie-break is the Intake agent's, not here).

Cues beyond the design note's table are marked EXTENSION below: they exist because the synthetic documents print
their own titles and masked identifiers (for example "KNOW YOUR CUSTOMER (KYC) RECORD", a GSTIN as `X` marks and
four characters). They are PROVISIONAL and reviewed with the table.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: WORKING as a pure function (tests T-CLS-01..); not yet called by `IngestionService` or Intake (PLANNED).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Final, Literal

from saakshya.contracts.enums import DocType

ACCEPT_SCORE: Final = 80
ACCEPT_MARGIN: Final = 20
STRONG_POINTS: Final = 40
OTHER_POINTS: Final = 15
MAX_SCORE: Final = 100
CLASSIFIED_BY: Final = "RULE"

_ZERO_WIDTH = dict.fromkeys((0x200B, 0x200C, 0x200D, 0x2060, 0xFEFF))  # zero-width characters
_WORDS = re.compile(r"[a-z0-9]+")
_DATED_ROW = re.compile(r"^[0-9]{2}[/-][0-9]{2}[/-][0-9]{4}\b")
_PAN = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
_IFSC = re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")
_GSTIN = re.compile(r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
_GSTIN_MASKED = re.compile(r"\bX{11}[0-9A-Z]{4}\b")  # EXTENSION: what the synthetic returns print
_UDYAM = re.compile(r"\bUDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}\b")


def _has(text: str, *phrases: str) -> bool:
    return any(p in text for p in phrases)


def _word(text: str, word: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) is not None


@dataclass(frozen=True, slots=True)
class _Text:
    """The normalised text a cue looks at: `lower` for phrases, `raw` for upper-case patterns."""

    lower: str
    raw: str
    lines: tuple[str, ...]
    pages: int


Cue = Callable[[_Text], bool]


@dataclass(frozen=True, slots=True)
class _Rule:
    strong: tuple[Cue, ...]
    supporting: tuple[Cue, ...]
    structural: tuple[Cue, ...] = ()


def _phrase(*phrases: str) -> Cue:
    return lambda t: _has(t.lower, *phrases)


def _pattern(pattern: re.Pattern[str]) -> Cue:
    return lambda t: pattern.search(t.raw) is not None


def _any(*cues: Cue) -> Cue:
    return lambda t: any(c(t) for c in cues)


def _all_words(*words: str) -> Cue:
    return lambda t: all(_word(t.lower, w) for w in words)


def _table_header(t: _Text) -> bool:
    """One line with Date, a narration column, a debit column, a credit column and Balance."""
    for line in t.lines:
        if (
            _word(line, "date")
            and (_word(line, "narration") or _word(line, "particulars"))
            and (_word(line, "debit") or _word(line, "withdrawal"))
            and (_word(line, "credit") or _word(line, "deposit"))
            and _word(line, "balance")
        ):
            return True
    return False


def _dated_rows(t: _Text) -> bool:
    return sum(1 for line in t.lines if _DATED_ROW.match(line)) >= 5 and _word(t.lower, "balance")


def _tax_columns(t: _Text) -> bool:
    return _all_words("igst", "cgst", "sgst")(t)


def _section_numbers(t: _Text) -> bool:
    """Lines that start with the section numbers 3.1, 4, 5 and 6 of the return: at least three of the four."""
    starts = {line.split(maxsplit=1)[0] for line in t.lines}
    return len(starts & {"3.1", "4", "5", "6"}) >= 3


def _single_page(t: _Text) -> bool:
    return t.pages == 1


def _form_fields(t: _Text) -> bool:
    return sum(1 for line in t.lines if " : " in line) >= 4


_RULES: Final[Mapping[DocType, _Rule]] = {
    DocType.BANK_STATEMENT: _Rule(
        strong=(_phrase("statement of account", "account statement"),),
        supporting=(
            _pattern(_IFSC),
            _phrase("opening balance"),
            _phrase("closing balance"),
            _table_header,
        ),
        structural=(_dated_rows,),
    ),
    DocType.GST_RETURN_1: _Rule(
        strong=(_phrase("gstr-1", "gstr 1"),),
        supporting=(
            _any(_pattern(_GSTIN), _pattern(_GSTIN_MASKED)),
            _phrase("b2b"),
            _phrase("b2c"),
            _phrase("hsn"),
        ),
        structural=(_tax_columns,),
    ),
    DocType.GST_RETURN_3B: _Rule(
        strong=(_phrase("gstr-3b", "gstr 3b"),),
        supporting=(
            _any(_pattern(_GSTIN), _pattern(_GSTIN_MASKED)),
            _phrase("outward taxable supplies"),
            _phrase("itc", "input tax credit"),
            _phrase("integrated tax", "igst"),  # EXTENSION
        ),
        structural=(_section_numbers,),
    ),
    DocType.ITR: _Rule(
        strong=(_phrase("indian income tax return", "itr-3", "itr-4", "acknowledgement"),),
        supporting=(
            _phrase("assessment year"),
            _pattern(_PAN),
            _phrase("gross total income"),
            _phrase("44ad"),
        ),
    ),
    DocType.FINANCIAL_STATEMENTS: _Rule(
        strong=(
            _any(
                lambda t: _has(t.lower, "balance sheet") and _has(t.lower, "profit and loss"),
                _phrase("financial statements"),  # EXTENSION: the synthetic title
            ),
        ),
        supporting=(
            _phrase("schedule"),
            _phrase("revenue from operations"),
            _phrase(
                "auditor", "audit status"
            ),  # EXTENSION: "audit status" (the note has "auditor")
            _phrase("notes to accounts", "profit after tax"),  # EXTENSION: "profit after tax"
        ),
    ),
    DocType.KYC: _Rule(
        strong=(
            _phrase(
                "certificate of incorporation",
                "partnership deed",
                "know your customer",  # EXTENSION: the synthetic title
            ),
        ),
        supporting=(
            _pattern(_PAN),
            _phrase("date of birth", "date of incorporation"),
        ),
        structural=(_single_page,),
    ),
    DocType.UDYAM: _Rule(
        strong=(_phrase("udyam registration certificate"),),
        supporting=(
            _pattern(_UDYAM),
            _phrase("enterprise type", "type of enterprise"),
            _phrase("name of enterprise"),  # EXTENSION
            _phrase("nic code"),  # EXTENSION
        ),
    ),
    DocType.BUREAU_REPORT: _Rule(
        strong=(
            _phrase(
                "credit information report",
                "commercial credit report",
                "credit bureau report",  # EXTENSION: the synthetic title
            ),
        ),
        supporting=(
            _phrase("score"),
            _phrase("dpd"),
            _phrase("account summary", "number of accounts"),
        ),
    ),
    DocType.LOAN_APPLICATION: _Rule(
        strong=(_phrase("loan application"),),
        supporting=(
            _phrase("requested amount", "amount requested"),
            _phrase("tenure"),
            _phrase("purpose"),
        ),
        structural=(_form_fields,),
    ),
}

CLASSIFIABLE: Final = tuple(_RULES)
"""The types a rule exists for, in table order. Ties are broken by this order so a result never depends on a hash."""


def _normalise(pages: Sequence[str]) -> _Text:
    cleaned = [unicodedata.normalize("NFKC", page).translate(_ZERO_WIDTH) for page in pages]
    raw = "\n".join(cleaned)
    lines = tuple(" ".join(line.split()).lower() for line in raw.splitlines() if line.strip())
    raw_lines = "\n".join(" ".join(line.split()) for line in raw.splitlines())
    return _Text(
        lower=" ".join(raw.lower().split()), raw=raw_lines, lines=lines, pages=len(cleaned)
    )


def _score(rule: _Rule, text: _Text) -> int:
    points = STRONG_POINTS if any(cue(text) for cue in rule.strong) else 0
    points += OTHER_POINTS * sum(1 for cue in rule.supporting if cue(text))
    if (
        points
    ):  # a structural cue alone says nothing: one page, or a few form lines, fit any document
        points += OTHER_POINTS * sum(1 for cue in rule.structural if cue(text))
    return min(points, MAX_SCORE)


@dataclass(frozen=True, slots=True)
class Classification:
    best: DocType
    """`UNKNOWN` when no cue scored at all."""
    second: DocType | None
    confidence_pct: int
    """The top score, 0 to 100."""
    margin: int
    """Top score minus the second score."""
    scores: Mapping[DocType, int]
    accepted: bool
    """Top >= `ACCEPT_SCORE` and margin >= `ACCEPT_MARGIN`."""
    classified_by: Literal["RULE"] = "RULE"


def classify_text(pages: Sequence[str]) -> Classification:
    """Score the visible text of the first pages. Deterministic: same text, same result."""
    text = _normalise(pages)
    scores = {doc_type: _score(rule, text) for doc_type, rule in _RULES.items()}
    ranked = sorted(CLASSIFIABLE, key=lambda d: (-scores[d], CLASSIFIABLE.index(d)))
    top = scores[ranked[0]]
    if top == 0:
        return Classification(DocType.UNKNOWN, None, 0, 0, scores, accepted=False)
    runner_up = ranked[1]
    margin = top - scores[runner_up]
    return Classification(
        best=ranked[0],
        second=runner_up if scores[runner_up] > 0 else None,
        confidence_pct=top,
        margin=margin,
        scores=scores,
        accepted=top >= ACCEPT_SCORE and margin >= ACCEPT_MARGIN,
    )


UncertainReason = Literal["NO_CUE", "LOW_CONFIDENCE", "SLOT_MISMATCH"]


@dataclass(frozen=True, slots=True)
class Decision:
    doc_type: DocType
    """The type to use when `uncertain` is False; otherwise only the rule's best guess (never used silently)."""
    uncertain: bool
    """True means a `DOC_TYPE_UNCERTAIN` finding: the officer confirms the type."""
    reason: UncertainReason | None
    confidence_pct: int
    classified_by: Literal["RULE"] = "RULE"


def decide(result: Classification, slot: DocType | None) -> Decision:
    """The rule outcome against the officer's slot (design note section 7). The slot never silently overrides a
    confident result and the result never silently overrides the slot."""
    if result.best is DocType.UNKNOWN:
        return Decision(DocType.UNKNOWN, True, "NO_CUE", 0)
    if not result.accepted:
        return Decision(result.best, True, "LOW_CONFIDENCE", result.confidence_pct)
    if slot is not None and slot is not result.best:
        return Decision(result.best, True, "SLOT_MISMATCH", result.confidence_pct)
    return Decision(result.best, False, None, result.confidence_pct)
