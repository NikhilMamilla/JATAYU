"""Pure identity checks for the Credit-Risk agent: PAN / GSTIN / Udyam structure and name comparison.

Owner: Rishith. No I/O, no LLM, no registry lookup. STRUCTURE ONLY, by design:
- PAN: structure + holder-type letter; no Income Tax registry lookup (production item).
- GSTIN: structure + state code + embedded PAN; the check character is NOT validated, because the PoC's synthetic GSTINs
  are invented to FAIL the real checksum so no real business is ever implied ("checksum validation is a production item").
- Udyam: the format printed on the certificate; no portal lookup.
Sources (checked 1 Dec 2026) are cited in docs/architecture/scoring/credit_risk_design.md section 2.
Inputs are canonicalised only by trimming surrounding whitespace and upper-casing ASCII; any non-ASCII character
(e.g. a Cyrillic look-alike letter) makes an identifier invalid instead of being "repaired".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

# 4th character of a PAN = status of the holder (Income Tax Department FAQ; Protean PAN article). Source-verified only.
PAN_HOLDER_TYPES: dict[str, str] = {
    "P": "Individual",
    "C": "Company",
    "H": "Hindu Undivided Family",
    "F": "Firm / LLP",
    "A": "Association of Persons",
    "T": "Trust",
    "B": "Body of Individuals",
    "L": "Local Authority",
    "J": "Artificial Juridical Person",
    "G": "Government",
}
# GST state codes 01-38 and 97 (Other Territory). 99 is excluded: sources disagree on its meaning (Centre Jurisdiction /
# other country) and it is implausible for an MSME applicant; revisit if a real case needs it.
GST_STATE_CODES: frozenset[str] = frozenset({f"{n:02d}" for n in range(1, 39)} | {"97"})

_PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_GSTIN_RE = re.compile(
    r"^(?P<state>[0-9]{2})(?P<pan>[A-Z]{5}[0-9]{4}[A-Z])(?P<entity>[1-9A-Z])Z(?P<check>[0-9A-Z])$"
)
_UDYAM_RE = re.compile(r"^UDYAM-[A-Z]{2}-[0-9]{2}-[0-9]{7}$")


@dataclass(frozen=True)
class IdCheck:
    """Result of a structure check. `reason` is a stable machine code (for Finding params), never prose."""

    valid: bool
    canonical: str | None
    reason: Literal[
        "OK",
        "EMPTY",
        "NON_ASCII",
        "BAD_LENGTH",
        "BAD_PATTERN",
        "UNKNOWN_HOLDER_TYPE",
        "UNKNOWN_STATE_CODE",
        "EMBEDDED_PAN_INVALID",
        "EMBEDDED_PAN_MISMATCH",
    ]
    detail: str | None = None  # e.g. the PAN holder type or the GST state code


def _canonical(text: str) -> tuple[str | None, IdCheck | None]:
    value = text.strip(" \t\r\n")
    if not value:
        return None, IdCheck(False, None, "EMPTY")
    if not value.isascii():
        return None, IdCheck(False, None, "NON_ASCII")
    return value.upper(), None


def check_pan(text: str) -> IdCheck:
    """`AAAAA9999A` with a known holder-type letter in position 4."""
    value, failure = _canonical(text)
    if failure is not None or value is None:
        return failure or IdCheck(False, None, "EMPTY")
    if len(value) != 10:
        return IdCheck(False, value, "BAD_LENGTH")
    if not _PAN_RE.fullmatch(value):
        return IdCheck(False, value, "BAD_PATTERN")
    holder = PAN_HOLDER_TYPES.get(value[3])
    if holder is None:
        return IdCheck(False, value, "UNKNOWN_HOLDER_TYPE")
    return IdCheck(True, value, "OK", holder)


def check_gstin(text: str, applicant_pan: str | None = None) -> IdCheck:
    """15 characters: state code (01-38, 97) + PAN + entity number (1-9, A-Z) + 'Z' + check character (NOT verified).
    With `applicant_pan`, the embedded PAN must equal it (rule: the PAN inside the GSTIN is the applicant's PAN)."""
    value, failure = _canonical(text)
    if failure is not None or value is None:
        return failure or IdCheck(False, None, "EMPTY")
    if len(value) != 15:
        return IdCheck(False, value, "BAD_LENGTH")
    match = _GSTIN_RE.fullmatch(value)
    if match is None:
        return IdCheck(False, value, "BAD_PATTERN")
    if match["state"] not in GST_STATE_CODES:
        return IdCheck(False, value, "UNKNOWN_STATE_CODE", match["state"])
    embedded = check_pan(match["pan"])
    if not embedded.valid:
        return IdCheck(False, value, "EMBEDDED_PAN_INVALID")
    if applicant_pan is not None:
        applicant = check_pan(applicant_pan)
        if not applicant.valid or applicant.canonical != embedded.canonical:
            return IdCheck(False, value, "EMBEDDED_PAN_MISMATCH")
    return IdCheck(True, value, "OK", match["state"])


def check_udyam(text: str) -> IdCheck:
    """`UDYAM-XX-00-0000000` (19 characters) as on the Udyam portal. `UDYAM-I-` (Udyam Assist) numbers are out of scope."""
    value, failure = _canonical(text)
    if failure is not None or value is None:
        return failure or IdCheck(False, None, "EMPTY")
    if len(value) != 19:
        return IdCheck(False, value, "BAD_LENGTH")
    if not _UDYAM_RE.fullmatch(value):
        return IdCheck(False, value, "BAD_PATTERN")
    return IdCheck(True, value, "OK", value[6:8])


# ---------------------------------------------------------------- names
HONORIFICS: frozenset[str] = frozenset(
    {"MR", "MRS", "MS", "MISS", "DR", "SHRI", "SRI", "SMT", "KUMARI", "MESSRS"}
)
# Legal-form words, mapped to a form so that "PVT LTD" and "PRIVATE LIMITED" compare equal but "LLP" and "PVT LTD" do not.
_LEGAL_FORMS: dict[tuple[str, ...], str] = {
    ("PRIVATE", "LIMITED"): "PRIVATE_LIMITED",
    ("PVT", "LTD"): "PRIVATE_LIMITED",
    ("PVT", "LIMITED"): "PRIVATE_LIMITED",
    ("PRIVATE", "LTD"): "PRIVATE_LIMITED",
    ("LIMITED",): "LIMITED",
    ("LTD",): "LIMITED",
    ("LLP",): "LLP",
}
_NON_ALNUM = re.compile(r"[^0-9A-Z]+")


@dataclass(frozen=True)
class NormalisedName:
    tokens: tuple[str, ...]
    legal_form: str | None


def normalise_name(text: str) -> NormalisedName:
    """Uppercase, unify width (NFKC), strip punctuation, drop honorifics and a trailing legal form, collapse spaces.
    Raises ValueError when nothing usable is left (the caller treats that as a missing name, not a mismatch)."""
    folded = unicodedata.normalize("NFKC", text).upper().replace("M/S", " ")
    tokens = [t for t in _NON_ALNUM.sub(" ", folded).split() if t not in HONORIFICS]
    legal_form: str | None = None
    for words, form in sorted(_LEGAL_FORMS.items(), key=lambda item: -len(item[0])):
        if len(tokens) > len(words) and tuple(tokens[-len(words) :]) == words:
            tokens = tokens[: -len(words)]
            legal_form = form
            break
    if not tokens:
        raise ValueError("name has no usable words after normalisation")
    return NormalisedName(tuple(tokens), legal_form)


NameOutcome = Literal["MATCH", "POSSIBLE", "MISMATCH"]
NameReason = Literal[
    "SAME", "SPACING", "INITIALS", "SPELLING", "EXTRA_WORD", "LEGAL_FORM_DIFFERS", "DIFFERENT"
]


@dataclass(frozen=True)
class NameComparison:
    outcome: NameOutcome
    reason: NameReason


def _one_edit_apart(a: str, b: str) -> bool:
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b, strict=True)) == 1
    short, long_ = (a, b) if len(a) < len(b) else (b, a)
    return any(long_[:i] + long_[i + 1 :] == short for i in range(len(long_)))


