"""Monetary types. Money is integer paise; ratios and parsed amounts are `Decimal`, serialised
as strings. No `float` anywhere in this module (enforced by tests/contracts/test_no_float.py).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`MetricStatus` lives in `enums.py` only, not here, per DECISIONS_LOG 2026-12-01 (the master prompt
mentions it in both places; `enums.py` wins) — this file intentionally does not define it.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

Paise = Annotated[int, Field(ge=0, strict=True)]
"""Non-negative integer paise. A genuinely signed amount uses a plain `int` field named
`*_signed_paise` instead of this alias (architecture.md 5.6; master.md 7.1)."""

DecimalAsString = Annotated[
    Decimal, PlainSerializer(lambda d: str(d), return_type=str, when_used="json")
]
"""Any `Decimal` that must serialise to JSON as a string, never a float. The quantisation point
for a specific metric is decided by kernel/finance, not here."""

Ratio = DecimalAsString
"""A `Decimal` ratio or percentage-as-decimal, serialised as a string."""

UnitAsWritten = Literal["INR", "THOUSAND", "LAKH", "CRORE", "UNKNOWN"]
"""The unit a parser believed an amount was written in, before normalisation to paise."""


class ParsedAmount(BaseModel):
    """An amount as read off a document, before `normalize` converts it to paise exactly once.
    Producer: ingestion parsers. Consumer: normalize (ingestion), then discarded."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    value: DecimalAsString
    unit_as_written: UnitAsWritten
    raw_text: Annotated[
        str, Field(default="", max_length=64, json_schema_extra={"x-untrusted": True})
    ]
    """The amount as printed, before parsing. Default `""` for backwards compatibility with
    callers built before this field existed."""
    sign_marker: Literal["NONE", "MINUS", "PARENS", "DR", "CR"] = "NONE"
    """How the sign was written. `value` stays positive for `DR`/`CR`; the marker carries the
    direction (matches `Transaction.direction`, avoids reading sign off a minus sign alone)."""


class Money:
    """Namespace for exact monetary conversions. Not a pydantic model; contract fields use
    `Paise` directly."""

    @staticmethod
    def from_rupees_decimal(rupees: Decimal) -> int:
        """Convert rupees to whole paise, exactly. Raises `ValueError` if `rupees` carries more
        precision than whole paise (never rounds — no float is ever involved)."""
        paise = rupees * 100
        if paise != paise.to_integral_value():
            raise ValueError(f"{rupees} rupees is not a whole number of paise")
        return int(paise)


def format_inr(paise: int) -> str:
    """Format paise for display with Indian digit grouping, e.g. `123456789` -> `"₹12,34,567.89"`."""
    rupees = Decimal(paise) / 100
    sign = "-" if rupees < 0 else ""
    rupees = abs(rupees)
    whole = int(rupees)
    frac = int((rupees - whole) * 100)
    digits = str(whole)
    if len(digits) > 3:
        last3, rest = digits[-3:], digits[:-3]
        groups: list[str] = []
        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]
        if rest:
            groups.insert(0, rest)
        digits = ",".join([*groups, last3])
    return f"{sign}₹{digits}.{frac:02d}"
