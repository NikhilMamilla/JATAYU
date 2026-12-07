"""kernel.finance.contract_adapter: the case-level entry point from contract types to the kernel.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: DONE against contracts v0.2.3 (3 Dec 2026; v0.2.2 on 2 Dec). Since v0.2 the calculators take the contract
``Transaction`` / ``BankStatement`` directly (``kernel.finance.rows``), so nothing is converted
any more. What stays here is what the contract validators do not check across rows and
statements, and the mapping of kernel INCONCLUSIVE reasons onto ``Metric.inconclusive_reason``.

Checked by the contract (not repeated): seq strictly increasing, ev id unique and
``account_no_hash`` equal within one statement; signed balances only on CC/OD accounts; amounts
positive and in range and strict ints (0.2.3, N1); period start <= end; ``statement_id`` of the
form ``STMT-{6 hex}-{2 digits}`` (0.2.3).

Checked here (fail closed, ``FinanceInputError``; cashflow_design.md section 5):
- statement ids unique in the case;
- every row's ``statement_id`` and ``account_holder_key`` equal its statement's (since 0.2.3, N4,
  the contract checks this too at construction; kept as a second layer for statements built
  with ``model_construct`` or read back from the store);
- every row's ``ev_id`` is of kind T (decisions A3.1: a transaction IS its kind-T ev id);
- ev ids unique across the whole case (``rows.canonical_order``).

``applicant_rows`` gives the applicant-only view the cash-flow calculators take (3 Dec 2026,
found by the scenario B dry run: docs/architecture/finance/scenario_dryrun.md).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.metrics import MetricInconclusiveReason
from saakshya.kernel.finance.numeric import FinanceInputError, InconclusiveReason
from saakshya.kernel.finance.rows import BankStatement, Transaction, canonical_order


@dataclass(frozen=True, slots=True)
class CaseRows:
    """All bank statements of a case, checked: statements sorted by id, rows in canonical order."""

    statements: tuple[BankStatement, ...]
    txns: tuple[Transaction, ...]


def _check_row(txn: Transaction, stmt: BankStatement) -> None:
    if txn.statement_id != stmt.statement_id:
        raise FinanceInputError("transaction statement_id differs from its statement")
    if txn.account_holder_key != stmt.account_holder_key:
        raise FinanceInputError("transaction account_holder_key differs from its statement")
    if parse_ev_id(txn.ev_id).kind != "T":
        raise FinanceInputError("transaction ev_id must be of kind T")


def case_rows(statements: Iterable[BankStatement]) -> CaseRows:
    """Check the case's statements as a whole and return them with their rows flattened."""
    ordered = tuple(sorted(statements, key=lambda s: s.statement_id))
    seen: set[str] = set()
    for stmt in ordered:
        if stmt.statement_id in seen:
            raise FinanceInputError("duplicate bank statement_id in case")
        seen.add(stmt.statement_id)
        for txn in stmt.transactions:
            _check_row(txn, stmt)
    return CaseRows(ordered, canonical_order(t for s in ordered for t in s.transactions))


def applicant_rows(rows: CaseRows) -> CaseRows:
    """Only the APPLICANT's statements and their rows (finance_design.md table row 50, T-CLS-08).

    A related party's statement (``holder_role`` not ``APPLICANT``) is in the case for the Fraud
    graph only; it never enters the applicant's cash-flow metrics. The calculators do not look
    at ``holder_role`` (ABB excepted), so the Cash-Flow agent passes them this view.
    """
    kept = tuple(s for s in rows.statements if s.holder_role == "APPLICANT")
    ids = {s.statement_id for s in kept}
    return CaseRows(kept, tuple(t for t in rows.txns if t.statement_id in ids))


METRIC_REASON: Final[Mapping[InconclusiveReason, MetricInconclusiveReason]] = MappingProxyType(
    {
        InconclusiveReason.MISSING_INPUT: "MISSING_INPUT",
        InconclusiveReason.ZERO_DENOMINATOR: "ZERO_DENOMINATOR",
        InconclusiveReason.NEGATIVE_INPUT: "NEGATIVE_INPUT",
        InconclusiveReason.OVERFLOW: "OVERFLOW",
        InconclusiveReason.NON_FINITE: "NON_FINITE",
        InconclusiveReason.OUT_OF_RANGE: "OUT_OF_RANGE",
        InconclusiveReason.INSUFFICIENT_PERIOD: "INSUFFICIENT_PERIOD",
        InconclusiveReason.NO_FINANCIALS: "NO_FINANCIALS",
    }
)
"""Kernel reason -> ``Metric.inconclusive_reason``, always the contract value of the same name.
Total since contracts 0.2.3 (N2 added ``NEGATIVE_INPUT``, ``OVERFLOW``, ``NON_FINITE`` and
``OUT_OF_RANGE``): the Cash-Flow and Fraud agents WRITE every kernel INCONCLUSIVE as an
INCONCLUSIVE ``Metric`` with this reason and never move it into ``AgentOutput.missing``."""
