"""`GET /cases/{id}/workflow`: what each agent did, in order, copied from the rows it stored. Synthetic data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_lifecycle_services import CASES, StoreHarness
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.api.workflow_view import STEPS, step_states
from saakshya.contracts.enums import AgentName, CaseStatus
from saakshya.store.repos import metrics as metrics_repo

pytestmark = pytest.mark.unit


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _states(status: CaseStatus, *wrote: AgentName) -> list[str]:
    return [s.state for s in step_states(status, frozenset(wrote))]


def test_the_steps_are_the_eight_agents_in_the_graphs_order() -> None:
    from saakshya.orchestrator.graph import NODES

    order: list[AgentName] = []
    for node in NODES:
        if node.agent not in order:
            order.append(node.agent)
    assert tuple(order) == STEPS


def test_a_running_case_marks_the_first_step_with_nothing_yet_as_working() -> None:
    assert _states(CaseStatus.RUNNING) == ["WORKING"] + ["WAITING"] * 7
    assert (
        _states(CaseStatus.RUNNING, AgentName.CASH_FLOW)
        == ["DONE"] * 2 + ["WORKING"] + ["WAITING"] * 5
    )


def test_a_queued_case_has_no_working_step() -> None:
    assert _states(CaseStatus.QUEUED) == ["WAITING"] * 8


def test_a_step_that_left_no_row_still_ran_when_the_run_finished() -> None:
    assert _states(CaseStatus.AWAITING_APPROVAL, AgentName.CASH_FLOW) == ["DONE"] * 8


def test_a_case_that_stopped_shows_what_never_ran() -> None:
    assert _states(CaseStatus.NEEDS_DOCS) == ["DONE"] + ["NOT_RUN"] * 7
    assert _states(CaseStatus.INTERRUPTED) == ["NOT_RUN"] * 8


def _read(h: StoreHarness, case_id: str, user: str = "officer1") -> dict[str, Any]:
    resp = h.client.get(f"{CASES}/{case_id}/workflow", headers=h.headers(user))
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


def test_the_fraud_case_shows_the_question_fraud_asked_and_the_new_total(h: StoreHarness) -> None:
    body = _read(h, _complete_with_the_real_worker(h, build_scenario_b, "B"))
    assert [s["state"] for s in body["steps"]] == ["DONE"] * 8
    question, answer, stress, stressed = body["messages"]
    assert (stress["frm"], stress["to"], stress["code"]) == (
        "challenger",
        "structuring",
        "STRESS_COVER",
    )
    assert (stressed["frm"], stressed["to"]) == ("structuring", "challenger")
    assert (question["frm"], question["to"], question["code"]) == (
        "fraud",
        "cash_flow",
        "RECHECK_INFLOW_EXCLUDING",
    )
    assert (answer["frm"], answer["to"], answer["kind"]) == ("cash_flow", "fraud", "ANSWER")
    assert answer["ev_ids"] == question["ev_ids"]
    values = {m["code"]: m["value_text"] for m in body["metrics"]}
    assert int(values["TOTAL_INFLOW"]) - int(values["TOTAL_INFLOW_ADJ"]) == 50_000_00
    assert body["risk"]["grade"] == "E"
    assert [c["cap_code"] for c in body["risk"]["caps"]] == ["CAP_CRITICAL_FRAUD", "CAP_HIGH_FRAUD"]


def test_each_bank_statement_says_whose_account_it_is(h: StoreHarness) -> None:
    body = _read(h, _complete_with_the_real_worker(h, build_scenario_b, "B"))
    held = [(d["doc_type"], d["holder_role"]) for d in body["documents"]]
    assert held.count(("BANK_STATEMENT", "APPLICANT")) == 1
    assert held.count(("BANK_STATEMENT", "RELATED_ENTITY")) == 2
    assert all(role is None for kind, role in held if kind != "BANK_STATEMENT")
    labels = {d["holder_label"] for d in body["documents"] if d["holder_label"]}
    assert len(labels) == 3


def test_the_months_are_the_ones_cash_flow_stored(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    body = _read(h, case_id, "analyst1")
    stored = {
        m.period.label: m.value
        for m in metrics_repo.list_metrics(h.conn, case_id, 1)
        if m.code == "TOTAL_INFLOW" and m.period.kind == "MONTH"
    }
    assert {m["label"]: m["inflow_paise"] for m in body["months"]} == stored
    assert len(body["months"]) == 12
    assert body["messages"] == []


def test_a_new_case_has_its_steps_and_nothing_else(h: StoreHarness) -> None:
    body = _read(h, h.create_case())
    assert body["run_no"] is None and body["documents"] == [] and body["metrics"] == []
    assert [s["state"] for s in body["steps"]] == ["NOT_RUN"] * 8


def test_an_unknown_case_is_404_and_reading_changes_nothing(h: StoreHarness) -> None:
    resp = h.client.get(f"{CASES}/CASE-NONE/workflow", headers=h.headers("officer1"))
    assert resp.status_code == 404
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    before = h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    headers = h.headers("officer1")  # the sign-in itself is audited
    assert h.client.get(f"{CASES}/{case_id}/workflow", headers=headers).status_code == 200
    assert h.conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before + 1


def test_the_log_shows_the_question_before_its_answer(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    resp = h.client.get(f"{CASES}/{case_id}/activity", headers=h.headers("officer1"))
    assert resp.status_code == 200, resp.text
    said = [(x["agent"], x["to"]) for x in resp.json()["lines"] if x["kind"] == "MESSAGE"]
    assert said == [
        ("fraud", "cash_flow"), ("cash_flow", "fraud"),
        ("challenger", "structuring"), ("structuring", "challenger"),
    ]  # fmt: skip
