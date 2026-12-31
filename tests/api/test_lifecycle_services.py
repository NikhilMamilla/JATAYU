"""The real-store `Services` adapter (`api/lifecycle_services.py`) end to end on a real SQLite file. Rishith.

The worker (W1-09) does not exist yet, so `_simulate_worker` writes what it will write (proposal, CAM, objections,
policy results, status AWAITING_APPROVAL) through Nikhil's store repositories. TEST ONLY: the API never does this.
Everything else goes through HTTP and `store.lifecycle`.
"""

from __future__ import annotations

import re
import threading
import uuid
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from pydantic import ValidationError
from tests.api.helpers import TEST_SECRET, FakeClock, dev_settings
from tests.store.policy_seed import ACTIVE_RULES, passing_hard_result
from tests.store.sealed import sealed

import saakshya.api.lifecycle_services as lifecycle_services_module
from saakshya.api.app import create_app
from saakshya.api.auth import PasswordHasher
from saakshya.api.deps import RUN_STARTABLE, ApiSettings, AuthenticatedUser
from saakshya.api.errors import ApiError
from saakshya.api.lifecycle_services import LifecycleServices, seed_dev_users
from saakshya.api.schemas import DecisionRequestBody, Role
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.cam import CamSentence, CamVersion
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    CaseStatus,
    DocType,
    FactBasis,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.objections import Objection
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.policy import PolicyResult
from saakshya.contracts.proposal import LoanProposal
from saakshya.contracts.risk import RiskGrade
from saakshya.contracts.transactions import Transaction
from saakshya.orchestrator import policy_wiring
from saakshya.store import db, lifecycle
from saakshya.store.decisions import RoleNotAllowedError
from saakshya.store.repos import (
    audit_log,
    bank_statements,
    cam_versions,
    cases,
    findings,
    policy_results,
    proposals,
)
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

CASES = "/api/v1/cases"
_SHA = "d" * 64
_EV = make_ev_id(_SHA, "T", 1, 1)
_PASSWORDS = {  # test only
    "officer1": "officer1-test-only-pw",
    "officer2": "officer2-test-only-pw",
    "analyst1": "analyst1-test-only-pw",
    "admin1": "admin1-test-only-pw",
}
_ROLES = {
    "officer1": Role.OFFICER,
    "officer2": Role.OFFICER,
    "analyst1": Role.ANALYST,
    "admin1": Role.ADMIN,
}


class StoreHarness:
    """API on `LifecycleServices` over a fresh SQLite file, with three users of known (test-only) passwords."""

    def __init__(self, db_path: Path) -> None:
        self.clock = FakeClock()
        self.db_path = str(db_path)
        self.services = LifecycleServices(self.db_path, self.clock)
        hasher = PasswordHasher(4)
        self.user_ids: dict[str, str] = {}
        for username in (
            "admin1",
            "officer1",
            "officer2",
            "analyst1",
        ):  # admin1 is the bootstrap user
            self.user_ids[username] = self.services.create_user(
                username=username,
                role=_ROLES[username],
                password_hash=hasher.hash(_PASSWORDS[username]),
                created_by=self.user_ids.get("admin1"),
                request_id=f"req-seed-{username}",
            )
        self.client = self.new_client()
        self.conn = db.connect(self.db_path)  # the test's own connection, for seeding and checks

    def new_client(self) -> TestClient:
        """A fresh app (fresh in-memory idempotency cache) over the same database."""
        app = create_app(
            services=self.services,
            settings=dev_settings(max_json_body_bytes=1_048_576),
            clock=self.clock,
        )
        return TestClient(app, raise_server_exceptions=False)

    def headers(
        self, username: str, key: str | None = None, client: TestClient | None = None
    ) -> dict[str, str]:
        resp = (client or self.client).post(
            "/api/v1/auth/login", json={"username": username, "password": _PASSWORDS[username]}
        )
        assert resp.status_code == 200, resp.text
        return {
            "Authorization": f"Bearer {resp.json()['access_token']}",
            "Idempotency-Key": key or str(uuid.uuid4()),
        }

    def create_case(self, label: str = "SYNTHETIC STORE CO") -> str:
        resp = self.client.post(
            CASES, json={"applicant_label": label}, headers=self.headers("officer1")
        )
        assert resp.status_code == 201, resp.text
        case_id: str = resp.json()["case_id"]
        return case_id

    def start_run(self, case_id: str) -> dict[str, Any]:
        resp = self.client.post(f"{CASES}/{case_id}/runs", headers=self.headers("officer1"))
        assert resp.status_code == 202, resp.text
        body: dict[str, Any] = resp.json()
        return body

    def count(self, table: str, case_id: str) -> int:
        row = self.conn.execute(
            f"SELECT COUNT(*) AS n FROM {table} WHERE case_id = ?", (case_id,)
        ).fetchone()
        return int(row["n"])


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _objection(
    objection_id: str,
    *,
    blocker_class: BlockerClass = BlockerClass.OVERRIDABLE,
    severity: Severity = Severity.CRITICAL,
    code: str = "CIRCULAR_TRADING",
) -> Objection:
    return Objection(
        objection_id=objection_id,
        code=code,
        severity=severity,
        blocker_class=blocker_class,
        owner_agent=AgentName.FRAUD,
        raised_by=AgentName.CHALLENGER,
        summary="SYNTHETIC: round-tripping between two accounts",
        status=ObjectionStatus.OPEN,
        ev_ids=(_EV,),
    )


