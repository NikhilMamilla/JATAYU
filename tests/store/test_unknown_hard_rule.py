"""K1: a HARD rule that could not be checked (UNKNOWN) blocks approval in the store, exactly as a failing one does.

The returned-cheques rule is UNKNOWN when the bank statements do not cover 6 full months. Turning a case down or
sending it back is still allowed."""

from __future__ import annotations

import sqlite3

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.store.test_decisions import _CASE_ID, _request, _seed_ready_case

from saakshya.contracts.enums import DecisionKind, RuleKind
from saakshya.contracts.policy import PolicyResult
from saakshya.store import db
from saakshya.store.decisions import PolicyBlockedError, finalize_decision
from saakshya.store.repos import policy_results

pytestmark = pytest.mark.unit


def _unknown_bounces(conn: sqlite3.Connection, clock: FakeClock) -> None:
    unknown = PolicyResult(
        rule_id="POL-BNC-001",
        outcome="UNKNOWN",
        kind=RuleKind.HARD,
        value_shown="",
        threshold_shown="LTE 3",
        reason_code="UNKNOWN_FACT",
        clause_ref="POL-5.2",
        stage="PRE_STRUCTURING",
    )
    with db.transaction(conn):
        policy_results.insert_policy_result(conn, _CASE_ID, 1, unknown, at=clock.now())


def test_k1_an_unknown_hard_rule_blocks_approval(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    _unknown_bounces(conn, clock)
    with pytest.raises(PolicyBlockedError):
        finalize_decision(
            conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
    row = conn.execute(
        "SELECT error_code FROM audit_log WHERE case_id = ? ORDER BY seq DESC LIMIT 1", (_CASE_ID,)
    ).fetchone()
    assert row["error_code"] == "E-DEC-006"


def test_k1_an_unknown_hard_rule_does_not_stop_a_rejection(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _seed_ready_case(conn, clock)
    _unknown_bounces(conn, clock)
    decision = finalize_decision(
        conn,
        clock,
        _request(kind=DecisionKind.REJECT, reason_text="statements do not cover 6 months"),
        actor_user_id="officer-1",
        request_id="req-1",
        required_rule_ids=SEEDED_RULES,
    )
    assert decision.kind == DecisionKind.REJECT
