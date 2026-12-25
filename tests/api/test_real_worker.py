"""W2-RS-05: the API on cases completed by the REAL worker, no TEST ONLY worker stand-in. Rishith. Synthetic data.

Path per scenario A, B, C:
1. TEST INPUT, labelled: the scenario's documents are loaded with `seed_case_from_bundle`. The upload router
   (Hansika, W3-HK-02) does not exist yet; this is the only stand-in left in the path.
2. HTTP: `POST /cases/{id}/runs` queues the job.
3. The real worker (W2-NK-12, #120): in process, `main.prepare()` (the start-up gate: active policy bundle and
   pinned scorecard) then `main.serve(..., until_idle=True)` (the claim loop); as a process, T-API-123 starts
   `python -m saakshya.orchestrator.main` on the API's own database file.
4. HTTP: case detail, review packet, decision, audit verify.

Since step 8 (Wed 16 Dec) the real worker also runs the real Structuring planner, so a completed case has a
`LoanProposal` and a `CamVersion` and `GET /review` returns the packet (T-API-121, T-API-122). A case whose
Structuring wrote no proposal (T-API-124: no loan application) still answers 409 E-API-008 that names what is
missing (R-RS-04, agreed Tue 8 Dec: the API says why, the worker does not hold the case; T-API-125).

Gate G2b: T-API-127 takes A, B and C through the decision step with the packet's own hashes. A and C have no open
objection and an APPROVE is accepted; B is refused with E-DEC-002 (open HARD objection, POL-FRD-001 FAIL), the refusal
is audited and the case stays at the gate. T-API-128: a case with no applicant bank statement stops at NEEDS_DOCS (real
Intake, #131; routing, #146) and is never offered for approval.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.api.test_lifecycle_services import CASES, StoreHarness, _decision_body, _err
from tests.orchestrator.conftest import seed_case_from_bundle
from tests.orchestrator.test_worker_process_kill9 import _stop, _wait_for_gate, _worker

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.contracts.audit import AuditAction
from saakshya.contracts.enums import BlockerClass, RuleKind
from saakshya.contracts.review import objection_blocks_approval
from saakshya.orchestrator import main
from saakshya.store import lifecycle
from saakshya.store.repos import cam_versions, cases, policy_results, proposals, risk_assessments
from saakshya.store.repos import metrics as metrics_repo
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

Builder = Callable[[int], tuple[CaseBundle, object]]
SCENARIOS = [
    pytest.param(build_scenario_a, "A", id="A"),
    pytest.param(build_scenario_b, "B", id="B"),
    pytest.param(build_scenario_c, "C", id="C"),
]
# The demo seed's business names (spikes/rishith/seed_real_worker_cases.py). T-API-127 and T-API-128 also run with
# them, to show the name on the case changes no result.
DEMO_NAMES = {
    "A": "Meruva Textiles",
    "B": "Talari Traders",
    "C": "Sonvara Foods",
    "N": "Palmora Agro",
}


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _queue_through_the_api(
    h: StoreHarness, builder: Builder, name: str, applicant_name: str | None = None
) -> str:
    bundle, _label = builder(1)
    # TEST INPUT: documents loaded without the upload router (Week 3). The API's id pattern needs a plain id.
    case_id = seed_case_from_bundle(
        h.conn,
        cast(Any, h.clock),
        bundle,
        case_id=f"CASE-RW-{name}",
        applicant_name=applicant_name,
    )
    started = h.start_run(case_id)  # HTTP
    assert (started["status"], started["run_no"]) == ("QUEUED", 1)
    return case_id


def _complete_with_the_real_worker(
    h: StoreHarness, builder: Builder, name: str, applicant_name: str | None = None
) -> str:
    case_id = _queue_through_the_api(h, builder, name, applicant_name)
    startup = main.prepare()  # the worker's start-up gate: active policy bundle, pinned scorecard
    ran = main.serve(h.conn, h.clock, startup, until_idle=True, worker_id="worker-rs05")
    assert ran == 1
    return case_id


def _assert_completed_through_the_api(h: StoreHarness, case_id: str) -> None:
    detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1"))
    assert detail.status_code == 200, detail.text
    assert detail.json()["status"] == "AWAITING_APPROVAL"
    record = cases.get_case(h.conn, case_id)
    assert record is not None and record.current_run_no == 1
    job = h.conn.execute(
        "SELECT status FROM jobs WHERE case_id = ? AND run_no = 1", (case_id,)
    ).fetchone()
    assert job["status"] == "SUCCEEDED"
    assessment = risk_assessments.get_risk_assessment(h.conn, case_id, 1)
    assert assessment is not None and assessment.scorecard_hash == SCORECARD_V1_HASH
    verify = h.client.get("/api/v1/audit/verify", headers=h.headers("admin1"))
    assert verify.status_code == 200 and verify.json()["ok"] is True


@pytest.mark.parametrize(("builder", "name"), SCENARIOS)
def test_t_api_120_the_real_worker_completes_a_run_queued_through_the_api(
    h: StoreHarness, builder: Builder, name: str
) -> None:
    case_id = _complete_with_the_real_worker(h, builder, name)
    _assert_completed_through_the_api(h, case_id)


@pytest.mark.skipif(sys.platform == "win32", reason="needs POSIX signals to stop the worker")
@pytest.mark.parametrize(("builder", "name"), SCENARIOS)
def test_t_api_123_the_worker_process_completes_a_run_queued_through_the_api(
    h: StoreHarness, builder: Builder, name: str
) -> None:
    """The real `python -m saakshya.orchestrator.main` process on the API's own database file."""
    case_id = _queue_through_the_api(h, builder, name)
    proc = _worker(Path(h.db_path), f"worker-rs05-{name}")
    _wait_for_gate(Path(h.db_path), case_id, proc)
    _stop(proc)
    _assert_completed_through_the_api(h, case_id)


