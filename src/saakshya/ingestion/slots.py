"""The officer-stated slot of a bank statement, and the INTERIM account hash (R-HK-13, decided Tue 15 Dec 2026).

A bank statement PDF does not say whose account it is, what role the holder has or what kind of account it is.
The officer states it at upload (`BankSlot`): the holder's role and the account type (the contract's values), the
holder (a short ASCII label) and the bank's IFSC. The document never chooses its own holder or role, which is the
property the fixtures-only `StatementContextTable` lacks.

INTERIM account hash. `StatementContext` needs a lowercase SHA-256 `account_no_hash` and the HMAC scheme (the J2
gate) does not exist yet, so `interim_account_hash` is the SHA-256 of the case id, the bank identifier, the holder
key and the masked account number the statement prints. Four conditions, from the decision:
1. It is named INTERIM everywhere: `INTERIM_ACCOUNT_HASH`, this docstring, `STATUS.md` and the test that pins it.
2. It is never a secret and never an identity. A masked account has few digits, so anyone can recompute the value;
   nothing may rely on it staying hidden, and nothing may use it to decide that two people are the same person.
3. It is replaced when the HMAC scheme exists. `INTERIM_ACCOUNT_HASH` is the one switch: the day the scheme lands,
   this function and that constant are removed together.
4. What the hash can and cannot tell apart. The case, the bank, the holder key and the last four digits are in the
   input, so accounts that differ in any of them get different hashes. Two accounts that share the case, the bank,
   the holder key, the account type and the last four digits are ONE account to this hash: a masked number cannot
   tell them apart and this scheme does not try. `IngestionService` refuses a second document in a case that gives
   the same hash with a different holder key or account type (`E-ING-012`); with the same holder key and type the
   second document is taken as another statement of the same account.

No logging, no document text, ASCII only (`[0-9]`, never the digit shorthand). Owner: Hansika. Layer: L2.
Allowed imports: contracts and ports only.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, get_args

from saakshya.contracts.documents import Document
from saakshya.contracts.parsed import AccountType, HolderRole
from saakshya.ingestion.normalize.counterparty import identity_key
from saakshya.ingestion.service import StatementContext

INTERIM_ACCOUNT_HASH: Final = True
"""True while `interim_account_hash` is the placeholder for the HMAC scheme (J2). A test fails the build when the
scheme lands and this is still True."""

_VERSION = b"INTERIM-1"
_IFSC = re.compile(r"[A-Z]{4}0[A-Z0-9]{6}")
_HOLDER = re.compile(r"[ -~]{1,100}")
_SEPARATOR = b"\x00"  # cannot occur in any field: every field is printable ASCII


def holder_key_of(label: str) -> str:
    """The holder key of a typed label: ASCII printable, upper case, white space collapsed. `ValueError` if it is
    not 1 to 100 printable ASCII characters (no tab, no newline, no zero-width or look-alike character)."""
    if not _HOLDER.fullmatch(label):
        raise ValueError("holder must be 1 to 100 printable ASCII characters")
    key = " ".join(label.upper().split())
    if not key:
        raise ValueError("holder must not be empty")
    return key


@dataclass(frozen=True, slots=True)
class BankSlot:
    """What the officer states about one bank statement. Build it with `parse`."""

    role: HolderRole
    account_type: AccountType
    holder_key: str
    bank_ifsc: str

    @staticmethod
    def parse(*, role: str, account_type: str, holder: str, bank_ifsc: str) -> BankSlot:
        if role not in get_args(HolderRole):
            raise ValueError("role is not one of the contract's holder roles")
        if account_type not in get_args(AccountType):
            raise ValueError("account type is not one of the contract's account types")
        if not _IFSC.fullmatch(bank_ifsc):
            raise ValueError("bank_ifsc must be four letters, a zero and six letters or digits")
        return BankSlot(
            role=role,  # type: ignore[arg-type]
            account_type=account_type,  # type: ignore[arg-type]
            holder_key=holder_key_of(holder),
            bank_ifsc=bank_ifsc,
        )


def interim_account_hash(case_id: str, bank_ifsc: str, holder_key: str, account_masked: str) -> str:
    """INTERIM (see the module docstring): never a secret, never an identity, replaced when the HMAC scheme exists."""
    parts = (
        _VERSION,
        case_id.encode(),
        bank_ifsc.encode(),
        holder_key.encode(),
        account_masked.encode(),
    )
    return hashlib.sha256(_SEPARATOR.join(parts)).hexdigest()


class SlotStatementContexts:
    """A `StatementContextProvider` over the officer's slots: `lookup(doc_id)` returns the slot or None.

    None back (no slot, or the statement printed no account) fails the document closed with `E-ING-010`."""

    def __init__(self, lookup: Callable[[str], BankSlot | None]) -> None:
        self._lookup = lookup

    def context_for(
        self, document: Document, account_masked: str | None = None
    ) -> StatementContext | None:
        slot = self._lookup(document.doc_id)
        if slot is None or not account_masked:
            return None
        return StatementContext(
            account_holder_key=identity_key(slot.holder_key)
            or slot.holder_key,  # as in a narration
            account_no_hash=interim_account_hash(
                document.case_id, slot.bank_ifsc, slot.holder_key, account_masked
            ),
            holder_role=slot.role,
            account_type=slot.account_type,
        )