def _simulate_worker(
    h: StoreHarness,
    case_id: str,
    *,
    objections: tuple[Objection, ...] = (),
    policy: tuple[PolicyResult, ...] = (),
) -> None:
    """TEST ONLY stand-in for the worker: what it will write when a run completes."""
    record = cases.get_case(h.conn, case_id)
    assert record is not None
    assert record.current_run_no is not None
    run_no = record.current_run_no
    at = h.clock.now()
    with db.transaction(h.conn):
        proposals.insert_proposal(
            h.conn,
            sealed(
                LoanProposal(
                    proposal_id=f"PROP-{case_id}-{run_no}",
                    case_id=case_id,
                    run_no=run_no,
                    amount_paise=10_00_000_00,
                    tenure_months=36,
                    emi_paise=3_32_143_00,
                    rate_bps=1200,
                    binding_constraint="REQUESTED",
                    risk_grade=RiskGrade.B,
                    sanctionable=True,
                    rounding_unit_paise=1_00_000,
                    proposal_hash="a" * 64,
                )
            ),
            at=at,
        )
        cam_versions.insert_cam_version(
            h.conn,
            sealed(
                CamVersion(
                    cam_id=f"CAM-{case_id}-{run_no}",
                    case_id=case_id,
                    run_no=run_no,
                    version_no=1,
                    sentences=(
                        CamSentence(
                            sentence_id=f"SENT-{case_id}-1",
                            section="summary",
                            claim_ids=("CLAIM-1",),
                            template="t",
                            rendered_text="SYNTHETIC: average monthly credits are stable.",
                            ev_ids=(_EV,),
                        ),
                    ),
                    deleted_count=1,
                    total_candidate_sentences=2,
                    cam_hash="b" * 64,
                )
            ),
            at=at,
        )
        for objection in objections:
            objections_repo.insert_objection(h.conn, case_id, run_no, objection, at=at)
        given = {r.rule_id for r in policy}  # a real run has a result for every rule of the policy
        rest = tuple(
            passing_hard_result().model_copy(update={"rule_id": rule_id})
            for rule_id in ACTIVE_RULES
            if rule_id not in given
        )
        for result in (*policy, *rest):
            policy_results.insert_policy_result(h.conn, case_id, run_no, result, at=at)
        cases.update_case_status(
            h.conn,
            case_id=case_id,
            status=CaseStatus.AWAITING_APPROVAL,
            current_run_no=run_no,
            at=at,
        )


def _ready_case(h: StoreHarness, **worker: Any) -> tuple[str, dict[str, Any]]:
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id, **worker)
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    return case_id, packet


def _decision_body(
    packet: dict[str, Any], kind: str = "APPROVE", reason: str = ""
) -> dict[str, Any]:
    return {
        "kind": kind,
        "case_version": packet["case_version"],
        "run_no": packet["run_no"],
        "proposal_hash": packet["proposal_hash"],
        "cam_hash": packet["cam_hash"],
        "reason_text": reason,
    }


def _err(resp: Response) -> str:
    code: str = resp.json()["error"]["code"]
    return code


# ---------------------------------------------------------------- login and readiness
def test_t_api_90_login_and_ready_on_the_store(h: StoreHarness) -> None:
    assert h.client.get("/api/v1/ready").status_code == 200
    headers = h.headers("officer1")
    me = h.client.get("/api/v1/auth/me", headers=headers).json()
    assert (me["user_id"], me["username"], me["role"]) == (
        h.user_ids["officer1"],
        "officer1",
        "officer",
    )
    bad = h.client.post(
        "/api/v1/auth/login", json={"username": "officer1", "password": "wrong-password"}
    )
    assert bad.status_code == 401
    assert _err(bad) == "E-AUTH-001"
    actions = [e.action.value for e in lifecycle.list_audit(h.conn)]
    assert "AUTH_LOGIN_SUCCEEDED" in actions
    assert "AUTH_LOGIN_FAILED" in actions


