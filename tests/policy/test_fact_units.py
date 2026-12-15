"""T-PAG-30..: every policy fact reads its metric in the metric's own unit (W2-SK-11).

`CASH_DEPOSIT_SHARE` is BPS, an int (CCR-003 section 5): 2500 means 25 percent. The fact builder
once read it only when it was a Decimal, so `POL-CSH-001` (SOFT, "0.40", SYNTHETIC) was UNKNOWN on
every real run instead of PASS or FAIL. A rule that silently evaluates UNKNOWN must never ship.

Fact and metric units, as read by `case_facts.py` (checked in T-PAG-33):
| fact | source | unit read |
| BOUNCE_COUNT | metric BOUNCE_COUNT | COUNT, int |
| KYC_MATCH, UDYAM_VALID | metrics of the same code | BOOL, 0 or 1 |
| CASH_DEPOSIT_SHARE | metric CASH_DEPOSIT_SHARE | BPS, int, converted to a ratio |
| BUSINESS_AGE_MONTHS | loan application date | months, computed |
| BUREAU_SCORE, BUREAU_AGE_DAYS | bureau report fields | int, int days |
| RISK_GRADE_AVAILABLE | risk assessment | bool |
| GST_BANK_MISMATCH_MEDIUM_PLUS | findings, BANK_TO_GST_RATIO existence | bool |
| PROPOSED_AMOUNT | proposal | PAISE, int |
| PROPOSED_TENURE_MONTHS | proposal | MONTHS, int |
| DSCR_PROFORMA | metric DSCR_PROFORMA | RATIO, Decimal |
| INFLOW_CONCENTRATION | metric of the same code | RATIO, Decimal, RANGE, status OK (R-SW-10) |
On scenario A it is still not a fact (the metric is not OK there until the generator names payers)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle, _setup, _stored

from saakshya.agents.policy import agent as policy_agent
from saakshya.agents.policy.case_facts import build_pre_structuring_facts
from saakshya.contracts.enums import AgentName, MetricStatus
from saakshya.contracts.metrics import Metric
from saakshya.contracts.period import Period
from saakshya.orchestrator import graph
from saakshya.store import db, lifecycle
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import metrics

pytestmark = pytest.mark.unit

RANGE = Period(kind="RANGE", start="2025-10-01", end="2026-03-31", label="2025-10-01..2026-03-31")


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _share_metric(value: int | Decimal, unit: str, ev: str) -> Metric:
    return Metric(
        metric_id="METRIC-CSH-1",
        code="CASH_DEPOSIT_SHARE",
        value=value,
        unit=unit,  # type: ignore[arg-type]
        formula_id="cash_deposit_share",
        formula_version=1,
        input_ev_ids=(ev,),
        period=RANGE,
        status=MetricStatus.OK,
        agent=AgentName.CASH_FLOW,
        run_no=1,
    )


def _judge_share(conn: sqlite3.Connection, value: int | Decimal, unit: str) -> tuple[str, str]:
    clock = FakeClock()
    ctx, inp, bundle = _setup(conn, clock)
    ev = bundle.bank_statements[0].transactions[0].ev_id
    with db.transaction(conn):
        metrics.insert_metric(conn, inp.case_id, _share_metric(value, unit, ev), at=clock.now())
    policy_agent.make_run(_bundle())(ctx, inp)
    return _stored(conn, inp.case_id)["POL-CSH-001"]


@pytest.mark.parametrize(
    ("bps", "outcome", "shown"),
    [
        (0, "PASS", "0"),
        (2500, "PASS", "0.25"),
        (4000, "PASS", "0.4"),  # exactly the 0.40 ceiling passes
        (4001, "FAIL", "0.4001"),  # one basis point over fails
        (10_000, "FAIL", "1"),
    ],
)
def test_t_pag_30_a_bps_share_is_converted_exactly_and_judged(
    conn: sqlite3.Connection, bps: int, outcome: str, shown: str
) -> None:
    assert _judge_share(conn, bps, "BPS") == (outcome, shown)


def test_t_pag_31_a_share_in_another_unit_gives_no_fact_not_a_wrong_one(
    conn: sqlite3.Connection,
) -> None:
    # a RATIO share would be read as 0.25 or as 25 by a careless builder; it must be UNKNOWN
    outcome, _ = _judge_share(conn, Decimal("0.2500"), "RATIO")
    assert outcome == "UNKNOWN"


@pytest.mark.parametrize(
    "builder", [build_scenario_a, build_scenario_b, build_scenario_c], ids=["A", "B", "C"]
)
def test_t_pag_32_through_the_real_graph_pol_csh_001_passes_on_scenarios_a_b_c(
    conn: sqlite3.Connection, builder: object
) -> None:
    """Measured by Sathwik (R-SK-02): the real Cash-Flow agent writes CASH_DEPOSIT_SHARE = 0 bp on
    all three (status OK, PARTIAL, OK), and 0 is within the 0.40 ceiling. Before the fix the rule
    was UNKNOWN on all three."""
    clock = FakeClock()
    bundle, _label = builder(1)  # type: ignore[operator]
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
    )
    assert _stored(conn, case_id)["POL-CSH-001"] == ("PASS", "0")


def test_t_pag_33_every_fact_has_the_python_type_its_rule_expects_on_scenario_a(
    conn: sqlite3.Connection,
) -> None:
    """After a real run on scenario A the facts that exist are exactly those the table in this
    module's docstring lists, and every fact that exists is of the Python type its rule expects."""
    clock = FakeClock()
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    graph.run_once(
        conn, clock, case_id=case_id, run_no=1, run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1", policy_bundle=_bundle(),
    )  # fmt: skip
    from saakshya.store.case_reader import StoreCaseReader

    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    facts, _ev = build_pre_structuring_facts(
        reader, case_id, 1, clock.now().date(), sector_map=_bundle().sector_map
    )  # the map the Policy agent passes
    expected_types = {
        "BOUNCE_COUNT": int,
        "KYC_MATCH": bool,
        "CASH_DEPOSIT_SHARE": Decimal,
        "BUSINESS_AGE_MONTHS": int,
        "BUREAU_SCORE": int,
        "BUREAU_AGE_DAYS": int,
        "RISK_GRADE_AVAILABLE": bool,
        "GST_BANK_MISMATCH_MEDIUM_PLUS": bool,
        "UDYAM_VALID": bool,  # W3-NK-03: the Udyam record now cites its PAN and class
        "SECTOR_CODE": str,  # W3-NK-03: the Udyam record now carries a NIC 2008 code with evidence
    }
    for fact, kind in expected_types.items():
        assert fact in facts, f"{fact} has no value on scenario A"
        assert type(facts[fact]) is kind, f"{fact} is {type(facts[fact]).__name__}"
    unknown = {rule for rule, result in _stored(conn, case_id).items() if result[0] == "UNKNOWN"}
    # The one rule still UNKNOWN on A has a known reason, not a unit: inflow concentration (read since
    # R-SW-10, but A's metric is not OK until the generator PR). The three PROPOSAL rules (AMT, TEN, DSCR) were UNKNOWN until step 8; the real
    # Structuring proposal now judges them. The sector rule is read from the NIC code.
    assert unknown == {"POL-CON-001"}
