"""T-CHL-120..: hardening item 19. A model objection from an earlier round is retired (closed with a
reason) when a later model round ran and no longer raises it, so it cannot linger.

Rules: only OPEN, LLM-origin, PRE_CAM objections that the Challenger raised are retired; a CLEARED
one (the officer answered) is never touched; the retirement happens only when the later round really
consulted the model (a failed, missing or switched-off model retires nothing); advisory only (a
model objection never blocks approval, retired or not)."""

from __future__ import annotations

import dataclasses
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from tests.challenger.test_challenger_retire import _cleared, _contradiction, _two_evs
from tests.challenger.test_checklist import _bundle, _finding
from tests.challenger.test_critique import _critique, _item
from tests.orchestrator.conftest import FakeClock

from saakshya.agents.challenger import agent as challenger_agent
from saakshya.agents.challenger import critique
from saakshya.contracts.enums import AgentName, AgentStatus, ObjectionStatus, Severity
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


def _second_finding(ev: str) -> Any:
    return _finding(
        "F-CON-2",
        "GST_BANK_MISMATCH",
        Severity.HIGH,
        findings_basis(),
        params=_contradiction(ev).params,
        ev=(ev,),
    )


def findings_basis() -> Any:
    from saakshya.contracts.enums import FactBasis

    return FactBasis.CONTRADICTION


