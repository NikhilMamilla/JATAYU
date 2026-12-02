"""Agent 3: Fraud, STUB against contracts v0.2.2 (CCR-003 section 14.2 item 4).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: STUB (2 Dec 2026). Writes no finding and no metric: the detectors are Week 2 work
(recon_design.md). What it does already, so the walking skeleton exercises the real input path:
- no bank statement -> status ``inconclusive``, ``missing`` includes BANK_STATEMENT;
- no GST return -> ``missing`` includes GST_RETURN (GST-vs-bank checks impossible);
- statements that break the kernel's case-level rules -> status ``failed`` with one
  ``FINANCE_INPUT`` error; any other error -> ``failed`` with ``STUB_INTERNAL``;
- otherwise -> status ``inconclusive``, ``missing`` includes AGENT_STUB (never a made-up finding).
``run`` never raises. ``ctx.llm`` is never used. Error messages carry no narration, amount or
exception text.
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
ERROR_INTERNAL: Final = "STUB_INTERNAL"


def _error(code: str, exc: Exception, *, retryable: bool) -> AgentError:
    return AgentError(code=code, message=type(exc).__name__, retryable=retryable)


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Fraud agent (contracts.ports.AgentFn)."""
    started = ctx.clock.now()
    status = AgentStatus.INCONCLUSIVE
    missing: list[str] = []
    errors: tuple[AgentError, ...] = ()
    try:
        statements = ctx.case.bank_statements()
        if not statements:
            missing.append(MISSING_STATEMENT)
        else:
            contract_adapter.case_rows(statements)
        if not ctx.case.gst_returns():
            missing.append(MISSING_GST)
    except FinanceInputError as exc:
        status, errors = AgentStatus.FAILED, (_error(ERROR_FINANCE_INPUT, exc, retryable=False),)
    except Exception as exc:  # the Fraud stub must never raise
        status, errors = AgentStatus.FAILED, (_error(ERROR_INTERNAL, exc, retryable=True),)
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