def _initials_compatible(a: tuple[str, ...], b: tuple[str, ...]) -> bool:
    """Same length, every word equal or one side is the single-letter initial of the other."""
    if len(a) != len(b):
        return False
    return all(
        x == y or (len(x) == 1 and y.startswith(x)) or (len(y) == 1 and x.startswith(y))
        for x, y in zip(a, b, strict=True)
    )


def compare_names(left: str, right: str) -> NameComparison:
    """MATCH (same words; spacing-only difference), POSSIBLE (initials, one-letter spelling difference, one extra word,
    different legal form) or MISMATCH. POSSIBLE is never upgraded to MATCH: an officer must look (OVERRIDABLE objection).
    Word ORDER differences count as the same words ("KUMAR RAMESH" = "RAMESH KUMAR"), as Indian documents vary in order."""
    a, b = normalise_name(left), normalise_name(right)
    forms_differ = (
        a.legal_form is not None and b.legal_form is not None and a.legal_form != b.legal_form
    )
    if sorted(a.tokens) == sorted(b.tokens) or "".join(a.tokens) == "".join(b.tokens):
        if forms_differ:
            return NameComparison("POSSIBLE", "LEGAL_FORM_DIFFERS")
        return NameComparison(
            "MATCH", "SAME" if sorted(a.tokens) == sorted(b.tokens) else "SPACING"
        )
    if _initials_compatible(a.tokens, b.tokens):
        return NameComparison("POSSIBLE", "INITIALS")
    if len(a.tokens) == len(b.tokens):
        diffs = [(x, y) for x, y in zip(a.tokens, b.tokens, strict=True) if x != y]
        if (
            len(diffs) == 1
            and _one_edit_apart(*diffs[0])
            and min(len(diffs[0][0]), len(diffs[0][1])) >= 4
        ):
            return NameComparison("POSSIBLE", "SPELLING")
    shorter, longer = sorted((set(a.tokens), set(b.tokens)), key=len)
    if len(shorter) >= 2 and shorter < longer and len(longer - shorter) == 1:
        return NameComparison("POSSIBLE", "EXTRA_WORD")
    return NameComparison("MISMATCH", "DIFFERENT")
