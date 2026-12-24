"""Which documents a case needs, found by taking one away at a time from a case that can be approved. Synthetic data.

The screens list the same six as required (`web/src/lib/documents.ts`). If this test changes, change that list too."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.scenarios import build_scenario_a
from tests.orchestrator.conftest import seed_case_from_bundle

from saakshya.contracts.enums import BlockerClass, CaseStatus
from saakshya.orchestrator import main
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock
from saakshya.store.repos import objections, proposals, risk_assessments

pytestmark = pytest.mark.unit

REQUIRED = {
    "bank_statements",  # stops at Intake
    "gst_returns",
    "financial_statements",
    "kyc_packs",
    "udyam_records",
    "loan_applications",
}
OPTIONAL = {"itr_returns", "bureau_reports"}  # GSTR-1 has no parser yet, so no agent can need it


def _run_without(tmp_path: Path, name: str | None) -> tuple[bool, str | None]:
    """(can an officer approve it, the grade) after a real run on the clean case without `name`."""
    clock = SystemClock()
    conn = db.connect_and_migrate(str(tmp_path / "case.db"))
    bundle = build_scenario_a(1)[0]
    if name is not None:
        getattr(bundle, name).clear()
    case_id = seed_case_from_bundle(conn, clock, bundle, case_id="CASE-DOC-1")  # type: ignore[arg-type]
    lifecycle.start_run(conn, clock, case_id, request_id="req-doc")
    main.serve(conn, clock, main.prepare(), until_idle=True, worker_id="worker-doc")
    record = lifecycle.get_status(conn, case_id)
    assert record is not None
    hard = [
        o
        for o in objections.list_objections(conn, case_id, 1)
        if o.blocker_class is BlockerClass.HARD
    ]
    risk = risk_assessments.get_risk_assessment(conn, case_id, 1)
    approvable = (
        record.status is CaseStatus.AWAITING_APPROVAL
        and proposals.latest_proposal(conn, case_id, 1) is not None
        and not hard
    )
    conn.close()
    return approvable, None if risk is None else risk.grade.value


def test_the_complete_case_can_be_approved(tmp_path: Path) -> None:
    assert _run_without(tmp_path, None) == (True, "A")


@pytest.mark.parametrize("name", sorted(REQUIRED))
def test_without_a_required_document_nobody_can_approve(tmp_path: Path, name: str) -> None:
    assert _run_without(tmp_path, name)[0] is False


@pytest.mark.parametrize(("name", "grade"), [("itr_returns", "A"), ("bureau_reports", "B")])
def test_without_an_optional_document_the_case_can_still_be_approved(
    tmp_path: Path, name: str, grade: str
) -> None:
    assert name in OPTIONAL
    assert _run_without(tmp_path, name) == (True, grade)
