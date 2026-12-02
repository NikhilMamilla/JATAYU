"""AgentMessage: the A2A (agent-to-agent) typed message. architecture.md 5.8.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #11). CCR-003 item 10's proposed 5000-id cap
on `ev_ids` (vs. Finding's 60) is not pre-applied — this module places no cap, matching the
master, which states none (DECISIONS_LOG 2026-12-01).
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import AgentName, MessageKind, Severity
from saakshya.contracts.ids import EvidenceId, MsgId, RunId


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
    ev_ids: tuple[EvidenceId, ...] = ()
    claim_code: str | None = None
