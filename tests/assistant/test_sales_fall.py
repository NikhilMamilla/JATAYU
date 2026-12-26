"""What if sales fall: worked out by hand, and right one step before and one step after the breaking point.

Sales of Rs 10 lakh a month are Rs 1,20,00,000 a year. Free cash Rs 40,00,000, present debt Rs 10,00,000 a year.
Rs 20 lakh over 36 months at 11% is Rs 65,477.44 a month, Rs 7,85,729.28 a year. All debt: Rs 17,85,729.28.
The limit 1.25 needs free cash of Rs 22,32,161.60, so Rs 17,67,838.40 may go missing.
If the costs fall with the sales, that is 44.19% of the free cash. If no cost falls, it is 14.73% of the sales.
"""

from __future__ import annotations

from typing import Any

import pytest

from saakshya.assistant.tools import Plan, plan

LAKH = 1_00_000_00


def review(**over: tuple[str, str] | None) -> dict[str, Any]:
    figures: dict[str, tuple[str, str] | None] = {
        "CFADS_ANNUAL": (str(40 * LAKH), "OK"),
        "DEBT_SERVICE_ANNUAL": (str(10 * LAKH), "OK"),
        "AVG_MONTHLY_TURNOVER": (str(10 * LAKH), "OK"),
        "MONTHS_COVERED": ("12", "OK"),
        **over,
    }
    return {
        "proposal": {"risk_grade": "A", "rate_bp": 1100},
        "metrics": [
            {"code": c, "value_text": v[0], "status": v[1], "ev_ids": [f"ev:{c}"]}
            for c, v in figures.items()
            if v
        ],
    }


def run(fall: int, amount: int = 20 * LAKH, **over: tuple[str, str] | None) -> Plan:
    done = plan(
        review(**over),
        amount,
        36,
        sales_fall_pct=fall,
        rate_by_grade={"A": 1100},
        tenures=(12, 36),
        floor_text="1.25",
        cap_paise=50 * LAKH,
    )
    assert done is not None
    return done


@pytest.mark.parametrize(
    ("fall", "lost", "cover", "holds"),
    [(0, 0, "2.24", True), (44, 17_60_000_00, "1.25", True), (45, 18 * LAKH, "1.23", False)],
)
def test_the_cover_when_sales_fall(fall: int, lost: int, cover: str, holds: bool) -> None:
    s = run(fall).sales
    assert s is not None
    assert (s.month_paise, s.lost_paise, s.cover_text, s.holds) == (10 * LAKH, lost, cover, holds)
    assert (s.holds_until_pct, s.strict_until_pct) == (44, 14)


def test_an_average_of_three_months_says_so() -> None:
    over = {"AVG_MONTHLY_TURNOVER": (str(LAKH), "PARTIAL"), "MONTHS_COVERED": ("3", "OK")}
    s = run(10, TOTAL_INFLOW_ADJ=(str(9 * LAKH), "PARTIAL"), **over).sales
    assert s is not None and (s.months, s.month_paise) == (3, LAKH)  # never above the plain average


def test_the_other_figures_do_not_move() -> None:
    assert run(0).cover_text == run(30).cover_text == "2.24"


def test_a_smaller_loan_lasts_longer() -> None:
    small, large = run(0, 10 * LAKH).sales, run(0).sales
    assert small is not None and large is not None
    assert small.holds_until_pct is not None and large.holds_until_pct is not None
    assert small.strict_until_pct is not None and large.strict_until_pct is not None
    assert small.holds_until_pct > large.holds_until_pct
    assert small.strict_until_pct > large.strict_until_pct


