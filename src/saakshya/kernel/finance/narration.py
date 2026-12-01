"""kernel.finance.narration: versioned narration rules (shared by Cash-Flow and Fraud).

Owner: Sathwik
Allowed imports: the standard library (``re``, ``unicodedata``).
Status: RULES v1, PARTIAL (Fri 4 Dec 2026): cash, reversal/refund, loan disbursal, interest.
Bounce/return, EMI and salary rules follow (Sat 5 Dec / spike F4).

Rules
- Patterns run on a NORMALISED narration: uppercase, every control or non-printable character
  (NUL, newline, tab...) replaced by a space, whitespace collapsed, at most 512 characters.
- Word boundaries everywhere, so a company called CASHEW TRADERS is not a cash deposit and a
  person called EMILY is not an EMI.
- No Unicode folding: a Cyrillic or full-width look-alike letter does NOT match the ASCII word.
  Bank narrations are ASCII; a look-alike is treated as "not this rule", never as a match.
- No floats, no fuzzy scores. A rule matches or it does not.
These patterns are modelled on commonly seen Indian bank narration styles and have been tested
only on synthetic text. Validation on real bank statements is future work.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

RULES_VERSION: Final = 1
MAX_NARRATION_CHARS: Final = 512
_WHITESPACE: Final = re.compile(r"\s+")


def _clean_char(ch: str) -> str:
    category = unicodedata.category(ch)
    if (
        category == "Cf"
    ):  # zero-width and other format characters: delete, so "CA\u200bSH" is "CASH"
        return ""
    if category.startswith(("C", "Z")):  # NUL, newline, tab, other controls and separators
        return " "
    return ch


def normalise_narration(text: str) -> str:
    """Uppercase, delete format characters, turn controls into spaces, collapse spaces, cap length.

    Format characters (zero-width space/joiner) are deleted rather than turned into spaces, so
    inserting one inside a keyword cannot hide it from a rule.
    """
    cleaned = "".join(_clean_char(ch) for ch in text[: MAX_NARRATION_CHARS * 4])
    return _WHITESPACE.sub(" ", cleaned).strip().upper()[:MAX_NARRATION_CHARS]


def _rule(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.ASCII)


CASH_DEPOSIT: Final = _rule(r"\b(?:CASH\s*DEP(?:OSIT)?|CSH\s*DEP|BY\s+CASH|CASH\s+CR|CDM)\b")
REVERSAL: Final = _rule(r"\b(?:REV|REVERSAL|REVERSED|REFUND|REFUNDED)\b")
LOAN_DISBURSAL: Final = _rule(r"\b(?:LOAN\s+DISB[A-Z]*|DISBURSAL|DISBURSEMENT|DISBURSED)\b")
INTEREST_CREDIT: Final = _rule(
    r"\b(?:INT\.?\s*PD|INT\s+PAID|INTEREST\s+(?:CREDIT|PAID|CR)|SB\s+INT|CR\s+INT)\b"
)


def matches(rule: re.Pattern[str], narration: str) -> bool:
    """True if the rule matches the narration after normalisation (idempotent on normalised text)."""
    return rule.search(normalise_narration(narration)) is not None
