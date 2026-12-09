"""``CFADS_ANNUAL`` and ``DEBT_SERVICE_ANNUAL`` (CCR-006, contracts 1.1.0; W2-SW-14):
T-CFD-01..06 and P-CFD-01 for ``kernel.finance.dscr.cfads_and_debt_service``.

The fixture is finance_design.md 2.4's worked example (``fs()`` from the ``DSCR`` tests): PAT
12 lakh, depreciation 3 lakh, finance cost 5 lakh, current maturities 10 lakh, so CFADS
= 12 + 3 + 5 = 20 lakh, debt service = 5 + 10 = 15 lakh and ``DSCR`` = 20 / 15 = 1.3333.
Evidence ids: r001 PAT, r002 depreciation, r003 finance cost, r004 current maturities.
"""

from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.finance.test_dscr_metrics import FIELD_EV, LAKH, fs

from saakshya.kernel.finance.dscr import (
    AnnualPaise,
    cfads_and_debt_service,
    dscr_from_financials,
)
from saakshya.kernel.finance.numeric import MAX_PAISE, Inconclusive, InconclusiveReason
from saakshya.kernel.finance.periods import fy_period

pytestmark = pytest.mark.unit

PAT, DEP, FIN, CM = (FIELD_EV[f] for f in FIELD_EV)  # r001..r004


def both(*statements: object, fallback: int | None = None) -> tuple[AnnualPaise, AnnualPaise]:
    cover = cfads_and_debt_service(statements, fallback)  # type: ignore[arg-type]
    assert cover is not None
    return cover.cfads, cover.debt_service


def reason(m: AnnualPaise) -> tuple[InconclusiveReason, str]:
    assert isinstance(m.value, Inconclusive)
    return m.value.reason, m.value.detail


def test_t_cfd_01_worked_example_and_evidence_per_code() -> None:
    cfads, ds = both(fs())
    assert (cfads.value, cfads.status, cfads.period) == (20 * LAKH, "OK", fy_period(2025))
    assert (ds.value, ds.status, ds.period) == (15 * LAKH, "OK", fy_period(2025))
    assert cfads.input_ev_ids == (PAT, DEP, FIN)  # PAT, depreciation, finance cost
    assert ds.input_ev_ids == (FIN, CM)  # finance cost, current maturities
    dscr = dscr_from_financials([fs()], None)
    assert dscr is not None and dscr.period == cfads.period  # the same statement and FY
    assert dscr.value == Decimal("1.3333")  # 20 / 15


def test_t_cfd_02_debt_service_zero_is_a_true_value_and_cfads_may_be_negative() -> None:
    cfads, ds = both(fs(finance_cost_paise=0, current_maturities_ltd_paise=0))
    assert (ds.value, ds.status) == (0, "OK")  # a debt-free applicant, not ZERO_DENOMINATOR
    assert cfads.value == 15 * LAKH  # 12 + 3 + 0
    dscr = dscr_from_financials([fs(finance_cost_paise=0, current_maturities_ltd_paise=0)], None)
    assert dscr is not None and reason_of(dscr.value) == InconclusiveReason.ZERO_DENOMINATOR
    loss, _ = both(fs(profit_after_tax_paise=-30 * LAKH))
    assert (loss.value, loss.status) == (-22 * LAKH, "OK")  # -30 + 3 + 5: signed paise


def reason_of(value: object) -> InconclusiveReason:
    assert isinstance(value, Inconclusive)
    return value.reason


def test_t_cfd_03_missing_current_maturities_touches_only_debt_service() -> None:
    cfads, ds = both(fs(current_maturities_ltd_paise=None))
    assert reason(ds) == (InconclusiveReason.MISSING_INPUT, "current_maturities_ltd_paise")
    assert (ds.status, ds.input_ev_ids) == ("INCONCLUSIVE", ())
    assert (cfads.value, cfads.status) == (20 * LAKH, "OK")  # CFADS does not use the field


