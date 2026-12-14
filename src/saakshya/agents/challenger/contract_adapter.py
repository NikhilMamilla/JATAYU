"""Build contract `Objection` and `AgentMessage` objects with deterministic ids.

Owner: Saket. Allowed imports: standard library, contracts. Status: IMPLEMENTED (adapter only).

The objection id is a hash of (case, run, code, sorted evidence ids, phase), so a replay never
creates a duplicate. The adapter does not decide severity or blocker class: the caller passes them
(checklist rules are deterministic code; an LLM-origin objection cap needs Nikhil's decision on
CCR-002 item 5 and is not applied here).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Literal

from saakshya.contracts.enums import (
    AgentName,
    BlockerClass,
    MessageKind,
    ObjectionStatus,
    Severity,
)
from saakshya.contracts.ids import CaseId, RunId
from saakshya.contracts.messages import AgentMessage
from saakshya.contracts.objections import Objection

Phase = Literal["PRE_CAM", "POST_CAM"]


def _digest(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def objection_id(
    case_id: CaseId,
    run_no: int,
    code: str,
    ev_ids: Sequence[str],
    phase: Phase,
    discriminator: str = "",
) -> str:
    """Deterministic id. `discriminator` tells apart two objections of one code that share the same
    evidence (for example the same code for two agents that cite none). It is hashed only when
    non-empty, so an id built without it is unchanged."""
    parts = [case_id, str(run_no), code, ",".join(sorted(ev_ids)), phase]
    if discriminator:
        parts.append(discriminator)
    return f"OBJ-{_digest(*parts)}"


def build_objection(
    *,
    case_id: CaseId,
    run_no: int,
    code: str,
    severity: Severity,
    blocker_class: BlockerClass,
    owner_agent: AgentName,
    summary: str,
    ev_ids: Sequence[str],
    phase: Phase,
    discriminator: str = "",
    id_from_evidence: bool = True,
    checklist_item_id: str | None = None,
) -> Objection:
    """`id_from_evidence=False` keeps the id independent of the evidence list, for an objection
    that gathers several findings (its evidence may grow between rounds, its id must not).
    Evidence is not a material field in the store, so the first row is kept."""
    return Objection(
        objection_id=objection_id(
            case_id, run_no, code, ev_ids if id_from_evidence else (), phase, discriminator
        ),
        checklist_item_id=checklist_item_id,
        code=code,
        severity=severity,
        blocker_class=blocker_class,
        owner_agent=owner_agent,
        raised_by=AgentName.CHALLENGER,
        summary=summary,
        status=ObjectionStatus.OPEN,
        ev_ids=tuple(ev_ids),
    )


def build_message(
    *,
    run_id: RunId,
    to: AgentName,
    kind: MessageKind,
    severity: Severity,
    code: str,
    text: str,
    ev_ids: Sequence[str] = (),
) -> AgentMessage:
    return AgentMessage(
        msg_id=f"MSG-{_digest(run_id, AgentName.CHALLENGER.value, to.value, kind.value, code, ','.join(sorted(ev_ids)))}",
        run_id=run_id,
        frm=AgentName.CHALLENGER,
        to=to,
        kind=kind,
        severity=severity,
        code=code,
        text=text,
        ev_ids=tuple(ev_ids),
    )
