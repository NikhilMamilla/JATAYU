"""What changed since the run before: real PDF files, the real worker, the real API."""

from __future__ import annotations

from typing import Any

import pytest
from synthetic.lab import make as lab
from tests.api.test_changed_row_blocks import BUSINESS, Desk, _fresh_statement
from tests.api.test_lifecycle_services import _decision_body

pytestmark = pytest.mark.unit
ASKED = "Please send a fresh statement from the bank."


@pytest.fixture
def desk(tmp_path: Any) -> Desk:
    return Desk(tmp_path)


def changes(desk: Desk, case_id: str, who: str = "officer1") -> dict[str, Any]:
    resp = desk.h.client.get(
        f"/api/v1/insight/cases/{case_id}/changes", headers=desk.h.headers(who)
    )
    assert resp.status_code == 200, resp.text
    done: dict[str, Any] = resp.json()
    return done


def first_run(desk: Desk) -> str:
    """A changed number in the bank statement: blocked, then sent back."""
    case_id = desk.h.create_case(BUSINESS)
    for file in lab.make(lab.Choice("edit", business=BUSINESS))[0]:
        desk.send(case_id, file)
    packet = desk.run(case_id)
    assert packet["blocking"]["open_hard"] == 1
    assert changes(desk, case_id)["compared"] is None
    back = _decision_body(packet, "SEND_BACK", ASKED)
    assert desk.post(case_id, "/decision", back).status_code == 200
    return case_id


def run_rows(desk: Desk, case_id: str, run_no: int) -> list[Any]:
    """Everything that is stored for one run."""
    tables = ("runs", "bank_statements", "parsed_docs", "metrics", "findings", "objections", "policy_results", "proposals", "cam_versions", "risk_assessments", "decisions")  # fmt: skip
    rows: list[Any] = []
    for t in tables:
        rows += [tuple(r) for r in desk.h.conn.execute(f"SELECT * FROM {t} WHERE case_id = ? AND run_no = ? ORDER BY 1", (case_id, run_no))]  # fmt: skip
    return rows


def test_a_fresh_statement_solves_the_problem(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:
    case_id = first_run(desk)
    before = run_rows(desk, case_id, 1)
    desk.send(case_id, _fresh_statement(monkeypatch, 1))
    again = desk.run(case_id)
    assert again["proposal"]["risk_grade"] == "A" and again["blocking"]["open_hard"] == 0

    done = changes(desk, case_id)
    assert done["compared"] == [1, 2] and done["result"] == "GONE" and done["note"] is None
    assert done["headline"] == "The problem is gone."
    assert done["detail"] == "The bank statement was replaced, and the row that did not add up is no longer there."  # fmt: skip
    assert done["decision"].startswith("Sent back by officer1 on ")
    assert done["decision"].endswith(f": {ASKED}")
    rows = {r["name"]: r for r in done["rows"]}
    assert rows["Bank statement"]["before"] == "The earlier file"
    assert rows["Bank statement"]["now"] == "A new file"
    problem = next(r for r in done["rows"] if r["state"] == "GONE")
    assert problem["now"] == "No longer there" and "does not add up" in problem["before"]
    # only rows that differ, and nothing that is only noise of the old file that was set aside
    assert all(r["before"] != r["now"] for r in done["rows"])
    assert "Loan" not in rows and "GST return" not in rows
    assert not any("could not be" in r["now"] for r in done["rows"])
    # the old run is only read
    assert run_rows(desk, case_id, 1) == before
    assert changes(desk, case_id, "analyst1") == done


def test_a_new_statement_that_is_changed_too_is_still_the_same_problem(desk: Desk) -> None:
    case_id = first_run(desk)
    files, _ = lab.make(lab.Choice("edit", business=BUSINESS, amount=7_00_000))
    desk.send(case_id, next(f for f in files if f.slot == "BANK_STATEMENT"))
    assert desk.run(case_id)["blocking"]["open_hard"] == 1
    done = changes(desk, case_id)
    assert (done["result"], done["headline"]) == ("SAME", "Still the same problem.")
    assert done["detail"].startswith("The bank statement was replaced, but ")
    assert "does not add up" in done["detail"]
    assert any(r["state"] == "SAME" for r in done["rows"])


def test_nothing_new_was_sent(desk: Desk) -> None:
    case_id = first_run(desk)
    desk.run(case_id)
    done = changes(desk, case_id)
    assert done["result"] == "SAME" and done["detail"].startswith("No paper was replaced, and ")
    assert [r["state"] for r in done["rows"]] == ["SAME"]


def test_a_third_run_that_stopped_is_not_compared(desk: Desk, monkeypatch: pytest.MonkeyPatch) -> None:  # fmt: skip
    case_id = first_run(desk)
    desk.send(case_id, _fresh_statement(monkeypatch, 1))
    packet = desk.run(case_id)
    before = changes(desk, case_id)
    assert desk.post(case_id, "/decision", _decision_body(packet, "SEND_BACK", "Once more, please.")).status_code == 200  # fmt: skip
    desk.h.start_run(case_id)  # nobody works on it: it has no result
    done = changes(desk, case_id)
    assert done["compared"] == [1, 2] and done["rows"] == before["rows"]
    assert done["note"] == "Run 3 has no result, so it is left out."


def test_an_unknown_case_and_no_login(desk: Desk) -> None:
    path = "/api/v1/insight/cases/CASE-NONE/changes"
    assert desk.h.client.get(path, headers=desk.h.headers("officer1")).status_code == 404
    assert desk.h.client.get(path).status_code == 401
