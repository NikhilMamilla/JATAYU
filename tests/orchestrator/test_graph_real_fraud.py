"""W2-NK-05 part 6: the re-check loop with the REAL Fraud and Cash-Flow agents (no scripted agent).

Scenario A with two round-trip pairs planted on rows it already has (so every evidence id keeps its
evidence row) and its GST turnover cut by 20 %, so the bank side is above GST. Fraud then sends one
REQUEST_RECHECK, Cash-Flow answers it, Fraud runs again with nothing new to ask (and withdraws its
GST mismatch, which the round-trip credits explain), and the run ends at the human gate. T-FRA-21 is not touched here: it needs the real Challenger and a policy bundle."""

from __future__ import annotations

import sqlite3
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import AgentName, CaseStatus, MessageKind, ObjectionStatus
from saakshya.contracts.transactions import Transaction
from saakshya.orchestrator import graph
from saakshya.store import lifecycle
from saakshya.store.agent_writer import record_subject_ref
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import audit_log, messages
from saakshya.store.repos import findings as findings_repo

pytestmark = pytest.mark.unit

PARTY = "SYN-PARTY-P"
NAME = "SHAKTI TEXTILES"


def _planted(rows: tuple[Transaction, ...], pairs: int) -> tuple[Transaction, ...]:
    """Make `pairs` credit/debit pairs with one party, equal amounts, a few days apart, out of
    rows that exist: the first credit and the first debit after it, then the next such pair."""
    out = list(rows)
    used: set[int] = set()
    done = 0
    for i, credit in enumerate(rows):
        if done == pairs:
            break
        if credit.direction != "CR" or i in used:
            continue
        j = next(
            (k for k in range(i + 1, len(rows)) if rows[k].direction == "DR" and k not in used),
            None,
        )
        if j is None or (rows[j].txn_date - credit.txn_date).days > 20:
            continue
        used |= {i, j}
        out[i] = credit.model_copy(update={"party_key": PARTY, "counterparty_raw": NAME})
        out[j] = rows[j].model_copy(
            update={
                "party_key": PARTY,
                "counterparty_raw": NAME,
                "amount_paise": credit.amount_paise,
            }
        )
        done += 1
    assert done == pairs, "scenario A has no room for the planted pairs"
    return tuple(out)


def _run(conn: sqlite3.Connection, clock: FakeClock, **kw: Any) -> tuple[str, Any]:
    bundle, _ = build_scenario_a(1)
    statement = bundle.bank_statements[0]
    bundle.bank_statements[0] = statement.model_copy(
        update={"transactions": _planted(statement.transactions, 2)}
    )
    bundle.gst_returns = [
        g.model_copy(update={"taxable_outward_paise": g.taxable_outward_paise * 8 // 10})
        for g in bundle.gst_returns
    ]
    case_id = seed_case_from_bundle(conn, clock, bundle)
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        **kw,
    )
    return case_id, state


def test_t_nk05_real_fraud_asks_once_cash_flow_answers_and_the_run_reaches_the_gate(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id, state = _run(conn, clock)
    assert state.status == CaseStatus.AWAITING_APPROVAL
    assert state.current_node == graph.NODE_HUMAN_GATE
    assert state.reroute_counts == {AgentName.FRAUD: 1}  # one request, one re-route
    assert state.pending_messages == ()
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    requests = [
        m for m in messages.list_messages(conn, case_id, 1) if m.kind is MessageKind.REQUEST_RECHECK
    ]
    assert len(requests) == 1 and requests[0].frm is AgentName.FRAUD
    assert requests[0].to is AgentName.CASH_FLOW
    codes = {f.code for f in reader.findings() if f.agent is AgentName.FRAUD}
    assert "ROUND_TRIPPING" in codes
    ratios = [m for m in reader.metrics() if m.code == "BANK_TO_GST_RATIO"]
    assert len(ratios) == 1  # exactly one RANGE ratio, never one per Fraud run (A6)
    replaced = [
        e
        for e in audit_log.list_for_case(conn, case_id, limit=10_000)
        if e.action is AuditAction.RECORD_REPLACED
    ]
    # the second Fraud run reads Cash-Flow's TOTAL_INFLOW_ADJ back (recon 8.6): without the two
    # round-trip credits the bank side is 100,004,106 against GST 98,000,000, 200 bp, within, so
    # it withdraws the mismatch; exactly one replace: its SUPERSEDED version (Nikhil, 7 Dec)
    (withdrawn,) = [
        f for f in findings_repo.list_findings(conn, case_id, 1) if f.code == "GST_BANK_MISMATCH"
    ]
    assert withdrawn.status is ObjectionStatus.SUPERSEDED
    assert [e.subject_ref for e in replaced] == [
        record_subject_ref("findings", withdrawn.finding_id)
    ]
