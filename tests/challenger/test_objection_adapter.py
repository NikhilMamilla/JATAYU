"""T-OBA-01..: building contract `Objection` and `AgentMessage` objects."""

from __future__ import annotations

import re

import pytest
from pydantic import ValidationError

from saakshya.agents.challenger.contract_adapter import (
    build_message,
    build_objection,
    objection_id,
)
from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    MessageKind,
    ObjectionStatus,
    Severity,
)

pytestmark = pytest.mark.unit

EV_A = "ev:AAAAAA:T:p001:r001"
EV_B = "ev:AAAAAA:T:p001:r002"


def _obj(**over: object):
    args: dict[str, object] = {
        "case_id": "CASE-AAA001",
        "run_no": 1,
        "code": "OPEN_CRITICAL_FINDING",
        "severity": Severity.HIGH,
        "blocker_class": BlockerClass.OVERRIDABLE,
        "owner_agent": AgentName.FRAUD,
        "summary": "A critical finding is still open.",
        "ev_ids": (EV_A, EV_B),
        "phase": "PRE_CAM",
    }
    args.update(over)
    return build_objection(**args)  # type: ignore[arg-type]


def test_t_oba_01_fields_and_defaults() -> None:
    o = _obj()
    assert o.raised_by is AgentName.CHALLENGER
    assert o.owner_agent is AgentName.FRAUD
    assert o.status is ObjectionStatus.OPEN
    assert o.severity is Severity.HIGH and o.blocker_class is BlockerClass.OVERRIDABLE
    assert o.ev_ids == (EV_A, EV_B)
    assert o.answer_text is None and o.answered_by is None and o.answered_at is None
    assert re.match(r"^OBJ-[0-9a-f]{16}$", o.objection_id)


def test_t_oba_02_id_ignores_evidence_order_but_not_phase_or_code() -> None:
    assert _obj().objection_id == _obj(ev_ids=(EV_B, EV_A)).objection_id
    assert _obj().objection_id != _obj(phase="POST_CAM").objection_id
    assert _obj().objection_id != _obj(code="STALE_BUREAU").objection_id
    assert _obj().objection_id != _obj(run_no=2).objection_id
    assert objection_id("CASE-AAA001", 1, "X", (EV_A,), "PRE_CAM") == objection_id(
        "CASE-AAA001", 1, "X", (EV_A,), "PRE_CAM"
    )


def test_t_oba_03_an_objection_without_evidence_needs_a_structural_code() -> None:
    with pytest.raises(ValidationError):
        _obj(ev_ids=())
    assert _obj(code="AGENT_FAILED", ev_ids=()).code == "AGENT_FAILED"


def test_t_oba_04_message_fields_and_deterministic_id() -> None:
    kwargs = {
        "run_id": "RUN-OBA-0001",
        "to": AgentName.CASH_FLOW,
        "kind": MessageKind.REQUEST_RECHECK,
        "severity": Severity.MEDIUM,
        "code": "RECHECK_BANK",
        "text": "Please recheck the bank statement.",
        "ev_ids": (EV_A,),
    }
    m = build_message(**kwargs)  # type: ignore[arg-type]
    assert m.frm is AgentName.CHALLENGER and m.to is AgentName.CASH_FLOW
    assert m.kind is MessageKind.REQUEST_RECHECK and m.ev_ids == (EV_A,)
    assert re.match(r"^MSG-[0-9a-f]{16}$", m.msg_id)
    assert m.msg_id == build_message(**kwargs).msg_id  # type: ignore[arg-type]
