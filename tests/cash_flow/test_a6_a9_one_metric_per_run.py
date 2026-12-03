"""A6 and A9 (docs/contracts/decisions/CCR-003-004-supplement.md): per run, exactly ONE of each
metric the scorecard reads, so it never has to pick between candidates (never first-wins):

- RANGE-period ``ABB``, ``BOUNCE_COUNT``, ``CASH_DEPOSIT_SHARE``, ``MONTHS_COVERED`` (Cash-Flow);
- FY-period ``DSCR`` (Cash-Flow);
- RANGE-period ``BANK_TO_GST_RATIO`` covering the whole applicant statement window (Fraud).

Metrics of other periods (per month, per quarter) may exist and are not counted. An INCONCLUSIVE
metric still counts as the one metric (for example ``DSCR`` with ``NO_FINANCIALS`` in scenario B).

Every scenario the synthetic generator knows (``_BUILDERS``, so a new scenario is covered without
editing this file) runs through the real graph against the real store (in-memory SQLite), and
the run's stored metrics are counted.

T-A69-01 is ``xfail(strict=True)`` while the Cash-Flow and Fraud agents are stubs that write no
metric (Week 2). Strict: once both agents write their metrics the test XPASSes, which fails the
suite until the marker is removed, so the rule cannot stay unchecked after the agents land.
T-A69-02 checks the counter itself, so the guard is known to catch 0, 2, a wrong agent and a
wrong window.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterable, Iterator, Sequence
from datetime import date
from typing import Any

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.kernel.finance.periods import fy_period, month_period, range_period
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos.metrics import list_metrics

pytestmark = pytest.mark.unit

CF, FR = AgentName.CASH_FLOW, AgentName.FRAUD
ONE_PER_RUN: dict[str, tuple[str, AgentName]] = {
    "ABB": ("RANGE", CF),
    "BOUNCE_COUNT": ("RANGE", CF),
    "CASH_DEPOSIT_SHARE": ("RANGE", CF),
    "MONTHS_COVERED": ("RANGE", CF),
    "DSCR": ("FY", CF),
    "BANK_TO_GST_RATIO": ("RANGE", FR),
}
WHOLE_WINDOW = frozenset({"BANK_TO_GST_RATIO"})


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def a6_a9_violations(metrics: Iterable[Metric], window: tuple[date, date]) -> list[str]:
    """Every breach of A6/A9 in one run's metrics; empty when the run is correct."""
    metrics = tuple(metrics)
    out: list[str] = []
    for code, (kind, agent) in ONE_PER_RUN.items():
        found = [m for m in metrics if m.code == code and m.period.kind == kind]
        if len(found) != 1:
            out.append(f"{code}: {len(found)} {kind}-period metrics, expected exactly 1")
            continue
        (metric,) = found
        if metric.agent != agent:
            out.append(f"{code}: written by {metric.agent}, expected {agent}")
        if code in WHOLE_WINDOW and (metric.period.start, metric.period.end) != window:
            out.append(f"{code}: period {metric.period.label}, expected the window {window}")
    return out


@pytest.mark.xfail(
    strict=True,
    reason="Cash-Flow and Fraud agents are stubs and write no metric yet (Week 2)",
)
@pytest.mark.parametrize("scenario", sorted(_BUILDERS))
def test_t_a69_01_every_scenario_run_writes_exactly_one_of_each(
    conn: sqlite3.Connection, clock: FakeClock, scenario: str
) -> None:
    bundle, _label = _BUILDERS[scenario](1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
    )
    applicant = [s for s in bundle.bank_statements if s.holder_role == "APPLICANT"]
    window = (min(s.period_start for s in applicant), max(s.period_end for s in applicant))
    assert a6_a9_violations(list_metrics(conn, case_id, 1), window) == []


def _metric(code: str, period: Period, agent: AgentName, n: int) -> Metric:
    fields: dict[str, Any] = {
        "metric_id": f"METRIC-{n}",
        "code": code,
        "value": None,
        "unit": "RATIO" if code in {"DSCR", "BANK_TO_GST_RATIO"} else "COUNT",
        "period": period,
        "status": MetricStatus.INCONCLUSIVE,
        "inconclusive_reason": "MISSING_INPUT",
        "agent": agent,
        "run_no": 1,
    }
    return Metric(**fields)


def _run(extra: Sequence[tuple[str, Period, AgentName]] = ()) -> list[Metric]:
    whole = range_period(date(2025, 4, 1), date(2026, 3, 31))
    rows = [
        (code, fy_period(2025) if kind == "FY" else whole, agent)
        for code, (kind, agent) in ONE_PER_RUN.items()
    ]
    return [_metric(c, p, a, n) for n, (c, p, a) in enumerate([*rows, *extra])]


def test_t_a69_02_the_counter_catches_every_breach() -> None:
    window = (date(2025, 4, 1), date(2026, 3, 31))
    correct = _run()
    assert a6_a9_violations(correct, window) == []
    # metrics of other periods are ignored (per-month ABB, per-quarter or per-month ratio)
    monthly = _run([("ABB", month_period(2025, 4), CF), ("BANK_TO_GST_RATIO", fy_period(2025), FR)])
    assert a6_a9_violations(monthly, window) == []
    # zero candidates
    assert a6_a9_violations([m for m in correct if m.code != "DSCR"], window) == [
        "DSCR: 0 FY-period metrics, expected exactly 1"
    ]
    # two candidates (never first-wins)
    twice = _run([("ABB", range_period(date(2025, 4, 1), date(2025, 9, 30)), CF)])
    assert a6_a9_violations(twice, window) == ["ABB: 2 RANGE-period metrics, expected exactly 1"]
    # wrong producer (A7 and the scorecard read the Fraud agent's ratio only)
    wrong = [
        m.model_copy(update={"agent": CF}) if m.code == "BANK_TO_GST_RATIO" else m for m in correct
    ]
    assert a6_a9_violations(wrong, window) == [
        "BANK_TO_GST_RATIO: written by cash_flow, expected fraud"
    ]
    # a RANGE ratio that does not cover the whole statement window
    short = (date(2025, 4, 1), date(2026, 4, 30))
    assert a6_a9_violations(correct, short) == [
        "BANK_TO_GST_RATIO: period 2025-04-01..2026-03-31, expected the window "
        "(datetime.date(2025, 4, 1), datetime.date(2026, 4, 30))"
    ]