class Case:
    """One real-store case with two cited evidence ids, run through several Challenger rounds."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.ctx, self.inp, self.ev1, self.ev2, self.reader = _two_evs(conn, FakeClock())
        self.reader._kw["findings"] = (_contradiction(self.ev1), _second_finding(self.ev2))
        self.conn = conn
        self.run = challenger_agent.make_run(_bundle(), critique=True)

    def round(self, llm: Any) -> Any:
        return self.run(dataclasses.replace(self.ctx, llm=llm), self.inp)

    def stored(self) -> dict[str, Objection]:
        return {o.objection_id: o for o in self.reader.objections()}

    def model_rows(self) -> list[Objection]:
        return [o for o in self.stored().values() if o.origin == "LLM"]


def _open(rows: list[Objection]) -> list[Objection]:
    return [o for o in rows if o.status is ObjectionStatus.OPEN]


def _say(*items: dict[str, Any]) -> FakeLLM:
    return FakeLLM([_critique(*items)])


# --- the pure function ----------------------------------------------------------------------


def _model_objection(ev: str, severity: Severity = Severity.MEDIUM, **kw: Any) -> Objection:
    from saakshya.agents.challenger.contract_adapter import objection_id
    from saakshya.contracts.enums import BlockerClass, FactBasis

    base = {
        "objection_id": objection_id(
            "CASE-X", 1, critique.ADVISORY_CODE, (ev,), "PRE_CAM", f"LLM:{severity.value}"
        ),
        "code": critique.ADVISORY_CODE,
        "severity": severity,
        "blocker_class": BlockerClass.OVERRIDABLE,
        "owner_agent": AgentName.FRAUD,
        "raised_by": AgentName.CHALLENGER,
        "basis": FactBasis.INFERRED,
        "origin": "LLM",
        "phase": "PRE_CAM",
        "summary": "Look again at this point.",
        "status": ObjectionStatus.OPEN,
        "ev_ids": (ev,),
    }
    return Objection(**{**base, **kw})


EV_X = "ev:AAAAAA:T:p001:r001"
EV_Y = "ev:AAAAAA:T:p001:r002"


def test_t_chl_120_an_open_model_objection_not_in_the_new_set_is_superseded_with_a_reason() -> None:
    old, keep = _model_objection(EV_X), _model_objection(EV_Y)
    out = challenger_agent.stale_model_objections([old, keep], [keep])
    assert len(out) == 1 and out[0].objection_id == old.objection_id
    assert out[0].status is ObjectionStatus.SUPERSEDED
    assert (
        out[0].summary.startswith(old.summary) and challenger_agent.RETIRED_REASON in out[0].summary
    )
    same = ("severity", "blocker_class", "origin", "phase", "ev_ids", "code", "owner_agent")
    assert all(getattr(out[0], f) == getattr(old, f) for f in same)
    assert not objection_blocks_approval(out[0])


def test_t_chl_121_nothing_else_is_ever_retired() -> None:
    new = _model_objection(EV_Y)
    cases = {
        "cleared": _cleared(_model_objection(EV_X)).model_copy(update={"objection_id": "OBJ-c1"}),
        "superseded": _model_objection(
            EV_X, status=ObjectionStatus.SUPERSEDED, objection_id="OBJ-s1"
        ),
        "rule": _model_objection(EV_X, origin="RULE", basis="OBSERVED", objection_id="OBJ-r1"),
        "post_cam": _model_objection(EV_X, phase="POST_CAM", objection_id="OBJ-p1"),
        "other_raiser": _model_objection(EV_X, raised_by=AgentName.FRAUD, objection_id="OBJ-f1"),
    }
    assert challenger_agent.stale_model_objections(list(cases.values()), [new]) == ()


def test_t_chl_122_a_long_summary_still_fits_after_the_reason_is_added() -> None:
    long_one = _model_objection(EV_X, summary="x" * 500)
    (out,) = challenger_agent.stale_model_objections([long_one], [])
    assert len(out.summary) <= 500 and challenger_agent.RETIRED_REASON in out.summary


def test_t_chl_123_a_non_advisory_code_from_an_older_round_is_retired_too() -> None:
    """Before the allowlist a model could use any code; such a row must not linger either."""
    legacy = _model_objection(EV_X, code="THIN_EVIDENCE", objection_id="OBJ-legacy")
    (out,) = challenger_agent.stale_model_objections([legacy], [])
    assert out.status is ObjectionStatus.SUPERSEDED and out.code == "THIN_EVIDENCE"


# --- through the agent and the real store ---------------------------------------------------


def test_t_chl_124_round_2_with_another_point_retires_round_1s_and_raises_the_new_one(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    (first,) = _open(case.model_rows())
    second = case.round(_say(_item(ev_ids=(case.ev2,))))
    assert second.status is AgentStatus.OK and second.errors == ()
    rows = case.stored()
    assert rows[first.objection_id].status is ObjectionStatus.SUPERSEDED
    assert challenger_agent.RETIRED_REASON in rows[first.objection_id].summary
    (now_open,) = _open(case.model_rows())
    assert now_open.ev_ids == (case.ev2,) and now_open.objection_id != first.objection_id


def test_t_chl_125_a_different_rating_replaces_the_old_row_instead_of_adding_one(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item("LLM_ADVISORY", "MEDIUM", (case.ev1,))))
    case.round(_say(_item("LLM_ADVISORY", "LOW", (case.ev1,))))
    (only,) = _open(case.model_rows())
    assert only.severity is Severity.LOW
    assert len(case.model_rows()) == 2  # the MEDIUM one is kept as SUPERSEDED, not deleted


def test_t_chl_126_a_round_with_no_items_retires_everything_the_model_raised_before(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,)), _item(ev_ids=(case.ev2,))))
    assert len(_open(case.model_rows())) == 2
    out = case.round(FakeLLM([_critique()]))
    assert out.status is AgentStatus.OK and out.missing[-1:] != (challenger_agent.MISSING_CRITIQUE,)
    assert _open(case.model_rows()) == []


def test_t_chl_127_the_same_round_twice_retires_and_rewrites_nothing(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    before = case.stored()
    case.round(_say(_item(ev_ids=(case.ev1,))))
    assert case.stored() == before
    assert (
        conn.execute("SELECT count(*) FROM audit_log WHERE action = 'RECORD_REPLACED'").fetchone()[
            0
        ]
        == 0
    )


@pytest.mark.parametrize("later", ["dead", "fallback", "off", "no_llm", "no_claims"])
def test_t_chl_128_a_later_round_that_did_not_consult_the_model_retires_nothing(
    conn: sqlite3.Connection, later: str
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    before = {k: v for k, v in case.stored().items() if v.origin == "LLM"}
    if later == "off":
        fake = _say(_item(ev_ids=(case.ev2,)))
        challenger_agent.make_run(_bundle())(dataclasses.replace(case.ctx, llm=fake), case.inp)
        assert fake.call_count == 0
    elif later == "no_llm":
        challenger_agent.make_run(_bundle(), critique=True)(
            dataclasses.replace(case.ctx, llm=None), case.inp
        )
    elif later == "no_claims":
        case.reader._kw["findings"] = ()
        case.round(_say(_item(ev_ids=(case.ev1,))))
    else:
        from saakshya.llm.fakes import fallback

        case.round(FakeLLM([failed() if later == "dead" else fallback()]))
    after = {k: v for k, v in case.stored().items() if v.origin == "LLM"}
    assert {k: v.status for k, v in after.items()} == {k: v.status for k, v in before.items()}
    assert len(_open(list(after.values()))) == 1


def test_t_chl_129_a_cleared_model_objection_is_never_touched_and_never_conflicts(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    (row,) = case.model_rows()
    cleared = row.model_copy(
        update={
            "status": ObjectionStatus.CLEARED,
            "answer_text": "Reviewed with the applicant.",
            "answered_by": "officer-1",
            "answered_at": datetime(2026, 12, 22, tzinfo=UTC),
        }
    )
    objection_repo.replace_objection(conn, cleared, at=datetime(2026, 12, 22, tzinfo=UTC))
    # round 2 raises another point: the cleared one stays as the officer left it
    out = case.round(_say(_item(ev_ids=(case.ev2,))))
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE not in out.missing
    assert case.stored()[row.objection_id].status is ObjectionStatus.CLEARED
    # round 3 raises the cleared point again: it is not re-opened and nothing fails
    out = case.round(_say(_item(ev_ids=(case.ev1,))))
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE not in out.missing
    assert case.stored()[row.objection_id].status is ObjectionStatus.CLEARED


def test_t_chl_130_a_retired_point_the_model_raises_again_is_skipped_without_a_failure(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    case.round(_say(_item(ev_ids=(case.ev2,))))  # retires the first
    out = case.round(_say(_item(ev_ids=(case.ev1,))))  # the first point is raised again
    assert out.status is AgentStatus.OK and out.errors == ()
    assert challenger_agent.MISSING_CRITIQUE not in out.missing
    assert all(o.objection_id for o in out.objections)


def test_t_chl_131_retiring_never_touches_a_rule_objection_or_the_checklist_set(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    first = case.round(_say(_item(ev_ids=(case.ev1,))))
    second = case.round(_say(_item(ev_ids=(case.ev2,))))
    rule_1 = [o for o in first.objections if o.origin == "RULE"]
    rule_2 = [o for o in second.objections if o.origin == "RULE"]
    assert rule_1 == rule_2 and rule_1
    assert all(case.stored()[o.objection_id].status is ObjectionStatus.OPEN for o in rule_2)
    assert all(objection_blocks_approval(o) for o in rule_2)
    assert not any(objection_blocks_approval(o) for o in case.model_rows())


def test_t_chl_132_a_store_refusal_while_retiring_keeps_the_checklist_and_says_so(
    conn: sqlite3.Connection,
) -> None:
    case = Case(conn)
    case.round(_say(_item(ev_ids=(case.ev1,))))
    real = case.ctx.out

    class Refuse:
        def write_objection(self, o: Objection) -> None:
            if o.status is ObjectionStatus.SUPERSEDED and o.origin == "LLM":
                raise RuntimeError("store said no")
            real.write_objection(o)

    ctx = dataclasses.replace(case.ctx, out=Refuse(), llm=_say(_item(ev_ids=(case.ev2,))))
    out = case.run(ctx, case.inp)
    assert out.status is AgentStatus.OK and challenger_agent.MISSING_CRITIQUE in out.missing
    assert out.objections and out.errors == ()
