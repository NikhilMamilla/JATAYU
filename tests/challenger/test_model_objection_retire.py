"""T-CHL-100..: retiring model objections of earlier Challenger rounds (hardening item 19, W3-SK-01a).

Before: `stale_objections` touched only RULE-origin objections, and the severity is part of a model
objection's id, so a model that stopped raising a point left it OPEN and a different rating added
another one. They never block approval, but they pile up for the officer.

Rule (opened by Nikhil as a backstop for Saket): after a round in which the model answered (critique
status OK), every OPEN, LLM-origin, PRE_CAM, Challenger-raised `LLM_ADVISORY` objection of this run
that the model did not raise again is rewritten as SUPERSEDED. A CLEARED one is never touched. A round
in which the model failed, had nothing to look at, or was switched off retires nothing. Retiring
never reads or changes a RULE objection, and never makes anything block. Only the scripted
`FakeLLM` is used; no test reaches a real model."""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.challenger.test_challenger_retire import _contradiction, _two_evs
from tests.challenger.test_checklist import _bundle, _inputs
from tests.challenger.test_critique import _critique, _item
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger.checklist import run_checklist
from saakshya.agents.challenger.critique import ADVISORY_CODE
from saakshya.contracts.enums import AgentName, AgentStatus, ObjectionStatus
from saakshya.contracts.objections import Objection
from saakshya.contracts.review import objection_blocks_approval
from saakshya.llm.fakes import FakeLLM, failed
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import objections as objection_repo

pytestmark = pytest.mark.unit


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _setup(conn: sqlite3.Connection, script: list[Any]) -> tuple[Any, Any, str, Any, FakeLLM]:
    ctx, inp, ev1, _ev2, reader = _two_evs(conn, FakeClock())
    reader._kw["findings"] = (_contradiction(ev1),)  # gives the model claims to look at
    fake = FakeLLM(script)
    return dataclasses.replace(ctx, llm=fake), inp, ev1, reader, fake


def _status_by_id(reader: Any) -> dict[str, ObjectionStatus]:
    return {o.objection_id: o.status for o in reader.objections()}


def _model_ids(reader: Any) -> list[str]:
    return [o.objection_id for o in reader.objections() if o.origin == "LLM"]


def test_t_chl_100_a_point_the_model_stops_raising_is_retired(conn: sqlite3.Connection) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    fake = FakeLLM([_critique(_item(ev_ids=(ev,))), _critique()])
    ctx = dataclasses.replace(ctx, llm=fake)
    run = challenger_agent.make_run(_bundle(), critique=True)
    (raised,) = [o for o in run(ctx, inp).objections if o.origin == "LLM"]
    second = run(ctx, inp)
    assert second.status is AgentStatus.OK
    assert _status_by_id(reader)[raised.objection_id] is ObjectionStatus.SUPERSEDED
    stored = next(o for o in reader.objections() if o.objection_id == raised.objection_id)
    assert not objection_blocks_approval(stored)
    assert fake.call_count == 2


def test_t_chl_101_a_different_rating_of_the_same_point_leaves_exactly_one_open(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    fake = FakeLLM(
        [
            _critique(_item(severity="MEDIUM", ev_ids=(ev,))),
            _critique(_item(severity="LOW", ev_ids=(ev,))),
        ]
    )
    ctx = dataclasses.replace(ctx, llm=fake)
    run = challenger_agent.make_run(_bundle(), critique=True)
    (old,) = [o for o in run(ctx, inp).objections if o.origin == "LLM"]
    (new,) = [o for o in run(ctx, inp).objections if o.origin == "LLM"]
    assert old.objection_id != new.objection_id  # the severity is part of the id
    status = _status_by_id(reader)
    assert status[old.objection_id] is ObjectionStatus.SUPERSEDED
    assert status[new.objection_id] is ObjectionStatus.OPEN
    open_model = [
        o for o in reader.objections() if o.origin == "LLM" and o.status is ObjectionStatus.OPEN
    ]
    assert len(open_model) == 1


def test_t_chl_102_the_same_point_again_keeps_the_same_row_open_and_writes_nothing_new(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    ctx = dataclasses.replace(ctx, llm=FakeLLM([_critique(_item(ev_ids=(ev,)))] * 2))
    run = challenger_agent.make_run(_bundle(), critique=True)
    run(ctx, inp)
    rows_before = conn.execute("SELECT count(*) FROM objections").fetchone()[0]
    run(ctx, inp)
    assert conn.execute("SELECT count(*) FROM objections").fetchone()[0] == rows_before
    assert all(o.status is ObjectionStatus.OPEN for o in reader.objections() if o.origin == "LLM")


def test_t_chl_103_a_cleared_model_objection_is_never_touched(conn: sqlite3.Connection) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    ctx = dataclasses.replace(ctx, llm=FakeLLM([_critique(_item(ev_ids=(ev,))), _critique()]))
    run = challenger_agent.make_run(_bundle(), critique=True)
    (raised,) = [o for o in run(ctx, inp).objections if o.origin == "LLM"]
    cleared = raised.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "Reviewed with the applicant.",
            "answered_by": "officer-1",
            "answered_at": datetime(2026, 12, 21, tzinfo=UTC),
        }
    )
    objection_repo.replace_objection(conn, cleared, at=datetime(2026, 12, 21, tzinfo=UTC))
    run(ctx, inp)
    assert _status_by_id(reader)[raised.objection_id] is ObjectionStatus.CLEARED


