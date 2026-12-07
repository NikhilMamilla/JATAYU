"""kernel.finance.numeric: exact money and ratio arithmetic (integer paise, Decimal ratios, no float).

Owner: Sathwik
Allowed imports: the standard library only (``decimal``, ``dataclasses``, ``enum``, ``contextlib``).
Status: IMPLEMENTED (1 Dec 2026). Rounding modes are provisional until spike F1's verdict.

Conventions
- Money is ``int`` paise. Accepted magnitude is at most ``MAX_PAISE`` (10**15 paise = Rs 10 lakh crore).
- Ratios are ``Decimal``. Arithmetic runs inside ``finance_context()``: a LOCAL context with 50
  significant digits. The global decimal context is never changed.
- Ratios are quantised to ``RATIO_PLACES`` (4) decimal places with ROUND_HALF_EVEN.
- Shares and tolerances are integer basis points (1 bp = 0.01 %, 10000 bp = 100 %).

Failure behaviour
- DATA problems never raise. They return an ``Inconclusive(reason)`` value: a missing value,
  a zero denominator, a negative amount where only non-negative is allowed, an amount above
  ``MAX_PAISE``, a NaN or infinite Decimal, or a result too large for the context.
  A function never answers a data problem with 0, infinity or a plausible-looking number.
- PROGRAMMER errors raise ``FinanceInputError``: a wrong argument type (``bool``, ``str``, a float
  passed where an int or Decimal is required), an invalid number of decimal places, a basis-point
  constant out of range, or calling an integer rounding helper with a negative dividend or a
  non-positive divisor (those helpers are building blocks; their callers validate data first).
"""

from __future__ import annotations

import decimal
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Final, TypeGuard

DECIMAL_PRECISION: Final = 50
"""Significant digits for all finance Decimal arithmetic."""

MAX_PAISE: Final = 10**15
"""Largest accepted absolute paise value (Rs 10,00,00,00,00,000 = Rs 10 lakh crore)."""

BPS_PER_UNIT: Final = 10_000
"""Basis points in a ratio of 1 (100 %)."""

MAX_ABS_BPS: Final = 10**12
"""Largest absolute basis-point value accepted or produced (a ratio of 100 million)."""

RATIO_PLACES: Final = 4
"""Decimal places for every ratio stored in a Metric."""

MAX_PLACES: Final = 20
"""Largest number of decimal places a caller may ask ``quantize_ratio`` for."""

RATIO_ROUNDING: Final = decimal.ROUND_HALF_EVEN
"""Rounding mode for ratio quantisation (unbiased over many values; provisional until F1)."""

_MAX_INTEGER_DIGITS: Final = 30
"""Values whose integer part has more than 31 digits are refused before int conversion (OVERFLOW).
Far above any paise (16 digits) or basis-point (13 digits) value, and it stops a hostile
``Decimal('1E+999999')`` from being expanded into a million-digit int."""


class FinanceInputError(ValueError):
    """A programmer error: the caller passed an argument of the wrong type or an impossible constant."""


class InconclusiveReason(StrEnum):
    """Why a finance function could not produce a number."""

    MISSING_INPUT = "MISSING_INPUT"
    ZERO_DENOMINATOR = "ZERO_DENOMINATOR"
    NEGATIVE_INPUT = "NEGATIVE_INPUT"
    OVERFLOW = "OVERFLOW"
    NON_FINITE = "NON_FINITE"
    OUT_OF_RANGE = "OUT_OF_RANGE"
    INSUFFICIENT_PERIOD = "INSUFFICIENT_PERIOD"
    """No full calendar month to compute a per-month or range figure over (Week 2)."""
    NO_FINANCIALS = "NO_FINANCIALS"
    """``DSCR`` without any financial statements in the case (Week 2)."""


@dataclass(frozen=True, slots=True)
class Inconclusive:
    """An explicit "cannot compute" result. ``detail`` names the argument; it never holds amounts."""

    reason: InconclusiveReason
    detail: str = ""