# ---------------------------------------------------------------- create, register, start run
def test_t_api_91_create_register_start_enqueues_exactly_one_job(h: StoreHarness) -> None:
    case_id = h.create_case()
    assert h.count("jobs", case_id) == 0
    lifecycle.register_document(  # what the upload router (Hansika) will call
        h.conn,
        h.clock,
        Document(
            doc_id=f"DOC-{case_id}-1",
            case_id=case_id,
            sha256=_SHA,
            doc_type=DocType.BANK_STATEMENT,
            page_count=3,
            size_bytes=1024,
        ),
        actor_user_id=h.user_ids["officer1"],
        request_id="req-register-1",
    )
    key = str(uuid.uuid4())
    headers = h.headers("officer1", key)
    first = h.client.post(f"{CASES}/{case_id}/runs", headers=headers)
    assert first.status_code == 202, first.text
    assert first.json()["status"] == "QUEUED"
    assert first.json()["run_no"] == 1
    assert h.count("jobs", case_id) == 1

    replay = h.client.post(f"{CASES}/{case_id}/runs", headers=headers)  # same key: idempotent
    assert replay.json() == first.json()
    again = h.client.post(
        f"{CASES}/{case_id}/runs", headers=h.headers("officer1")
    )  # new key: refused
    assert again.status_code == 409
    assert _err(again) == "E-API-008"
    assert h.count("jobs", case_id) == 1

    actions = [e.action.value for e in lifecycle.list_audit(h.conn, case_id)]
    assert actions.count("CASE_CREATED") == 1  # written once, by the store (no double audit)
    assert actions.count("RUN_STARTED") == 1
    assert actions.count("DOCUMENT_REGISTERED") == 1
    assert (
        h.client.post(f"{CASES}/CASE-NOPE/runs", headers=h.headers("officer1")).status_code == 404
    )


def _force_status(h: StoreHarness, case_id: str, status: CaseStatus) -> None:
    """TEST ONLY: put a case in `status` directly through the repository, as the worker or a
    decision would. The API never does this."""
    record = cases.get_case(h.conn, case_id)
    assert record is not None
    with db.transaction(h.conn):
        cases.update_case_status(
            h.conn,
            case_id=case_id,
            status=status,
            current_run_no=record.current_run_no,
            at=h.clock.now(),
        )


@pytest.mark.parametrize(
    "status",
    [
        CaseStatus.QUEUED,
        CaseStatus.RUNNING,
        CaseStatus.AWAITING_APPROVAL,
        CaseStatus.APPROVED,
        CaseStatus.REJECTED,
    ],
)
def test_t_api_110_second_start_run_is_refused_in_every_non_startable_status(
    h: StoreHarness, status: CaseStatus
) -> None:
    case_id = h.create_case()
    h.start_run(case_id)
    if status != CaseStatus.QUEUED:
        _force_status(h, case_id, status)
    again = h.client.post(f"{CASES}/{case_id}/runs", headers=h.headers("officer1"))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "E-API-008"
    assert again.json()["error"]["details"] == {"status": status.value}
    assert h.count("jobs", case_id) == 1


