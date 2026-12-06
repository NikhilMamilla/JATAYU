"""T-CHL-24..29: retiring stale objections, per-run agent statuses, and scenario B's DSCR.

Retiring (Nikhil, 6 Dec): after the new checklist set is computed, every OPEN, RULE-origin,
PRE_CAM checklist objection of this run that is not in it is rewritten as SUPERSEDED; a CLEARED
one is never touched. The REAL store refuses that rewrite today (`status` is a material field in
`StoreAgentWriter.write_objection`), so the end-to-end test is a strict xfail that starts failing
the day the store accepts it, and the agent's behaviour against the refusal is tested as it is."""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.challenger.test_checklist import (
    _bundle,
    _challenger_ctx,
    _finding,
    _inputs,
    _metric,
    _Reader,
    _stored_objections,
)
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger.checklist import run_checklist
from saakshya.contracts.enums import (
    AgentName,
    AgentStatus,
    BlockerClass,
    FactBasis,
    MetricStatus,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.objections import Objection
from saakshya.contracts.review import objection_blocks_approval
from saakshya.store.db import connect_and_migrate
from saakshya.store.repos import objections as objection_repo

pytestmark = pytest.mark.unit

_CON_PARAMS = {
    "period_label": "2026-03",
    "gst_paise": 1,
    "bank_paise": 2,
    "ratio_bp": 3,
    "tolerance_bp": 4,
    "direction": "BANK_LOW",
    "adjusted": False,
}


@pytest.fixture
def conn() -> Iterator[sqlite3.Connection]:
    connection = connect_and_migrate(":memory:")
    try:
        yield connection
    finally:
        connection.close()


def _contradiction(ev: str) -> Any:
    return _finding(
        "F-CON-1", "GST_BANK_MISMATCH", Severity.HIGH, FactBasis.CONTRADICTION,
        params=_CON_PARAMS, ev=(ev,),
    )  # fmt: skip


class _LiveReader(_Reader):
    """Fixed findings and so on, but objections read from the real store, as production does."""

    def __init__(self, conn: sqlite3.Connection, case_id: str, **kw: Any) -> None:
        super().__init__(**kw)
        self._conn, self._case_id = conn, case_id

    def objections(self) -> tuple[Objection, ...]:
        return objection_repo.list_objections(self._conn, self._case_id, 1)


class _Recorder:
    """A writer that accepts everything (what the store will do once it allows a supersede)."""

    def __init__(self) -> None:
        self.written: dict[str, Objection] = {}

    def write_objection(self, objection: Objection) -> None:
        self.written[objection.objection_id] = objection


def _two_evs(conn: sqlite3.Connection, clock: FakeClock) -> tuple[Any, Any, str, str, _LiveReader]:
    reader = _LiveReader(conn, "")
    ctx, inp, ev1 = _challenger_ctx(conn, clock, reader)
    row = conn.execute("SELECT ev_id FROM evidence WHERE ev_id != ? LIMIT 1", (ev1,)).fetchone()
    reader._case_id = inp.case_id
    inp = inp.model_copy(update={"inputs_ref": {"agent_statuses": ""}})
    return ctx, inp, ev1, row[0], reader


def test_t_chl_24_round_2_supersedes_the_old_objection_and_raises_the_new_one(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev1, ev2, reader = _two_evs(conn, FakeClock())
    run = challenger_agent.make_run(_bundle())
    reader._kw["findings"] = (_contradiction(ev1),)
    first = run(ctx, inp)
    reader._kw["findings"] = (_contradiction(ev2),)  # the finding's evidence changed
    second = run(ctx, inp)
    assert second.status is AgentStatus.OK
    old, new = first.objections[0], second.objections[0]
    assert old.objection_id != new.objection_id
    stored = {o.objection_id: o.status for o in reader.objections()}
    assert stored[new.objection_id] is ObjectionStatus.OPEN
    assert stored[old.objection_id] is ObjectionStatus.SUPERSEDED


test_t_chl_24_round_2_supersedes_the_old_objection_and_raises_the_new_one = pytest.mark.xfail(
    strict=True,
    reason="StoreAgentWriter.write_objection refuses OPEN to SUPERSEDED (status is material); "
    "needs Nikhil's store change. Remove this marker in the same PR as that change.",
)(test_t_chl_24_round_2_supersedes_the_old_objection_and_raises_the_new_one)


def test_t_chl_25_against_the_real_store_the_refusal_is_reported_not_hidden(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev1, ev2, reader = _two_evs(conn, FakeClock())
    run = challenger_agent.make_run(_bundle())
    reader._kw["findings"] = (_contradiction(ev1),)
    first = run(ctx, inp)
    reader._kw["findings"] = (_contradiction(ev2),)
    second = run(ctx, inp)
    assert second.status is AgentStatus.OK  # the new objection is still raised
    assert f"{challenger_agent.MISSING_RETIRE_REFUSED}:1" in second.missing
    stored = {o.objection_id: o.status for o in reader.objections()}
    assert stored[first.objections[0].objection_id] is ObjectionStatus.OPEN  # not retired
    assert len(_stored_objections(conn)) == 2


def _cleared(base: Objection) -> Objection:
    return base.model_copy(
        update={
            "objection_id": "OBJ-cleared-0001",
            "status": ObjectionStatus.CLEARED,
            "answer_text": "Reviewed with the applicant.",
            "answered_by": "officer-1",
            "answered_at": datetime(2026, 12, 7, tzinfo=UTC),
        }
    )


def test_t_chl_26_a_writer_that_accepts_it_gets_superseded_for_stale_and_nothing_for_cleared(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, ev1, ev2, reader = _two_evs(conn, FakeClock())
    old = run_checklist(_inputs(findings=(_contradiction(ev1),)))[0]
    cleared = _cleared(old)
    reader.objections = lambda: (old, cleared)  # type: ignore[method-assign]
    reader._kw["findings"] = (_contradiction(ev2),)
    recorder = _Recorder()
    out = challenger_agent.make_run(_bundle())(dataclasses.replace(ctx, out=recorder), inp)
    new = out.objections[0]
    assert out.missing == () and new.objection_id != old.objection_id
    assert recorder.written[new.objection_id].status is ObjectionStatus.OPEN
    assert recorder.written[old.objection_id].status is ObjectionStatus.SUPERSEDED
    assert cleared.objection_id not in recorder.written  # never touched
    # nothing OPEN is left from the old one, so it no longer blocks approval
    assert not objection_blocks_approval(recorder.written[old.objection_id])
    assert not objection_blocks_approval(cleared)
    assert objection_blocks_approval(recorder.written[new.objection_id])


def test_t_chl_27_only_open_rule_pre_cam_checklist_objections_are_retired() -> None:
    base = run_checklist(_inputs(agent_statuses={AgentName.FRAUD: AgentStatus.FAILED}))[0]
    llm = base.model_copy(
        update={
            "objection_id": "OBJ-llm-0001",
            "origin": "LLM",
            "severity": Severity.MEDIUM,
            "blocker_class": BlockerClass.OVERRIDABLE,
            "basis": FactBasis.INFERRED,
        }
    )
    post_cam = base.model_copy(update={"objection_id": "OBJ-post-0001", "phase": "POST_CAM"})
    other_code = base.model_copy(update={"objection_id": "OBJ-other-001", "code": "AGENT_FAILED"})
    done = base.model_copy(
        update={"objection_id": "OBJ-done-0001", "status": ObjectionStatus.SUPERSEDED}
    )
    existing = (base, llm, post_cam, other_code, done, _cleared(base))
    retired = challenger_agent.stale_objections(existing, ())
    assert [o.objection_id for o in retired] == [base.objection_id]
    assert retired[0].status is ObjectionStatus.SUPERSEDED
    assert challenger_agent.stale_objections(existing, (base,)) == ()  # still raised: kept


def test_t_chl_28_statuses_come_from_inputs_ref_and_a_missing_key_is_marked(
    conn: sqlite3.Connection,
) -> None:
    ctx, inp, _, _, _reader = _two_evs(conn, FakeClock())
    run = challenger_agent.make_run(_bundle())
    absent = run(ctx, inp.model_copy(update={"inputs_ref": {}}))
    assert absent.missing == (challenger_agent.MISSING_STATUS_SOURCE,)
    assert absent.objections == ()  # nothing could fire
    given = run(
        ctx,
        inp.model_copy(
            update={"inputs_ref": {"agent_statuses": "FRAUD=FALLBACK,CASH_FLOW=FAILED"}}
        ),
    )
    assert given.missing == ()
    assert sorted(o.code for o in given.objections) == ["CHK_AGENT_FAILED", "CHK_FALLBACK_USED"]
    noisy = run(
        ctx,
        inp.model_copy(
            update={"inputs_ref": {"agent_statuses": "FRAUD=OK,BOGUS=OK,INTAKE=NOPE,x"}}
        ),
    )
    assert f"{challenger_agent.MISSING_STATUS_IGNORED}:3" in noisy.missing


def test_t_chl_28b_the_parser_accepts_names_and_values_in_any_case() -> None:
    parsed, ignored = challenger_agent.parse_agent_statuses(
        " FRAUD=ok , cash_flow=Failed,,CREDIT_RISK=inconclusive"
    )
    assert ignored == 0
    assert parsed == {
        AgentName.FRAUD: AgentStatus.OK,
        AgentName.CASH_FLOW: AgentStatus.FAILED,
        AgentName.CREDIT_RISK: AgentStatus.INCONCLUSIVE,
    }
    assert challenger_agent.parse_agent_statuses("") == ({}, 0)


def test_t_chl_29_scenario_b_inconclusive_dscr_is_a_hard_critical_objection() -> None:
    """Intended, not accidental: scenario B has no financial statements, so the Cash-Flow agent's
    DSCR is INCONCLUSIVE (NO_FINANCIALS) and the checklist blocks with a HARD objection. Built
    from the metric shape the real agent will write (W2-SW-03), not from a real agent run."""
    dscr = _metric("DSCR", MetricStatus.INCONCLUSIVE).model_copy(
        update={"inconclusive_reason": "NO_FINANCIALS"}
    )
    found = [
        o for o in run_checklist(_inputs(metrics=(dscr,))) if o.code == "CHK_AGENT_INCONCLUSIVE"
    ]
    assert len(found) == 1
    assert (found[0].severity, found[0].blocker_class) == (Severity.CRITICAL, BlockerClass.HARD)
    assert found[0].owner_agent is AgentName.CASH_FLOW
    assert objection_blocks_approval(found[0])
