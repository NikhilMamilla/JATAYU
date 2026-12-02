"""kernel.finance.contract_adapter: contracts v0.1 bank-statement types -> kernel types.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance``.
Status: DONE against contracts v0.1 (2 Dec 2026). CCR-003 section 14.2 item 1. ``_temp_types``
stays until the contract carries what the calculators need (signed balance, account key,
instrument reference); this module is the only place that knows both shapes.

Mapping (CCR-003 section 14.1):
- ``statement_id`` and ``doc_ev_id`` = the contract ``doc_id`` (one statement per document; the
  contract ``BankStatement`` has no evidence id of its own, and only the sort order of
  ``doc_ev_id`` is used by the calculators).
- ``account_no_hash`` = SHA-256 of ``account_identifier`` with spaces and hyphens removed and
  upper-cased, so the raw number never reaches a calculator.
- ``holder_role`` = APPLICANT (ISSUE-1 undecided; v0.1 has no role).
- direction and amount from ``debit_paise`` / ``credit_paise`` (the contract guarantees exactly
  one is non-zero).
- ``seq`` = page * 1000 + row of the kind-T evidence id: the printed order.
- ``narration_norm`` = ``narration.normalise_narration``; ``channel`` = the enum value; an empty
  ``party_key`` becomes None; ``instrument_ref`` = None (not in v0.1).

A transaction whose ``doc_id`` differs from its statement, or whose evidence id is not kind T,
is a contract violation: ``FinanceInputError`` (fail closed, cashflow_design.md section 5).
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable

from saakshya.contracts.ids import parse_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance import narration
from saakshya.kernel.finance._temp_types import BankTxn, StatementMeta
from saakshya.kernel.finance.numeric import FinanceInputError

ROW_STRIDE = 1000  # rows are 0..999 in an evidence id, so page * 1000 + row keeps printed order


def account_key(account_identifier: str) -> str:
    """Deterministic account key: SHA-256 hex of the identifier without spaces/hyphens, upper-cased."""
    canonical = "".join(ch for ch in account_identifier if ch not in " -\t").upper()
    if not canonical:
        raise FinanceInputError("account_identifier must not be empty")
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def statement_meta(stmt: BankStatement) -> StatementMeta:
    """The kernel header of one contract ``BankStatement``."""
    return StatementMeta(
        statement_id=stmt.doc_id,
        account_no_hash=account_key(stmt.account_identifier),
        period_start=stmt.period_start,
        period_end=stmt.period_end,
        doc_ev_id=stmt.doc_id,
        opening_balance_paise=stmt.opening_balance_paise,
        holder_role="APPLICANT",
    )


def bank_txn(txn: Transaction, statement_id: str) -> BankTxn:
    """One contract ``Transaction`` as a kernel ``BankTxn`` of the statement ``statement_id``."""
    if txn.doc_id != statement_id:
        raise FinanceInputError("transaction doc_id differs from its statement")
    parsed = parse_ev_id(txn.ev_id)
    if parsed.kind != "T":
        raise FinanceInputError("transaction ev_id must be of kind T")
    is_credit = txn.credit_paise > 0
    return BankTxn(
        ev_id=txn.ev_id,
        statement_id=statement_id,
        seq=parsed.page * ROW_STRIDE + parsed.row,
        txn_date=txn.date,
        direction="CR" if is_credit else "DR",
        amount_paise=txn.credit_paise if is_credit else txn.debit_paise,
        narration_norm=narration.normalise_narration(txn.narration),
        party_key=txn.party_key or None,
        channel=txn.channel.value,
        balance_after_paise=txn.balance_paise,
        reversal_of=txn.reversal_of,
        instrument_ref=None,
    )


def from_statements(
    statements: Iterable[BankStatement],
) -> tuple[tuple[StatementMeta, ...], tuple[BankTxn, ...]]:
    """All statements of a case as (headers, transactions), sorted by statement id.

    Two statements with the same ``doc_id`` are a contract violation (``FinanceInputError``).
    """
    metas: list[StatementMeta] = []
    txns: list[BankTxn] = []
    seen: set[str] = set()
    for stmt in sorted(statements, key=lambda s: s.doc_id):
        if stmt.doc_id in seen:
            raise FinanceInputError("duplicate bank statement doc_id")
        seen.add(stmt.doc_id)
        meta = statement_meta(stmt)
        metas.append(meta)
        txns.extend(bank_txn(t, meta.statement_id) for t in stmt.transactions)
    return tuple(metas), tuple(txns)