def is_inconclusive(value: object) -> TypeGuard[Inconclusive]:
    """Return True if ``value`` is an ``Inconclusive`` result.

    Note: ``TypeGuard`` narrows only the True branch. To narrow both branches (e.g. early return
    on Inconclusive, then use the int), write ``isinstance(value, Inconclusive)`` instead.
    """
    return isinstance(value, Inconclusive)


@contextmanager
def finance_context() -> Iterator[decimal.Context]:
    """Run Decimal arithmetic in a fresh local context (50 digits, ROUND_HALF_EVEN, strict traps).

    The traps turn silent NaN/infinity production into exceptions, which the public functions
    of this module catch and convert into ``Inconclusive`` results.
    """
    ctx = decimal.Context(
        prec=DECIMAL_PRECISION,
        rounding=decimal.ROUND_HALF_EVEN,
        traps=[decimal.InvalidOperation, decimal.DivisionByZero, decimal.Overflow],
    )
    with decimal.localcontext(ctx) as local:
        yield local


# ---------------------------------------------------------------------------- type checks


def _require_int(value: object, name: str) -> int:
    # bool is a subclass of int; True must never be accepted as 1 paise.
    if isinstance(value, bool) or not isinstance(value, int):
        raise FinanceInputError(f"{name} must be int, got {type(value).__name__}")
    return value


def _require_number(value: object, name: str) -> int | Decimal:
    if isinstance(value, Decimal):
        return value
    return _require_int(value, name)


def _is_finite(value: int | Decimal) -> bool:
    return not isinstance(value, Decimal) or value.is_finite()


def _positive_zero(value: Decimal) -> Decimal:
    """Turn a negative zero (``-0`` or ``-0.0000``) into a positive zero of the same exponent."""
    return value.copy_abs() if value.is_zero() else value


# ---------------------------------------------------------------------------- paise guards


def ensure_non_negative_paise(value: int | None, name: str = "value") -> int | Inconclusive:
    """Validate an amount that must be 0 or more paise (a credit, a principal, a turnover).

    Returns the value unchanged, or Inconclusive: MISSING_INPUT (None), NEGATIVE_INPUT (< 0),
    OVERFLOW (> MAX_PAISE). Raises FinanceInputError if the value is not an int.
    """
    if value is None:
        return Inconclusive(InconclusiveReason.MISSING_INPUT, name)
    paise = _require_int(value, name)
    if paise < 0:
        return Inconclusive(InconclusiveReason.NEGATIVE_INPUT, name)
    if paise > MAX_PAISE:
        return Inconclusive(InconclusiveReason.OVERFLOW, name)
    return paise


def ensure_signed_paise(value: int | None, name: str = "value") -> int | Inconclusive:
    """Validate an amount that may be negative (an overdraft balance, a net inflow).

    Returns the value unchanged, or Inconclusive: MISSING_INPUT (None), OVERFLOW (|value| > MAX_PAISE).
    Raises FinanceInputError if the value is not an int.
    """
    if value is None:
        return Inconclusive(InconclusiveReason.MISSING_INPUT, name)
    paise = _require_int(value, name)
    if abs(paise) > MAX_PAISE:
        return Inconclusive(InconclusiveReason.OVERFLOW, name)
    return paise


def ensure_int_in_range(value: int | None, name: str, low: int, high: int) -> int | Inconclusive:
    """Validate a bounded integer input such as a rate in bps or a tenure in months.

    Returns the value, or Inconclusive: MISSING_INPUT (None), NEGATIVE_INPUT (below 0 when
    ``low >= 0``), OUT_OF_RANGE (outside ``low..high``). Raises FinanceInputError if the value is
    not an int or if ``low > high``.
    """
    if _require_int(low, "low") > _require_int(high, "high"):
        raise FinanceInputError("low must be <= high")
    if value is None:
        return Inconclusive(InconclusiveReason.MISSING_INPUT, name)
    number = _require_int(value, name)
    if number < 0 <= low:
        return Inconclusive(InconclusiveReason.NEGATIVE_INPUT, name)
    if not low <= number <= high:
        return Inconclusive(InconclusiveReason.OUT_OF_RANGE, name)
    return number


# ---------------------------------------------------------------------------- division


