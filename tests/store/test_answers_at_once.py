"""An objection is answered once: also when two officers answer at the same moment, and never after the decision."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.store.test_decisions import _CASE_ID, _llm_objection, _request, _seed_ready_case

from saakshya.contracts.enums import DecisionKind, ObjectionStatus
from saakshya.contracts.objections import Objection
from saakshya.store import audit_chain, db, lifecycle
from saakshya.store.decisions import finalize_decision
from saakshya.store.repos import objections

pytestmark = pytest.mark.integration
ROUNDS = 20


def _seed(path: Path) -> sqlite3.Connection:
    conn, clock = db.connect_and_migrate(str(path)), FakeClock()
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        objections.insert_objection(conn, _CASE_ID, 1, _llm_objection("OBJ-1"), at=clock.now())
    return conn


def _answer(conn: sqlite3.Connection, who: str) -> Objection:
    return lifecycle.answer_objection(
        conn,
        FakeClock(),
        objection_id="OBJ-1",
        answer_text=f"answer of {who}",
        answered_by=who,
        request_id=f"req-{who}",
    )


def _lines(conn: sqlite3.Connection) -> int:
    sql = "SELECT COUNT(*) FROM audit_log WHERE action = 'OBJECTION_ANSWERED'"
    return int(conn.execute(sql).fetchone()[0])


def test_of_two_answers_at_the_same_moment_one_stays(tmp_path: Path) -> None:
    for n in range(ROUNDS):
        path = tmp_path / f"{n}.db"
        conn, start = _seed(path), threading.Barrier(2)
        given: list[str] = []
        refused: list[str] = []

        def send(
            who: str,
            path: Path = path,
            start: threading.Barrier = start,
            given: list[str] = given,
            refused: list[str] = refused,
        ) -> None:
            own = db.connect(str(path), busy_timeout_ms=30_000)
            try:
                start.wait(timeout=30)
                _answer(own, who)
                given.append(who)
            except ValueError:
                refused.append(who)
            finally:
                own.close()

        threads = [threading.Thread(target=send, args=(w,)) for w in ("officer-1", "officer-2")]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert (len(given), len(refused)) == (1, 1)
        stored = objections.get_objection(conn, "OBJ-1")
        assert stored is not None and stored.status is ObjectionStatus.CLEARED
        assert (stored.answered_by, stored.answer_text) == (given[0], f"answer of {given[0]}")
        assert _lines(conn) == 1
        assert audit_chain.verify_chain(conn) is None
        conn.close()


def test_a_decided_case_takes_no_answer(tmp_path: Path) -> None:
    conn = _seed(tmp_path / "saakshya.db")
    finalize_decision(
        conn,
        FakeClock(),
        _request(kind=DecisionKind.REJECT, reason_text="SYNTHETIC reason"),
        actor_user_id="officer-1",
        request_id="req-d",
        required_rule_ids=SEEDED_RULES,
    )
    with pytest.raises(ValueError, match="decided"):
        _answer(conn, "officer-1")
    stored = objections.get_objection(conn, "OBJ-1")
    assert stored is not None and stored.status is ObjectionStatus.OPEN
    assert _lines(conn) == 0
