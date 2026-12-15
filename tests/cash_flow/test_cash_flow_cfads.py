"""``CFADS_ANNUAL`` and ``DEBT_SERVICE_ANNUAL`` through the real Cash-Flow agent and store
(CCR-006, contracts 1.1.0; W2-SW-14): T-CFA-23..25.

Hand values, scenarios A and C seed 1 (one 12-month statement for FY2025-26): PAT 120,000,000,
depreciation 30,000,000, finance cost 50,000,000, current maturities 10,000,000 paise, so
CFADS = 200,000,000 and debt service = 60,000,000; 200,000,000 / 60,000,000 = 3.3333 = ``DSCR``.
B and B-single have no financial statements: both codes INCONCLUSIVE ``NO_FINANCIALS`` on the FY
``DSCR`` is written on.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.cash_flow.test_cash_flow_agent import replaced_events, scenario_context
from tests.store.conftest import FakeClock

from saakshya.agents.cash_flow import agent
from saakshya.contracts.enums import MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.store.db import connect_and_migrate

pytestmark = pytest.mark.unit
CODES = ("CFADS_ANNUAL", "DEBT_SERVICE_ANNUAL")
SCENARIOS = ["A_clean", "B_circular", "B_circular_single_account", "C_hidden_instruction"]


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _fy(metrics: tuple[Metric, ...]) -> dict[str, Metric]:
    rows = [m for m in metrics if m.code in (*CODES, "DSCR")]
    assert all(m.period.kind == "FY" for m in rows)
    out = {m.code: m for m in rows}
    assert len(out) == len(rows)  # one row per code
    return out


@pytest.mark.parametrize("scenario", ["A_clean", "C_hidden_instruction"])
def test_t_cfa_23_golden_values_evidence_per_code_and_equal_to_dscr(
    conn: sqlite3.Connection, scenario: str
) -> None:
    out = agent.run(*scenario_context(conn, FakeClock(), scenario))
    fy = _fy(out.metrics)
    cfads, ds, dscr = fy["CFADS_ANNUAL"], fy["DEBT_SERVICE_ANNUAL"], fy["DSCR"]
    assert (cfads.value, cfads.unit, cfads.status) == (200_000_000, "PAISE", MetricStatus.OK)
    assert (ds.value, ds.unit, ds.status) == (60_000_000, "PAISE", MetricStatus.OK)
    assert cfads.period == ds.period == dscr.period  # the same statement, the same FY
    assert (cfads.formula_id, ds.formula_id) == CODES
    assert isinstance(cfads.value, int) and isinstance(ds.value, int)
    ratio = Fraction(cfads.value, ds.value)  # 10/3
    assert dscr.value == Decimal(round(ratio * 10_000)).scaleb(-4) == Decimal("3.3333")
    (fs,) = _BUILDERS[scenario](1)[0].financial_statements
    ev = fs.field_ev_ids
    assert set(cfads.input_ev_ids) == {
        ev["profit_after_tax_paise"],
        ev["depreciation_paise"],
        ev["finance_cost_paise"],
    }
    assert set(ds.input_ev_ids) == {ev["finance_cost_paise"], ev["current_maturities_ltd_paise"]}


@pytest.mark.parametrize("scenario", ["B_circular", "B_circular_single_account"])
def test_t_cfa_24_no_financial_statements_gives_no_financials_on_dscr_fy(
    conn: sqlite3.Connection, scenario: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # generator 0.6.0: B carries financial statements, so the absence case is B with them taken out
    real = _BUILDERS[scenario]

    def without_statements(seed: int) -> object:
        bundle, label = real(seed)
        bundle.financial_statements = []
        return bundle, label

    monkeypatch.setitem(_BUILDERS, scenario, without_statements)
    out = agent.run(*scenario_context(conn, FakeClock(), scenario))
    fy = _fy(out.metrics)
    for code in CODES:
        metric = fy[code]
        assert (metric.status, metric.value, metric.inconclusive_reason) == (
            MetricStatus.INCONCLUSIVE,
            None,
            "NO_FINANCIALS",
        )
        assert metric.period == fy["DSCR"].period
    assert out.missing == ("FINANCIAL_STATEMENTS",)


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_t_cfa_25_one_fy_row_each_per_run_and_a_replay_writes_nothing(
    conn: sqlite3.Connection, scenario: str
) -> None:
    ctx, inp = scenario_context(conn, FakeClock(), scenario)
    first = agent.run(ctx, inp)
    stored = [m for m in ctx.case.metrics() if m.code in CODES]
    assert sorted(m.code for m in stored) == sorted(CODES)  # exactly one of each (A9)
    assert agent.run(ctx, inp).metrics == first.metrics  # deterministic ids and values
    assert replaced_events(conn) == 0
