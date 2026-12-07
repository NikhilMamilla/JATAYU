"""W2-RS-05: the API on cases completed by the REAL worker, no TEST ONLY worker stand-in. Rishith. Synthetic data.

Path per scenario A, B, C:
1. TEST INPUT, labelled: the scenario's documents are loaded with `seed_case_from_bundle`. The upload router
   (Hansika, W3-HK-02) does not exist yet; this is the only stand-in left in the path.
2. HTTP: `POST /cases/{id}/runs` queues the job.
3. The real worker code: `orchestrator.worker.run_one_job` with the active policy bundle and the pinned scorecard
   (as `start_and_run` loads them). When Nikhil's worker entry point lands (W2-NK-12), it replaces this one call.
4. HTTP: case detail, review packet, decision, audit verify.

Today (Mon 7 Dec) the real worker reaches AWAITING_APPROVAL, but Structuring and the CAM Writer are still stubs and
write no `LoanProposal` or `CamVersion`. So the store has no review packet, and `GET /review` answers 409. The two
acceptance checks that need the packet are strict xfails naming that dependency; they flip on their own once it lands.
The TEST ONLY worker stand-in in `test_lifecycle_services.py` stays the labelled fallback until then.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.api.test_lifecycle_services import CASES, StoreHarness, _decision_body, _err
from tests.orchestrator.conftest import seed_case_from_bundle

from saakshya.agents.credit_risk.agent import SCORECARD_V1_HASH
from saakshya.contracts.review import objection_blocks_approval
from saakshya.orchestrator import policy_wiring, scorecard_wiring, worker
from saakshya.store.repos import cam_versions, cases, proposals, risk_assessments
from saakshya.store.repos import objections as objections_repo

pytestmark = pytest.mark.unit

Builder = Callable[[int], tuple[CaseBundle, object]]
SCENARIOS = [
    pytest.param(build_scenario_a, "A", id="A"),
    pytest.param(build_scenario_b, "B", id="B"),
    pytest.param(build_scenario_c, "C", id="C"),
]
NEEDS_PACKET = (
    "Needs a LoanProposal and a CamVersion from the real Structuring and CAM Writer agents (Nikhil W3, Saket "
    "W2-SK-05) and the real-worker wiring W2-NK-06/W2-NK-12; until then the store has no review packet for a run "
    "the worker completed (GET /review is 409)."
)


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _complete_with_the_real_worker(h: StoreHarness, builder: Builder, name: str) -> str:
    bundle, _label = builder(1)
    # TEST INPUT: documents loaded without the upload router (Week 3). The API's id pattern needs a plain id.
    case_id = seed_case_from_bundle(h.conn, cast(Any, h.clock), bundle, case_id=f"CASE-RW-{name}")
    started = h.start_run(case_id)  # HTTP
    assert (started["status"], started["run_no"]) == ("QUEUED", 1)
    # worker start: the same two loads as `start_and_run`, then the real worker claims and runs the job
    bundle_policy = policy_wiring.load_active_bundle()
    scorecard_wiring.load_scorecard()
    assert worker.run_one_job(h.conn, h.clock, worker_id="worker-rs05", policy_bundle=bundle_policy)
    return case_id


@pytest.mark.parametrize(("builder", "name"), SCENARIOS)
def test_t_api_120_the_real_worker_completes_a_run_queued_through_the_api(
    h: StoreHarness, builder: Builder, name: str
) -> None:
    case_id = _complete_with_the_real_worker(h, builder, name)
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


@pytest.mark.xfail(strict=True, reason=NEEDS_PACKET)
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


@pytest.mark.xfail(
    strict=True, reason=NEEDS_PACKET + " Also needs the Challenger to raise B's CRITICAL fraud."
)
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