def test_t_api_124_without_a_proposal_the_api_names_what_is_missing(h: StoreHarness) -> None:
    """R-RS-04 (agreed Tue 8 Dec): when Structuring writes no proposal the worker still moves the case to
    AWAITING_APPROVAL, and the review request names the missing part instead of a bare 409. Here the
    TEST INPUT has no loan application, so Structuring is INCONCLUSIVE (`MISSING_SOURCE:LOAN_APPLICATION`)."""
    bundle, _label = build_scenario_a(1)
    bundle.loan_applications = []  # TEST INPUT: no loan application was uploaded
    case_id = seed_case_from_bundle(h.conn, cast(Any, h.clock), bundle, case_id="CASE-RW-NOAPP")
    h.start_run(case_id)  # HTTP
    assert (
        main.serve(h.conn, h.clock, main.prepare(), until_idle=True, worker_id="worker-rs05") == 1
    )
    assert proposals.latest_proposal(h.conn, case_id, 1) is None
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1"))
    assert resp.status_code == 409 and _err(resp) == "E-API-008"
    assert resp.json()["error"]["details"] == {
        "status": "AWAITING_APPROVAL",
        "reason": "NO_REVIEW_PACKET",
        "missing": "LOAN_PROPOSAL",
    }
    refused = _approve_without_a_packet(h, case_id)
    assert refused.status_code == 409 and _err(refused) == "E-DEC-001"
    assert h.count("decisions", case_id) == 0


def test_t_api_125_a_case_with_no_run_yet_names_the_run_as_missing(h: StoreHarness) -> None:
    bundle, _label = build_scenario_a(1)
    case_id = seed_case_from_bundle(h.conn, cast(Any, h.clock), bundle, case_id="CASE-RW-NORUN")
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1"))
    assert resp.status_code == 409 and _err(resp) == "E-API-008"
    details = resp.json()["error"]["details"]
    assert (details["reason"], details["missing"]) == ("NO_REVIEW_PACKET", "RUN")


def _approve_without_a_packet(h: StoreHarness, case_id: str) -> Any:
    """APPROVE as an officer would send it with no packet to read the hashes from: the case's current version, run 1
    and placeholder hashes (the UI offers no Approve button here; this is the server's own refusal)."""
    detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1")).json()
    body = {
        "kind": "APPROVE",
        "case_version": detail["case_version"],
        "run_no": 1,
        "proposal_hash": "0" * 64,
        "cam_hash": "0" * 64,
        "reason_text": "",
    }
    return h.client.post(f"{CASES}/{case_id}/decision", json=body, headers=h.headers("officer1"))


def _refusals(h: StoreHarness, case_id: str) -> list[str | None]:
    return [
        e.error_code
        for e in lifecycle.list_audit(h.conn, case_id)
        if e.action == AuditAction.DECISION_REFUSED
    ]


