"""Round-trip and invalid-example tests for messages.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, MessageKind, Severity
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.messages import AgentMessage

pytestmark = pytest.mark.unit

_RUN_ID = "88888888-8888-8888-8888-888888888888"
_MSG_ID = "99999999-9999-9999-9999-999999999999"
_SHA = "e" * 64


def test_agent_message_round_trip() -> None:
    original = AgentMessage(
        msg_id=_MSG_ID,
        run_id=_RUN_ID,
        frm=AgentName.FRAUD,
        to=AgentName.CASH_FLOW,
        kind=MessageKind.REQUEST_RECHECK,
        severity=Severity.MEDIUM,
        code="RECHECK_INFLOW_EXCLUDING",
        text="please re-check inflow excluding flagged transactions",
        ev_ids=(),
    )
    restored = AgentMessage.model_validate_json(original.model_dump_json())
    assert restored == original


def test_agent_message_rejects_unknown_field() -> None:
    with pytest.raises(ValueError):
        AgentMessage.model_validate(
            {
                "msg_id": _MSG_ID,
                "run_id": _RUN_ID,
                "frm": AgentName.FRAUD,
                "to": AgentName.CASH_FLOW,
                "kind": MessageKind.FINDING,
                "severity": Severity.LOW,
                "code": "X",
                "text": "y",
                "extra": 1,
            }
        )


def test_agent_message_rejects_empty_code() -> None:
    with pytest.raises(ValueError):
        AgentMessage(
            msg_id=_MSG_ID,
            run_id=_RUN_ID,
            frm=AgentName.FRAUD,
            to=AgentName.CASH_FLOW,
            kind=MessageKind.FINDING,
            severity=Severity.LOW,
            code="",
            text="y",
        )


def test_ev_ids_cap_is_5000_not_60() -> None:
    ids = tuple(make_ev_id(_SHA, "T", 0, i) for i in range(61))
    msg = AgentMessage(
        msg_id=_MSG_ID,
        run_id=_RUN_ID,
        frm=AgentName.FRAUD,
        to=AgentName.CASH_FLOW,
        kind=MessageKind.REQUEST_RECHECK,
        severity=Severity.MEDIUM,
        code="RECHECK_INFLOW_EXCLUDING",
        text="x",
        ev_ids=ids,
    )
    assert len(msg.ev_ids) == 61


def test_ev_ids_over_5000_cap_rejected() -> None:
    with pytest.raises(ValueError):
        AgentMessage(
            msg_id=_MSG_ID,
            run_id=_RUN_ID,
            frm=AgentName.FRAUD,
            to=AgentName.CASH_FLOW,
            kind=MessageKind.FINDING,
            severity=Severity.LOW,
            code="X",
            text="y",
            ev_ids=tuple(make_ev_id(_SHA, "T", 0, i) for i in range(5001)),
        )


def test_recheck_inflow_excluding_rejects_non_txn_evidence() -> None:
    with pytest.raises(ValueError, match="kind-T"):
        AgentMessage(
            msg_id=_MSG_ID,
            run_id=_RUN_ID,
            frm=AgentName.FRAUD,
            to=AgentName.CASH_FLOW,
            kind=MessageKind.REQUEST_RECHECK,
            severity=Severity.MEDIUM,
            code="RECHECK_INFLOW_EXCLUDING",
            text="x",
            ev_ids=(make_ev_id(_SHA, "F", 0, 0),),
        )
