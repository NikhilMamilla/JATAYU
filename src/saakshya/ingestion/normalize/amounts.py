"""Printed amount text -> integer paise, or a refusal. Exact, no float, never rescales a unit.

`parse_amount` is a pure function over a string: no I/O, no clock, no logging, and it never raises.
It reads what the page printed and nothing else. Anything it cannot read in exactly one way is refused
with a code from `contracts.ERROR_CATALOGUE`, never guessed (P3 fail closed, decision Q8):

- E-ING-008 (ambiguous): `1.234,56`, a comma after the decimal point, not exactly two decimals,
  grouping that is neither Indian (12,34,567) nor Western (1,234,567), two sign markers, a character
  outside the allowed set (full-width digits included: they are refused, not normalised).
- E-ING-007 (not rupees): a currency marker other than INR, Rs. or the rupee sign.
- E-ING-010 (field invalid): empty text, or a magnitude above the contract's 10**15 paise.

Accepted forms: `1,23,456.78`, `1234567.89`, `1,234,567.89`, `12,345`, `Rs. 1,000.00`, `-1,000.00`,
`(1,000.00)`, `1,000.00 Dr`, `1,000.00 Cr`, `1,000.00(Cr)`. The sign marker is returned as written; what it means (a
debit, an overdraft) is decided by the layout profile, not here. The unit is always rupees (`INR`):
"lakh" and "crore" words are not understood and are refused, so a unit is never rescaled.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from saakshya.contracts import ERROR_CATALOGUE

NON_INR_CODE: str = ERROR_CATALOGUE["E-ING-007"].code
AMBIGUOUS_CODE: str = ERROR_CATALOGUE["E-ING-008"].code
FIELD_INVALID_CODE: str = ERROR_CATALOGUE["E-ING-010"].code

MAX_PAISE = 10**15

SignMarker = Literal["NONE", "MINUS", "PARENS", "DR", "CR"]

DETAIL_EMPTY = "the amount is empty"
DETAIL_AMBIGUOUS = "the amount can be read in more than one way"
DETAIL_NON_INR = "the amount is not in Indian rupees"
DETAIL_TOO_LARGE = "the amount is larger than the largest allowed amount"

_CURRENCY_OTHER = re.compile(r"(?i)(?:\busd\b|\beur\b|\bgbp\b|\baed\b|\bsgd\b|\bjpy\b|[$€£¥])")
_PREFIX_INR = re.compile(r"(?i)^(?:₹|rs\.?|inr)\s*")
_SUFFIX_MARKER = re.compile(r"(?i)\s*(?:\((?P<in>dr|cr)\)|(?P<bare>dr|cr)\.?)$")
_NUMBER = re.compile(
    r"^(?P<int>[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}|[0-9]+)(?:\.(?P<dec>[0-9]{2}))?$"
)


@dataclass(frozen=True, slots=True)
class AmountValue:
    magnitude_paise: int
    """Always >= 0. The sign, if any, is in `sign_marker`."""
    sign_marker: SignMarker
    unit_as_written: Literal["INR"] = "INR"


@dataclass(frozen=True, slots=True)
class AmountResult:
    value: AmountValue | None
    error_code: str | None
    detail: str

    @property
    def ok(self) -> bool:
        return self.value is not None


def _refuse(code: str, detail: str) -> AmountResult:
    return AmountResult(value=None, error_code=code, detail=detail)


def parse_amount(text: str) -> AmountResult:
    """Read one printed amount. See the module docstring for what is accepted and refused."""
    body = text.strip()
    if not body:
        return _refuse(FIELD_INVALID_CODE, DETAIL_EMPTY)
    prefix = _PREFIX_INR.match(body)
    if prefix:
        body = body[prefix.end() :]
    if _CURRENCY_OTHER.search(body):
        return _refuse(NON_INR_CODE, DETAIL_NON_INR)

    markers: list[SignMarker] = []
    suffix = _SUFFIX_MARKER.search(body)
    if suffix:
        written = suffix.group("in") or suffix.group("bare")
        markers.append("DR" if written.lower() == "dr" else "CR")
        body = body[: suffix.start()]
    body = body.strip()
    if body.startswith("(") and body.endswith(")"):
        markers.append("PARENS")
        body = body[1:-1].strip()
    if body.startswith("-"):
        markers.append("MINUS")
        body = body[1:].strip()
    if len(markers) > 1:
        return _refuse(AMBIGUOUS_CODE, DETAIL_AMBIGUOUS)

    match = _NUMBER.match(body)
    if match is None or not body.isascii():
        return _refuse(AMBIGUOUS_CODE, DETAIL_AMBIGUOUS)
    rupees = int(match.group("int").replace(",", ""))
    paise = rupees * 100 + int(match.group("dec") or 0)
    if paise > MAX_PAISE:
        return _refuse(FIELD_INVALID_CODE, DETAIL_TOO_LARGE)
    marker: SignMarker = markers[0] if markers else "NONE"
    return AmountResult(AmountValue(paise, marker), None, "ok")


def balance_paise(value: AmountValue) -> int:
    """A printed balance as a signed integer: a minus sign, parentheses or `Dr` mean negative
    (an overdraft); `Cr` and no marker mean positive."""
    negative = value.sign_marker in ("MINUS", "PARENS", "DR")
    return -value.magnitude_paise if negative else value.magnitude_paise
