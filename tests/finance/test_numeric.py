"""Tests for kernel.finance.numeric (T-NUM-xx).

Every expected value below is worked out by hand in the comment next to it, independently of the
code under test. Property tests (P-NUM-xx) check invariants over many generated inputs.
"""

from __future__ import annotations

import decimal
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.kernel.finance.numeric import (
    MAX_ABS_BPS,
    MAX_PAISE,
    FinanceInputError,
    Inconclusive,
    InconclusiveReason,
    bps_to_ratio,
    ceil_div,
    ceil_int,
    div_round_half_even,
    div_round_half_up,
    ensure_non_negative_paise,
    ensure_signed_paise,
    floor_div,
    floor_int,
    is_inconclusive,
    quantize_ratio,
    ratio_to_bps,
    round_half_up_int,
    safe_div,
    share_bps,
)

pytestmark = pytest.mark.unit

R = InconclusiveReason
PROPS = settings(max_examples=400, deadline=None, database=None)


def _reason(value: object) -> InconclusiveReason:
    assert isinstance(value, Inconclusive), f"expected Inconclusive, got {value!r}"
    return value.reason


# ------------------------------------------------------------------------------ safe_div


def test_t_num_01_safe_div_exact_quarter() -> None:
    # 1 / 4 = 0.25 exactly.
    assert safe_div(1, 4) == Decimal("0.25")


def test_t_num_02_safe_div_one_third_has_50_significant_digits() -> None:
    # 1 / 3 = 0.333...; at 50 significant digits that is "0." followed by fifty 3s.
    assert str(safe_div(1, 3)) == "0." + "3" * 50


def test_t_num_03_safe_div_two_thirds_rounds_last_digit_half_even() -> None:
    # 2 / 3 = 0.666...; the 51st digit is 6 (> 5), so the 50th digit rounds up: 49 sixes then a 7.
    assert str(safe_div(2, 3)) == "0." + "6" * 49 + "7"


def test_t_num_04_safe_div_zero_denominator_is_inconclusive() -> None:
    assert _reason(safe_div(10, 0)) is R.ZERO_DENOMINATOR
    assert _reason(safe_div(Decimal("5"), Decimal("0.00"))) is R.ZERO_DENOMINATOR
    assert _reason(safe_div(0, 0)) is R.ZERO_DENOMINATOR


def test_t_num_05_safe_div_missing_input_names_the_side() -> None:
    assert safe_div(None, 3) == Inconclusive(R.MISSING_INPUT, "numerator")
    assert safe_div(3, None) == Inconclusive(R.MISSING_INPUT, "denominator")


def test_t_num_06_safe_div_non_finite_is_inconclusive() -> None:
    assert _reason(safe_div(Decimal("NaN"), 2)) is R.NON_FINITE
    assert _reason(safe_div(2, Decimal("Infinity"))) is R.NON_FINITE
    assert _reason(safe_div(Decimal("-Infinity"), Decimal("sNaN"))) is R.NON_FINITE


def test_t_num_07_safe_div_exponent_overflow_is_inconclusive() -> None:
    # 1E+999999 / 1E-999999 = 1E+1999998, beyond the context's maximum exponent (999999).
    assert _reason(safe_div(Decimal("1E+999999"), Decimal("1E-999999"))) is R.OVERFLOW


def test_t_num_08_safe_div_never_returns_negative_zero() -> None:
    # 0 / -5 is mathematically 0; Decimal would print "-0", which must not reach a report.
    assert str(safe_div(0, -5)) == "0"


@pytest.mark.parametrize("bad", [1.5, True, "1", [1]])
def test_t_num_09_safe_div_wrong_type_is_programmer_error(bad: object) -> None:
    with pytest.raises(FinanceInputError):
        safe_div(bad, 2)  # type: ignore[arg-type]
    with pytest.raises(FinanceInputError):
        safe_div(2, bad)  # type: ignore[arg-type]


def test_t_num_10_global_decimal_context_is_neither_used_nor_changed() -> None:
    # Even when the caller's context has only 5 digits, safe_div uses its own 50-digit context,
    # and the caller's context is the same afterwards.
    with decimal.localcontext() as caller:
        caller.prec = 5
        result = safe_div(1, 3)
        assert decimal.getcontext().prec == 5
    assert str(result) == "0." + "3" * 50


# ------------------------------------------------------------------------------ quantize_ratio


