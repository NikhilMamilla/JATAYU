"""Seven ways an approval must be stopped or counted once, tried on the real approval code. Made-up data only.

    PYTHONPATH=.:src python spikes/nikhil/approval_safety.py

Every check gets a new database in a temporary folder, with one hand-made case that is ready for approval: a loan, a
memo, and a PASS for every rule of the active policy. Nothing outside that folder is touched and no network is used.
One line for each check. The exit code is 1 if any result is wrong.

It starts where the officer's click reaches the store (`lifecycle.submit_decision`), so it does not show the login, the
web page, or the check that the uploaded papers are unchanged."""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from saakshya.contracts.cam import CamSentence, CamVersion, compute_cam_hash
from saakshya.contracts.decision import Decision, DecisionRequest
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DecisionKind,
    ObjectionStatus,
    Role,
    RuleKind,
    Severity,
)
from saakshya.contracts.objections import Objection
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal, compute_proposal_hash
from saakshya.contracts.risk import RiskGrade
from saakshya.kernel.policy import required_rule_ids
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock
from saakshya.store.repos import cam_versions, cases, objections, policy_results, proposals, users

CASE, OFFICER, CLOCK = "CASE-SAFETY01", "officer-1", SystemClock()
RULES = required_rule_ids(load_active_bundle())


def ready_case(path: Path) -> tuple[sqlite3.Connection, dict[str, Any]]:
    """The database with the case, and the request the officer's page would send."""
    conn, now = db.connect_and_migrate(str(path)), CLOCK.now()
    loan = LoanProposal(
        proposal_id="PROP-SAFETY1",
        case_id=CASE,
        run_no=1,
        amount_paise=10_00_000,
        tenure_months=12,
        emi_paise=90_000,
        rate_bps=1200,
        binding_constraint="REQUESTED",
        risk_grade=RiskGrade.B,
        sanctionable=True,
        rounding_unit_paise=1_00_000,
        proposal_hash="0" * 64,
    )
    loan = loan.model_copy(update={"proposal_hash": compute_proposal_hash(loan)})
    sentence = CamSentence(
        sentence_id="SENT-SAFETY1",
        section="summary",
        claim_ids=("CLAIM-1",),
        template="Sales are steady.",
        rendered_text="Sales are steady.",
    )
    memo = CamVersion(
        cam_id="CAM-SAFETY1",
        case_id=CASE,
        run_no=1,
        version_no=1,
        sentences=(sentence,),
        deleted_count=0,
        cam_hash="0" * 64,
    )
    memo = memo.model_copy(update={"cam_hash": compute_cam_hash(memo)})
    with db.transaction(conn):
        cases.insert_case(
            conn,
            case_id=CASE,
            applicant_name="Made-up Traders",
            created_by="officer-2",
            synthetic=True,
            at=now,
        )
        cases.update_case_status(
            conn, case_id=CASE, status=CaseStatus.AWAITING_APPROVAL, current_run_no=1, at=now
        )
        proposals.insert_proposal(conn, loan, at=now)
        cam_versions.insert_cam_version(conn, memo, at=now)
        for rule_id in RULES:
            result = PolicyResult(
                rule_id=rule_id,
                outcome="PASS",
                kind=RuleKind.HARD,
                value_shown="1",
                threshold_shown="GTE 1",
                reason_code="PASS",
                clause_ref="POL-1.1",
                stage="PROPOSAL",
            )
            policy_results.insert_policy_result(conn, CASE, 1, result, at=now)
        users.insert_user(
            conn, user_id=OFFICER, username=OFFICER, password_hash="x", role=Role.OFFICER, at=now
        )
    case = cases.get_case(conn, CASE)
    assert case is not None
    return conn, {
        "case_id": CASE,
        "kind": DecisionKind.APPROVE,
        "case_version": case.case_version,
        "run_no": 1,
        "proposal_hash": loan.proposal_hash,
        "cam_hash": memo.cam_hash,
        "idempotency_key": "safety-click-0001",
    }


def approve(conn: sqlite3.Connection, request: dict[str, Any]) -> Decision:
    return lifecycle.submit_decision(
        conn,
        CLOCK,
        DecisionRequest.model_validate(request),
        OFFICER,
        request_id="req-safety",
        required_rule_ids=RULES,
    )


def saved(conn: sqlite3.Connection) -> tuple[str, int, int]:
    """`(status of the case, decisions, approved loans)`"""
    count = "SELECT COUNT(*) FROM "
    case = cases.get_case(conn, CASE)
    assert case is not None
    return (
        case.status.value,
        conn.execute(count + "decisions").fetchone()[0],
        conn.execute(count + "ledger_drafts WHERE status = 'SANCTIONED'").fetchone()[0],
    )


