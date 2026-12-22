"""T-FRA-55..: hardening 44 (K10). A worker killed after Fraud's first pass and before Cash-Flow
answers the re-check must recover to the clean run: the replayed Fraud asks for the re-check again.

Hand case of ``test_fraud_readback`` (round-trip rows, April 2026): the pairs flag r1 and r3, and
with GST at 5 lakh the window is OUTSIDE with the bank side above GST, so Fraud asks Cash-Flow to
re-check inflow excluding them.

"Answered" means this run has a Cash-Flow RANGE ``TOTAL_INFLOW_ADJ`` in any status: Cash-Flow
always writes it when it handles a re-check (valued, or INCONCLUSIVE on bad ids).
"""

from __future__ import annotations

from typing import Any

import pytest
from tests.fraud.test_fraud_findings import CREDITS_PAIRED, LAKH, ROUND_TRIP_ROWS, _gst, _statement
from tests.fraud.test_fraud_readback import _adj

from saakshya.agents.fraud import agent
from saakshya.contracts.enums import MessageKind, MetricStatus
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric

pytestmark = pytest.mark.unit
CASE = "CASE-HAND-01"
GST = 5 * LAKH


def _plan(findings: tuple[Finding, ...] = (), metrics: tuple[Metric, ...] = ()) -> Any:
    inputs = agent.CaseInputs(
        (_statement(ROUND_TRIP_ROWS),),
        (_gst(GST),),
        frozenset(),
        findings=findings,
        metrics=metrics,
    )
    return agent.plan(inputs, CASE, 1)


def _rechecks(built: Any) -> list[Any]:
    return [m for m in built.messages if m.kind is MessageKind.REQUEST_RECHECK]


def _first_pass() -> tuple[Any, tuple[Finding, ...]]:
    """Fraud's first pass, and what it left in the store: its findings (the message is written
    first, the findings after it)."""
    built = _plan()
    (ask,) = _rechecks(built)
    assert set(ask.ev_ids) == set(CREDITS_PAIRED)
    return ask, tuple(built.findings)


def test_t_fra_55_a_replay_before_the_answer_asks_again_with_the_same_message() -> None:
    ask, stored = _first_pass()
    (again,) = _rechecks(_plan(findings=stored))  # the replay: findings stored, no answer yet
    assert again == ask  # same msg_id and payload, so the store's insert is a no-op


def test_t_fra_56_an_inconclusive_answer_stops_a_second_ask() -> None:
    _ask, stored = _first_pass()
    inconclusive = _adj(CREDITS_PAIRED).model_copy(
        update={"status": MetricStatus.INCONCLUSIVE, "value": None}
    )
    assert _rechecks(_plan(findings=stored, metrics=(inconclusive,))) == []


def test_t_fra_57_a_replay_of_a_completed_run_asks_nothing() -> None:
    _ask, stored = _first_pass()
    answered = _adj(CREDITS_PAIRED)
    assert _rechecks(_plan(findings=stored, metrics=(answered,))) == []
