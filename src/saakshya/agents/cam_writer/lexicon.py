"""Word lists used by the CAM verifier. Data only, no logic.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 1).

Every list here has its own test (tests/cam/test_lexicon.py). The lists are deliberately blunt:
if a template needs one of these words, the template is wrong, not the list. Known cost: the
plain word "one" and the words "first"/"second" are banned, so templates must avoid them
("a single", "initial", "next"). "may" is NOT banned as a month because it is a common verb.
"""

from __future__ import annotations

from typing import Final

_UNITS: Final = [
    "zero",
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]
_TENS: Final = ["thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_SCALES: Final = [
    "hundred",
    "thousand",
    "lakh",
    "crore",
    "million",
    "billion",
    "trillion",
    "dozen",
    "half",
    "hundreds",
    "thousands",
    "lakhs",
    "crores",
    "millions",
    "billions",
    "dozens",
]
_ORDINALS: Final = [
    "first",
    "second",
    "third",
    "fourth",
    "fifth",
    "sixth",
    "seventh",
    "eighth",
    "ninth",
    "tenth",
    "eleventh",
    "twelfth",
    "thirteenth",
    "fourteenth",
    "fifteenth",
    "sixteenth",
    "seventeenth",
    "eighteenth",
    "nineteenth",
    "twentieth",
    "thirtieth",
    "fortieth",
    "fiftieth",
    "sixtieth",
    "seventieth",
    "eightieth",
    "ninetieth",
    "hundredth",
    "thousandth",
]
_FRACTIONS: Final = ["once", "twice", "thrice", "double", "triple", "quarter", "quarters", "tens"]

NUMBER_WORDS: Final[frozenset[str]] = frozenset(_UNITS + _TENS + _SCALES + _ORDINALS + _FRACTIONS)

CURRENCY_SYMBOLS: Final[frozenset[str]] = frozenset("₹$€£¥₨")
CURRENCY_WORDS: Final[frozenset[str]] = frozenset(
    {"rs", "inr", "usd", "eur", "gbp", "rupee", "rupees", "dollar", "dollars", "paise", "paisa"}
)
PERCENT_WORDS: Final[frozenset[str]] = frozenset(
    {"percent", "percentage", "percentages", "pct", "bps", "bp", "permille"}
)
PERCENT_SYMBOLS: Final[frozenset[str]] = frozenset("%‰‱")

MONTH_NAMES: Final[frozenset[str]] = frozenset(
    {
        "january", "february", "march", "april", "june", "july", "august", "september",
        "october", "november", "december",
        "jan", "feb", "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec",
    }
)  # fmt: skip
WEEKDAY_NAMES: Final[frozenset[str]] = frozenset(
    {"monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"}
)
DATE_WORDS: Final[frozenset[str]] = (
    MONTH_NAMES | WEEKDAY_NAMES | frozenset({"fy", "ay", "h1", "h2", "q1", "q2", "q3", "q4"})
)

DECISION_STEMS: Final[tuple[str, ...]] = ("approv", "sanction", "disburs")
"""Words starting with these stems are decision-like and forbidden outside the allow-list."""

DECISION_ALLOWED_CLAIM_CODES: Final[frozenset[str]] = frozenset({"CLAIM_PROPOSAL"})
"""The only claim whose sentence may contain a decision-like word. Even then the sentence must
contain the word 'recommend' (it is a recommendation to the officer, never a decision)."""
RECOMMEND_STEM: Final = "recommend"

ALLOWED_PUNCTUATION: Final[frozenset[str]] = frozenset(" .,;:'\"()-/&!?\n")
"""Besides ASCII letters and digits, these are the only characters a sentence may contain (after
NFKC normalisation). Curly quotes, dashes, currency signs and look-alike letters from other
scripts are therefore rejected, which also stops them dodging the word lists."""

MAX_SENTENCE_CHARS: Final = 600
