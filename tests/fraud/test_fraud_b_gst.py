"""T-FRA-51 (W2-SW-13): scenario B **as generated** fires the re-check loop through the real graph.

Before W2-SW-13 B had no GST return, so Fraud reported ``MISSING_FILING`` and never asked for a
re-check; Nikhil's ``test_graph_real_recheck_b.py`` had to add a return by hand. Hand values (see
``tests/synthetic/test_scenario_b_gst_return.py``): bank 29,002,022 against GST 23,600,000 =
1863 bp, OUTSIDE, HIGH (MEDIUM up to 2000 bp, one level higher because the cycle's credit is in
the window); Cash-Flow leaves the cycle's credit (5,000,000) out: 24,002,022.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from decimal import Decimal

import pytest
from synthetic.scenarios import build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import (
    AgentName,
    CaseStatus,
    MessageKind,
    MetricStatus,
    ObjectionStatus,
    Severity,
)
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import messages

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def test_t_fra_51_b_as_generated_fires_the_recheck_loop(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    bundle, label = build_scenario_b(1)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn, clock, case_id=case_id, run_no=1, run_id=f"RUN-{case_id}-0001", correlation_id="c"
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    assert 1 <= state.reroute_counts[AgentName.FRAUD] <= 2 and state.pending_messages == ()

    cycle_credit = label.planted_defects[0].cycle_edges[-1].credit_ev_id  # C -> A, into A
    (ask,) = [
        m for m in messages.list_messages(conn, case_id, 1) if m.kind is MessageKind.REQUEST_RECHECK
    ]
    assert ask.ev_ids == (cycle_credit,)

    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    (adj,) = [m for m in reader.metrics() if m.code == "TOTAL_INFLOW_ADJ"]
    assert adj.value == 24_002_022 and cycle_credit not in adj.input_ev_ids
    assert adj.status is MetricStatus.PARTIAL  # three months: fewer than Cash-Flow requires
    (ratio,) = [m for m in reader.metrics() if m.code == "BANK_TO_GST_RATIO"]
    assert ratio.value == Decimal("1.2289")  # 29,002,022 / 23,600,000; was INSUFFICIENT_PERIOD

    fraud = {f.code: f for f in reader.findings() if f.agent is AgentName.FRAUD}
    assert "MISSING_FILING" not in fraud  # the quarter is filed now
    mismatch = fraud["GST_BANK_MISMATCH"]
    assert (mismatch.status, mismatch.severity) == (ObjectionStatus.OPEN, Severity.HIGH)
    assert {
        k: mismatch.params[k] for k in ("gst_paise", "bank_paise", "ratio_bp", "direction")
    } == {
        "gst_paise": 23_600_000,
        "bank_paise": 29_002_022,
        "ratio_bp": 1863,
        "direction": "BANK_ABOVE_GST",
    }
    assert fraud["CIRCULAR_TRADING"].severity is Severity.CRITICAL  # unchanged (T-FRA-20)
