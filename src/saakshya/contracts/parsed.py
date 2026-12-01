"""Parsed-document models: the typed shape of each document type after ingestion parses it.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

PROVISIONAL until CCR-001 and Hansika's parsers are reviewed (DECISIONS_LOG 2026-12-01). CCR-001
(Hansika's) has not been submitted as of drafting; per Nikhil's explicit instruction this module
is implemented from NIKHIL_WEEK01_MASTER.md 7.2 #7 as given, not blocked on it. Every field below
may change in W1-05 once CCR-001 arrives. Where the master gives no field list at all
(`ItrReturn`, `KycPack`, `UdyamRecord`, `BureauReport`), the model carries only identity and
evidence fields — nothing beyond the master spec is invented, including from CCR-003/004, which
are explicitly not pre-applied (Nikhil's instruction).
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from saakshya.contracts.ids import CaseId, DocId, EvidenceId
from saakshya.contracts.money import Paise
from saakshya.contracts.transactions import Transaction


class BankStatement(BaseModel):
    """PROVISIONAL. master.md 7.2 #7: account, period, opening/closing balance, transactions,
    balance_check_ok. Producer: ingestion (bank-statement parser). Consumer: kernel/finance."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    account_identifier: str
    period_start: date
    period_end: date
    opening_balance_paise: Paise
    closing_balance_paise: Paise
    transactions: tuple[Transaction, ...] = ()
    balance_check_ok: bool


class GstReturn(BaseModel):
    """PROVISIONAL. master.md 7.2 #7: type 1 or 3B, period, taxable value paise, tax paise,
    gstin. Producer: ingestion (GST parser). Consumer: Fraud agent (GST_TURNOVER, mismatch
    findings)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    return_type: Literal["GSTR1", "GSTR3B"]
    period_start: date
    period_end: date
    taxable_value_paise: Paise
    tax_paise: Paise
    gstin: str = Field(min_length=1)


class ItrReturn(BaseModel):
    """PROVISIONAL. The master names this model but gives no field list beyond that; no fields
    beyond identity/evidence are invented here. Producer: ingestion (ITR parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    ev_ids: tuple[EvidenceId, ...] = ()


class FinancialStatements(BaseModel):
    """PROVISIONAL. master.md 7.2 #7: revenue, EBITDA, debt, etc., all paise — "etc." signals
    more fields are expected once CCR-001 lands; only the three named figures are implemented
    now. Producer: ingestion (financial-statements parser). Consumer: Cash-Flow (DSCR)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    revenue_paise: Paise
    ebitda_paise: Paise
    debt_paise: Paise


class KycPack(BaseModel):
    """PROVISIONAL. The master names this model but gives no field list beyond that; no fields
    beyond identity/evidence are invented here. Producer: ingestion (KYC parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    ev_ids: tuple[EvidenceId, ...] = ()


class UdyamRecord(BaseModel):
    """PROVISIONAL. The master names this model but gives no field list beyond that; no fields
    beyond identity/evidence are invented here. Producer: ingestion (Udyam parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    ev_ids: tuple[EvidenceId, ...] = ()


class BureauReport(BaseModel):
    """PROVISIONAL. The master names this model but gives no field list beyond that; no fields
    beyond identity/evidence are invented here. Producer: ingestion (bureau-report parser)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    ev_ids: tuple[EvidenceId, ...] = ()


class LoanApplication(BaseModel):
    """PROVISIONAL. master.md 7.2 #7: requested amount paise, tenure months, purpose, applicant
    identifiers. Producer: ingestion (loan-application parser). Consumer: Structuring agent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    doc_id: DocId
    requested_amount_paise: Paise
    tenure_months: int = Field(ge=1)
    purpose: str = Field(min_length=1)
    applicant_identifiers: tuple[str, ...] = ()