def test_t_api_111_store_guard_refuses_when_the_api_pre_check_is_passed(
    h: StoreHarness, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Request 5d: the race the API pre-check cannot close. With the pre-check opened up, the
    store's own `RunNotStartableError` still refuses, and the API maps it to E-API-008."""
    case_id = h.create_case()
    h.start_run(case_id)
    monkeypatch.setattr(lifecycle_services_module, "RUN_STARTABLE", frozenset(CaseStatus))
    again = h.client.post(f"{CASES}/{case_id}/runs", headers=h.headers("officer1"))
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "E-API-008"
    assert again.json()["error"]["details"] == {"status": "QUEUED"}
    assert h.count("jobs", case_id) == 1
    actions = [e.action.value for e in lifecycle.list_audit(h.conn, case_id)]
    assert actions.count("RUN_STARTED") == 1


def test_t_api_112_api_run_startable_matches_the_store() -> None:
    """`api.deps.RUN_STARTABLE` is a copy (api may not import store: `.importlinter`); this keeps
    it equal to the authoritative `store.lifecycle.RUN_STARTABLE` so the two cannot drift."""
    assert RUN_STARTABLE == lifecycle.RUN_STARTABLE


def test_t_api_113_applicant_name_comes_back_as_plain_text(h: StoreHarness) -> None:
    """CaseRecord.applicant_name (request 5a, contracts 0.2.5) is untrusted: stored and returned
    exactly as sent, never escaped, stripped or interpreted by the API."""
    label = 'SYNTHETIC <b>Bold</b> & "Sons" <script>x</script>'
    case_id = h.create_case(label)
    headers = h.headers("officer1")
    detail = h.client.get(f"{CASES}/{case_id}", headers=headers).json()
    assert detail["applicant_label"] == label
    listing = h.client.get(CASES, headers=headers).json()
    assert [c["applicant_label"] for c in listing["items"]] == [label]
    record = cases.get_case(h.conn, case_id)
    assert record is not None
    assert record.applicant_name == label


def test_t_api_92_case_list_and_detail_from_the_store(h: StoreHarness) -> None:
    first = h.create_case("SYNTHETIC ONE")
    second = h.create_case("SYNTHETIC TWO")
    h.start_run(second)
    headers = h.headers("officer1")
    listing = h.client.get(CASES, headers=headers).json()
    assert {c["case_id"] for c in listing["items"]} == {first, second}
    assert listing["total"] == 2
    assert all(c["synthetic"] for c in listing["items"])
    assert {c["applicant_label"] for c in listing["items"]} == {  # request 5a, CCR-005 item 2
        "SYNTHETIC ONE",
        "SYNTHETIC TWO",
    }
    queued = h.client.get(CASES, params={"status": "QUEUED"}, headers=headers).json()
    assert [c["case_id"] for c in queued["items"]] == [second]
    assert queued["total"] == 1
    page = h.client.get(CASES, params={"page": 2, "page_size": 1}, headers=headers).json()
    assert len(page["items"]) == 1
    assert page["total"] == 2

    detail = h.client.get(f"{CASES}/{second}", headers=headers).json()
    assert detail["applicant_label"] == "SYNTHETIC TWO"
    assert detail["created_by"] == h.user_ids["officer1"]
    assert [s["status"] for s in detail["status_history"]] == ["DRAFT", "QUEUED"]
    assert detail["requested_amount_paise"] is None
    assert _err(h.client.get(f"{CASES}/CASE-NOPE", headers=headers)) == "E-API-005"


def test_t_api_93_review_packet_comes_from_the_store(h: StoreHarness) -> None:
    case_id = h.create_case()
    h.start_run(case_id)
    headers = h.headers("officer1")
    early = h.client.get(f"{CASES}/{case_id}/review", headers=headers)
    assert early.status_code == 409
    assert _err(early) == "E-API-008"
    _simulate_worker(h, case_id, objections=(_objection(f"OBJ-{case_id}-1"),))
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=headers).json()
    store_packet = lifecycle.get_review_packet(h.conn, case_id)
    assert store_packet is not None
    assert packet["case_version"] == store_packet.case_version
    assert packet["run_no"] == store_packet.run_no
    assert packet["proposal_hash"] == store_packet.proposal_hash
    assert packet["cam_hash"] == store_packet.cam_hash
    assert packet["proposal"]["rate_bp"] == 1200
    assert packet["cam"]["deleted_count"] == 1
    assert packet["objections"][0]["raised_by"] == "challenger"
    assert packet["blocking"] == {
        "blocked": True,
        "open_objections": 1,
        "open_hard": 0,
        "open_critical": 1,
        "reasons": ["CIRCULAR_TRADING"],
    }


def _store_cycle(h: StoreHarness, case_id: str, *, applicant_holder: str | None) -> None:
    """A CIRCULAR_TRADING finding of the current run, plus one bank statement whose holder role is APPLICANT."""
    record = cases.get_case(h.conn, case_id)
    assert record is not None and record.current_run_no is not None
    run_no = record.current_run_no
    at = h.clock.now()
    with db.transaction(h.conn):
        if applicant_holder is not None:
            account = "e" * 64
            bank_statements.insert_bank_statement(
                h.conn,
                case_id,
                run_no,
                BankStatement(
                    statement_id="STMT-ABC123-01",
                    doc_ev_id=make_ev_id(_SHA, "P", 1, 0),
                    account_holder_key=applicant_holder,
                    account_no_hash=account,
                    holder_role="APPLICANT",
                    account_type="CURRENT",
                    period_start="2026-04-01",
                    period_end="2026-04-30",
                    transactions=(
                        Transaction(
                            ev_id=_EV,
                            statement_id="STMT-ABC123-01",
                            account_holder_key=applicant_holder,
                            account_no_hash=account,
                            seq=1,
                            txn_date="2026-04-05",
                            direction="CR",
                            amount_paise=50_00,
                            narration="SYNTHETIC deposit",
                        ),
                    ),
                ),
                at=at,
            )
        findings.insert_finding(
            h.conn,
            case_id,
            Finding(
                finding_id=f"FINDING-{case_id}-MC",
                code="CIRCULAR_TRADING",
                severity=Severity.CRITICAL,
                basis=FactBasis.RISK_INDICATOR,
                agent=AgentName.FRAUD,
                run_no=run_no,
                summary="Money went round 3 parties and back within 40 days (2 trip(s)).",
                params={
                    "cycle_len": 3,
                    "cycle_party_keys": "MERUVA TEXTILES>TALARI TRADERS>SONVARA FOODS",
                    "cycle_total_paise": 300_000_00,
                    "amount_spread_bp": 120,
                    "elapsed_days": 40,
                    "match_level": "EXACT",
                },
                ev_ids=(_EV,),
            ),
            at=at,
        )


