"""AgentMessage: the A2A (agent-to-agent) typed message. architecture.md 5.8.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape per CCR-003 item 10 (decisions A10, v0.2):
`ev_ids` is capped at 5000 (an exclusion list is an input to a calculation, so it is not
truncated at Finding's 60-id display cap), and `RECHECK_INFLOW_EXCLUDING` carries only kind-T
ids.
"""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import AgentName, MessageKind, Severity
from saakshya.contracts.ids import EvidenceId, MsgId, RunId, parse_ev_id

_EV_IDS_CAP = 5000


class AgentMessage(BaseModel):
    """One A2A message in graph state. Producer/consumer: any agent, routed by the
    orchestrator. Routing reads `kind`, `severity`, `code` — never `text`, which is for humans
    only."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    msg_id: MsgId
    run_id: RunId
    frm: AgentName
    to: AgentName
    kind: MessageKind
    severity: Severity
    code: str = Field(min_length=1)
    text: str
    ev_ids: tuple[EvidenceId, ...] = Field(default=(), max_length=_EV_IDS_CAP)
    claim_code: str | None = None

    @model_validator(mode="after")
    def _recheck_inflow_carries_only_txn_evidence(self) -> Self:
        if self.code == "RECHECK_INFLOW_EXCLUDING" and any(
            parse_ev_id(ev).kind != "T" for ev in self.ev_ids
        ):
            raise ValueError("RECHECK_INFLOW_EXCLUDING must carry only kind-T evidence ids")
        return self