def safe_div(
    numerator: int | Decimal | None, denominator: int | Decimal | None
) -> Decimal | Inconclusive:
    """Divide exactly to 50 significant digits. The only data-facing division in kernel/finance.

    Returns the unquantised quotient (callers quantise at their documented point), or Inconclusive:
    MISSING_INPUT (either side None), NON_FINITE (NaN or infinity given), ZERO_DENOMINATOR,
    OVERFLOW (quotient beyond the Decimal exponent range). Never raises on data.
    Raises FinanceInputError for a non-number argument such as a float or bool.
    """
    if numerator is None:
        return Inconclusive(InconclusiveReason.MISSING_INPUT, "numerator")
    if denominator is None:
        return Inconclusive(InconclusiveReason.MISSING_INPUT, "denominator")
    num = _require_number(numerator, "numerator")
    den = _require_number(denominator, "denominator")
    if not (_is_finite(num) and _is_finite(den)):
        return Inconclusive(InconclusiveReason.NON_FINITE)
    if den == 0:
        return Inconclusive(InconclusiveReason.ZERO_DENOMINATOR)
    with finance_context():
        try:
            quotient = Decimal(num) / Decimal(den)
        except (decimal.Overflow, decimal.InvalidOperation):
            return Inconclusive(InconclusiveReason.OVERFLOW)
    return _positive_zero(quotient)


# ---------------------------------------------------------------------------- ratios and bps


def quantize_ratio(value: int | Decimal, places: int = RATIO_PLACES) -> Decimal | Inconclusive:
    """Round a ratio to ``places`` decimal places with ROUND_HALF_EVEN.

    Example: 1.23445 -> 1.2344 and 1.23455 -> 1.2346 (a tie goes to the even last digit).
    Returns Inconclusive NON_FINITE for NaN/infinity, OVERFLOW if the result would need more than
    50 digits. Raises FinanceInputError if ``places`` is not an int in 0..MAX_PLACES.
    """
    number = _require_number(value, "value")
    digits = _require_int(places, "places")
    if not 0 <= digits <= MAX_PLACES:
        raise FinanceInputError(f"places must be in 0..{MAX_PLACES}")
    if not _is_finite(number):
        return Inconclusive(InconclusiveReason.NON_FINITE)
    with finance_context():
        try:
            rounded = Decimal(number).quantize(Decimal(1).scaleb(-digits), rounding=RATIO_ROUNDING)
        except decimal.InvalidOperation:
            return Inconclusive(InconclusiveReason.OVERFLOW)
    return _positive_zero(rounded)


def bps_to_ratio(bps: int) -> Decimal:
    """Convert basis points to an exact ratio: 1000 bp -> Decimal('0.1000').

    ``bps`` normally comes from config or policy, so an out-of-range value is a programmer or
    config error and raises FinanceInputError (|bps| > MAX_ABS_BPS or not an int).
    """
    value = _require_int(bps, "bps")
    if abs(value) > MAX_ABS_BPS:
        raise FinanceInputError(f"bps magnitude above {MAX_ABS_BPS}")
    with finance_context():
        return Decimal(value).scaleb(-4)


def ratio_to_bps(ratio: int | Decimal) -> int | Inconclusive:
    """Convert a ratio to integer basis points, ROUND_HALF_EVEN: Decimal('0.12345') -> 1234.

    (0.12345 * 10000 = 1234.5, a tie, rounded to the even 1234.)
    Returns Inconclusive NON_FINITE for NaN/infinity, OVERFLOW if |result| > MAX_ABS_BPS.
    """
    number = _require_number(ratio, "ratio")
    if not _is_finite(number):
        return Inconclusive(InconclusiveReason.NON_FINITE)
    if Decimal(number).adjusted() > _MAX_INTEGER_DIGITS:
        return Inconclusive(InconclusiveReason.OVERFLOW)
    with finance_context():
        # |number| < 10**31 here, so the product fits the context and cannot overflow.
        scaled = (Decimal(number) * BPS_PER_UNIT).to_integral_value(rounding=RATIO_ROUNDING)
    result = int(scaled)
    if abs(result) > MAX_ABS_BPS:
        return Inconclusive(InconclusiveReason.OVERFLOW)
    return result