@pytest.mark.parametrize(
    ("holder", "expected"),
    [
        (
            "TALARI TRADERS",
            [("TALARI TRADERS", True), ("SONVARA FOODS", False), ("MERUVA TEXTILES", False)],
        ),
        (None, [("MERUVA TEXTILES", False), ("TALARI TRADERS", False), ("SONVARA FOODS", False)]),
        (
            "NOT IN THE CYCLE",
            [("MERUVA TEXTILES", False), ("TALARI TRADERS", False), ("SONVARA FOODS", False)],
        ),
    ],
)
def test_t_api_114_money_circle_comes_from_the_store_and_the_applicant_is_proved(
    h: StoreHarness, holder: str | None, expected: list[tuple[str, bool]]
) -> None:
    case_id = h.create_case()
    h.start_run(case_id)
    _simulate_worker(h, case_id)
    _store_cycle(h, case_id, applicant_holder=holder)
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    (finding,) = [f for f in packet["findings"] if f["code"] == "CIRCULAR_TRADING"]
    circle = finding["money_circle"]
    assert [(p["label"], p["is_applicant"]) for p in circle["parties"]] == expected
    assert (circle["amount_paise"], circle["elapsed_days"], circle["trips"]) == (300_000_00, 40, 2)


# ---------------------------------------------------------------- decisions through finalize_decision
def test_t_api_94_stale_case_version_is_409_e_dec_001(h: StoreHarness) -> None:
    case_id, packet = _ready_case(h)
    body = {**_decision_body(packet), "case_version": packet["case_version"] + 5}
    resp = h.client.post(f"{CASES}/{case_id}/decision", json=body, headers=h.headers("officer1"))
    assert resp.status_code == 409
    assert _err(resp) == "E-DEC-001"
    refused = [
        e for e in lifecycle.list_audit(h.conn, case_id) if e.action.value == "DECISION_REFUSED"
    ]
    assert [e.error_code for e in refused] == ["E-DEC-001"]


def test_t_api_95_open_critical_objection_is_409_e_dec_002_then_answer_and_approve(
    h: StoreHarness,
) -> None:
    objection_id = "OBJ-T95-1"
    case_id, packet = _ready_case(h, objections=(_objection(objection_id),))
    officer = h.headers("officer1")
    blocked = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    assert blocked.status_code == 409
    assert _err(blocked) == "E-DEC-002"

    answer = h.client.post(
        f"{CASES}/{case_id}/objections/{objection_id}/answer",
        json={
            "answer_text": "SYNTHETIC: both accounts belong to the applicant; transfers are sweeps."
        },
        headers=h.headers("officer1"),
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["status"] == "CLEARED"
    assert answer.json()["answered_by"] == h.user_ids["officer1"]

    packet = h.client.get(f"{CASES}/{case_id}/review", headers=officer).json()
    no_reason = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    assert _err(no_reason) == "E-DEC-007"
    approved = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, reason="Sweep transfers explained; within policy."),
        headers=h.headers("officer2"),
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["resulting_status"] == "APPROVED"
    assert h.client.get(f"{CASES}/{case_id}", headers=officer).json()["status"] == "APPROVED"


def test_an_edited_amount_is_409_and_the_loan_stays_undecided(h: StoreHarness) -> None:
    """The officer read one amount, the database now holds another one under the same fingerprint."""
    case_id, packet = _ready_case(h)
    with db.transaction(h.conn):
        changed = h.conn.execute(
            "UPDATE proposals SET payload_json = replace(payload_json, ?, ?) WHERE case_id = ?",
            ('"amount_paise":100000000', '"amount_paise":990000000', case_id),
        )
    assert changed.rowcount == 1
    shown = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer2")).json()
    assert shown["proposal"]["amount_paise"] == 990000000  # the edit is what the page shows
    resp = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    assert (resp.status_code, _err(resp)) == (409, "E-DEC-001")
    assert h.count("decisions", case_id) == 0