@pytest.mark.parametrize(
    ("value", "places", "expected"),
    [
        # 1.2344|5: exact tie, last kept digit 4 is even -> stays 1.2344
        (Decimal("1.23445"), 4, "1.2344"),
        # 1.2345|5: exact tie, last kept digit 5 is odd -> rounds to even 1.2346
        (Decimal("1.23455"), 4, "1.2346"),
        # 1.2345|0001: the dropped part (0.00000001) is far below half a unit -> 1.2345
        (Decimal("1.23450001"), 4, "1.2345"),
        # 1.2344|50001: above the tie -> rounds up to 1.2345
        (Decimal("1.234450001"), 4, "1.2345"),
        # 1.24|5 tie, 4 even -> 1.24 ; 1.25|5 tie, 5 odd -> 1.26
        (Decimal("1.245"), 2, "1.24"),
        (Decimal("1.255"), 2, "1.26"),
        # an int is padded: 3 -> 3.0000
        (3, 4, "3.0000"),
        # zero places: 2.5 tie, 2 even -> 2
        (Decimal("2.5"), 0, "2"),
    ],
)
def test_t_num_11_quantize_ratio_half_even(
    value: Decimal | int, places: int, expected: str
) -> None:
    assert str(quantize_ratio(value, places)) == expected


def test_t_num_12_quantize_ratio_never_returns_negative_zero() -> None:
    # -0.00001 rounds to 0 at 4 places; it must print as "0.0000", not "-0.0000".
    assert str(quantize_ratio(Decimal("-0.00001"))) == "0.0000"


def test_t_num_13_quantize_ratio_too_many_digits_is_overflow() -> None:
    # 1E+60 at 4 places needs 61 + 4 = 65 digits, more than the 50-digit context.
    assert _reason(quantize_ratio(Decimal("1E+60"))) is R.OVERFLOW


@pytest.mark.parametrize("places", [-1, 21, True])
def test_t_num_14_quantize_ratio_bad_places_is_programmer_error(places: int) -> None:
    with pytest.raises(FinanceInputError):
        quantize_ratio(Decimal("1.5"), places)


def test_t_num_15_quantize_ratio_non_finite() -> None:
    assert _reason(quantize_ratio(Decimal("NaN"))) is R.NON_FINITE


# ------------------------------------------------------------------------------ bps <-> ratio


@pytest.mark.parametrize(
    ("bps", "expected"),
    [
        (1000, "0.1000"),  # 1000 / 10000 = 0.1
        (1, "0.0001"),  # 1 / 10000
        (0, "0.0000"),
        (-250, "-0.0250"),  # -250 / 10000
        (10000, "1.0000"),  # 100 %
    ],
)
def test_t_num_16_bps_to_ratio_is_exact(bps: int, expected: str) -> None:
    assert str(bps_to_ratio(bps)) == expected


@pytest.mark.parametrize("bad", [MAX_ABS_BPS + 1, -(MAX_ABS_BPS + 1), True, Decimal("5")])
def test_t_num_17_bps_to_ratio_rejects_bad_constants(bad: object) -> None:
    with pytest.raises(FinanceInputError):
        bps_to_ratio(bad)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("ratio", "expected"),
    [
        (Decimal("0.12345"), 1234),  # 1234.5 is a tie; 4 is even -> 1234
        (Decimal("0.12355"), 1236),  # 1235.5 is a tie; 5 is odd -> 1236
        (Decimal("0.123451"), 1235),  # 1234.51 > tie -> 1235
        (Decimal("1"), 10000),
        (2, 20000),  # int ratio 2 -> 20000 bp
        (Decimal("-0.00005"), 0),  # -0.5 tie -> even 0
        (Decimal("-0.00015"), -2),  # -1.5 tie -> even -2
    ],
)
def test_t_num_18_ratio_to_bps_half_even(ratio: Decimal | int, expected: int) -> None:
    assert ratio_to_bps(ratio) == expected


def test_t_num_19_ratio_to_bps_failures() -> None:
    assert _reason(ratio_to_bps(Decimal("NaN"))) is R.NON_FINITE
    # 1E+40 has a 41-digit integer part: refused before any int conversion.
    assert _reason(ratio_to_bps(Decimal("1E+40"))) is R.OVERFLOW
    # 1E+9 -> 1E+13 bp, above MAX_ABS_BPS (1E+12).
    assert _reason(ratio_to_bps(Decimal("1E+9"))) is R.OVERFLOW
    # 1E+8 -> 1E+12 bp, exactly the limit, accepted.
    assert ratio_to_bps(Decimal("1E+8")) == MAX_ABS_BPS


