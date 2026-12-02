"""Agent 2: Cash-Flow, STUB against contracts v0.1 (CCR-003 section 14.2 item 4).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: STUB (2 Dec 2026). Writes no metric and no finding: every metric code it will produce
needs contract changes first (CCR-003 section 14.3). What it does already, so the walking
skeleton exercises the real input path:
- no bank statement -> status ``inconclusive``, ``missing`` = BANK_STATEMENT (T-CFA-05);
- statements that violate the kernel's input rules -> status ``failed`` with one ``AgentError``,
  nothing written, ``run`` does not raise (T-CFA-04);
- otherwise -> status ``inconclusive``, ``missing`` = AGENT_STUB (never a made-up metric).
The error message never contains narration or amounts (T-CFA-06).
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.numeric import FinanceInputError

IS_STUB: Final = True
AGENT: Final = AgentName.CASH_FLOW
MISSING_STATEMENT: Final = "BANK_STATEMENT"
MISSING_STUB: Final = "AGENT_STUB"
ERROR_FINANCE_INPUT: Final = "FINANCE_INPUT"


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Cash-Flow agent (contracts.ports.AgentFn)."""
    started = ctx.clock.now()
    statements = ctx.case.bank_statements()
    status = AgentStatus.INCONCLUSIVE
    missing: tuple[str, ...] = (MISSING_STUB,)
    errors: tuple[AgentError, ...] = ()
    if not statements:
        missing = (MISSING_STATEMENT, MISSING_STUB)
    else:
        try:
            contract_adapter.from_statements(statements)
        except FinanceInputError as exc:
            status = AgentStatus.FAILED
            errors = (AgentError(code=ERROR_FINANCE_INPUT, message=str(exc), retryable=False),)
    elapsed = (ctx.clock.now() - started) // timedelta(milliseconds=1)
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        missing=missing,
        errors=errors,
        duration_ms=max(0, elapsed),
    )
