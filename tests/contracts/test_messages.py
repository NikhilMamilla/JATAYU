"""Round-trip and invalid-example tests for messages.py."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, MessageKind, Severity
from saakshya.contracts.messages import AgentMessage

pytestmark = pytest.mark.unit

_RUN_ID = "88888888-8888-8888-8888-888888888888"
_MSG_ID = "99999999-9999-9999-9999-999999999999"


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
