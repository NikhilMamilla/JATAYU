"""The loop's pure helpers (W2-NK-05; DECISIONS_LOG 47 c, g).

Owner: Nikhil. Allowed imports: contracts.

No I/O and no clock. Everything here reads typed fields only: a message's ``kind``, ``frm``,
``to``, ``code``, ``msg_id`` and ``ev_ids``, never its ``text``. The limits equal ``config/app.yaml``
(``graph.max_reroutes_to_fraud``, ``graph.max_challenger_rounds``); a test keeps them equal.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Final

from saakshya.contracts.enums import AgentName, AgentStatus, MessageKind
from saakshya.contracts.messages import AgentMessage

MAX_REROUTES_TO_FRAUD: Final = 2
MAX_CHALLENGER_ROUNDS: Final = 2

STAGE_KEY: Final = "stage"
AGENT_STATUSES_KEY: Final = "agent_statuses"
RECHECK_MESSAGE_ID_KEY: Final = "recheck_message_id"
RECHECK_EV_IDS_KEY: Final = "recheck_ev_ids"
ROW_DOUBT_CODE: Final = "ROW_IN_DOUBT"
DOUBT_MESSAGE_ID_KEY: Final = "doubt_message_id"
DOUBT_EV_IDS_KEY: Final = "doubt_ev_ids"
CHALLENGER_ROUND_KEY: Final = "challenger_round"
CHALLENGE_MESSAGE_ID_KEY: Final = "challenge_message_id"


@dataclass(frozen=True, slots=True)
class Recheck:
    """Fraud's request that Cash-Flow recompute without these transactions."""

    msg_id: str
    ev_ids: tuple[str, ...]


def agent_statuses_ref(statuses: Mapping[AgentName, AgentStatus]) -> str:
    """``inputs_ref["agent_statuses"]`` for the Challenger: ``"CASH_FLOW=FAILED,FRAUD=OK"``,
    sorted by agent name so the same run always gives the same string."""
    return ",".join(
        f"{agent.name}={status.name}"
        for agent, status in sorted(statuses.items(), key=lambda item: item[0].name)
    )


def pick_recheck(messages: Iterable[AgentMessage]) -> Recheck | None:
    """The last ``REQUEST_RECHECK`` from Fraud to Cash-Flow in one agent output, or None.
    The last one wins because Fraud's exclusion set only grows."""
    found: Recheck | None = None
    for msg in messages:
        if (
            msg.kind == MessageKind.REQUEST_RECHECK
            and msg.frm == AgentName.FRAUD
            and msg.to == AgentName.CASH_FLOW
        ):
            found = Recheck(msg_id=msg.msg_id, ev_ids=msg.ev_ids)
    return found


def recheck_refs(recheck: Recheck) -> dict[str, str]:
    """``inputs_ref`` entries for the Cash-Flow recheck (ids comma-separated, in order)."""
    return {
        RECHECK_MESSAGE_ID_KEY: recheck.msg_id,
        RECHECK_EV_IDS_KEY: ",".join(recheck.ev_ids),
    }


def row_doubt_refs(messages: Iterable[AgentMessage]) -> dict[str, str]:
    """``inputs_ref`` entries for Cash-Flow when Intake named rows that do not add up, else empty."""
    refs: dict[str, str] = {}
    for msg in messages:
        if (
            msg.kind == MessageKind.FINDING
            and msg.code == ROW_DOUBT_CODE
            and msg.frm == AgentName.INTAKE
            and msg.to == AgentName.CASH_FLOW
        ):
            refs = {DOUBT_MESSAGE_ID_KEY: msg.msg_id, DOUBT_EV_IDS_KEY: ",".join(msg.ev_ids)}
    return refs


def may_reroute(done: int, limit: int = MAX_REROUTES_TO_FRAUD) -> bool:
    """True while fewer than ``limit`` Fraud re-routes have run."""
    return done < limit


def may_run_challenger_again(done: int, limit: int = MAX_CHALLENGER_ROUNDS) -> bool:
    """True while fewer than ``limit`` Challenger rounds have run."""
    return done < limit


ANSWERING_AGENTS: Final = frozenset(
    {
        AgentName.CASH_FLOW,
        AgentName.FRAUD,
        AgentName.CREDIT_RISK,
        AgentName.POLICY,
        AgentName.STRUCTURING,
    }
)
"""Agents a Challenger objection can be sent back to. Intake, the CAM Writer and the Challenger
itself are not re-run for an objection."""


@dataclass(frozen=True, slots=True)
class Challenge:
    """The Challenger's request that ``target`` answers an objection; the run goes back to it."""

    msg_id: str
    target: AgentName


def pick_challenge(messages: Iterable[AgentMessage]) -> Challenge | None:
    """The last ``OBJECTION`` message from the Challenger to an answering agent, or None."""
    found: Challenge | None = None
    for msg in messages:
        if (
            msg.kind == MessageKind.OBJECTION
            and msg.frm == AgentName.CHALLENGER
            and msg.to in ANSWERING_AGENTS
        ):
            found = Challenge(msg_id=msg.msg_id, target=msg.to)
    return found