def _decide(h: StoreHarness, case_id: str, body: dict[str, Any], key: str) -> Response:
    return h.client.post(
        f"{CASES}/{case_id}/decision", json=body, headers=h.headers("officer2", key)
    )


@pytest.mark.parametrize("rule_id", ACTIVE_RULES)
def test_approve_is_refused_when_any_one_rule_has_no_result(h: StoreHarness, rule_id: str) -> None:
    case_id, packet = _ready_case(h)
    with db.transaction(h.conn):
        h.conn.execute("DELETE FROM policy_results WHERE rule_id = ?", (rule_id,))
    refused = _decide(h, case_id, _decision_body(packet), "idem-rule-missing-1")
    assert (refused.status_code, _err(refused)) == (409, "E-DEC-006")


def test_approve_is_refused_when_the_policy_cannot_be_loaded(
    h: StoreHarness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case_id, packet = _ready_case(h)
    empty = tmp_path / "no-policy"
    empty.mkdir()
    monkeypatch.setattr(policy_wiring, "POLICY_DIR", empty)
    refused = _decide(h, case_id, _decision_body(packet), "idem-no-policy-1")
    assert (refused.status_code, _err(refused)) == (409, "E-DEC-006")
    last = audit_log.list_for_case(h.conn, case_id, limit=1000)
    assert "E-DEC-006" in [e.error_code for e in last]
    body = _decision_body(packet, "REJECT", "the policy could not be read")
    assert _decide(h, case_id, body, "idem-no-policy-2").status_code in (200, 201)


def test_t_api_96_objection_answer_guards(h: StoreHarness) -> None:
    hard_id, other_id = "OBJ-T96-HARD", "OBJ-T96-OTHER"
    case_id, _ = _ready_case(h, objections=(_objection(hard_id, blocker_class=BlockerClass.HARD),))
    other_case, _ = _ready_case(h, objections=(_objection(other_id),))
    text = {"answer_text": "SYNTHETIC: an answer that is long enough."}
    hard = h.client.post(
        f"{CASES}/{case_id}/objections/{hard_id}/answer", json=text, headers=h.headers("officer1")
    )
    assert hard.status_code == 409
    assert _err(hard) == "E-DEC-005"
    # another case's objection id is not reachable through this case
    cross = h.client.post(
        f"{CASES}/{case_id}/objections/{other_id}/answer", json=text, headers=h.headers("officer1")
    )
    assert cross.status_code == 404
    untouched = objections_repo.get_objection(h.conn, other_id)
    assert untouched is not None
    assert untouched.status == ObjectionStatus.OPEN
    assert other_case != case_id


def test_t_api_97_analyst_gets_403_at_the_api_and_at_the_store(h: StoreHarness) -> None:
    case_id, packet = _ready_case(h)
    resp = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("analyst1")
    )
    assert resp.status_code == 403
    # Even if the API check were bypassed, the store refuses inside its transaction (HA-3).
    analyst = AuthenticatedUser(
        user_id=h.user_ids["analyst1"], username="analyst1", role=Role.ANALYST
    )
    with pytest.raises(RoleNotAllowedError):
        h.services.submit_decision(
            analyst,
            case_id,
            DecisionRequestBody.model_validate(_decision_body(packet)),
            str(uuid.uuid4()),
            "req-bypass",
        )
    assert h.count("decisions", case_id) == 0


def test_t_api_98_idempotency_same_key_same_decision_different_key_409(h: StoreHarness) -> None:
    case_id, packet = _ready_case(h)
    key = str(uuid.uuid4())
    body = _decision_body(packet, kind="REJECT", reason="SYNTHETIC: income not evidenced.")
    url = f"{CASES}/{case_id}/decision"
    first = h.client.post(url, json=body, headers=h.headers("officer1", key))
    assert first.status_code == 200, first.text
    replay = h.client.post(url, json=body, headers=h.headers("officer1", key))
    assert replay.json()["decision_id"] == first.json()["decision_id"]

    # A fresh API process has no in-memory cache: the store's own idempotency answers.
    fresh = h.new_client()
    from_store = fresh.post(url, json=body, headers=h.headers("officer1", key, fresh))
    assert from_store.status_code == 200, from_store.text
    assert from_store.json()["decision_id"] == first.json()["decision_id"]
    third = h.new_client()  # again no API cache, so the conflict below is the store's own E-DEC-004
    changed = third.post(
        url,
        json={**body, "reason_text": "SYNTHETIC: other reason."},
        headers=h.headers("officer1", key, third),
    )
    assert changed.status_code == 409
    assert _err(changed) == "E-DEC-004"

    other_key = h.client.post(url, json=body, headers=h.headers("officer1"))
    assert other_key.status_code == 409
    assert _err(other_key) == "E-DEC-001"  # the case is no longer AWAITING_APPROVAL
    assert h.count("decisions", case_id) == 1


