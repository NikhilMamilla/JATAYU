"""kernel.finance.dedupe: drop second copies of rows printed in overlapping statements.

Owner: Sathwik
Allowed imports: contracts, the standard library and ``kernel.finance.*``.
Status: IMPLEMENTED (1 Dec 2026). Rule: finance_design.md section 4, CCR-003 item 17.

Why not de-duplicate by ev id: an ev id contains the document hash, so the same real transaction
printed in two statements has two different ev ids. Rows are matched on their content instead:
``(txn_date, direction, amount, balance_after, narration text, instrument_ref)``, only between
statements of the SAME account and only on dates the earlier statement covers. Matching is by
multiset: if a day has the row twice in statement A and once in B, it is kept twice (max, never
the sum), so two genuinely identical payments on one day are never merged. The rule holds for any
number of statements: a match in one statement does not use up the kept row for the next one.
Statements are processed in ``(doc_ev_id, statement_id)`` order; the earlier one's copy is kept.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType

from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.finance.rows import (
    BankStatement,
    Transaction,
    canonical_order,
    narration_text,
)

ContentKey = tuple[date, str, int, int | None, str, str | None]


def content_key(txn: Transaction) -> ContentKey:
    return (
        txn.txn_date,
        txn.direction,
        txn.amount_paise,
        txn.balance_after_paise,
        narration_text(txn),
        txn.instrument_ref,
    )


@dataclass(frozen=True, slots=True)
class DedupeResult:
    kept: tuple[Transaction, ...]
    dropped: Mapping[str, str]
    """dropped ev id -> ev id of the kept copy it duplicates (listed, never silently lost)."""


def index_statements(statements: Iterable[BankStatement]) -> dict[str, BankStatement]:
    """Statements by id; a repeated statement id is a programmer error."""
    metas: dict[str, BankStatement] = {}
    for meta in statements:
        if meta.statement_id in metas:
            raise FinanceInputError("duplicate statement_id")
        metas[meta.statement_id] = meta
    return metas


def dedupe_overlapping(
    statements: Iterable[BankStatement], txns: Iterable[Transaction]
) -> DedupeResult:
    """Remove rows that repeat, in a later statement of the same account, a row already kept."""
    metas = index_statements(statements)
    by_statement: dict[str, list[Transaction]] = {sid: [] for sid in metas}
    for txn in canonical_order(txns):
        if txn.statement_id not in by_statement:
            raise FinanceInputError("transaction refers to an unknown statement_id")
        by_statement[txn.statement_id].append(txn)

    accounts: dict[str, list[BankStatement]] = {}
    for meta in metas.values():
        accounts.setdefault(meta.account_no_hash, []).append(meta)

    kept: list[Transaction] = []
    dropped: dict[str, str] = {}
    for account in sorted(accounts):
        processed: list[BankStatement] = []
        kept_ids: dict[ContentKey, list[str]] = {}
        for meta in sorted(accounts[account], key=lambda m: (m.doc_ev_id, m.statement_id)):
            kept_here: list[Transaction] = []
            # A fresh copy: a match here must not use up the kept row for the next statement.
            pool = {key: list(ev_ids) for key, ev_ids in kept_ids.items()}
            for txn in by_statement[meta.statement_id]:
                key = content_key(txn)
                covered = any(p.period_start <= txn.txn_date <= p.period_end for p in processed)
                if covered and pool.get(key):
                    dropped[txn.ev_id] = pool[key].pop(0)
                else:
                    kept_here.append(txn)
            for txn in kept_here:
                kept_ids.setdefault(content_key(txn), []).append(txn.ev_id)
            kept.extend(kept_here)
            processed.append(meta)
    return DedupeResult(canonical_order(kept), MappingProxyType(dict(sorted(dropped.items()))))
