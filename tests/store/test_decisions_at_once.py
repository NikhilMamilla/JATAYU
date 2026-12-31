"""Two decisions on one case at the same moment: real threads, one connection each, one database file."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.store.test_decisions import _CASE_ID, _request, _seed_ready_case

from saakshya.contracts.decision import Decision
from saakshya.contracts.enums import CaseStatus, DecisionKind, Role
from saakshya.store import audit_chain, db
from saakshya.store.decisions import (
    CreatorCannotApproveError,
    StaleApprovalError,
    finalize_decision,
)
from saakshya.store.repos import cases, users

pytestmark = pytest.mark.integration
ROUNDS = 30
KEY_1, KEY_2 = "idem-key-0000001", "idem-key-0000002"
Outcome = Decision | Exception


def _open_case(path: Path) -> sqlite3.Connection:
    """A case that user-1 opened, waiting for a decision, and three officers: user-1, officer-1 and officer-2."""
    conn, clock = db.connect_and_migrate(str(path)), FakeClock()
    _seed_ready_case(conn, clock)
    with db.transaction(conn):
        for name in ("user-1", "officer-2"):
            users.insert_user(
                conn,
                user_id=name,
                username=name,
                password_hash="x",
                role=Role.OFFICER,
                at=clock.now(),
            )
    return conn


def _both(path: Path, *calls: tuple[str, dict[str, object]]) -> list[Outcome]:
    """Send every call at the same moment."""
    start, found = threading.Barrier(len(calls)), dict[int, Outcome]()

    def send(n: int, who: str, over: dict[str, object]) -> None:
        conn = db.connect(str(path), busy_timeout_ms=30_000)
        try:
            start.wait(timeout=30)
            found[n] = finalize_decision(
                conn,
                FakeClock(),
                _request(**over),
                actor_user_id=who,
                request_id=f"req-{n}",
                required_rule_ids=SEEDED_RULES,
            )
        except Exception as exc:  # the test looks at it
            found[n] = exc
        finally:
            conn.close()

    threads = [threading.Thread(target=send, args=(n, *call)) for n, call in enumerate(calls)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return [found[n] for n in range(len(calls))]


def _one_decision(conn: sqlite3.Connection, winner: Decision, refused: int) -> None:
    rows = conn.execute("SELECT decision_id, decided_by FROM decisions").fetchall()
    assert [tuple(r) for r in rows] == [(winner.decision_id, winner.decided_by)]
    ledger = [r["status"] for r in conn.execute("SELECT status FROM ledger_drafts")]
    approved = winner.kind == DecisionKind.APPROVE
    assert ledger == ["SANCTIONED" if approved else "DRAFT"]
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None
    assert case.status == (CaseStatus.APPROVED if approved else CaseStatus.REJECTED)
    actions = [r["action"] for r in conn.execute("SELECT action FROM audit_log")]
    assert sorted(actions) == ["DECISION_ACCEPTED"] + ["DECISION_REFUSED"] * refused
    assert audit_chain.verify_chain(conn) is None


def _rounds(tmp_path: Path, check: Callable[[Path, sqlite3.Connection], None]) -> None:
    for n in range(ROUNDS):
        path = tmp_path / f"{n}.db"
        conn = _open_case(path)
        try:
            check(path, conn)
        finally:
            conn.close()


def _exactly_one(found: list[Outcome]) -> Decision:
    won = [f for f in found if isinstance(f, Decision)]
    lost = [f for f in found if isinstance(f, StaleApprovalError)]
    assert (len(won), len(lost)) == (1, 1), found
    return won[0]


def test_approve_against_reject(tmp_path: Path) -> None:
    def check(path: Path, conn: sqlite3.Connection) -> None:
        reject = {
            "kind": DecisionKind.REJECT,
            "reason_text": "Not enough papers.",
            "idempotency_key": KEY_2,
        }
        found = _both(path, ("officer-1", {"idempotency_key": KEY_1}), ("officer-2", reject))
        _one_decision(conn, _exactly_one(found), refused=1)

    _rounds(tmp_path, check)


def test_two_officers_approve(tmp_path: Path) -> None:
    def check(path: Path, conn: sqlite3.Connection) -> None:
        found = _both(
            path,
            ("officer-1", {"idempotency_key": KEY_1}),
            ("officer-2", {"idempotency_key": KEY_2}),
        )
        _one_decision(conn, _exactly_one(found), refused=1)

    _rounds(tmp_path, check)


def test_the_same_click_sent_twice_is_one_decision_and_both_get_it(tmp_path: Path) -> None:
    def check(path: Path, conn: sqlite3.Connection) -> None:
        first, second = _both(path, ("officer-1", {}), ("officer-1", {}))
        assert isinstance(first, Decision) and first == second
        _one_decision(conn, first, refused=0)

    _rounds(tmp_path, check)


def test_the_creator_never_wins_against_another_officer(tmp_path: Path) -> None:
    def check(path: Path, conn: sqlite3.Connection) -> None:
        creator, other = _both(
            path, ("user-1", {"idempotency_key": KEY_1}), ("officer-1", {"idempotency_key": KEY_2})
        )
        # Who comes first is told that it is the creator's own case; who comes second, that it is decided.
        assert isinstance(creator, CreatorCannotApproveError | StaleApprovalError), creator
        assert isinstance(other, Decision), other
        _one_decision(conn, other, refused=1)

    _rounds(tmp_path, check)
