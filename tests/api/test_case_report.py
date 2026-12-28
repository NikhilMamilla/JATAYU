"""The report of a case says what is stored: the papers, the hashes, who opened and who decided, and the audit trail."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _err,
    _ready_case,
    h,  # noqa: F401
)
from tests.api.test_papers_stay_the_same import _decide, _with_paper

from saakshya.store.repos import cases

pytestmark = pytest.mark.unit


def _report(h: StoreHarness, case_id: str, who: str = "officer1"):  # type: ignore[no-untyped-def]  # noqa: F811
    return h.client.get(f"{CASES}/{case_id}/report", headers=h.headers(who))


def test_the_report_of_an_approved_case(h: StoreHarness, tmp_path: Path) -> None:  # noqa: F811
    case_id, packet, _ = _with_paper(h, tmp_path, uploaded=True)
    before = _report(h, case_id).json()
    assert before["decided_on_this"] is None and before["case"]["last_decision"] is None
    assert _decide(h, case_id, packet).status_code == 200
    headers = h.headers("officer1")  # the sign-in is a line of the trail too
    lines = h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]

    report = h.client.get(f"{CASES}/{case_id}/report", headers=headers).json()
    run = cases.get_run(h.conn, case_id, 1)
    assert run is not None
    assert (report["run"]["run_id"], report["run"]["policy_hash"]) == (run.run_id, run.policy_hash)
    assert report["run"]["proposal_hash"] == packet["proposal_hash"]
    assert report["run"]["cam_hash"] == packet["cam_hash"]
    assert [(p["file"], len(p["sha256"])) for p in report["papers"]] == [("SAME", 64)]
    assert report["case"]["created_by_name"] == "officer1"
    assert report["case"]["last_decision"]["decided_by_name"] == "officer2"
    assert report["decided_on_this"] is True
    assert report["audit"] == {"ok": True, "events_checked": lines, "first_broken_seq": None}
    assert (report["checkpoint"]["count"], len(report["checkpoint"]["hash"])) == (lines, 64)
    assert len(report["not_proved"]) == 4
    # a read only
    assert h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == lines


def test_a_changed_paper_and_a_changed_trail_are_on_the_report(
    h: StoreHarness,  # noqa: F811
    tmp_path: Path,
) -> None:
    case_id, _, file = _with_paper(h, tmp_path, uploaded=True)
    file.write_bytes(b"something else")
    h.conn.execute("DROP TRIGGER IF EXISTS audit_log_no_update")
    for (name,) in h.conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'trigger' AND tbl_name = 'audit_log'"
    ).fetchall():
        h.conn.execute(f"DROP TRIGGER {name}")
    h.conn.execute("UPDATE audit_log SET request_id = 'changed' WHERE seq = 2")
    report = _report(h, case_id).json()
    assert [p["file"] for p in report["papers"]] == ["CHANGED"]
    assert (report["audit"]["ok"], report["audit"]["first_broken_seq"]) == (False, 2)


def test_a_demo_case_says_that_its_files_were_not_kept(h: StoreHarness, tmp_path: Path) -> None:  # noqa: F811
    case_id, _, file = _with_paper(h, tmp_path, uploaded=False)
    file.unlink()
    assert [p["file"] for p in _report(h, case_id).json()["papers"]] == ["NOT_KEPT"]


def test_a_new_case_has_a_report_without_a_run(h: StoreHarness) -> None:  # noqa: F811
    report = _report(h, h.create_case()).json()
    assert (report["run"], report["papers"], report["objections"]) == (None, [], [])


def test_only_a_person_who_decides_can_open_it(h: StoreHarness) -> None:  # noqa: F811
    case_id, _ = _ready_case(h)
    refused = _report(h, case_id, "analyst1")
    assert (refused.status_code, _err(refused)) == (403, "E-AUTH-003")
    assert _report(h, "CASE-NOPE").status_code == 404


def test_the_dev_services_answer_too() -> None:
    dev = Harness()
    report = dev.client.get(f"{CASES}/CASE-A001/report", headers=dev.as_user("officer1"))
    assert report.status_code == 200, report.text
    assert report.json()["run"] is None