def test_t_cfd_04_no_statements_conflict_and_part_year() -> None:
    cfads, ds = both(fallback=2024)
    for m in (cfads, ds):  # scenario B: no financial statements
        assert reason(m) == (InconclusiveReason.NO_FINANCIALS, "financial_statements")
        assert m.period == fy_period(2024)
    assert cfads_and_debt_service([], None) is None  # nothing to anchor, nothing written
    cfads, ds = both(fs(), fs(profit_after_tax_paise=1))  # two statements for one FY
    assert (
        reason(cfads)
        == reason(ds)
        == (
            InconclusiveReason.MISSING_INPUT,
            "conflicting_financial_statements",
        )
    )
    cfads, ds = both(fs(months_in_period=9))  # part year: PARTIAL, no annualisation
    assert (cfads.status, cfads.value, ds.status, ds.value) == (
        "PARTIAL",
        20 * LAKH,
        "PARTIAL",
        15 * LAKH,
    )


def test_t_cfd_05_overflow_above_the_paise_cap() -> None:
    cfads, ds = both(fs(profit_after_tax_paise=MAX_PAISE, depreciation_paise=1))
    assert reason(cfads) == (InconclusiveReason.OVERFLOW, "cfads_annual")
    assert ds.value == 15 * LAKH
    cfads, ds = both(fs(finance_cost_paise=MAX_PAISE, profit_after_tax_paise=-MAX_PAISE))
    assert reason(ds) == (InconclusiveReason.OVERFLOW, "debt_service_annual")
    assert cfads.value == 3 * LAKH  # -MAX + 3 lakh + MAX: inside the cap
    # the sum, not one input, is checked: -MAX - 8 lakh - 1 + 3 lakh + 5 lakh = -MAX - 1
    cfads, _ = both(fs(profit_after_tax_paise=-MAX_PAISE - 8 * LAKH - 1))
    assert reason(cfads) == (InconclusiveReason.OVERFLOW, "cfads_annual")  # |value| counts
    edge, _ = both(fs(profit_after_tax_paise=-MAX_PAISE - 8 * LAKH))
    assert edge.value == -MAX_PAISE  # exactly at the cap is still a value


def test_t_cfd_06_a_missing_evidence_id_shows_on_its_own_code_only() -> None:
    def without(*fields: str) -> tuple[AnnualPaise, AnnualPaise]:
        ids = {f: e for f, e in FIELD_EV.items() if f not in fields}
        return both(fs(field_ev_ids=ids))

    cfads, ds = without("finance_cost_paise")  # used by both codes
    assert cfads.missing_evidence_fields == ds.missing_evidence_fields == ("finance_cost_paise",)
    assert (cfads.input_ev_ids, ds.input_ev_ids) == ((PAT, DEP), (CM,))
    assert (cfads.status, ds.status) == ("OK", "OK")  # DSCR's rule: cite what exists
    cfads, ds = without("depreciation_paise")  # CFADS only
    assert (cfads.missing_evidence_fields, ds.missing_evidence_fields) == (
        ("depreciation_paise",),
        (),
    )
    cfads, ds = without("finance_cost_paise", "current_maturities_ltd_paise")
    assert reason(ds) == (InconclusiveReason.MISSING_INPUT, "field_ev_ids")  # none of its own
    assert (cfads.status, cfads.input_ev_ids) == ("OK", (PAT, DEP))


@settings(max_examples=200, deadline=None)
@given(
    pat=st.integers(min_value=-(10**13), max_value=10**13),
    dep=st.integers(min_value=0, max_value=10**13),
    fin=st.integers(min_value=0, max_value=10**13),
    cm=st.integers(min_value=0, max_value=10**13),
)
def test_p_cfd_01_the_two_codes_reproduce_dscr(pat: int, dep: int, fin: int, cm: int) -> None:
    statement = fs(
        profit_after_tax_paise=pat,
        depreciation_paise=dep,
        finance_cost_paise=fin,
        current_maturities_ltd_paise=cm,
    )
    cfads, ds = both(statement)
    assert (cfads.value, ds.value) == (pat + dep + fin, fin + cm)  # exact paise, no rounding
    dscr = dscr_from_financials([statement], None)
    assert dscr is not None
    if ds.value == 0:
        assert reason_of(dscr.value) == InconclusiveReason.ZERO_DENOMINATOR
    else:
        assert isinstance(cfads.value, int) and isinstance(ds.value, int)
        # DSCR = CFADS / DS rounded half-even to 4 dp: computed exactly by hand, no tolerance
        ten_thousandths = round(Fraction(cfads.value * 10_000, ds.value))  # round() is half-even
        assert dscr.value == Decimal(ten_thousandths).scaleb(-4)
