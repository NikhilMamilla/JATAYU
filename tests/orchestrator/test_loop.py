"""W2-NK-05 part 1: the loop's pure helpers. Routing reads typed fields only, never `text`."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from saakshya.contracts.agent_io import AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus, MessageKind, Severity
from saakshya.contracts.messages import AgentMessage
from saakshya.orchestrator import loop

pytestmark = pytest.mark.unit

EV_1 = "ev:0000AA:T:p001:r001"
EV_2 = "ev:0000AA:T:p001:r002"


def message(
    msg_id: str = "MSG-1",
    *,
    frm: AgentName = AgentName.FRAUD,
    to: AgentName = AgentName.CASH_FLOW,
    kind: MessageKind = MessageKind.REQUEST_RECHECK,
    text: str = "",
    ev_ids: tuple[str, ...] = (EV_1,),
) -> AgentMessage:
    return AgentMessage(
        msg_id=msg_id,
        run_id="RUN-1",
        frm=frm,
        to=to,
        kind=kind,
        severity=Severity.INFO,
        code="RECHECK_INFLOW_EXCLUDING",
        text=text,
        ev_ids=ev_ids,
    )


def test_limits_equal_config_app_yaml() -> None:
    cfg = yaml.safe_load((Path(__file__).parents[2] / "config" / "app.yaml").read_text("utf-8"))
    assert cfg["graph"]["max_reroutes_to_fraud"] == loop.MAX_REROUTES_TO_FRAUD
    assert cfg["graph"]["max_challenger_rounds"] == loop.MAX_CHALLENGER_ROUNDS


def test_agent_statuses_ref_is_sorted_and_uses_names() -> None:
    ref = loop.agent_statuses_ref(
        {AgentName.FRAUD: AgentStatus.OK, AgentName.CASH_FLOW: AgentStatus.FAILED}
    )
    assert ref == "CASH_FLOW=FAILED,FRAUD=OK"


def test_agent_statuses_ref_of_nothing_is_empty() -> None:
    assert loop.agent_statuses_ref({}) == ""


def test_agent_statuses_ref_comes_out_the_same_whatever_the_insertion_order() -> None:
    a = {AgentName.INTAKE: AgentStatus.OK, AgentName.POLICY: AgentStatus.FALLBACK}
    b = dict(reversed(list(a.items())))
    assert loop.agent_statuses_ref(a) == loop.agent_statuses_ref(b)


def test_pick_recheck_takes_a_fraud_message_to_cash_flow() -> None:
    found = loop.pick_recheck((message("MSG-7", ev_ids=(EV_2, EV_1)),))
    assert found == loop.Recheck(msg_id="MSG-7", ev_ids=(EV_2, EV_1))


def test_pick_recheck_takes_the_last_one_when_there_are_several() -> None:
    found = loop.pick_recheck((message("MSG-1"), message("MSG-2", ev_ids=(EV_1, EV_2))))
    assert found is not None and found.msg_id == "MSG-2"


@pytest.mark.parametrize(
    "other",
    [
        message(kind=MessageKind.FINDING),
        message(kind=MessageKind.OBJECTION),
        message(frm=AgentName.CHALLENGER),
        message(to=AgentName.CREDIT_RISK),
    ],
    ids=["finding", "objection", "not-from-fraud", "not-to-cash-flow"],
)
def test_pick_recheck_ignores_every_other_message(other: AgentMessage) -> None:
    assert loop.pick_recheck((other,)) is None


def test_pick_recheck_never_reads_text() -> None:
    # Free text that looks like a request does not make one; an empty text still does.
    assert loop.pick_recheck((message(kind=MessageKind.FINDING, text="REQUEST_RECHECK"),)) is None
    assert loop.pick_recheck((message(text=""),)) is not None


def test_recheck_refs_are_comma_separated_in_message_order() -> None:
    refs = loop.recheck_refs(loop.Recheck(msg_id="MSG-7", ev_ids=(EV_2, EV_1)))
    assert refs == {"recheck_message_id": "MSG-7", "recheck_ev_ids": f"{EV_2},{EV_1}"}


def test_the_recheck_of_an_agent_output_is_found_through_its_messages() -> None:
    out = AgentOutput(
        case_id="CASE-1",
        run_id="RUN-1",
        agent=AgentName.FRAUD,
        status=AgentStatus.OK,
        messages=(message(),),
        duration_ms=0,
    )
    assert loop.pick_recheck(out.messages) is not None


@pytest.mark.parametrize(("done", "may"), [(0, True), (1, True), (2, False), (3, False)])
def test_a_reroute_is_allowed_only_below_the_limit(done: int, may: bool) -> None:
    assert loop.may_reroute(done) is may


@pytest.mark.parametrize(("done", "may"), [(0, True), (1, True), (2, False)])
def test_a_challenger_round_is_allowed_only_below_the_limit(done: int, may: bool) -> None:
    assert loop.may_run_challenger_again(done) is may


def test_limits_can_be_overridden() -> None:
    assert loop.may_reroute(2, limit=3) and not loop.may_reroute(3, limit=3)
    assert loop.may_run_challenger_again(2, limit=3)


def challenge(
    msg_id: str = "MSG-C1",
    *,
    to: AgentName = AgentName.FRAUD,
    frm: AgentName = AgentName.CHALLENGER,
    kind: MessageKind = MessageKind.OBJECTION,
) -> AgentMessage:
    return message(msg_id, frm=frm, to=to, kind=kind, ev_ids=())


def test_pick_challenge_takes_a_challenger_objection_to_an_agent_that_can_answer() -> None:
    assert loop.pick_challenge((challenge(to=AgentName.CREDIT_RISK),)) == loop.Challenge(
        msg_id="MSG-C1", target=AgentName.CREDIT_RISK
    )


def test_pick_challenge_takes_the_last_one() -> None:
    found = loop.pick_challenge((challenge("MSG-C1"), challenge("MSG-C2", to=AgentName.POLICY)))
    assert found == loop.Challenge(msg_id="MSG-C2", target=AgentName.POLICY)


@pytest.mark.parametrize(
    "other",
    [
        challenge(kind=MessageKind.FINDING),
        challenge(frm=AgentName.FRAUD),
        challenge(to=AgentName.INTAKE),
        challenge(to=AgentName.CHALLENGER),
        challenge(to=AgentName.CAM_WRITER),
        challenge(to=AgentName.ORCHESTRATOR),
    ],
    ids=["finding", "not-from-challenger", "intake", "itself", "cam-writer", "orchestrator"],
)
def test_pick_challenge_ignores_every_other_message(other: AgentMessage) -> None:
    assert loop.pick_challenge((other,)) is None


def test_recursion_limit_equals_config_app_yaml() -> None:
    from saakshya.orchestrator import graph

    cfg = yaml.safe_load((Path(__file__).parents[2] / "config" / "app.yaml").read_text("utf-8"))
    assert cfg["graph"]["recursion_limit"] == graph.RECURSION_LIMIT


def _doubt(**changes: object) -> AgentMessage:
    fields: dict[str, object] = {
        "msg_id": "MSG-D",
        "run_id": "RUN-1",
        "frm": AgentName.INTAKE,
        "to": AgentName.CASH_FLOW,
        "kind": MessageKind.FINDING,
        "severity": Severity.HIGH,
        "code": "ROW_IN_DOUBT",
        "text": "",
        "ev_ids": (EV_1, EV_2),
    }
    return AgentMessage.model_validate({**fields, **changes})


def test_a_row_in_doubt_is_passed_on_with_its_message_id_and_rows() -> None:
    assert loop.row_doubt_refs([_doubt()]) == {
        "doubt_message_id": "MSG-D",
        "doubt_ev_ids": f"{EV_1},{EV_2}",
    }


@pytest.mark.parametrize(
    "changes",
    [
        {"frm": AgentName.FRAUD},
        {"to": AgentName.FRAUD},
        {"kind": MessageKind.ANSWER},
        {"code": "SOMETHING_ELSE"},
    ],
)
def test_no_other_message_is_read_as_a_row_in_doubt(changes: dict[str, object]) -> None:
    assert loop.row_doubt_refs([_doubt(**changes)]) == {}
