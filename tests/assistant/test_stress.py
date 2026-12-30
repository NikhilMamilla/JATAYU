"""The stress test: a higher rate on the new loan and higher costs, worked out by hand.

The case of `test_sales_fall.py`: sales Rs 10 lakh a month (Rs 1,20,00,000 a year), free cash Rs 40,00,000, present
debt Rs 10,00,000 a year, Rs 20 lakh over 36 months at 11%: EMI Rs 65,477.44, all debt Rs 17,85,729.28, cover 2.24.
Costs are the year's sales less the free cash: Rs 80,00,000.

- Costs up 10%: Rs 8,00,000 more, free cash Rs 32,00,000, cover 32,00,000 / 17,85,729.28 = 1.79.
- Costs up 22%: Rs 17,60,000 more, cover 1.2544, holds. Up 23%: Rs 18,40,000 more, cover 1.2096, fails.
- Rate up 300 bp (14%): EMI Rs 68,355.26, all debt Rs 18,20,263.12, cover 2.1975.
- Rate up 600 bp (17%): EMI Rs 71,305.46, all debt Rs 18,55,665.52. With costs up 20% (Rs 16,00,000): free cash
  Rs 24,00,000, cover 1.2933, holds. With costs up 25% (Rs 20,00,000): cover 1.0777, fails.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.assistant.test_sales_fall import LAKH, review

from saakshya.assistant.tools import (
    MAX_COST_RISE_PCT,
    MAX_RATE_CHANGE_BPS,
    Stress,
    plan,
    stress,
)

NUMBERS: dict[str, Any] = {
    "rate_by_grade": {"A": 1100},
    "floor_text": "1.25",
    "cap_paise": 50 * LAKH,
}


def run(
    bps: int = 0, pct: int = 0, amount: int = 20 * LAKH, **over: tuple[str, str] | None
) -> Stress:
    done = stress(review(**over), amount, 36, rate_change_bps=bps, cost_rise_pct=pct, **NUMBERS)
    assert done is not None
    return done


def test_t_str_01_zero_stress_gives_exactly_todays_figures() -> None:
    done = run()
    today = plan(review(), 20 * LAKH, 36, tenures=(12, 36), **NUMBERS)
    assert today is not None
    assert done.stressed == done.today
    assert (
        done.today.emi_paise,
        done.today.cover_text,
        done.today.fits_cover,
        done.today.largest_paise,
        done.today.rate_bps,
    ) == (today.emi_paise, today.cover_text, today.fits_cover, today.largest_paise, today.rate_bps)
    assert (done.today.emi_paise, done.today.cover_text, done.today.free_paise) == (
        65_477_44,
        "2.24",
        40 * LAKH,
    )
    assert done.extra_cost_paise == 0 and done.costs_paise == 80 * LAKH


@pytest.mark.parametrize(
    ("bps", "pct", "emi", "free", "cover", "holds"),
    [
        (0, 10, 65_477_44, 32 * LAKH, "1.79", True),
        (0, 22, 65_477_44, 22_40_000_00, "1.25", True),
        (0, 23, 65_477_44, 21_60_000_00, "1.20", False),
        (300, 0, 68_355_26, 40 * LAKH, "2.19", True),
        (600, 20, 71_305_46, 24 * LAKH, "1.29", True),
        (600, 25, 71_305_46, 20 * LAKH, "1.07", False),
    ],
)
def test_t_str_02_the_hand_worked_figures(
    bps: int, pct: int, emi: int, free: int, cover: str, holds: bool
) -> None:
    done = run(bps, pct)
    s = done.stressed
    assert (s.rate_bps, s.emi_paise, s.free_paise, s.cover_text, s.fits_cover) == (
        1100 + bps,
        emi,
        free,
        cover,
        holds,
    )
    assert done.extra_cost_paise == 40 * LAKH - free
    assert done.today.cover_text == "2.24"  # today never moves


def test_t_str_03_more_stress_never_lends_more() -> None:
    last = run().stressed
    for bps, pct in ((100, 0), (100, 5), (300, 5), (300, 15), (600, 15), (600, 30)):
        now = run(bps, pct).stressed
        assert now.largest_paise <= last.largest_paise
        assert now.emi_paise >= last.emi_paise and now.free_paise <= last.free_paise
        last = now


def test_t_str_04_an_odd_cost_rounds_the_extra_cost_up() -> None:
    # Sales Rs 3,333.33 more a month: costs 80,00,000 + 39,999.96 = 80,39,999.96; 1% is 80,399.9996, so 80,400.00.
    done = run(0, 1, AVG_MONTHLY_TURNOVER=(str(10 * LAKH + 3_333_33), "OK"))
    assert done.costs_paise == 80_39_999_96
    assert done.extra_cost_paise == 80_400_00


def test_t_str_05_unknown_sales_apply_no_cost_rise_and_say_so() -> None:
    done = run(300, 20, AVG_MONTHLY_TURNOVER=None)
    assert done.costs_paise is None and done.extra_cost_paise == 0
    assert done.stressed.free_paise == 40 * LAKH and done.stressed.emi_paise == 68_355_26


def test_t_str_06_less_sales_than_free_cash_means_no_costs_to_raise() -> None:
    done = run(0, 30, AVG_MONTHLY_TURNOVER=(str(3 * LAKH), "OK"))
    assert done.costs_paise == 0 and done.stressed == done.today


def test_t_str_07_unknown_free_cash_gives_nothing() -> None:
    assert stress(review(CFADS_ANNUAL=None), 20 * LAKH, 36, **NUMBERS) is None


@pytest.mark.parametrize(
    ("bps", "pct"), [(-1, 0), (MAX_RATE_CHANGE_BPS + 1, 0), (0, -1), (0, MAX_COST_RISE_PCT + 1)]
)
def test_t_str_08_values_out_of_range_are_refused(bps: int, pct: int) -> None:
    with pytest.raises(ValueError):
        stress(review(), 20 * LAKH, 36, rate_change_bps=bps, cost_rise_pct=pct, **NUMBERS)


def test_t_str_09_evidence_names_the_sales_only_when_costs_were_used() -> None:
    assert set(run(300, 0).ev_ids) == {"ev:CFADS_ANNUAL", "ev:DEBT_SERVICE_ANNUAL"}
    assert set(run(0, 10).ev_ids) == {
        "ev:CFADS_ANNUAL",
        "ev:DEBT_SERVICE_ANNUAL",
        "ev:AVG_MONTHLY_TURNOVER",
        "ev:MONTHS_COVERED",
    }


def test_t_str_10_money_stays_whole_paise() -> None:
    done = run(450, 17, AVG_MONTHLY_TURNOVER=(str(10 * LAKH + 7), "OK"))
    for value in (
        done.extra_cost_paise,
        done.stressed.free_paise,
        done.stressed.emi_paise,
        done.stressed.largest_paise,
    ):
        assert type(value) is int
