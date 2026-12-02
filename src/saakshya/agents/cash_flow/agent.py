"""Agent 2: Cash-Flow, STUB against contracts v0.2.2 (CCR-003 section 14.2 item 4).

Owner: Sathwik
Allowed imports: contracts, kernel, ports
Status: STUB (2 Dec 2026). Writes no metric and no finding (the real agent is Week 2 work,
cashflow_design.md). What it does already, so the walking skeleton exercises the real input path:
- no bank statement -> status ``inconclusive``, ``missing`` = BANK_STATEMENT (T-CFA-05);
- statements that break the kernel's case-level rules (``contract_adapter.case_rows``) -> status
  ``failed`` with one ``FINANCE_INPUT`` error, nothing written (T-CFA-04);
- any other error (e.g. a store read failure) -> status ``failed``, ``STUB_INTERNAL``;
- otherwise -> status ``inconclusive``, ``missing`` = AGENT_STUB (never a made-up metric).
``run`` never raises. ``ctx.llm`` is never used. Error messages carry no narration, amount or
exception text (T-CFA-06): pydantic and sqlite messages can echo input values.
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
ERROR_INTERNAL: Final = "STUB_INTERNAL"


def _error(code: str, exc: Exception, *, retryable: bool) -> AgentError:
    return AgentError(code=code, message=type(exc).__name__, retryable=retryable)


def run(ctx: AgentContext, inp: AgentInput) -> AgentOutput:
    """``AgentFn`` for the Cash-Flow agent (contracts.ports.AgentFn)."""
    started = ctx.clock.now()
    status = AgentStatus.INCONCLUSIVE
    missing: tuple[str, ...] = (MISSING_STUB,)
    errors: tuple[AgentError, ...] = ()
    try:
        statements = ctx.case.bank_statements()
        if not statements:
            missing = (MISSING_STATEMENT, MISSING_STUB)
        else:
            contract_adapter.case_rows(statements)
    except FinanceInputError as exc:
        status, errors = AgentStatus.FAILED, (_error(ERROR_FINANCE_INPUT, exc, retryable=False),)
    except Exception as exc:  # the stub must never raise (cashflow_design.md section 5)
        status, errors = AgentStatus.FAILED, (_error(ERROR_INTERNAL, exc, retryable=True),)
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
