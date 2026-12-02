"""Parsed-document models: the typed shape of each document type after ingestion parses it.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

`BankStatement`, `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`/`RelatedPerson` follow
CCR-003 items 3.2-3.6 exactly (decisions A3.2-A3.6, v0.2): none of those five carry `case_id`/
`doc_id` — a statement or return is linked to its case/document through `Evidence`/the store, not
through a field on the parsed model itself. `BureauReport`, `UdyamRecord`, `LoanApplication` keep
their v0.1 `case_id`/`doc_id` (CCR-003 does not touch them) and gain the PROVISIONAL bureau/KYC/
Udyam/application fields from CCR-004 decisions B8; nothing beyond the named fields is invented.
"""

from __future__ import annotations

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.ids import CaseId, DocId, EvidenceId
from saakshya.contracts.money import Paise
from saakshya.contracts.period import Period
from saakshya.contracts.transactions import Transaction

_MAX_PAISE = 10**15
_SHA256_HEX = r"^[0-9a-f]{64}$"

HolderRole = Literal["APPLICANT", "PROMOTER", "RELATED_ENTITY", "OTHER"]
AccountType = Literal["CURRENT", "SAVINGS", "CC", "OD", "OTHER"]
_NEGATIVE_BALANCE_ALLOWED_TYPES = {"CC", "OD"}


