"""CaseRecord: the case read model the store and API expose. CCR-004 item 4, amended (decisions
E1): corrects the earlier plan to add these fields to `CaseState`.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`CaseState` (state.py) stays the orchestrator's graph state — ids and counters only. The
case-level bookkeeping a read model needs (`case_version`, `current_run_no`, `created_at`,
`updated_at`, `synthetic`) lives here instead, on a separate type returned by the store's
`get_status`/`list_cases` and embedded in `ReviewPacket` (review.py).
"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.enums import CaseStatus
from saakshya.contracts.ids import CaseId


class CaseRecord(BaseModel):
    """One case's current read-model state. Producer: the store (`get_status`/`list_cases`).
    Consumer: the API, `ReviewPacket`. `case_version` increments on every state change
    (CCR-004 item 4); it is the value `Decision`/`DecisionRequest.case_version` must match."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    status: CaseStatus
    case_version: int = Field(ge=1)
    current_run_no: int | None = Field(default=None, ge=1)
    created_at: datetime
    updated_at: datetime
    synthetic: bool