@pytest.mark.parametrize("named", [False, True], ids=["default-name", "demo-name"])
@pytest.mark.parametrize(("builder", "name"), SCENARIOS)
def test_t_api_127_an_approve_with_the_packets_hashes_is_accepted_on_a_and_c_and_refused_on_b(
    h: StoreHarness, builder: Builder, name: str, named: bool
) -> None:
    case_id = _complete_with_the_real_worker(h, builder, name, DEMO_NAMES[name] if named else None)
    if named:
        assert cases.get_case(h.conn, case_id).applicant_name == DEMO_NAMES[name]  # type: ignore[union-attr]
    proposal = proposals.latest_proposal(h.conn, case_id, 1)
    assert proposal is not None and proposal.sanctionable  # the real Structuring's (step 8)
    assert any(m.code == "DSCR_PROFORMA" for m in metrics_repo.list_metrics(h.conn, case_id, 1))
    packet = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1")).json()
    assert packet["proposal_hash"] == proposal.proposal_hash

    stored = objections_repo.list_objections(h.conn, case_id, 1)
    resp = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer1")
    )
    if name == "B":
        # An open HARD objection refuses APPROVE with E-DEC-002; POL-FRD-001 stays a HARD FAIL.
        assert any(
            objection_blocks_approval(o) and o.blocker_class == BlockerClass.HARD for o in stored
        )
        results = {r.rule_id: r for r in policy_results.list_policy_results(h.conn, case_id, 1)}
        assert (results["POL-FRD-001"].kind, results["POL-FRD-001"].outcome) == (
            RuleKind.HARD,
            "FAIL",
        )
        assert resp.status_code == 409, resp.text
        assert _err(resp) == "E-DEC-002"
        assert h.count("decisions", case_id) == 0
        detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1")).json()
        assert detail["status"] == "AWAITING_APPROVAL"
        assert _refusals(h, case_id) == ["E-DEC-002"]  # the refused attempt is in the audit trail
    else:
        assert not any(objection_blocks_approval(o) for o in stored)
        assert resp.status_code == 200, resp.text
        assert resp.json()["resulting_status"] == "APPROVED"
        assert h.count("decisions", case_id) == 1
    verify = h.client.get("/api/v1/audit/verify", headers=h.headers("admin1"))
    assert verify.status_code == 200 and verify.json()["ok"] is True


@pytest.mark.parametrize("named", [False, True], ids=["default-name", "demo-name"])
def test_t_api_128_a_case_with_no_applicant_bank_statement_stops_at_needs_docs_and_is_never_offered(
    h: StoreHarness, named: bool
) -> None:
    bundle, _label = build_scenario_a(1)
    bundle.bank_statements = []  # TEST INPUT: no applicant bank statement was uploaded
    case_id = seed_case_from_bundle(
        h.conn,
        cast(Any, h.clock),
        bundle,
        case_id="CASE-RW-NODOCS",
        applicant_name=DEMO_NAMES["N"] if named else None,
    )
    h.start_run(case_id)  # HTTP
    ran = main.serve(h.conn, h.clock, main.prepare(), until_idle=True, worker_id="worker-rs05")
    assert ran == 1

    detail = h.client.get(f"{CASES}/{case_id}", headers=h.headers("officer1")).json()
    assert detail["status"] == "NEEDS_DOCS"
    assert "AWAITING_APPROVAL" not in [change["status"] for change in detail["status_history"]]
    review = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1"))
    assert review.status_code == 409 and _err(review) == "E-API-008"
    assert review.json()["error"]["details"] == {
        "status": "NEEDS_DOCS",
        "reason": "NO_REVIEW_PACKET",
        "missing": "LOAN_PROPOSAL,CAM_VERSION",
    }
    resp = _approve_without_a_packet(h, case_id)
    assert resp.status_code == 409 and _err(resp) == "E-DEC-001"
    assert h.count("decisions", case_id) == 0


@pytest.mark.parametrize(("builder", "name"), SCENARIOS)
def test_t_api_121_review_packet_fields_match_the_store(
    h: StoreHarness, builder: Builder, name: str
) -> None:
    case_id = _complete_with_the_real_worker(h, builder, name)
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1"))
    assert resp.status_code == 200, resp.text
    packet = resp.json()
    record = cases.get_case(h.conn, case_id)
    proposal = proposals.latest_proposal(h.conn, case_id, 1)
    cam = cam_versions.latest_cam_version(h.conn, case_id, 1)
    stored = objections_repo.list_objections(h.conn, case_id, 1)
    assert record is not None and proposal is not None and cam is not None
    assert (packet["case_version"], packet["run_no"]) == (record.case_version, 1)
    assert (packet["proposal_hash"], packet["cam_hash"]) == (proposal.proposal_hash, cam.cam_hash)
    assert sorted(o["objection_id"] for o in packet["objections"]) == sorted(
        o.objection_id for o in stored
    )
    assert packet["blocking"]["blocked"] is any(objection_blocks_approval(o) for o in stored)


def test_t_api_122_scenario_b_stays_blocked_through_the_api_and_reject_works(
    h: StoreHarness,
) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    resp = h.client.get(f"{CASES}/{case_id}/review", headers=h.headers("officer1"))
    assert resp.status_code == 200, resp.text
    packet = resp.json()
    assert packet["blocking"]["blocked"] is True
    approve = h.client.post(
        f"{CASES}/{case_id}/decision", json=_decision_body(packet), headers=h.headers("officer1")
    )
    assert approve.status_code == 409 and _err(approve) == "E-DEC-002"
    reject = h.client.post(
        f"{CASES}/{case_id}/decision",
        json=_decision_body(packet, "REJECT", "Circular trading between related parties."),
        headers=h.headers("officer1"),
    )
    assert reject.status_code == 200, reject.text
    assert reject.json()["resulting_status"] == "REJECTED"
