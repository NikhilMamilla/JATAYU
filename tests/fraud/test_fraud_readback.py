"""Fraud reads Cash-Flow's ``TOTAL_INFLOW_ADJ`` back (recon_design.md 8.6; W2-SW-07 rest):
T-FRA-45..50.

Nikhil's conditions (7 Dec): withdraw ``GST_BANK_MISMATCH`` only with an OK metric that answers this
run's re-check, and never when the bank side is below GST; otherwise the finding stands with
``adjusted=true`` and the adjusted numbers.

Hand case (``test_fraud_findings``'s round-trip rows, April 2026, all credits business): credits
P 1 lakh (r1), P 2 lakh (r3), Q 10 lakh (r5); the round-trip pairs flag r1 and r3 (3 lakh). Bank
13 lakh; adjusted bank 13 - 3 = 10 lakh. Against GST:
- 5 lakh: raw 8/13 = 6154 bp, adjusted 5/10 = 5000 bp, still OUTSIDE: stands, adjusted;
- 10 lakh: raw 3/13 = 2307.69 -> 2308 bp, adjusted 0 bp, WITHIN: withdrawn;
- 11 lakh: raw 2/13 = 1538.46 -> 1538 bp, adjusted 1/11 = 909.09 -> 909 bp, WITHIN but the bank
  side is now below GST: stands, adjusted;
- 20 lakh: bank below GST from the start: no re-check, nothing adjusted.
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.fraud.test_fraud_findings import (
    CREDITS_PAIRED,
    LAKH,
    ROUND_TRIP_ROWS,
    FakeStore,
    _gst,
    _round,
    _row,
    _statement,
)
from tests.orchestrator.conftest import FakeClock as GraphClock
from tests.orchestrator.test_graph_real_fraud import _run as run_real_loop

from saakshya.agents.cash_flow import agent as cash_flow
from saakshya.agents.fraud import agent
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import AgentName, MessageKind, MetricStatus, ObjectionStatus, Severity
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.transactions import Transaction
from saakshya.store.agent_writer import record_subject_ref
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import audit_log
from saakshya.store.repos import findings as findings_repo

pytestmark = pytest.mark.unit
CASE = "CASE-HAND-01"
ADJ = "TOTAL_INFLOW_ADJ"
MISMATCH = "GST_BANK_MISMATCH"
EXTRA = ("flagged_credits_paise", "adjusted_bank_paise", "adjusted_diff_bp")


def _adj(
    excluded: tuple[str, ...], rows: tuple[Transaction, ...] = ROUND_TRIP_ROWS, *, ok: bool = True
) -> Metric:
    """Cash-Flow's own ``TOTAL_INFLOW_ADJ`` for a re-check leaving out ``excluded``. A one-month
    statement is PARTIAL for Cash-Flow (fewer months than required); ``ok`` marks it OK, as a full
    window is (scenario A, T-FRA-50)."""
    inputs = cash_flow.CaseInputs((_statement(rows),), (), frozenset(), ())
    refs = {
        cash_flow.RECHECK_MESSAGE_ID_KEY: "MSG-1",
        cash_flow.RECHECK_EV_IDS_KEY: ",".join(excluded),
    }
    built = cash_flow.plan(inputs, CASE, 1, recheck=cash_flow.read_recheck(refs))
    (metric,) = [m for m in built.metrics if m.code == ADJ]
    assert metric.status is MetricStatus.PARTIAL
    return metric.model_copy(update={"status": MetricStatus.OK}) if ok else metric


def _plan(gst: int, *metrics: Metric, rows: tuple[Transaction, ...] = ROUND_TRIP_ROWS) -> Any:
    inputs = agent.CaseInputs((_statement(rows),), (_gst(gst),), frozenset(), metrics=metrics)
    return agent.plan(inputs, CASE, 1)


def _mismatch(built: Any) -> Finding | None:
    found = [f for f in built.findings if f.code == MISMATCH]
    assert len(found) <= 1
    return found[0] if found else None


def _rechecks(built: Any) -> list[Any]:
    return [m for m in built.messages if m.kind is MessageKind.REQUEST_RECHECK]


def test_t_fra_45_a_persisting_mismatch_stands_with_the_adjusted_numbers() -> None:
    adj = _adj(CREDITS_PAIRED)
    assert adj.value == 10 * LAKH  # 13 - 1 - 2 lakh
    raw, read = _mismatch(_plan(5 * LAKH)), _mismatch(_plan(5 * LAKH, adj))
    assert raw is not None and read is not None
    assert raw.params["adjusted"] is False and not set(EXTRA) & set(raw.params)
    assert read.finding_id == raw.finding_id  # the same finding, now citing the adjustment
    assert read.severity is raw.severity is Severity.CRITICAL  # the raw rule, unchanged
    assert {k: read.params[k] for k in ("adjusted", *EXTRA)} == {
        "adjusted": True,
        "flagged_credits_paise": 3 * LAKH,
        "adjusted_bank_paise": 10 * LAKH,
        "adjusted_diff_bp": 5000,  # 5 / 10 lakh
    }
    assert {k: read.params[k] for k in ("bank_paise", "ratio_bp")} == {
        "bank_paise": 13 * LAKH,  # the raw side and gap stay as measured
        "ratio_bp": 6154,
    }
    assert _rechecks(_plan(5 * LAKH, adj)) == []  # the set it asked about is applied: no new ask


def test_t_fra_46_within_tolerance_after_the_adjustment_withdraws_the_mismatch() -> None:
    first = _mismatch(_plan(10 * LAKH))
    assert first is not None and first.params["ratio_bp"] == 2308
    assert _mismatch(_plan(10 * LAKH, _adj(CREDITS_PAIRED))) is None
    # through the agent and a store: round 1 raises it and asks; Cash-Flow answers; round 2
    # withdraws it: the SUPERSEDED version under the same id, everything else unchanged
    store = FakeStore((_statement(),), (_gst(10 * LAKH),))
    one = _round(store)
    (first,) = [f for f in one.findings if f.code == MISMATCH]  # under the store's case id
    (ask,) = [m for m in one.messages if m.kind is MessageKind.REQUEST_RECHECK]
    assert ask.ev_ids == tuple(sorted(CREDITS_PAIRED))
    adj = _adj(ask.ev_ids)
    store.metrics[adj.metric_id] = adj
    two = _round(store)
    assert two.messages == ()
    stored = store.findings[first.finding_id]
    assert stored == first.model_copy(update={"status": ObjectionStatus.SUPERSEDED})
    assert [f.finding_id for f in two.findings if f.status is ObjectionStatus.SUPERSEDED] == [
        first.finding_id
    ]
    assert {f.code for f in store.findings_view()} == {"ROUND_TRIPPING", "MULTIHOP_NOT_ASSESSABLE"}
    (ratio,) = [m for m in store.metrics.values() if m.code == "BANK_TO_GST_RATIO"]
    assert ratio.value is not None and str(ratio.value) == "1.3000"  # raw: 13 / 10 lakh


def test_t_fra_47_never_withdrawn_when_the_bank_side_is_below_gst() -> None:
    adj = _adj(CREDITS_PAIRED)
    read = _mismatch(_plan(11 * LAKH, adj))
    assert read is not None  # 909 bp is within 1000 bp, but the bank side is now below GST
    assert (read.params["ratio_bp"], read.params["direction"]) == (1538, "BANK_ABOVE_GST")
    assert {k: read.params[k] for k in ("adjusted", *EXTRA)} == {
        "adjusted": True,
        "flagged_credits_paise": 3 * LAKH,
        "adjusted_bank_paise": 10 * LAKH,
        "adjusted_diff_bp": 909,
    }
    below = _mismatch(_plan(20 * LAKH, adj))  # bank below GST from the start: never adjusted
    assert below is not None and below.params["direction"] == "BANK_BELOW_GST"
    assert below.params["adjusted"] is False and not set(EXTRA) & set(below.params)
    assert below == _mismatch(_plan(20 * LAKH))


def _other_run(m: Metric) -> Metric:
    return m.model_copy(update={"run_no": 2})


@pytest.mark.parametrize(
    "change",
    [
        pytest.param(lambda m: _adj(CREDITS_PAIRED[:1]), id="answers-another-set"),
        pytest.param(_other_run, id="another-run"),
        pytest.param(lambda m: m.model_copy(update={"agent": AgentName.FRAUD}), id="not-cash-flow"),
        pytest.param(lambda m: m.model_copy(update={"value": m.value + 1}), id="value-off-by-1"),
        pytest.param(
            lambda m: m.model_copy(
                update={
                    "value": None,
                    "status": MetricStatus.INCONCLUSIVE,
                    "inconclusive_reason": "MISSING_INPUT",
                }
            ),
            id="inconclusive",
        ),
        pytest.param(
            lambda m: m.model_copy(
                update={"input_ev_ids": (*m.input_ev_ids, ROUND_TRIP_ROWS[1].ev_id)}
            ),
            id="cites-a-debit",
        ),
        pytest.param(lambda m: m.model_copy(update={"code": "TOTAL_INFLOW"}), id="another-code"),
    ],
)
def test_t_fra_48_a_metric_that_does_not_answer_this_runs_recheck_changes_nothing(
    change: Any,
) -> None:
    metric = change(_adj(CREDITS_PAIRED))
    for gst in (5 * LAKH, 10 * LAKH):  # neither adjusts a standing mismatch nor withdraws one
        assert _mismatch(_plan(gst, metric)) == _mismatch(_plan(gst))
    two = (_adj(CREDITS_PAIRED), _adj(CREDITS_PAIRED[:1]))  # two of them: which one? none
    assert _mismatch(_plan(10 * LAKH, *two)) == _mismatch(_plan(10 * LAKH))


def test_t_fra_49_a_partial_metric_adjusts_but_never_withdraws() -> None:
    partial = _adj(CREDITS_PAIRED, ok=False)  # as Cash-Flow wrote it
    read = _mismatch(_plan(10 * LAKH, partial))
    assert read is not None  # WITHIN after the adjustment, but only an OK metric withdraws
    assert {k: read.params[k] for k in ("adjusted", *EXTRA)} == {
        "adjusted": True,
        "flagged_credits_paise": 3 * LAKH,
        "adjusted_bank_paise": 10 * LAKH,
        "adjusted_diff_bp": 0,
    }


def test_t_fra_49b_a_strictly_larger_flagged_set_still_asks_again() -> None:
    more = (
        *ROUND_TRIP_ROWS,
        _row(6, 22, "CR", "SYN-PARTY-P", 4 * LAKH),
        _row(7, 24, "DR", "SYN-PARTY-P", 4 * LAKH),
    )
    applied = _adj(CREDITS_PAIRED, rows=more)  # answered the first ask, before r6 was flagged
    (ask,) = _rechecks(_plan(5 * LAKH, applied, rows=more))
    assert set(ask.ev_ids) == {*CREDITS_PAIRED, more[5].ev_id}
    # it does not answer the larger set, so it neither adjusts nor withdraws
    raw = _mismatch(_plan(5 * LAKH, rows=more))
    assert _mismatch(_plan(5 * LAKH, applied, rows=more)) == raw
    answered = _adj(ask.ev_ids, rows=more)
    assert _rechecks(_plan(5 * LAKH, answered, rows=more)) == []


def test_t_fra_50_the_real_loop_withdraws_the_mismatch_once() -> None:
    conn = connect_and_migrate(":memory:")
    try:
        case_id, state = run_real_loop(conn, GraphClock())
        assert state.reroute_counts == {AgentName.FRAUD: 1}
        replaced = [
            e
            for e in audit_log.list_for_case(conn, case_id, limit=10_000)
            if e.action is AuditAction.RECORD_REPLACED
        ]
        assert len(replaced) == 1
        reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
        (adj,) = [m for m in reader.metrics() if m.code == ADJ]
        assert (adj.value, adj.status) == (100_004_106, MetricStatus.OK)
        visible = {f.code for f in reader.findings() if f.agent is AgentName.FRAUD}
        assert MISMATCH not in visible and "ROUND_TRIPPING" in visible  # the round trip stays
        (withdrawn,) = [  # the store keeps the row; readers no longer see it
            f for f in findings_repo.list_findings(conn, case_id, 1) if f.code == MISMATCH
        ]
        assert withdrawn.status is ObjectionStatus.SUPERSEDED
        assert replaced[0].subject_ref == record_subject_ref("findings", withdrawn.finding_id)
        # 119,997,070 against GST 98,000,000 before: 1833 bp; 100,004,106 after: 200 bp, within
        assert (withdrawn.params["bank_paise"], withdrawn.params["gst_paise"]) == (
            119_997_070,
            98_000_000,
        )
        assert withdrawn.params["adjusted"] is False  # the first round's content, superseded
        (ratio,) = [m for m in reader.metrics() if m.code == "BANK_TO_GST_RATIO"]
        assert ratio.value is not None and ratio.value > 1  # raw, decision (2)
    finally:
        conn.close()


def test_t_fra_49c_nothing_left_on_either_side_is_no_gap_and_no_withdrawal() -> None:
    rows = ROUND_TRIP_ROWS[:4]  # only the two round-trip pairs: every business credit flagged
    adj = _adj(CREDITS_PAIRED, rows=rows)
    assert adj.value == 0
    read = _mismatch(_plan(0, adj, rows=rows))
    assert read is not None  # GST 0 against bank 0 has no measurable gap: never a withdrawal
    assert read.params["ratio_bp"] == 10_000 and read.params["adjusted"] is True
    assert (read.params["flagged_credits_paise"], read.params["adjusted_bank_paise"]) == (
        3 * LAKH,
        0,
    )
    assert "adjusted_diff_bp" not in read.params
