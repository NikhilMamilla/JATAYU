"""kernel.finance.applicant: the applicant's bank view that both the Cash-Flow and the Fraud agent
build on, so the two agents always share one definition of business turnover.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (6 Dec 2026, W2-SW-04). Steps, in order (cashflow_design.md section 2):
case-level checks (fail closed), APPLICANT statements only, overlapping statements of one
account de-duplicated, coverage, bounce events, credit classes (rules 1-6, then rule 7) and
monthly flows. ``BANK_TO_GST_RATIO`` uses these raw business credits (board 7.1 answer (2)):
the Fraud agent's bank side equals the Cash-Flow agent's ``MONTHLY_TURNOVER``.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from saakshya.contracts.parsed import BankStatement
from saakshya.kernel.finance import contract_adapter
from saakshya.kernel.finance.bounces import BounceEvent, bounce_events
from saakshya.kernel.finance.cashflow import (
    CreditClass,
    Flows,
    StatementPeriods,
    classify_credits,
    monthly_flows,
    reclassify_returned_payments,
)
from saakshya.kernel.finance.dedupe import dedupe_overlapping
from saakshya.kernel.finance.periods import Coverage, Period, coverage_of, range_period
from saakshya.kernel.finance.rows import Transaction, statement_bounds


@dataclass(frozen=True, slots=True)
class ApplicantBank:
    """The applicant's de-duplicated bank rows and everything derived from them once."""

    statements: tuple[BankStatement, ...]
    txns: tuple[Transaction, ...]
    periods: StatementPeriods
    doc_ev_ids: tuple[str, ...]
    """The applicant statements' ``doc_ev_id`` (sorted): cited by every bank metric."""
    window: Period
    """The applicant statement window: first ``period_start`` to last ``period_end``."""
    coverage: Coverage
    events: tuple[BounceEvent, ...]
    classes: Mapping[str, CreditClass]
    months: tuple[Flows, ...]


def applicant_bank(
    statements: Iterable[BankStatement], promoter_keys: frozenset[str]
) -> ApplicantBank | None:
    """The applicant's bank view; None if the case has no APPLICANT statement. Raises
    ``FinanceInputError`` when the case's statements break a case-level rule."""
    applicant = contract_adapter.applicant_rows(contract_adapter.case_rows(statements))
    if not applicant.statements:
        return None
    txns = dedupe_overlapping(applicant.statements, applicant.txns).kept
    periods = {s.statement_id: statement_bounds(s) for s in applicant.statements}
    holders = frozenset(s.account_holder_key for s in applicant.statements)
    events = bounce_events(txns)
    classes = reclassify_returned_payments(
        classify_credits(txns, periods, holders, promoter_keys), events
    )
    return ApplicantBank(
        statements=applicant.statements,
        txns=txns,
        periods=periods,
        doc_ev_ids=tuple(sorted({s.doc_ev_id for s in applicant.statements})),
        window=range_period(
            min(s.period_start for s in applicant.statements),
            max(s.period_end for s in applicant.statements),
        ),
        coverage=coverage_of(periods.values()),
        events=events,
        classes=classes,
        months=monthly_flows(txns, periods, classes),
    )