def test_t_api_99_reject_without_reason_is_a_validation_error(h: StoreHarness) -> None:
    case_id, packet = _ready_case(h)
    resp = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, kind="REJECT"),
        headers=h.headers("officer1"),
    )
    assert resp.status_code == 422
    assert _err(resp) == "E-API-002"
    assert h.count("decisions", case_id) == 0


def test_t_api_100_ledger_entry_appears_only_through_finalize_decision(h: StoreHarness) -> None:
    objection_id = "OBJ-T100-1"
    case_id = h.create_case()
    assert h.count("ledger_drafts", case_id) == 0
    h.start_run(case_id)
    assert h.count("ledger_drafts", case_id) == 0
    _simulate_worker(h, case_id, objections=(_objection(objection_id),))
    h.client.post(
        f"{CASES}/{case_id}/objections/{objection_id}/answer",
        json={"answer_text": "SYNTHETIC: explained by the applicant."},
        headers=h.headers("officer1"),
    )
    assert h.count("ledger_drafts", case_id) == 0  # no ledger row before a decision
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    refused = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    assert _err(refused) == "E-DEC-007"
    assert h.count("ledger_drafts", case_id) == 0  # a refusal writes no ledger row
    ok = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, reason="SYNTHETIC: approved for sanction."),
        headers=h.headers("officer2"),
    )
    assert ok.status_code == 200, ok.text
    rows = h.conn.execute(
        "SELECT status FROM ledger_drafts WHERE case_id = ?", (case_id,)
    ).fetchall()
    assert [r["status"] for r in rows] == ["SANCTIONED"]  # a draft sanction record; no money moves


def test_t_api_101_audit_chain_verifies_after_the_whole_flow(h: StoreHarness) -> None:
    case_id, packet = _ready_case(h)
    h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer2")
    )
    admin = h.headers("admin1")
    verify = h.client.get("/api/v1/audit/verify", headers=admin).json()
    assert verify["ok"] is True
    assert verify["first_broken_seq"] is None
    assert verify["events_checked"] >= 6
    assert lifecycle.verify_audit_chain(h.conn) is None
    listing = h.client.get("/api/v1/audit", params={"case_id": case_id}, headers=admin).json()
    actions = [e["action"] for e in listing["items"]]
    assert actions[0] == "DECISION_ACCEPTED"  # newest first
    assert {"CASE_CREATED", "RUN_STARTED", "DECISION_ACCEPTED"} <= set(actions)
    only = h.client.get(
        "/api/v1/audit", params={"action": "AUDIT_CHAIN_VERIFIED"}, headers=admin
    ).json()
    assert only["total"] == 1
    assert all(e["event_hash"] for e in listing["items"])


def test_t_api_102_nothing_named_disburse(h: StoreHarness) -> None:
    forbidden = re.compile(r"disburs|payout|release_funds", re.IGNORECASE)
    spec = h.client.get("/openapi.json").text
    assert not forbidden.search(spec)
    source = Path(lifecycle_services_module.__file__).read_text(encoding="utf-8")
    assert not forbidden.search(source)
    assert all(not forbidden.search(getattr(route, "path", "")) for route in h.client.app.routes)


# ---------------------------------------------------------------- backend selection
def test_t_api_103_store_backend_outside_dev_needs_no_demo_data(tmp_path: Path) -> None:
    settings = ApiSettings(
        env="staging",
        auth_secret=TEST_SECRET,
        bcrypt_cost=4,
        services_backend="store",
        database_path=str(tmp_path / "s.db"),
    )
    client = TestClient(create_app(settings=settings), raise_server_exceptions=False)
    assert client.get("/api/v1/ready").status_code == 200
    conn = db.connect(str(tmp_path / "s.db"))
    assert (
        conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"] == 0
    )  # no dev users outside dev
    login = client.post("/api/v1/auth/login", json={"username": "officer1", "password": "x"})
    assert _err(login) == "E-AUTH-001"


