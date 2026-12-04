"""Placeholder `FormulaPort`/`PolicyEnginePort` implementations for `AgentContext` (W1-09).

Owner: Nikhil. Allowed imports: contracts, store, llm, kernel, ingestion, agents.

Neither port has a store-backed implementation yet (`agent_harness.md`: "llm, formulas, and
policy have no store-backed implementation in this repository yet"). None of the agents wired
into the graph so far (Cash-Flow, Fraud, Credit-Risk stubs; the generic registry fallback) call
`ctx.formulas`/`ctx.policy` — these raise loudly if that ever changes, rather than silently
returning a fabricated result.
"""

from __future__ import annotations

from collections.abc import Mapping

from saakshya.contracts.formulas import FormulaRequest, FormulaResult
from saakshya.contracts.ids import EvidenceId
from saakshya.contracts.policy import FactValue, PolicyBundle, PolicyResult, PolicyStage


class NotWiredFormulaPort:
    def calc(self, request: FormulaRequest) -> FormulaResult:
        raise NotImplementedError(
            f"FormulaPort is not wired yet (W1-09); an agent requested {request!r}"
        )


class NotWiredPolicyEnginePort:
    def evaluate(
        self,
        bundle: PolicyBundle,
        facts: Mapping[str, FactValue | None],
        ev_ids: Mapping[str, tuple[EvidenceId, ...]],
        stage: PolicyStage | None,
    ) -> tuple[PolicyResult, ...]:
        raise NotImplementedError(
            f"PolicyEnginePort is not wired yet (W1-09); an agent requested {bundle!r}/{facts!r}"
        )
