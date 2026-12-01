"""Transaction: one bank-statement row, exactly as specified by NIKHIL_WEEK01_MASTER.md 7.2 #6.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

This is the master prompt's spec verbatim, NOT the richer shape proposed in CCR-003 item 3.1 /
`kernel/finance/_temp_types.BankTxn` (per Nikhil's explicit instruction: implement the master
spec; do not pre-apply CCR-003 before his decision). See DECISIONS_LOG 2026-12-01 for the full
field-by-field comparison between this model and CCR-003's proposal.
"""

from __future__ import annotations

from datetime import date
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.ids import CaseId, DocId, EvidenceId, TxnId
from saakshya.contracts.money import Paise


class Transaction(BaseModel):
    """One bank-statement transaction row. Producer: ingestion (bank-statement parser).
    Consumer: kernel/finance, Cash-Flow agent, Fraud agent. Exactly one of `debit_paise`/
    `credit_paise` is non-zero."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    txn_id: TxnId
    ev_id: EvidenceId
    case_id: CaseId
    doc_id: DocId
    date: date
    narration: str
    debit_paise: Paise
    credit_paise: Paise
    balance_paise: Paise
    party_key: str
    channel: ChannelKind
    reversal_of: EvidenceId | None = None

    @model_validator(mode="after")
    def _exactly_one_of_debit_credit(self) -> Self:
        if (self.debit_paise > 0) == (self.credit_paise > 0):
            raise ValueError("exactly one of debit_paise/credit_paise must be non-zero")
        return self
