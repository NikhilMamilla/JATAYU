"""A stop-gap `StatementContextProvider`: who holds the account, from a table keyed by the printed account.

The PDF of a bank statement does not say whose account it is, or whether the holder is the applicant, a
related entity or a guarantor. The real source is the officer's upload slot (R-HK-06 a, a later row). Until
then this table supplies `StatementContext` (holder key, account hash, role, account type), built from
contract `BankStatement`s, for example the statements of a synthetic scenario bundle.

How a statement is matched: by the account number the statement prints, which is always masked
(`XXXXXXXX1234`). It fails closed (`None`, so the service fails that document with `E-ING-010`) when the
printed account is missing, unknown, or known with two different contexts. Nothing is guessed from the
document's name, size, period or page count.

STUB: this is a lookup table, not a source of truth. It does not hash an account number (`account_no_hash`
is copied from the statement it was built from; the HMAC scheme, the J2 gate, does not exist yet), it keeps
no document text, and it logs nothing.

Owner: Hansika. Layer: L2 (ingestion). Allowed imports: contracts and ports only.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from saakshya.contracts.documents import Document
from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.service import StatementContext

_AMBIGUOUS = object()


class StatementContextTable:
    """Immutable after construction. Build it with `from_statements`."""

    def __init__(self, entries: dict[str, StatementContext | object]) -> None:
        self._entries = dict(entries)

    @classmethod
    def from_statements(
        cls, statements: Iterable[BankStatement], *, masked_of: Callable[[BankStatement], str]
    ) -> StatementContextTable:
        """`masked_of` says what account number each statement prints; the caller knows its renderer or its
        slot, ingestion does not. Two statements for the same printed account with the same context are one
        entry; with different contexts the entry is ambiguous and answers `None`."""
        entries: dict[str, StatementContext | object] = {}
        for statement in statements:
            printed = masked_of(statement)
            context = StatementContext(
                account_holder_key=statement.account_holder_key,
                account_no_hash=statement.account_no_hash,
                holder_role=statement.holder_role,
                account_type=statement.account_type,
            )
            known = entries.get(printed)
            entries[printed] = context if known is None or known == context else _AMBIGUOUS
        return cls(entries)

    def context_for(
        self, document: Document, account_masked: str | None
    ) -> StatementContext | None:
        del document  # the match is by the printed account, never by the document
        if not account_masked:
            return None
        found = self._entries.get(account_masked)
        return found if isinstance(found, StatementContext) else None