def test_t_chl_104_a_round_where_the_model_failed_retires_nothing(conn: sqlite3.Connection) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    ctx = dataclasses.replace(
        ctx, llm=FakeLLM([_critique(_item(ev_ids=(ev,))), failed("E-LLM-001")])
    )
    run = challenger_agent.make_run(_bundle(), critique=True)
    (raised,) = [o for o in run(ctx, inp).objections if o.origin == "LLM"]
    second = run(ctx, inp)
    assert challenger_agent.MISSING_CRITIQUE in second.missing
    assert _status_by_id(reader)[raised.objection_id] is ObjectionStatus.OPEN


def test_t_chl_105_a_round_with_no_claims_or_the_switch_off_retires_nothing(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    ctx = dataclasses.replace(ctx, llm=FakeLLM([_critique(_item(ev_ids=(ev,)))]))
    (raised,) = [
        o
        for o in challenger_agent.make_run(_bundle(), critique=True)(ctx, inp).objections
        if o.origin == "LLM"
    ]
    # switch off (the default): nothing is retired and the model is not called
    challenger_agent.make_run(_bundle())(ctx, inp)
    assert _status_by_id(reader)[raised.objection_id] is ObjectionStatus.OPEN
    # no claims to look at: the model is not asked, so nothing is retired
    reader._kw["findings"] = ()
    challenger_agent.make_run(_bundle(), critique=True)(ctx, inp)
    assert _status_by_id(reader)[raised.objection_id] is ObjectionStatus.OPEN


def test_t_chl_106_retiring_never_changes_a_rule_objection(conn: sqlite3.Connection) -> None:
    ctx, inp, ev, reader, _ = _setup(conn, [])
    ctx = dataclasses.replace(ctx, llm=FakeLLM([_critique(_item(ev_ids=(ev,))), _critique()]))
    run = challenger_agent.make_run(_bundle(), critique=True)
    run(ctx, inp)
    rule_before = {o.objection_id: o for o in reader.objections() if o.origin == "RULE"}
    run(ctx, inp)
    rule_after = {o.objection_id: o for o in reader.objections() if o.origin == "RULE"}
    assert rule_after == rule_before and rule_before


def _model_objection(**update: Any) -> Objection:
    base = run_checklist(_inputs(agent_statuses={AgentName.FRAUD: AgentStatus.FAILED}))[0]
    fields: dict[str, Any] = {
        "objection_id": "OBJ-llm-0001",
        "code": ADVISORY_CODE,
        "origin": "LLM",
        "phase": "PRE_CAM",
        "raised_by": AgentName.CHALLENGER,
        "status": ObjectionStatus.OPEN,
    }
    fields.update(update)
    return base.model_copy(update=fields)


def test_t_chl_107_the_pure_rule_retires_only_open_advisory_model_objections_not_raised_again() -> (
    None
):
    mine = _model_objection()
    still = _model_objection(objection_id="OBJ-llm-0002")
    cleared = _model_objection(objection_id="OBJ-llm-0003", status=ObjectionStatus.CLEARED)
    done = _model_objection(objection_id="OBJ-llm-0004", status=ObjectionStatus.SUPERSEDED)
    post_cam = _model_objection(objection_id="OBJ-llm-0005", phase="POST_CAM")
    other_code = _model_objection(objection_id="OBJ-llm-0006", code="CHK_POLICY_HARD")
    rule = _model_objection(objection_id="OBJ-llm-0007", origin="RULE")
    other_agent = _model_objection(objection_id="OBJ-llm-0008", raised_by=AgentName.FRAUD)
    existing = (mine, still, cleared, done, post_cam, other_code, rule, other_agent)
    retired = challenger_agent.stale_model_objections(existing, (still,))
    assert [o.objection_id for o in retired] == ["OBJ-llm-0001"]
    assert retired[0].status is ObjectionStatus.SUPERSEDED
    assert challenger_agent.stale_model_objections(existing, (mine, still)) == ()
    # the existing rule for checklist objections is unchanged: it still never returns a model one
    assert challenger_agent.stale_objections((mine,), ()) == ()