class BankStatement(BaseModel):
    """CCR-003 item 3.2. Producer: ingestion (bank-statement parser). Consumer: kernel/finance,
    Fraud agent (multi-statement graph, CCR-003 item 1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    statement_id: str = Field(min_length=1)
    doc_ev_id: EvidenceId
    account_holder_key: str = Field(min_length=1)
    account_no_hash: str = Field(pattern=_SHA256_HEX)
    holder_role: HolderRole
    account_type: AccountType
    period_start: date
    period_end: date
    opening_balance_paise: int | None = None
    closing_balance_paise: int | None = None
    transactions: tuple[Transaction, ...] = ()

    @model_validator(mode="after")
    def _period_start_before_end(self) -> Self:
        if self.period_start > self.period_end:
            raise ValueError("period_start must not be after period_end")
        return self

    @model_validator(mode="after")
    def _balances_in_range_and_sign(self) -> Self:
        negative_allowed = self.account_type in _NEGATIVE_BALANCE_ALLOWED_TYPES
        for name in ("opening_balance_paise", "closing_balance_paise"):
            value = getattr(self, name)
            if value is None:
                continue
            if abs(value) > _MAX_PAISE:
                raise ValueError(f"{name} magnitude exceeds {_MAX_PAISE}")
            if value < 0 and not negative_allowed:
                raise ValueError(f"{name} is negative but account_type is not CC/OD")
        return self

    @model_validator(mode="after")
    def _transactions_consistent(self) -> Self:
        negative_allowed = self.account_type in _NEGATIVE_BALANCE_ALLOWED_TYPES
        seen_ev_ids: set[str] = set()
        prev_seq: int | None = None
        for txn in self.transactions:
            if txn.account_no_hash != self.account_no_hash:
                raise ValueError("every transaction's account_no_hash must match the statement's")
            if prev_seq is not None and txn.seq <= prev_seq:
                raise ValueError("transaction seq must strictly increase within a statement")
            prev_seq = txn.seq
            if txn.ev_id in seen_ev_ids:
                raise ValueError(f"duplicate transaction ev_id in statement: {txn.ev_id!r}")
            seen_ev_ids.add(txn.ev_id)
            if (
                txn.balance_after_paise is not None
                and txn.balance_after_paise < 0
                and not negative_allowed
            ):
                raise ValueError(
                    "a transaction's balance_after_paise is negative but account_type is not CC/OD"
                )
        return self


class GstReturn(BaseModel):
    """CCR-003 item 3.3. Producer: ingestion (GST parser). Consumer: Fraud agent
    (`GST_TURNOVER`, mismatch findings)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    form: Literal["GSTR1", "GSTR3B"]
    gstin_hash: str = Field(pattern=_SHA256_HEX)
    period: Period
    filing_frequency: Literal["MONTHLY", "QUARTERLY"]
    filing_status: Literal["FILED", "NOT_FILED", "UNKNOWN"]
    taxable_outward_paise: Paise
    zero_rated_paise: Paise | None = None
    nil_exempt_paise: Paise | None = None
    non_gst_paise: Paise | None = None
    igst_paise: Paise | None = None
    cgst_paise: Paise | None = None
    sgst_paise: Paise | None = None
    cess_paise: Paise | None = None
    filed_on: date | None = None
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class ItrReturn(BaseModel):
    """CCR-003 item 3.4. Producer: ingestion (ITR parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    assessment_year: str = Field(min_length=1)
    period: Period
    gross_receipts_paise: Paise
    net_profit_paise: int
    presumptive_scheme: Literal["44AD", "44ADA", "NONE", "UNKNOWN"]
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class FinancialStatements(BaseModel):
    """CCR-003 item 3.5: the exact lines `DSCR` needs. Producer: ingestion (financial-statements
    parser). Consumer: Cash-Flow (DSCR)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    period: Period
    months_in_period: int = Field(ge=1, le=12)
    audited: bool
    revenue_from_operations_paise: Paise
    profit_after_tax_paise: int
    depreciation_paise: Paise
    finance_cost_paise: Paise
    current_maturities_ltd_paise: Paise | None = None
    total_borrowings_paise: Paise | None = None
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class RelatedPerson(BaseModel):
    """CCR-003 item 3.6: one related party named in a `KycPack`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    party_key: str = Field(min_length=1)
    role: Literal["DIRECTOR", "PROMOTER", "PARTNER", "PROPRIETOR", "GROUP_ENTITY", "GUARANTOR"]
    ev_id: EvidenceId


class KycPack(BaseModel):
    """CCR-003 item 3.6 (`related_persons`) plus the PROVISIONAL identity fields from CCR-004
    decisions B8 (name, PAN, date of birth/incorporation). Producer: ingestion (KYC parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    name: str | None = None
    pan: str | None = None
    date_of_birth_or_incorporation: date | None = None
    related_persons: tuple[RelatedPerson, ...] = ()
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class UdyamRecord(BaseModel):
    """master.md 7.2 #7 (`case_id`/`doc_id`) plus the PROVISIONAL fields from CCR-004 decisions
    B8. Producer: ingestion (Udyam parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    registration_number: str | None = None
    name: str | None = None
    pan: str | None = None
    enterprise_class: str | None = None
    date_of_incorporation: date | None = None
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class BureauReport(BaseModel):
    """master.md 7.2 #7 (`case_id`/`doc_id`) plus the PROVISIONAL fields from CCR-004 decisions
    B8. `bureau_score is None` represents "no history". Producer: ingestion (bureau-report
    parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    bureau_score: int | None = None
    report_date: date | None = None
    dpd_12m_count: int | None = Field(default=None, ge=0)
    dpd_24m_count: int | None = Field(default=None, ge=0)
    utilisation_bp: int | None = Field(default=None, ge=0, le=10000)
    enquiries_6m_count: int | None = Field(default=None, ge=0)
    account_count: int | None = Field(default=None, ge=0)
    name: str | None = None
    pan: str | None = None
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)


class LoanApplication(BaseModel):
    """master.md 7.2 #7 plus the PROVISIONAL fields from CCR-004 decisions B8. Producer:
    ingestion (loan-application parser). Consumer: Structuring agent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    requested_amount_paise: Paise
    tenure_months: int = Field(ge=1)
    purpose: str = Field(min_length=1)
    applicant_identifiers: tuple[str, ...] = ()
    applicant_name: str | None = None
    pan: str | None = None
    gstin: str | None = None
    date_of_commencement: date | None = None
    field_ev_ids: dict[str, EvidenceId] = Field(default_factory=dict)