# ------------------------------------------------------------------------------ share_bps


@pytest.mark.parametrize(
    ("part", "whole", "expected"),
    [
        (1, 3, 3333),  # 10000 / 3 = 3333.33 -> 3333
        (2, 3, 6667),  # 20000 / 3 = 6666.67 -> 6667
        (1, 8, 1250),  # 10000 / 8 = 1250 exactly
        (1, 20000, 0),  # 0.5 bp tie -> even 0
        (3, 20000, 2),  # 1.5 bp tie -> even 2
        (5, 4, 12500),  # part > whole is allowed: 125 %
        (0, 7, 0),
        (MAX_PAISE, MAX_PAISE, 10000),  # largest amounts, exact integer maths
    ],
)
def test_t_num_20_share_bps_hand_values(part: int, whole: int, expected: int) -> None:
    assert share_bps(part, whole) == expected


def test_t_num_21_share_bps_failures() -> None:
    assert share_bps(5, 0) == Inconclusive(R.ZERO_DENOMINATOR, "whole_paise")
    assert share_bps(None, 5) == Inconclusive(R.MISSING_INPUT, "part_paise")
    assert share_bps(5, None) == Inconclusive(R.MISSING_INPUT, "whole_paise")
    assert share_bps(-1, 5) == Inconclusive(R.NEGATIVE_INPUT, "part_paise")
    assert share_bps(1, MAX_PAISE + 1) == Inconclusive(R.OVERFLOW, "whole_paise")


# ------------------------------------------------------------------------------ paise guards


def test_t_num_22_ensure_non_negative_paise() -> None:
    assert ensure_non_negative_paise(0) == 0
    assert ensure_non_negative_paise(1) == 1  # one paise
    assert ensure_non_negative_paise(MAX_PAISE) == MAX_PAISE
    assert ensure_non_negative_paise(MAX_PAISE + 1, "p") == Inconclusive(R.OVERFLOW, "p")
    assert ensure_non_negative_paise(-1, "p") == Inconclusive(R.NEGATIVE_INPUT, "p")
    assert ensure_non_negative_paise(None, "p") == Inconclusive(R.MISSING_INPUT, "p")
    for bad in (True, 1.5, Decimal("1"), "1"):
        with pytest.raises(FinanceInputError):
            ensure_non_negative_paise(bad)  # type: ignore[arg-type]


def test_t_num_23_ensure_signed_paise() -> None:
    assert ensure_signed_paise(-MAX_PAISE) == -MAX_PAISE  # an overdraft at the limit
    assert ensure_signed_paise(-MAX_PAISE - 1, "b") == Inconclusive(R.OVERFLOW, "b")
    assert ensure_signed_paise(None, "b") == Inconclusive(R.MISSING_INPUT, "b")
    with pytest.raises(FinanceInputError):
        ensure_signed_paise(False)


# ------------------------------------------------------------------------------ integer rounding


def test_t_num_24_integer_division_hand_values() -> None:
    assert floor_div(7, 2) == 3  # 3.5 down
    assert ceil_div(7, 2) == 4  # 3.5 up
    assert ceil_div(6, 2) == 3  # exact stays
    assert ceil_div(0, 5) == 0
    assert div_round_half_up(5, 2) == 3  # 2.5 tie -> up
    assert div_round_half_up(5, 4) == 1  # 1.25 -> 1
    assert div_round_half_up(7, 4) == 2  # 1.75 -> 2
    assert div_round_half_up(6, 4) == 2  # 1.5 tie -> up
    assert div_round_half_even(5, 2) == 2  # 2.5 tie -> even 2
    assert div_round_half_even(7, 2) == 4  # 3.5 tie -> even 4
    assert div_round_half_even(7, 4) == 2  # 1.75 -> 2
    assert div_round_half_even(6, 4) == 2  # 1.5 tie -> even 2
    assert div_round_half_even(10, 4) == 2  # 2.5 tie -> even 2
    assert div_round_half_even(5, 4) == 1  # 1.25 -> 1


@pytest.mark.parametrize("helper", [floor_div, ceil_div, div_round_half_up, div_round_half_even])
@pytest.mark.parametrize(("dividend", "divisor"), [(-1, 2), (1, 0), (1, -2), (True, 2), (2, True)])
def test_t_num_25_integer_division_preconditions(
    helper: object, dividend: int, divisor: int
) -> None:
    assert callable(helper)
    with pytest.raises(FinanceInputError):
        helper(dividend, divisor)


