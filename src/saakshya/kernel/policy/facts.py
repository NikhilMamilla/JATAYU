"""The fact registry: every fact code a policy rule may read, with its value type.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 1).

A rule can only name a fact that is in this registry, and its operator and threshold must suit the
fact's type. There is deliberately no float type: money is integer paise, ratios are Decimal.
Some codes below match metric codes in `contracts.codes.METRIC_CODES`; the rest are REQUESTED in
CCR-002 and are marked in `description`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final


class FactType(StrEnum):
    PAISE = "PAISE"  # int, integer paise
    RATIO = "RATIO"  # Decimal
    COUNT = "COUNT"  # int >= 0
    BP = "BP"  # int, basis points
    BOOL = "BOOL"  # bool
    ENUM_STR = "ENUM_STR"  # str matching ENUM_PATTERN
    DAYS = "DAYS"  # int >= 0


INT_FACT_TYPES: Final = frozenset({FactType.PAISE, FactType.COUNT, FactType.BP, FactType.DAYS})
NUMERIC_FACT_TYPES: Final = INT_FACT_TYPES | {FactType.RATIO}
ENUM_PATTERN: Final = r"^[A-Z0-9_]{1,64}$"


@dataclass(frozen=True)
class FactSpec:
    code: str
    value_type: FactType
    unit: str
    description: str


def _spec(code: str, value_type: FactType, unit: str, description: str) -> tuple[str, FactSpec]:
    return code, FactSpec(code, value_type, unit, description)


FACT_REGISTRY: Final = MappingProxyType(
    dict(
        [
            _spec("PROPOSED_AMOUNT", FactType.PAISE, "paise", "Loan amount in the proposal"),
            _spec("PROPOSED_TENURE_MONTHS", FactType.COUNT, "months", "Tenure in the proposal"),
            _spec("DSCR", FactType.RATIO, "ratio", "Debt service coverage ratio (metric DSCR)"),
            _spec("BOUNCE_COUNT", FactType.COUNT, "count", "Cheque/ECS bounces, last 6 months"),
            _spec("KYC_MATCH", FactType.BOOL, "bool", "PAN/name identity consistent (metric)"),
            _spec("UDYAM_VALID", FactType.BOOL, "bool", "Udyam registration valid (metric)"),
            _spec("SECTOR_CODE", FactType.ENUM_STR, "code", "Business sector code (REQUESTED)"),
            _spec("BUSINESS_AGE_MONTHS", FactType.COUNT, "months", "Vintage (REQUESTED)"),
            _spec("BUREAU_SCORE", FactType.COUNT, "score", "Bureau score (REQUESTED)"),
            _spec("BUREAU_AGE_DAYS", FactType.DAYS, "days", "Age of bureau report (REQUESTED)"),
            _spec(
                "DSCR_PROFORMA", FactType.RATIO, "ratio", "DSCR incl. proposed loan (Structuring)"
            ),
            _spec("RISK_GRADE_AVAILABLE", FactType.BOOL, "bool", "Risk grade exists (REQUESTED)"),
            _spec(
                "GST_BANK_MISMATCH_MEDIUM_PLUS",
                FactType.BOOL,
                "bool",
                "A GST_BANK_MISMATCH finding of MEDIUM or higher exists",
            ),
            _spec("CASH_DEPOSIT_SHARE", FactType.RATIO, "ratio", "Cash share of deposits"),
            _spec(
                "FRAUD_CRITICAL_COUNT",
                FactType.COUNT,
                "count",
                "OPEN CRITICAL findings written by the Fraud agent (POL-FRD-001)",
            ),
            _spec("INFLOW_CONCENTRATION", FactType.RATIO, "ratio", "Top-counterparty inflow share"),
        ]
    )
)