@pytest.mark.parametrize(
    "values",
    [
        {"env": "staging", "services_backend": "dev"},
        {"env": "staging", "demo_data": True},
        {"env": "dev", "services_backend": "dev"},  # dev stand-in still needs demo data on
        {"env": "dev", "demo_data": True, "services_backend": "store", "database_path": "x.db"},
        {"env": "dev", "services_backend": "store"},  # no database path
    ],
)
def test_t_api_104_invalid_backend_settings_refuse_to_start(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ApiSettings.model_validate(values)


def test_t_api_105_from_env_reads_the_backend() -> None:
    settings = ApiSettings.from_env(
        {"SAAKSHYA_ENV": "dev", "SAAKSHYA_SERVICES": "store", "SAAKSHYA_DB_PATH": "/data/s.db"}
    )
    assert settings.backend == "store"
    assert settings.database_path == "/data/s.db"
    assert ApiSettings.from_env({"SAAKSHYA_ENV": "dev", "SAAKSHYA_DEMO_DATA": "1"}).backend == "dev"
    assert ApiSettings.from_env({}).backend == "none"
    with pytest.raises(ValueError, match="SAAKSHYA_SERVICES"):
        ApiSettings.from_env({"SAAKSHYA_SERVICES": "memory"})


def test_t_api_106_dev_store_seeds_dev_users_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    settings = dev_settings(services_backend="store", database_path=str(tmp_path / "dev.db"))
    create_app(settings=settings)
    shown = capsys.readouterr().err
    assert "DEV ONLY - dev users created in the store database" in shown
    assert all(name in shown for name in ("officer1", "officer2", "analyst1", "admin1"))
    services = LifecycleServices(str(tmp_path / "dev.db"), FakeClock())
    assert (
        seed_dev_users(services, PasswordHasher(4)) == {}
    )  # already there: nothing new, nothing shown
    user = services.get_user_by_username("OFFICER1")
    second = services.get_user_by_username("officer2")
    analyst = services.get_user_by_username("analyst1")
    admin = services.get_user_by_username("admin1")
    assert user is not None and analyst is not None and admin is not None and second is not None
    assert user.role == second.role == Role.OFFICER
    created = {  # admin1 is the bootstrap user (SYSTEM), then the creator of the others
        e.subject_ref: e.actor_user_id
        for e in audit_log.list_recent(db.connect(str(tmp_path / "dev.db")))
        if e.action == AuditAction.USER_CREATED
    }
    assert created == {
        admin.user_id: None,
        user.user_id: admin.user_id,
        second.user_id: admin.user_id,
        analyst.user_id: admin.user_id,
    }


def test_t_api_108_users_are_created_through_the_store_with_an_audit_event(
    h: StoreHarness,
) -> None:
    """Request 5c: `store.lifecycle.create_user` writes USER_CREATED; the bootstrap user is SYSTEM-created."""
    events = [e for e in audit_log.list_recent(h.conn) if e.action == AuditAction.USER_CREATED]
    by_subject = {e.subject_ref: e for e in events}
    assert set(by_subject) == set(h.user_ids.values())
    assert by_subject[h.user_ids["admin1"]].actor_user_id is None
    assert by_subject[h.user_ids["officer1"]].actor_user_id == h.user_ids["admin1"]
    stored_hash = h.conn.execute(
        "SELECT password_hash FROM users WHERE username = 'officer1'"
    ).fetchone()[0]
    assert all(stored_hash not in e.model_dump_json() for e in events)


def test_t_api_109_create_user_refusals_map_to_api_codes(h: StoreHarness) -> None:
    hasher = PasswordHasher(4)
    with pytest.raises(ApiError) as taken:
        h.services.create_user(
            username="OFFICER1",  # case-folded: same user
            role=Role.OFFICER,
            password_hash=hasher.hash("another-test-only-pw"),
            created_by=h.user_ids["admin1"],
            request_id="req-dup",
        )
    assert (taken.value.code, taken.value.details) == ("E-API-009", {})  # request #8, 0.2.5
    with pytest.raises(ApiError) as no_creator:
        h.services.create_user(
            username="officer3",
            role=Role.OFFICER,
            password_hash=hasher.hash("another-test-only-pw"),
            created_by=None,  # only the very first user may have no creator
            request_id="req-no-creator",
        )
    assert no_creator.value.code == "E-SYS-001"
    assert h.services.get_user_by_username("officer3") is None


def test_t_api_107_one_connection_per_thread(h: StoreHarness) -> None:
    """sqlite3 refuses a connection used from another thread; a shared one would make this False."""
    results: list[bool] = []
    worker = threading.Thread(target=lambda: results.append(h.services.is_ready()))
    worker.start()
    worker.join()
    assert results == [True]
    assert h.services.is_ready()
