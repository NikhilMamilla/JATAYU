"""T-ICF-01..10: the `INFLOW_CONCENTRATION` fact for `POL-CON-001` (R-SW-10), tests first.

Written by Sathwik on Nikhil's instruction (15 Dec 2026) before the reading exists. The reading is
Saket's (`case_facts.py`); the generator change that gives scenario A payer names is Nikhil's
(generator 0.7.0). Neither is in this branch.

The reading agreed with Nikhil (15 Dec 2026): a fact exists only for exactly one metric with code
`INFLOW_CONCENTRATION`, period kind RANGE, status OK and unit RATIO. The value goes to the rule as it
is (4 dp, rounded up by the Cash-Flow kernel; no scaling). Anything else gives no fact, so the SOFT rule is UNKNOWN (WARN): INCONCLUSIVE (value None), PARTIAL, another unit, another
period kind, or more than one row. Metric definition: `R-SK-02_metric_handover.md` section 3.

Found while writing these tests: the store gives a whole-number ratio back as an int. `Metric.value`
is `int | DecimalAsString`, so `Decimal("1.0000")` is written as "1.0000" and read back as `1`
(and "0.0000" as `0`); "0.5000" stays a Decimal. A reading that accepts only a Decimal would make a
single-buyer business (concentration 1.0000) UNKNOWN instead of FAIL. T-ICF-02 therefore judges
0.0000 and 1.0000 through the store, and the reading must take a RATIO int as the same exact value.

Markers:
- T-ICF-01, T-ICF-02 and T-ICF-03 are strict xfail until `case_facts.py` reads the metric. The
  change that adds the reading removes their markers.
- T-ICF-10 (scenario A through the real graph) is strict xfail until both the reading and the
  generator's payer names are on `integration`. Whichever of the two lands last removes it.
- T-ICF-04..09 pass today, because the fact is never built. They must keep passing after the
  reading lands: they are its fail-closed cases.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from datetime import date
from decimal import Decimal

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import RUN_NO, _bundle, _setup

from saakshya.agents.policy import agent as policy_agent
from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import metrics, policy_results

pytestmark = pytest.mark.unit

CODE = "INFLOW_CONCENTRATION"
RULE = "POL-CON-001"
RANGE = Period(
    kind="RANGE", start=date(2025, 10, 1), end=date(2026, 3, 31), label="2025-10-01..2026-03-31"
)
MONTH = Period(kind="MONTH", start=date(2026, 3, 1), end=date(2026, 3, 31), label="2026-03")
NOT_READ_YET = pytest.mark.xfail(
    strict=True,
    reason="R-SW-10: case_facts.py does not read INFLOW_CONCENTRATION yet (Saket)",
)


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _metric(
    ev_ids: tuple[str, ...],
    *,
    value: int | Decimal | None = Decimal("0.4167"),
    unit: str = "RATIO",
    status: MetricStatus = MetricStatus.OK,
    period: Period = RANGE,
    reason: str | None = None,
    metric_id: str = "METRIC-CON-1",
) -> Metric:
    return Metric(
        metric_id=metric_id,
        code=CODE,
        value=value,
        unit=unit,  # type: ignore[arg-type]
        formula_id="inflow_concentration",
        formula_version=1,
        input_ev_ids=ev_ids,
        period=period,
        status=status,
        inconclusive_reason=reason,  # type: ignore[arg-type]
        agent=AgentName.CASH_FLOW,
        run_no=RUN_NO,
    )


def _judge(conn: sqlite3.Connection, **kwargs: object) -> tuple[dict[str, object], object, Metric]:
    """Store one metric (built with `kwargs`) on scenario A's case, then build the facts and run the
    real Policy agent with the shipped bundle. Returns (facts, POL-CON-001's result, the metric)."""
    clock = FakeClock()
    ctx, inp, bundle = _setup(conn, clock)
    ev = (bundle.bank_statements[0].transactions[0].ev_id,)
    metric = _metric(ev, **kwargs)  # type: ignore[arg-type]
    with db.transaction(conn):
        metrics.insert_metric(conn, inp.case_id, metric, at=clock.now())
    facts, _ev = build_pre_structuring_facts(
        StoreCaseReader(conn, case_id=inp.case_id, run_no=RUN_NO), inp.case_id, RUN_NO,
        clock.now().date(), sector_map=_bundle().sector_map,
    )  # fmt: skip
    policy_agent.make_run(_bundle())(ctx, inp)
    (result,) = [
        r
        for r in policy_results.list_policy_results(conn, inp.case_id, RUN_NO)
        if r.rule_id == RULE
    ]
    return dict(facts), result, metric


# ----------------------------------------------------------------- the fact exists (xfail for now)


@NOT_READ_YET
def test_t_icf_01_an_ok_range_ratio_is_the_fact_as_it_is(conn: sqlite3.Connection) -> None:
    facts, _result, _metric_row = _judge(conn, value=Decimal("0.4167"))
    assert facts[CODE] == Decimal("0.4167")
    assert type(facts[CODE]) is Decimal  # no float, no BPS conversion


@NOT_READ_YET
@pytest.mark.parametrize(
    ("value", "outcome"),
    [
        (Decimal("0.0000"), "PASS"),  # read back from the store as the int 0
        (Decimal("0.4167"), "PASS"),  # T-CFA-17's PASS value
        (Decimal("0.5000"), "PASS"),  # exactly the 0.50 ceiling passes (LTE)
        (Decimal("0.5001"), "FAIL"),  # one ten-thousandth over fails (the kernel rounds up)
        (Decimal("0.5834"), "FAIL"),  # T-CFA-17's FAIL value
        (Decimal("1.0000"), "FAIL"),  # read back as the int 1: one buyer, must FAIL, not UNKNOWN
    ],
)
def test_t_icf_02_boundary_through_the_real_engine(
    conn: sqlite3.Connection, value: Decimal, outcome: str
) -> None:
    _facts, result, _metric_row = _judge(conn, value=value)
    assert result.outcome == outcome  # type: ignore[attr-defined]


@NOT_READ_YET
def test_t_icf_03_the_rule_cites_the_metrics_evidence(conn: sqlite3.Connection) -> None:
    _facts, result, metric = _judge(conn, value=Decimal("0.4167"))
    assert result.input_ev_ids == metric.input_ev_ids  # type: ignore[attr-defined]


# ------------------------------------------------- no fact: fail closed (pass today, must stay so)


def _assert_no_fact(facts: dict[str, object], result: object) -> None:
    assert CODE not in facts
    assert result.outcome == "UNKNOWN"  # type: ignore[attr-defined]  # SOFT: WARN, never PASS


@pytest.mark.parametrize("reason", ["MISSING_INPUT", "ZERO_DENOMINATOR"])
def test_t_icf_04_inconclusive_gives_no_fact(conn: sqlite3.Connection, reason: str) -> None:
    facts, result, _metric_row = _judge(
        conn, value=None, status=MetricStatus.INCONCLUSIVE, reason=reason
    )
    _assert_no_fact(facts, result)


def test_t_icf_05_partial_gives_no_fact(conn: sqlite3.Connection) -> None:
    # Nikhil, 15 Dec: only an OK metric gives a fact. PARTIAL comes from the statement window
    # (fewer full months than cashflow.required_months, or a gap month), as for scenario B.
    facts, result, _metric_row = _judge(conn, value=Decimal("0.1725"), status=MetricStatus.PARTIAL)
    _assert_no_fact(facts, result)


@pytest.mark.parametrize(("unit", "value"), [("BPS", 4167), ("BPS", 0), ("COUNT", 1)])
def test_t_icf_06_another_unit_gives_no_fact(
    conn: sqlite3.Connection, unit: str, value: int
) -> None:
    # A careless reader would turn BPS 4167 into 4167 (FAIL) or 0.4167 (PASS); either is a guess.
    facts, result, _metric_row = _judge(conn, value=value, unit=unit)
    _assert_no_fact(facts, result)


def test_t_icf_07_a_month_period_gives_no_fact(conn: sqlite3.Connection) -> None:
    # Nikhil, 15 Dec: the reading requires period kind RANGE.
    facts, result, _metric_row = _judge(conn, period=MONTH)
    _assert_no_fact(facts, result)


def test_t_icf_08_two_range_rows_give_no_fact(conn: sqlite3.Connection) -> None:
    # Two rows are ambiguous even when they agree: no fact, never "the first one".
    clock = FakeClock()
    ctx, inp, bundle = _setup(conn, clock)
    ev = (bundle.bank_statements[0].transactions[0].ev_id,)
    with db.transaction(conn):
        for metric_id in ("METRIC-CON-1", "METRIC-CON-2"):
            metrics.insert_metric(
                conn, inp.case_id, _metric(ev, metric_id=metric_id), at=clock.now()
            )
    facts, _ev = build_pre_structuring_facts(
        StoreCaseReader(conn, case_id=inp.case_id, run_no=RUN_NO), inp.case_id, RUN_NO,
        clock.now().date(), sector_map=_bundle().sector_map,
    )  # fmt: skip
    policy_agent.make_run(_bundle())(ctx, inp)
    (result,) = [
        r
        for r in policy_results.list_policy_results(conn, inp.case_id, RUN_NO)
        if r.rule_id == RULE
    ]
    _assert_no_fact(dict(facts), result)


# ------------------------------------------------------------------------ through the real graph


def _graph_con_result(conn: sqlite3.Connection, builder: object) -> object:
    clock = FakeClock()
    bundle, _label = builder(1)  # type: ignore[operator]
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn, clock, case_id=case_id, run_no=1, run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1", policy_bundle=_bundle(),
    )  # fmt: skip
    (result,) = [
        r for r in policy_results.list_policy_results(conn, case_id, 1) if r.rule_id == RULE
    ]
    return result


def test_t_icf_09_scenario_b_stays_unknown_through_the_real_graph(conn: sqlite3.Connection) -> None:
    # B's statement covers one quarter, so its RANGE metrics are PARTIAL (coverage, not names):
    # B's concentration is 0.1725 PARTIAL today and stays PARTIAL with payer names, so the rule
    # stays UNKNOWN (WARN) under the OK-only reading.
    assert _graph_con_result(conn, build_scenario_b).outcome == "UNKNOWN"  # type: ignore[attr-defined]


@pytest.mark.xfail(
    strict=True,
    reason="R-SW-10 and W3-SW-03: needs case_facts.py's reading (Saket) and payer names on A "
    "(Nikhil's generator 0.7.0); the later of the two removes this marker",
)
def test_t_icf_10_scenario_a_passes_through_the_real_graph(conn: sqlite3.Connection) -> None:
    # Acceptance of W2-SW-10 / W3-SW-03: A's top buyer is under 50 % of A's business credits.
    result = _graph_con_result(conn, build_scenario_a)
    assert result.outcome == "PASS"  # type: ignore[attr-defined]
    assert Decimal(result.value_shown) < Decimal("0.50")  # type: ignore[attr-defined]