@pytest.mark.parametrize(("amount", "until"), [(20 * LAKH, (13, 4)), (10 * LAKH, (37, 12))])
def test_the_healthy_demo_business(amount: int, until: tuple[int, int]) -> None:
    """Free cash 20,00,000, present debt 6,00,000, sales 4,99,987.79 a month, 59,99,853.48 a year.
    Rs 20 lakh: all debt 13,85,729.28, times 1.25 is 17,32,161.60: 2,67,838.40 may go,
    13.39% of the free cash and 4.46% of the sales.
    Rs 10 lakh: all debt 9,92,864.64, times 1.25 is 12,41,080.80: 7,58,919.20 may go,
    37.94% of the free cash and 12.6% of the sales."""
    s = run(
        0,
        amount,
        CFADS_ANNUAL=(str(20 * LAKH), "OK"),
        DEBT_SERVICE_ANNUAL=(str(6 * LAKH), "OK"),
        AVG_MONTHLY_TURNOVER=("49998779", "OK"),
    ).sales
    assert s is not None and (s.holds_until_pct, s.strict_until_pct) == until


def test_the_demo_business_with_the_circle() -> None:
    """Free cash 20,00,000, present debt 6,00,000, grade E at 22%: EMI 76,380.91. All debt 15,16,570.92, times 1.25 is
    18,95,713.65: 1,04,286.35 may go. That is 5.21% of the free cash, and 2.17% of the sales without the circle
    (12,00,101.10 in 3 months, 48,00,404.40 a year). With 10% less free cash: 18,00,000 / 15,16,570.92 = 1.1869."""
    case = review(
        CFADS_ANNUAL=(str(20 * LAKH), "OK"),
        DEBT_SERVICE_ANNUAL=(str(6 * LAKH), "OK"),
        AVG_MONTHLY_TURNOVER=("48336703", "PARTIAL"),
        MONTHS_COVERED=("3", "OK"),
        TOTAL_INFLOW_ADJ=("120010110", "PARTIAL"),
    )
    case["proposal"] = {"risk_grade": "E", "rate_bp": 2200}
    numbers = {"rate_by_grade": {"E": 2200}, "tenures": (36,), "floor_text": "1.25"}
    done = plan(case, 20 * LAKH, 36, sales_fall_pct=10, cap_paise=50 * LAKH, **numbers)  # type: ignore[arg-type]
    assert done is not None and done.sales is not None
    s = done.sales
    assert (s.holds_until_pct, s.strict_until_pct, s.cover_text) == (5, 2, "1.18")


def test_less_sales_than_free_cash_gives_no_strict_view() -> None:
    s = run(0, AVG_MONTHLY_TURNOVER=(str(3 * LAKH), "OK")).sales
    assert s is not None and s.holds_until_pct == 44 and s.strict_until_pct is None


def test_it_never_says_more_than_half() -> None:
    none = {"DEBT_SERVICE_ANNUAL": ("0", "OK")}
    s = run(50, 5 * LAKH, **none).sales
    assert s is not None and s.holds and s.holds_until_pct == 50


def test_a_loan_that_does_not_hold_today_has_no_breaking_point() -> None:
    s = run(0, CFADS_ANNUAL=(str(20 * LAKH), "OK")).sales
    assert s is not None and not s.holds and s.holds_until_pct is s.strict_until_pct is None


def test_money_that_fraud_took_out_is_not_sales() -> None:
    s = run(10, TOTAL_INFLOW_ADJ=(str(96 * LAKH), "OK")).sales
    assert s is not None
    assert (s.month_paise, s.strict_until_pct) == (8 * LAKH, 18)  # 17,67,838.40 of 96 lakh


@pytest.mark.parametrize(
    "over",
    [
        {"AVG_MONTHLY_TURNOVER": None},
        {"AVG_MONTHLY_TURNOVER": ("", "INCONCLUSIVE")},
        {"MONTHS_COVERED": ("0", "OK")},
        {"TOTAL_INFLOW_ADJ": ("", "INCONCLUSIVE")},
    ],
)
def test_without_known_sales_there_is_nothing_to_test(over: dict[str, Any]) -> None:
    assert run(10, **over).sales is None