def share_bps(part_paise: int | None, whole_paise: int | None) -> int | Inconclusive:
    """Share of ``part`` in ``whole`` in integer basis points, exact integer maths, ROUND_HALF_EVEN.

    Example: part 1 paise of whole 3 paise -> 3333.33 bp -> 3333.
    Both amounts must be non-negative paise. ``part > whole`` is allowed and gives more than
    10000 bp (the caller decides whether that is a data problem).
    Returns Inconclusive for a missing/negative/oversized amount or ZERO_DENOMINATOR (whole == 0).
    """
    part = ensure_non_negative_paise(part_paise, "part_paise")
    if isinstance(part, Inconclusive):
        return part
    whole = ensure_non_negative_paise(whole_paise, "whole_paise")
    if isinstance(whole, Inconclusive):
        return whole
    if whole == 0:
        return Inconclusive(InconclusiveReason.ZERO_DENOMINATOR, "whole_paise")
    return div_round_half_even(part * BPS_PER_UNIT, whole)


# ---------------------------------------------------------------------------- integer rounding


def _check_int_division(dividend: int, divisor: int) -> None:
    _require_int(dividend, "dividend")
    _require_int(divisor, "divisor")
    if dividend < 0:
        raise FinanceInputError("dividend must be >= 0")
    if divisor <= 0:
        raise FinanceInputError("divisor must be > 0")


def floor_div(dividend: int, divisor: int) -> int:
    """Integer division rounded down: 7 / 2 -> 3. Non-negative dividend, positive divisor."""
    _check_int_division(dividend, divisor)
    return dividend // divisor


def ceil_div(dividend: int, divisor: int) -> int:
    """Integer division rounded up: 7 / 2 -> 4, 6 / 2 -> 3. Non-negative dividend, positive divisor."""
    _check_int_division(dividend, divisor)
    return -(-dividend // divisor)


def div_round_half_up(dividend: int, divisor: int) -> int:
    """Integer division, ties rounded up: 5 / 2 = 2.5 -> 3, 5 / 4 = 1.25 -> 1, 7 / 4 = 1.75 -> 2."""
    _check_int_division(dividend, divisor)
    return (2 * dividend + divisor) // (2 * divisor)


def div_round_half_even(dividend: int, divisor: int) -> int:
    """Integer division, ties to even: 5 / 2 = 2.5 -> 2, 7 / 2 = 3.5 -> 4, 7 / 4 = 1.75 -> 2."""
    _check_int_division(dividend, divisor)
    quotient, remainder = divmod(dividend, divisor)
    twice = 2 * remainder
    if twice > divisor or (twice == divisor and quotient % 2 == 1):
        quotient += 1
    return quotient


def _to_int(value: int | Decimal, rounding: str) -> int | Inconclusive:
    number = _require_number(value, "value")
    if not _is_finite(number):
        return Inconclusive(InconclusiveReason.NON_FINITE)
    if Decimal(number).adjusted() > _MAX_INTEGER_DIGITS:
        return Inconclusive(InconclusiveReason.OVERFLOW)
    with finance_context():
        # |number| < 10**31 here, so rounding to an integral value cannot overflow.
        integral = Decimal(number).to_integral_value(rounding=rounding)
    return int(integral)


def ceil_int(value: int | Decimal) -> int | Inconclusive:
    """Round a Decimal up to an int: 2.0001 -> 3, -2.5 -> -2. Used for EMI (never understated)."""
    return _to_int(value, decimal.ROUND_CEILING)


def floor_int(value: int | Decimal) -> int | Inconclusive:
    """Round a Decimal down to an int: 2.9999 -> 2, -2.5 -> -3. Used for principal capacity."""
    return _to_int(value, decimal.ROUND_FLOOR)


def round_half_up_int(value: int | Decimal) -> int | Inconclusive:
    """Round a Decimal to the nearest int, ties away from zero: 2.5 -> 3, -2.5 -> -3, 2.4999 -> 2."""
    return _to_int(value, decimal.ROUND_HALF_UP)
