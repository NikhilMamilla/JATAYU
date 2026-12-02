"""Agent 3: Fraud, STUB against contracts v0.1 (CCR-003 section 14.2 item 4).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: STUB (2 Dec 2026). Writes no finding and no metric: the detectors are Week 2 work
(recon_design.md) and several finding codes need contracts v1.0 (CCR-003 section 14.3). What it
does already, so the walking skeleton exercises the real input path:
- no bank statement -> status ``inconclusive``, ``missing`` includes BANK_STATEMENT;
- no GST return -> ``missing`` includes GST_RETURN (GST-vs-bank checks impossible);
- statements that violate the kernel's input rules -> status ``failed`` with one ``AgentError``,
  nothing written, ``run`` does not raise;
- otherwise -> status ``inconclusive``, ``missing`` includes AGENT_STUB (never a made-up finding).
The error message never contains narration or amounts.
"""

from __future__ import annotations

from datetime import timedelta
from typing import Final

from saakshya.contracts.agent_io import AgentContext, AgentError, AgentInput, AgentOutput
from saakshya.contracts.enums import AgentName, AgentStatus
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.numeric import FinanceInputError

IS_STUB: Final = True
AGENT: Final = AgentName.FRAUD
MISSING_STATEMENT: Final = "BANK_STATEMENT"
MISSING_GST: Final = "GST_RETURN"
MISSING_STUB: Final = "AGENT_STUB"
ERROR_FINANCE_INPUT: Final = "FINANCE_INPUT"


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Fraud agent (contracts.ports.AgentFn)."""
    started = ctx.clock.now()
    statements = ctx.case.bank_statements()
    status = AgentStatus.INCONCLUSIVE
    missing: list[str] = []
    errors: tuple[AgentError, ...] = ()
    if not statements:
        missing.append(MISSING_STATEMENT)
    else:
        try:
            contract_adapter.from_statements(statements)
        except FinanceInputError as exc:
            status = AgentStatus.FAILED
            errors = (AgentError(code=ERROR_FINANCE_INPUT, message=str(exc), retryable=False),)
    if not ctx.case.gst_returns():
        missing.append(MISSING_GST)
    missing.append(MISSING_STUB)
    elapsed = (ctx.clock.now() - started) // timedelta(milliseconds=1)
    return AgentOutput(
        case_id=inp.case_id,
        run_id=inp.run_id,
        agent=AGENT,
        status=status,
        missing=tuple(missing),
        errors=errors,
        duration_ms=max(0, elapsed),
    )