def _sql(conn: sqlite3.Connection, statement: str, *values: str) -> None:
    """Somebody with the database file changes exactly one row."""
    with db.transaction(conn):
        changed = conn.execute(statement, values).rowcount
    if changed != 1:
        raise RuntimeError(f"the preparation changed {changed} rows, not 1")


def disable_officer(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    _sql(conn, "UPDATE users SET active = 0 WHERE user_id = ?", OFFICER)


def lose_a_rule(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    _sql(conn, "DELETE FROM policy_results WHERE rule_id = ?", RULES[0])


def _edit(conn: sqlite3.Connection, table: str, old: str, new: str) -> None:
    _sql(
        conn,
        f"UPDATE {table} SET payload_json = replace(payload_json, ?, ?) WHERE instr(payload_json, ?)",  # noqa: S608
        old,
        new,
        old,
    )


def edit_amount(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    _edit(conn, "proposals", '"amount_paise":1000000', '"amount_paise":9900000')


def edit_memo(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    _edit(
        conn,
        "cam_versions",
        '"rendered_text":"Sales are steady."',
        '"rendered_text":"Sales doubled."',
    )


def stale_version(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    """The officer's page is older than the case."""
    request["case_version"] -= 1


def open_objection(conn: sqlite3.Connection, request: dict[str, Any]) -> None:
    objection = Objection(
        objection_id="OBJ-SAFETY1",
        code="AGENT_FAILED",
        severity=Severity.CRITICAL,
        blocker_class=BlockerClass.HARD,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="The fraud check did not finish.",
        status=ObjectionStatus.OPEN,
    )
    with db.transaction(conn):
        objections.insert_objection(conn, CASE, 1, objection, at=CLOCK.now())


Change = Callable[[sqlite3.Connection, dict[str, Any]], None]


def clean_case(path: Path) -> str | None:
    """What is wrong, or None."""
    conn, request = ready_case(path)
    approve(conn, request)
    found = saved(conn)
    return None if found == ("APPROVED", 1, 1) else f"saved {found}"


def refused(path: Path, change: Change, code: str) -> str | None:
    conn, request = ready_case(path)
    change(conn, request)
    try:
        approve(conn, request)
    except ValueError:  # every refusal is one; its code is in the audit trail
        pass
    else:
        return "it was approved"
    last = conn.execute(
        "SELECT action, error_code FROM audit_log ORDER BY seq DESC LIMIT 1"
    ).fetchone()
    found = (*(last or ()), *saved(conn))
    wanted = ("DECISION_REFUSED", code, "AWAITING_APPROVAL", 0, 0)
    return None if found == wanted else f"found {found}"


def double_click(path: Path) -> str | None:
    """The same request twice at the same moment, each on its own connection, as from the web server."""
    conn, request = ready_case(path)
    start, answers = threading.Barrier(2), []

    def click() -> None:
        own = db.connect(str(path))
        try:
            start.wait(timeout=5)
            answers.append(approve(own, request).decision_id)
        except Exception as exc:
            answers.append(type(exc).__name__)
        finally:
            own.close()

    clicks = [threading.Thread(target=click) for _ in range(2)]
    for thread in clicks:
        thread.start()
    for thread in clicks:
        thread.join()
    stored = [row[0] for row in conn.execute("SELECT decision_id FROM decisions")]
    if saved(conn) == ("APPROVED", 1, 1) and answers == stored * 2:
        return None
    return f"saved {saved(conn)}, answers {answers}"


CHECKS: tuple[tuple[str, str, Callable[[Path], str | None]], ...] = (
    ("Clean case", "approved, one decision and one approved loan", clean_case),
    *(
        (
            name,
            f"refused with {code}, nothing approved",
            lambda p, c=change, e=code: refused(p, c, e),
        )
        for name, change, code in (
            ("Disabled officer", disable_officer, "E-DEC-003"),
            ("Missing rule", lose_a_rule, "E-DEC-006"),
            ("Edited amount", edit_amount, "E-DEC-001"),
            ("Edited memo", edit_memo, "E-DEC-001"),
            ("Stale version", stale_version, "E-DEC-001"),
            ("Open critical objection", open_objection, "E-DEC-002"),
        )
    ),
    (
        "Double click",
        "one decision and one approved loan, both clicks get the same answer",
        double_click,
    ),
)


def main() -> int:
    wrong = 0
    with tempfile.TemporaryDirectory(prefix="saakshya-safety-") as folder:
        for number, (name, expected, check) in enumerate(CHECKS):
            try:
                problem = check(Path(folder) / f"{number}.db")
            except Exception as exc:  # a crash is a wrong result too
                problem = f"{type(exc).__name__}: {exc}"
            wrong += problem is not None
            sys.stdout.write(
                f"OK    {name}: {expected}\n"
                if problem is None
                else f"WRONG {name}: should be {expected}; {problem}\n"
            )
    sys.stdout.write(f"{len(CHECKS) - wrong} of {len(CHECKS)} as expected\n")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