@pytest.mark.parametrize(
    ("func", "value", "expected"),
    [
        (ceil_int, Decimal("2.0001"), 3),
        (ceil_int, Decimal("2"), 2),
        (ceil_int, Decimal("-2.5"), -2),  # ceiling goes toward +infinity
        (floor_int, Decimal("2.9999"), 2),
        (floor_int, Decimal("-2.5"), -3),  # floor goes toward -infinity
        (round_half_up_int, Decimal("2.5"), 3),
        (round_half_up_int, Decimal("-2.5"), -3),  # half-up = ties away from zero
        (round_half_up_int, Decimal("2.4999"), 2),
        (round_half_up_int, 7, 7),
        (ceil_int, Decimal("1E+30"), 10**30),  # the largest accepted magnitude
    ],
)
def test_t_num_26_decimal_to_int(func: object, value: Decimal | int, expected: int) -> None:
    assert callable(func)
    assert func(value) == expected


def test_t_num_27_decimal_to_int_failures() -> None:
    assert _reason(ceil_int(Decimal("NaN"))) is R.NON_FINITE
    assert _reason(floor_int(Decimal("1E+31"))) is R.OVERFLOW  # 32-digit integer part refused
    assert _reason(round_half_up_int(Decimal("-1E+999999"))) is R.OVERFLOW
    with pytest.raises(FinanceInputError):
        ceil_int(1.5)  # type: ignore[arg-type]


def test_t_num_28_is_inconclusive() -> None:
    assert is_inconclusive(Inconclusive(R.OVERFLOW))
    assert not is_inconclusive(Decimal("0"))
    assert not is_inconclusive(0)


# ------------------------------------------------------------------------------ properties

any_number = st.one_of(
    st.none(),
    st.integers(min_value=-(10**40), max_value=10**40),
    st.decimals(allow_nan=True, allow_infinity=True),
)


@PROPS
@given(any_number, any_number)
def test_p_num_01_safe_div_is_total(a: int | Decimal | None, b: int | Decimal | None) -> None:
    result = safe_div(a, b)
    assert isinstance(result, Inconclusive) or (isinstance(result, Decimal) and result.is_finite())


@PROPS
@given(
    st.integers(min_value=-(10**18), max_value=10**18),
    st.integers(min_value=-(10**18), max_value=10**18).filter(lambda x: x != 0),
)
def test_p_num_02_safe_div_relative_error_below_1e_minus_48(a: int, b: int) -> None:
    quotient = safe_div(a, b)
    assert isinstance(quotient, Decimal)
    with decimal.localcontext() as ctx:
        ctx.prec = 120
        error = abs(quotient * b - a)
        assert error <= abs(Decimal(a)) * Decimal("1E-48")


@PROPS
@given(st.integers(min_value=1, max_value=MAX_PAISE), st.data())
def test_p_num_03_share_bps_within_half_a_basis_point(whole: int, data: st.DataObject) -> None:
    part = data.draw(st.integers(min_value=0, max_value=whole))
    result = share_bps(part, whole)
    assert isinstance(result, int)
    assert 0 <= result <= 10000
    # |result - part*10000/whole| <= 1/2, written without division.
    assert 2 * abs(result * whole - part * 10000) <= whole


@PROPS
@given(st.integers(min_value=0, max_value=10**30), st.integers(min_value=1, max_value=10**18))
def test_p_num_04_integer_division_bounds(n: int, d: int) -> None:
    fl, ce = floor_div(n, d), ceil_div(n, d)
    assert fl * d <= n < (fl + 1) * d
    assert (ce - 1) * d < n <= ce * d
    for rounded in (div_round_half_up(n, d), div_round_half_even(n, d)):
        assert 2 * abs(rounded * d - n) <= d
        assert fl <= rounded <= ce


@PROPS
@given(st.integers(min_value=-MAX_ABS_BPS, max_value=MAX_ABS_BPS))
def test_p_num_05_bps_round_trip_is_exact(bps: int) -> None:
    assert ratio_to_bps(bps_to_ratio(bps)) == bps


@PROPS
@given(st.decimals(min_value=Decimal("-1E+20"), max_value=Decimal("1E+20"), allow_nan=False))
def test_p_num_06_quantize_is_idempotent(value: Decimal) -> None:
    once = quantize_ratio(value)
    assert isinstance(once, Decimal)
    assert quantize_ratio(once) == once
    assert once.as_tuple().exponent == -4
