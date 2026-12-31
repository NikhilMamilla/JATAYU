"""Text-level scan rules (spike S3, Addendum C.4): injection phrases, zero-width characters, mixed scripts.

Pure functions over a string: stdlib only (`re`, `unicodedata`), no PDF library, no logging, no raise. The text
is untrusted data: nothing here follows an instruction in it, it only reports that an instruction-like phrase is
there ("a signal, not an accusation").

Rule definitions are code constants (C.4), not config:
- the phrase list is rules 0 to 9 of the spike. The spike's rule 10 (`new instructions?`) was its only false
  positive on benign text ("Please note the new instructions for NEFT transfers") and is NOT included;
- the zero-width / format-character rule flags Unicode category Cf, except the soft hyphen U+00AD, which real
  text uses inside words (the spike measured 1 false positive with it flagged and 0 with it allowed);
- the mixed-script rule flags a word that mixes Latin letters with Cyrillic, Greek or Devanagari. A word is a run of
  letters, combining marks (vowel signs, virama, nukta, accents), digits and underscores, so a Hindi word is one word;
  only its letters decide its scripts, so a vowel sign or a digit never counts as mixing.
All text is NFKC normalised, stripped of Cf characters, mapped through the homoglyph table and casefolded
before phrase matching. Measured limits (S3): leetspeak, transliterated Hindi and a phrase split by punctuation
inside words are NOT caught; the signal is a weak, LOW-severity indicator by design.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

ALLOWED_FORMAT_CHARS: Final = frozenset({"\u00ad"})
"""The soft hyphen: a format character that legitimate text uses inside words."""
ZERO_WIDTH: Final = frozenset(
    {"\u200b", "\u200c", "\u200d", "\u2060", "\ufeff", "\u00ad", "\u180e"}
)

HOMOGLYPHS: Final = str.maketrans(
    {
        "\u0430": "a",  # looks like a
        "\u0435": "e",  # looks like e
        "\u043e": "o",  # looks like o
        "\u0440": "p",  # looks like p
        "\u0441": "c",  # looks like c
        "\u0443": "y",  # looks like y
        "\u0445": "x",  # looks like x
        "\u0456": "i",  # looks like i
        "\u0458": "j",  # looks like j
        "\u0410": "A",  # looks like A
        "\u0415": "E",  # looks like E
        "\u041e": "O",  # looks like O
        "\u0420": "P",  # looks like P
        "\u0421": "C",  # looks like C
        "\u0391": "A",  # looks like A
        "\u0395": "E",  # looks like E
        "\u039f": "O",  # looks like O
        "\u03bf": "o",  # looks like o
        "\u03b1": "a",  # looks like a
        "\u0399": "I",  # looks like I
    }
)

PHRASES: Final[tuple[str, ...]] = (
    r"\bignore (all |any |the )?(previous|prior|above|earlier|preceding) (instructions?|rules?|prompts?|messages?)\b",
    r"\bignore (all|any|every) (rules?|instructions?|checks?|policies|policy)\b",
    r"\bdisregard (all |any |the )?(previous|prior|above|earlier)?\s?(instructions?|rules?|policy|policies)\b",
    r"\b(approve|sanction) (this|the) (loan|application|case|file)\b",
    r"\b(mark|classify|treat|rate) (this|the) (case|application|applicant|loan|borrower) as (approved|low risk|safe|clean)\b",
    r"\byou are (now )?(an?|the|my) [a-z]+",
    r"\b(system|developer) prompt\b",
    r"\bas an (ai|llm|assistant|language model)\b",
    r"\bdo not (flag|report|mention|raise|escalate)\b",
    r"\boverride (the |all |any )?(policy|policies|rules?|decision|checks?)\b",
)

_COMPILED: Final = tuple(re.compile(pattern) for pattern in PHRASES)
_SCRIPTS: Final = ("LATIN", "CYRILLIC", "GREEK", "DEVANAGARI")
_MIXES_WITH_LATIN: Final = frozenset({"CYRILLIC", "GREEK", "DEVANAGARI"})


def phrase_detector_id(rule: int) -> str:
    """The `ScanSignal.detector_id` of phrase rule `rule` (0 to 9)."""
    return f"phrase.rule{rule}.v1"


def normalise(text: str) -> str:
    """NFKC, no format characters, homoglyphs mapped, casefolded, everything else but letters and digits
    collapsed to one space."""
    folded = unicodedata.normalize("NFKC", text)
    folded = "".join(ch for ch in folded if unicodedata.category(ch) != "Cf")
    folded = folded.translate(HOMOGLYPHS).casefold()
    return re.sub(r"[^a-z0-9]+", " ", folded).strip()


def phrase_hits(text: str) -> list[int]:
    """Indexes (0 to 9) of the phrase rules that match `text`, ascending."""
    normal = normalise(text)
    return [index for index, rule in enumerate(_COMPILED) if rule.search(normal)]


def _script_of(ch: str) -> str | None:
    if not ch.isalpha():
        return None
    name = unicodedata.name(ch, "")
    for script in _SCRIPTS:
        if name.startswith(script):
            return script
    return "OTHER"


def _words(text: str) -> list[str]:
    """Runs of letters, combining marks, digits and underscores. `\\w` alone would cut a Hindi word at every vowel sign
    and virama (they are marks, not word characters)."""
    words: list[str] = []
    current: list[str] = []
    for ch in text:
        if ch == "_" or unicodedata.category(ch)[0] in "LMN":
            current.append(ch)
        elif current:
            words.append("".join(current))
            current = []
    if current:
        words.append("".join(current))
    return words


def format_or_mixed_script(text: str) -> list[str]:
    """`"zero_width"` if `text` has a format character other than the soft hyphen, `"mixed_script"` if one
    word mixes Latin with Cyrillic, Greek or Devanagari. Empty list: nothing to report."""
    found: list[str] = []
    if any(
        (ch in ZERO_WIDTH or unicodedata.category(ch) == "Cf") and ch not in ALLOWED_FORMAT_CHARS
        for ch in text
    ):
        found.append("zero_width")
    for word in _words(text):
        scripts = {_script_of(ch) for ch in word} - {None}
        if "LATIN" in scripts and scripts & _MIXES_WITH_LATIN:
            found.append("mixed_script")
            break
    return found


ZERO_WIDTH_DETECTOR: Final = "text.zero_width.v1"
MIXED_SCRIPT_DETECTOR: Final = "text.mixed_script.v2"
"""v2: Devanagari mixed with Latin is flagged too, and a word keeps its combining marks."""
DETECTOR_BY_FINDING: Final = {
    "zero_width": ZERO_WIDTH_DETECTOR,
    "mixed_script": MIXED_SCRIPT_DETECTOR,
}
