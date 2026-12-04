"""Transaction: one bank-statement row, per CCR-003 item 3.1.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape (DECISIONS_LOG 2026-12-01 entry 2, superseded by
entry 27): no `txn_id`/`TxnId` — a transaction is identified by its kind-T `ev_id` plus `seq`
(decisions A3.1 edit a). `case_id`/`doc_id` are not carried on the row; they live on
`BankStatement`/`Evidence` (edit c). Cross-row validators (`seq` strictly increasing, `ev_id`
unique, one `account_no_hash` per statement) live on `BankStatement`, not here (edit d).
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import ChannelKind
from saakshya.contracts.ids import EvidenceId

_MAX_PAISE = 10**15
_SHA256_HEX = r"^[0-9a-f]{64}$"

TxnDirection = Literal["CR", "DR"]


class Transaction(BaseModel):
    """One bank-statement transaction row. Producer: ingestion (bank-statement parser).
    Consumer: kernel/finance, Cash-Flow agent, Fraud agent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    ev_id: EvidenceId
    statement_id: str = Field(min_length=1)
    account_holder_key: str = Field(min_length=1)
    account_no_hash: str = Field(pattern=_SHA256_HEX)
    seq: int = Field(ge=0)
    txn_date: date
    value_date: date | None = None
    direction: TxnDirection
    amount_paise: int = Field(gt=0, le=_MAX_PAISE, strict=True)
    balance_after_paise: int | None = Field(default=None, strict=True)
    narration: str = Field(max_length=512, json_schema_extra={"x-untrusted": True})
    narration_norm: str = ""
    counterparty_raw: str | None = Field(
        default=None, max_length=256, json_schema_extra={"x-untrusted": True}
    )
    party_key: str | None = None
    instrument_ref: str | None = Field(default=None, max_length=64)
    channel: ChannelKind | None = None
    reversal_of: EvidenceId | None = None

    @model_validator(mode="after")
    def _balance_after_paise_in_range(self) -> Self:
        if self.balance_after_paise is not None and abs(self.balance_after_paise) > _MAX_PAISE:
            raise ValueError(f"balance_after_paise magnitude exceeds {_MAX_PAISE}")
        return self
