"""Protocol ports the orchestrator injects into agents. master.md 7.2 #20.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Only `Clock` and `EvidenceResolver` are implemented here now: they are the two ports whose
method signatures need no type this build order hasn't reached yet. `CaseReader`, `AgentWriter`,
`LLMPort`, `PolicyEnginePort`, `FormulaPort`, and `AgentFn` are deferred — see DECISIONS_LOG
2026-12-01 for exactly which not-yet-built types each one needs.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import CaseId, EvidenceId


class Clock(Protocol):
    """The only source of the current time an agent may read; never `datetime.now()` directly,
    so a run is reproducible. architecture.md 5.7/5.8."""

    def now(self) -> datetime: ...


class EvidenceResolver(Protocol):
    """Read-only evidence lookup, used to verify a citation before a record is written.
    architecture.md 5.5: cross-case or unknown ids are rejected at write and at verify."""

    def exists(self, ev_id: EvidenceId, case_id: CaseId) -> bool: ...

    def get(self, ev_id: EvidenceId, case_id: CaseId) -> Evidence: ...
