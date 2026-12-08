"""W2-NK-05 part 6b: scenario B through the REAL Fraud and Cash-Flow agents, with the re-route
passing `recheck_message_id` and `recheck_ev_ids`. The loop ends within the cap of 2 re-routes, and
`TOTAL_INFLOW_ADJ` exists with the flagged credits left out.

Scenario B as generated has no GST return, so Fraud has nothing to compare the bank with and never
asks for a re-check (it reports MISSING_FILING). This test adds one: a return for the same quarter as
B's statements (Apr to Jun 2025) with a turnover far below the bank's, taken with its own document
and evidence from scenario A. Only the GST side is added; B's statements are untouched.
T-FRA-21 is not touched here."""

from __future__ import annotations

import sqlite3
from datetime import date

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.enums import AgentName, CaseStatus, MessageKind
from saakshya.contracts.period import Period
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import messages

pytestmark = pytest.mark.unit

QUARTER = Period(
    kind="RANGE", start=date(2025, 4, 1), end=date(2025, 6, 30), label="2025-04-01..2025-06-30"
)


def test_scenario_b_real_fraud_and_cash_flow_loop_ends_with_total_inflow_adj(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    bundle, _ = build_scenario_b(1)
    a_bundle, _ = build_scenario_a(1)
    bundle.gst_returns = [
        g.model_copy(
            update={"taxable_outward_paise": g.taxable_outward_paise // 1000, "period": QUARTER}
        )
        for g in a_bundle.gst_returns
    ]
    gst_evs = {ev for g in a_bundle.gst_returns for ev in g.field_ev_ids.values()}
    gst_ev_rows = [e for e in a_bundle.evidence if e.ev_id in gst_evs]  # the return's own evidence
    gst_docs = {e.doc_id for e in gst_ev_rows}
    bundle.documents.extend(d for d in a_bundle.documents if d.doc_id in gst_docs)
    bundle.evidence.extend(gst_ev_rows)
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")

    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
    )

    assert state.status == CaseStatus.AWAITING_APPROVAL and state.errors == ()
    assert 1 <= state.reroute_counts[AgentName.FRAUD] <= 2  # ends within the cap of 2 re-routes
    assert state.pending_messages == ()  # every request was answered
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    requests = [
        m for m in messages.list_messages(conn, case_id, 1) if m.kind is MessageKind.REQUEST_RECHECK
    ]
    assert len(requests) == state.reroute_counts[AgentName.FRAUD]
    left_out = {ev for m in requests for ev in m.ev_ids}
    assert left_out  # Fraud flagged at least one applicant credit

    adj = [m for m in reader.metrics() if m.code == "TOTAL_INFLOW_ADJ"]
    assert len(adj) == 1 and isinstance(adj[0].value, int)
    assert left_out.isdisjoint(adj[0].input_ev_ids)  # the flagged credits are not in its inputs
    total = next(
        m for m in reader.metrics() if m.code == "TOTAL_INFLOW" and m.period.label == QUARTER.label
    )
    removed = sum(t.amount_paise for t in reader.transactions() if t.ev_id in left_out)
    assert isinstance(total.value, int) and removed > 0
    assert adj[0].value == total.value - removed  # exactly the flagged credits, nothing else
