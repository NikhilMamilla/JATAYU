"""Cash-Flow's half of the re-check loop (cashflow_design.md section 7; W2-SW-03 rest, R-SW-04).

T-CFA-18 ``TOTAL_INFLOW_ADJ`` on scenario A, hand value; T-CFA-19 fail closed on a bad re-check;
T-CFA-20 the ``inputs_ref`` keys equal the orchestrator's; T-CFA-21 through the real store
(replay writes nothing, a larger set replaces the one metric); T-CFA-22 through the real graph
with the real Fraud agent (the case of ``tests/orchestrator/test_graph_real_fraud.py``), which
reads the metric back and withdraws its GST mismatch (one ``RECORD_REPLACED``).

Hand values, scenario A seed 1 (12 credits, all business, Rs 1,19,99,70.70 in all):
- leave out credits seq 0 (9,996,033 paise) and seq 2 (9,996,931): 119,997,070 - 19,992,964 =
  **100,004,106** paise;
- also leave out seq 4 (10,002,364): 100,004,106 - 10,002,364 = **90,001,742** paise.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from dataclasses import replace

import pytest
from synthetic.generator.cli import _BUILDERS
from tests.cash_flow.test_cash_flow_agent import replaced_events, scenario_context
from tests.orchestrator.conftest import FakeClock as GraphClock
from tests.orchestrator.test_graph_real_fraud import _run as run_real_loop
from tests.store.conftest import FakeClock

from saakshya.agents.cash_flow import agent
from saakshya.contracts.agent_io import AgentInput
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    MessageKind,
    MetricStatus,
    ObjectionStatus,
)
from saakshya.contracts.metrics import Metric
from saakshya.orchestrator import loop
from saakshya.store import lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import findings as findings_repo
from saakshya.store.repos import messages

pytestmark = pytest.mark.unit
ME = AgentName.CASH_FLOW
BUSINESS = 119_997_070
WITHOUT_0_2 = 100_004_106
WITHOUT_0_2_4 = 90_001_742


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _a() -> agent.CaseInputs:
    bundle, _ = _BUILDERS["A_clean"](1)
    return agent.CaseInputs(
        tuple(bundle.bank_statements), bundle.financial_statements, frozenset(), ()
    )


def _ev(inputs: agent.CaseInputs, *seqs: int) -> tuple[str, ...]:
    (stmt,) = inputs.statements
    return tuple(stmt.transactions[s].ev_id for s in seqs)


def _refs(message_id: str | None, ev_ids: tuple[str, ...] | str | None) -> dict[str, str]:
    refs = {}
    if message_id is not None:
        refs[agent.RECHECK_MESSAGE_ID_KEY] = message_id
    if ev_ids is not None:
        refs[agent.RECHECK_EV_IDS_KEY] = ev_ids if isinstance(ev_ids, str) else ",".join(ev_ids)
    return refs


def _adjusted(metrics: tuple[Metric, ...]) -> list[Metric]:
    return [m for m in metrics if m.code == "TOTAL_INFLOW_ADJ"]


def test_t_cfa_18_total_inflow_adj_equals_the_hand_value() -> None:
    inputs = _a()
    first = agent.plan(inputs, "CASE-X", 1)
    assert _adjusted(first.metrics) == [] and len(first.metrics) == 86  # first pass (W2-SW-14: +2)
    ids = _ev(inputs, 0, 2)
    recheck = agent.read_recheck(_refs("MSG-1", (*ids, ids[0])))  # a duplicate is ignored
    built = agent.plan(inputs, "CASE-X", 1, recheck=recheck)
    (adj,) = _adjusted(built.metrics)
    assert (adj.value, adj.unit, adj.status) == (WITHOUT_0_2, "PAISE", MetricStatus.OK)
    (inflow,) = [m for m in first.metrics if m.code == "TOTAL_INFLOW" and m.period.kind == "RANGE"]
    assert inflow.value == BUSINESS and adj.period == inflow.period  # the applicant window
    (stmt,) = inputs.statements
    kept = tuple(t.ev_id for t in stmt.transactions if t.direction == "CR" and t.seq not in (0, 2))
    assert adj.input_ev_ids == (*kept, stmt.doc_ev_id)  # the credits that stay, then the statement
    # every other metric is the first pass's, same id and value: a re-check replaces nothing else
    assert [m for m in built.metrics if m.code != "TOTAL_INFLOW_ADJ"] == list(first.metrics)
    assert (built.status, built.errors) == (AgentStatus.OK, ())
    # an empty set leaves every business credit in: the monthly turnovers summed
    (empty,) = _adjusted(
        agent.plan(inputs, "CASE-X", 1, recheck=agent.read_recheck(_refs("M", ""))).metrics
    )
    turnover = sum(int(m.value or 0) for m in first.metrics if m.code == "MONTHLY_TURNOVER")
    assert empty.value == turnover == BUSINESS


@pytest.mark.parametrize(
    ("message_id", "ev_ids"),
    [
        ("MSG-1", "ev:FFFFFF:T:p001:r001"),  # unknown in this case
        ("MSG-1", "debit"),  # a debit (seq 1), filled in below
        ("MSG-1", "credit,,credit"),  # an empty id between two commas
        (None, "credit"),  # no message id
        ("", "credit"),  # an empty message id
        ("MSG-1", None),  # no ev ids key
    ],
)
def test_t_cfa_19_a_bad_recheck_is_inconclusive_with_an_error(
    message_id: str | None, ev_ids: str | None
) -> None:
    inputs = _a()
    debit, credit = _ev(inputs, 1, 0)
    if ev_ids is not None:
        ev_ids = ev_ids.replace("debit", debit).replace("credit", credit)
    built = agent.plan(inputs, "CASE-X", 1, recheck=agent.read_recheck(_refs(message_id, ev_ids)))
    (adj,) = _adjusted(built.metrics)
    assert (adj.status, adj.value, adj.inconclusive_reason) == (
        MetricStatus.INCONCLUSIVE,
        None,
        "MISSING_INPUT",
    )
    assert built.status is AgentStatus.INCONCLUSIVE
    assert [(e.code, e.retryable) for e in built.errors] == [(agent.ERROR_RECHECK, False)]
    assert all(credit not in e.message and debit not in e.message for e in built.errors)


def test_t_cfa_19b_a_recheck_without_an_applicant_statement_is_an_error() -> None:
    inputs = replace(_a(), statements=())
    built = agent.plan(inputs, "CASE-X", 1, recheck=agent.read_recheck(_refs("M", "x")))
    assert _adjusted(built.metrics) == []
    assert built.status is AgentStatus.INCONCLUSIVE
    assert [e.code for e in built.errors] == [agent.ERROR_RECHECK]


def test_t_cfa_20_inputs_ref_keys_equal_the_orchestrators() -> None:
    assert (agent.RECHECK_MESSAGE_ID_KEY, agent.RECHECK_EV_IDS_KEY) == (
        loop.RECHECK_MESSAGE_ID_KEY,
        loop.RECHECK_EV_IDS_KEY,
    )
    ids = ("ev:AAAAAA:T:p001:r002", "ev:AAAAAA:T:p001:r000")
    read = agent.read_recheck(loop.recheck_refs(loop.Recheck(msg_id="MSG-9", ev_ids=ids)))
    assert read == agent.Recheck(message_id="MSG-9", ev_ids=ids, complete=True)
    assert agent.read_recheck({}) is None
    assert agent.read_recheck({loop.STAGE_KEY: "PRE_CAM"}) is None


def test_t_cfa_21_through_the_real_store_replay_and_a_larger_set(conn: sqlite3.Connection) -> None:
    clock = FakeClock()
    ctx, inp = scenario_context(conn, clock, "A_clean")
    # a replace needs a RUNNING run (store rule), as the graph's begin_run makes it
    lifecycle.begin_run(conn, clock, inp.case_id, 1, policy_hash=inp.policy_hash, request_id="r")
    (stmt,) = ctx.case.bank_statements()
    ids = tuple(stmt.transactions[s].ev_id for s in (0, 2, 4))

    def run_with(refs: dict[str, str]) -> AgentStatus:
        out = agent.run(ctx, AgentInput.model_validate({**inp.model_dump(), "inputs_ref": refs}))
        return out.status

    def stored() -> list[Metric]:
        return _adjusted(StoreCaseReader(conn, case_id=inp.case_id, run_no=1).metrics())

    assert run_with({}) is AgentStatus.OK and stored() == []  # first pass
    assert run_with(_refs("MSG-1", ids[:2])) is AgentStatus.OK
    assert [m.value for m in stored()] == [WITHOUT_0_2] and replaced_events(conn) == 0
    assert run_with(_refs("MSG-1", ids[:2])) is AgentStatus.OK  # replay: nothing new
    assert replaced_events(conn) == 0
    # the answer to Fraud is one stored message: a replay adds none, a first pass sends none
    (answer,) = messages.list_messages(conn, inp.case_id, 1)
    assert (answer.frm, answer.to, answer.kind) == (ME, AgentName.FRAUD, MessageKind.ANSWER)
    assert answer.ev_ids == tuple(sorted(ids[:2]))
    # a second re-route with a strictly larger set: the same id, the new value (store: REPLACE)
    assert run_with(_refs("MSG-2", ids)) is AgentStatus.OK
    assert [m.value for m in stored()] == [WITHOUT_0_2_4] and replaced_events(conn) == 1


def test_t_cfa_22_the_real_loop_writes_one_total_inflow_adj() -> None:
    connection = connect_and_migrate(":memory:")
    try:
        case_id, state = run_real_loop(connection, GraphClock())
        assert state.reroute_counts == {AgentName.FRAUD: 1}
        (ask,) = [
            m
            for m in messages.list_messages(connection, case_id, 1)
            if m.kind is MessageKind.REQUEST_RECHECK
        ]
        reader = StoreCaseReader(connection, case_id=case_id, run_no=1)
        (stmt,) = reader.bank_statements()
        assert set(ask.ev_ids) == {stmt.transactions[0].ev_id, stmt.transactions[2].ev_id}
        (adj,) = _adjusted(reader.metrics())
        assert (adj.value, adj.status, adj.agent) == (WITHOUT_0_2, MetricStatus.OK, ME)
        assert not set(ask.ev_ids) & set(adj.input_ev_ids)
        # one replace: Fraud read the metric back and withdrew its GST mismatch (SUPERSEDED,
        # recon 8.6); the metric itself was written once
        assert replaced_events(connection) == 1
        (withdrawn,) = [
            f
            for f in findings_repo.list_findings(connection, case_id, 1)
            if f.code == "GST_BANK_MISMATCH"
        ]
        assert withdrawn.status is ObjectionStatus.SUPERSEDED
    finally:
        connection.close()
