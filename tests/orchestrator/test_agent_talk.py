"""Two talks between agents (decision 99), through the real graph, store and agents.

Talk A: the cover after the loan passed close to its limit, so the Challenger asks Structuring for the cover with 10% less
free cash. Hand value, scenario B seed 1: free cash 20,00,000.00 a year, old instalments 6,00,000.00, new ones
12 x 76,380.91 = 9,16,570.92. 20,00,000 / 15,16,570.92 = 1.3188 (limit 1.25); 18,00,000 / 15,16,570.92 = 1.1869.

Talk B: Intake names a row that does not add up, and Cash flow counts the money in without it. Hand value, scenario A
seed 1: 11,99,970.70 came in; the first credit is 99,960.33, so 11,00,010.37 is left.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from typing import Any

import pytest
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle
from tests.policy.test_policy_agent import _bundle

from saakshya.agents.cash_flow import agent as cash_flow
from saakshya.agents.challenger import agent as challenger
from saakshya.agents.intake import agent as intake
from saakshya.agents.structuring import agent as structuring
from saakshya.contracts.enums import AgentName, CaseStatus, MessageKind
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.ports import IngestionIssue, IngestionReport
from saakshya.contracts.state import CaseState
from saakshya.orchestrator import graph, loop
from saakshya.store import lifecycle
from saakshya.store.agent_writer import StoreAgentWriter
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.repos import messages

pytestmark = pytest.mark.unit

ALL_IN, WITHOUT_FIRST = "₹11,99,970.70", "₹11,00,010.37"


class Report:
    """An ingest port that read nothing new and reports a break at the given rows."""

    def __init__(self, *rows: str, kind: str = "ROW") -> None:
        self.rows, self.kind = rows, kind

    def ingest_case(self, case_id: str, run_no: int) -> IngestionReport:
        return IngestionReport(
            case_id=case_id,
            run_no=run_no,
            quality=tuple(
                IngestionIssue(
                    doc_id="DOC-X",
                    code="BALANCE_BREAK",
                    params={
                        "break_kind": self.kind,
                        "stated_paise": 500,
                        "computed_paise": 400,
                        "diff_paise": 100,
                    },
                    ev_ids=(row,),
                )
                for row in self.rows
            ),
        )


def run(
    conn: sqlite3.Connection,
    clock: FakeClock,
    builder: Callable[[int], Any],
    ingest: Report | None = None,
) -> tuple[StoreCaseReader, tuple[AgentMessage, ...], CaseState]:
    case_id = seed_case_from_bundle(conn, clock, builder(1)[0])
    lifecycle.start_run(conn, clock, case_id, request_id="req-1")
    state = graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        run_id=f"RUN-{case_id}-0001",
        correlation_id="corr-1",
        policy_bundle=_bundle(),
        ingest=ingest,
    )
    assert state.status == CaseStatus.AWAITING_APPROVAL
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    return reader, messages.list_messages(conn, case_id, 1), state


def about(said: tuple[AgentMessage, ...], code: str) -> list[AgentMessage]:
    return [m for m in said if m.code.startswith(code)]


def rows_of(builder: Callable[[int], Any], role: str, direction: str) -> list[str]:
    statement = next(s for s in builder(1)[0].bank_statements if s.holder_role == role)
    return [t.ev_id for t in statement.transactions if t.direction == direction]


def decided(reader: StoreCaseReader) -> dict[str, Any]:
    """Everything a decision rests on."""
    return {
        "proposals": reader.proposals(),
        "risk": reader.get_risk_assessment(reader.proposals()[0].case_id, 1),
        "rules": reader.policy_results(),
        "metrics": reader.metrics(),
        "findings": reader.findings(),
        "objections": reader.objections(),
    }


# ------------------------------------------------------------------------------ talk A


def test_near_the_limit_there_is_one_question_and_one_answer_with_the_hand_value(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    reader, said, state = run(conn, clock, build_scenario_b)
    question, answer = about(said, "STRESS_COVER")
    assert (question.frm, question.to, question.kind, question.code) == (
        AgentName.CHALLENGER,
        AgentName.STRUCTURING,
        MessageKind.OBJECTION,
        "STRESS_COVER",
    )
    assert "1.31" in question.text and "1.25" in question.text and "10%" in question.text
    assert (answer.frm, answer.to, answer.kind, answer.code) == (
        AgentName.STRUCTURING,
        AgentName.CHALLENGER,
        MessageKind.ANSWER,
        "STRESS_COVER_ANSWER",
    )
    assert "₹18,00,000.00" in answer.text and "₹20,00,000.00" in answer.text
    assert "1.18" in answer.text and "1.25" in answer.text and "no longer" in answer.text
    (cover,) = [m for m in reader.metrics() if m.code == "DSCR_PROFORMA"]
    assert str(cover.value) == "1.3188"
    assert answer.ev_ids == question.ev_ids == cover.input_ev_ids
    assert state.challenger_rounds == 2 and state.pending_messages == () and state.errors == ()


def test_far_from_the_limit_nobody_asks(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _, said, state = run(conn, clock, build_scenario_a)  # cover 1.4433
    assert said == () and state.challenger_rounds == 1


def test_the_stress_talk_changes_nothing_a_decision_rests_on(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from saakshya.store.db import connect_and_migrate

    reader, said, _ = run(conn, clock, build_scenario_b)
    monkeypatch.setattr(challenger, "stress_question", lambda *a: None)
    silent = connect_and_migrate(":memory:")
    try:
        quiet, unsaid, _ = run(silent, FakeClock(), build_scenario_b)
        assert about(said, "STRESS_COVER") and not about(unsaid, "STRESS_COVER")  # the control
        assert decided(reader) == decided(quiet)
        assert reader.proposals()[0].proposal_hash == quiet.proposals()[0].proposal_hash
    finally:
        silent.close()


def refuse(monkeypatch: pytest.MonkeyPatch, code: str) -> None:
    real = StoreAgentWriter.write_message

    def write(self: StoreAgentWriter, message: AgentMessage) -> None:
        if message.code == code:
            raise sqlite3.OperationalError("SECRET TEXT")
        real(self, message)

    monkeypatch.setattr(StoreAgentWriter, "write_message", write)


@pytest.mark.parametrize(
    ("code", "left"), [("STRESS_COVER", 0), ("STRESS_COVER_ANSWER", 1)], ids=["question", "answer"]
)
def test_a_stress_message_that_cannot_be_written_is_an_error_and_not_a_failure(
    conn: sqlite3.Connection,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
    left: int,
) -> None:
    refuse(monkeypatch, code)
    _, said, state = run(conn, clock, build_scenario_b)  # it still reaches the human gate
    assert len(about(said, "STRESS_COVER")) == left  # an unsent question gets no answer
    assert [(e.code, e.message) for e in state.errors] == [
        ("MESSAGE_NOT_WRITTEN", "OperationalError")
    ]
    assert state.pending_messages == ()


# ------------------------------------------------------------------------------ talk B


def test_a_changed_row_is_named_and_the_answer_has_both_totals(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    row = rows_of(build_scenario_a, "APPLICANT", "CR")[0]
    _, said, state = run(conn, clock, build_scenario_a, Report(row))
    told, answer = about(said, "ROW_IN_DOUBT")
    assert (told.frm, told.to, told.kind, told.code) == (
        AgentName.INTAKE,
        AgentName.CASH_FLOW,
        MessageKind.FINDING,
        "ROW_IN_DOUBT",
    )
    assert (answer.frm, answer.to, answer.kind, answer.code) == (
        AgentName.CASH_FLOW,
        AgentName.CHALLENGER,
        MessageKind.ANSWER,
        "ROW_IN_DOUBT_ANSWER",
    )
    assert told.ev_ids == answer.ev_ids == (row,)
    assert ALL_IN in answer.text and WITHOUT_FIRST in answer.text
    assert state.errors == ()


def test_no_row_in_doubt_no_message(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _, said, _ = run(conn, clock, build_scenario_a, Report())
    assert said == ()


def test_a_break_that_names_no_row_sends_no_message(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    row = rows_of(build_scenario_a, "APPLICANT", "CR")[0]
    reader, said, _ = run(conn, clock, build_scenario_a, Report(row, kind="CLOSING"))
    assert [f.code for f in reader.findings() if f.agent is AgentName.INTAKE] == ["BALANCE_BREAK"]
    assert about(said, "ROW_IN_DOUBT") == []


def test_the_row_talk_changes_nothing_a_decision_rests_on(
    conn: sqlite3.Connection, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from saakshya.store.db import connect_and_migrate

    row = rows_of(build_scenario_a, "APPLICANT", "CR")[0]
    reader, said, _ = run(conn, clock, build_scenario_a, Report(row))
    monkeypatch.setattr(intake, "row_in_doubt", lambda *a: None)
    silent = connect_and_migrate(":memory:")
    try:
        quiet, unsaid, _ = run(silent, FakeClock(), build_scenario_a, Report(row))
        assert len(about(said, "ROW_IN_DOUBT")) == 2  # the control
        assert about(unsaid, "ROW_IN_DOUBT") == []
        assert decided(reader) == decided(quiet)
    finally:
        silent.close()


def test_a_row_of_money_going_out_leaves_the_money_in_as_it_is(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    row = rows_of(build_scenario_a, "APPLICANT", "DR")[0]
    _, said, _ = run(conn, clock, build_scenario_a, Report(row))
    (answer,) = about(said, "ROW_IN_DOUBT_ANSWER")
    assert ALL_IN in answer.text and "changes nothing" in answer.text


def test_a_row_of_another_companys_statement_is_said_and_the_total_left_alone(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    row = rows_of(build_scenario_b, "RELATED_ENTITY", "CR")[0]
    reader, said, _ = run(conn, clock, build_scenario_b, Report(row))
    (answer,) = about(said, "ROW_IN_DOUBT_ANSWER")
    assert "not in the applicant's own statement" in answer.text
    (total,) = [
        m.value for m in reader.metrics() if m.code == "TOTAL_INFLOW" and m.period.kind == "RANGE"
    ]
    assert total == 29_002_022 and "₹2,90,020.22" in answer.text
    assert answer.text.count("₹") == 1


def test_a_mix_leaves_out_only_the_applicants_row_and_says_so(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    mine = rows_of(build_scenario_b, "APPLICANT", "CR")[0]
    other = rows_of(build_scenario_b, "RELATED_ENTITY", "CR")[0]
    _, said, _ = run(conn, clock, build_scenario_b, Report(mine, other))
    (told,) = [m for m in said if m.code == "ROW_IN_DOUBT"]
    (answer,) = about(said, "ROW_IN_DOUBT_ANSWER")
    assert set(told.ev_ids) == set(answer.ev_ids) == {mine, other}
    assert answer.text.count("₹") == 2 and "not in the applicant's own statement" in answer.text


@pytest.mark.parametrize(
    ("code", "left"), [("ROW_IN_DOUBT", 0), ("ROW_IN_DOUBT_ANSWER", 1)], ids=["told", "answer"]
)
def test_a_row_message_that_cannot_be_written_is_an_error_and_not_a_failure(
    conn: sqlite3.Connection,
    clock: FakeClock,
    monkeypatch: pytest.MonkeyPatch,
    code: str,
    left: int,
) -> None:
    refuse(monkeypatch, code)
    row = rows_of(build_scenario_a, "APPLICANT", "CR")[0]
    reader, said, state = run(conn, clock, build_scenario_a, Report(row))
    assert len(about(said, "ROW_IN_DOUBT")) == left and reader.metrics()
    assert [(e.code, e.message) for e in state.errors] == [
        ("MESSAGE_NOT_WRITTEN", "OperationalError")
    ]


# ------------------------------------------------------------------------------- words


def test_no_code_and_no_raw_number_shows_in_the_texts(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    row = rows_of(build_scenario_b, "APPLICANT", "CR")[0]
    _, said, _ = run(conn, clock, build_scenario_b, Report(row))
    talks = [*about(said, "STRESS_COVER"), *about(said, "ROW_IN_DOUBT")]
    assert [m.code for m in talks] == [
        "STRESS_COVER", "STRESS_COVER_ANSWER", "ROW_IN_DOUBT", "ROW_IN_DOUBT_ANSWER",
    ]  # fmt: skip
    for text in (m.text for m in talks):
        assert "_" not in text and "POL-" not in text and "bps" not in text and "ev:" not in text


def test_the_graph_and_the_agents_use_the_same_keys() -> None:
    assert challenger.ROUND_KEY == loop.CHALLENGER_ROUND_KEY
    assert structuring.QUESTION_KEY == loop.CHALLENGE_MESSAGE_ID_KEY
    assert cash_flow.DOUBT_MESSAGE_ID_KEY == loop.DOUBT_MESSAGE_ID_KEY
    assert cash_flow.DOUBT_EV_IDS_KEY == loop.DOUBT_EV_IDS_KEY
    assert intake.ROW_DOUBT_CODE == loop.ROW_DOUBT_CODE
