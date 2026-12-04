"""FormulaPort's typed request/result shapes. CCR-003 item 9 (decisions A9).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Replaces the v0.1 `FormulaPort.compute(formula_id, inputs: Mapping[str, int | str]) -> Metric`
(DECISIONS_LOG 2026-12-01, superseded here): a typed discriminated union, so a wrong key or a
rupee value in a paise field is caught by mypy/pydantic, not at run time. These are pure numeric
helpers with no evidence requirement — the caller cites the evidence of its own inputs in its
own records; evidence-bound `Metric`s are created only by the owning agent through its writer.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.money import DecimalAsString


class EmiAmortReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["EMI_AMORT"] = "EMI_AMORT"
    principal_paise: int = Field(gt=0, strict=True)
    rate_bps: int = Field(ge=0, strict=True)
    tenure_months: int = Field(ge=1, strict=True)


class MaxPrincipalReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["MAX_PRINCIPAL_FOR_EMI"] = "MAX_PRINCIPAL_FOR_EMI"
    emi_capacity_paise: int = Field(gt=0, strict=True)
    rate_bps: int = Field(ge=0, strict=True)
    tenure_months: int = Field(ge=1, strict=True)


class DscrReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["DSCR"] = "DSCR"
    profit_after_tax_paise: int = Field(strict=True)
    depreciation_paise: int = Field(ge=0, strict=True)
    finance_cost_paise: int = Field(ge=0, strict=True)
    principal_repayment_paise: int = Field(ge=0, strict=True)


class DscrEmiCapacityReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["DSCR_EMI_CAPACITY"] = "DSCR_EMI_CAPACITY"
    cfads_annual_paise: int = Field(strict=True)
    existing_debt_service_annual_paise: int = Field(ge=0, strict=True)
    min_dscr: DecimalAsString


class SafeDivReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["SAFE_DIV"] = "SAFE_DIV"
    numerator: int | DecimalAsString
    denominator: int | DecimalAsString
    places: int = Field(ge=0)


class BpsToRatioReq(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: Literal["BPS_TO_RATIO"] = "BPS_TO_RATIO"
    bps: int


FormulaRequest = Annotated[
    EmiAmortReq | MaxPrincipalReq | DscrReq | DscrEmiCapacityReq | SafeDivReq | BpsToRatioReq,
    Field(discriminator="formula_id"),
]
"""The typed union every `FormulaPort.calc` request is. `DSCR_EMI_CAPACITY` is added beyond the
original three (`EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI`, `DSCR`): Structuring's
`amount = min(requested, policy cap, DSCR capacity)` needs the capacity formula in this one
module, not re-derived in Structuring; `min_dscr` is always an argument, never hard-coded."""

FormulaResultUnit = Literal["PAISE", "RATIO", "BPS"]
FormulaResultStatus = Literal["OK", "INCONCLUSIVE"]


class FormulaResult(BaseModel):
    """One `FormulaPort.calc` result. `INCONCLUSIVE` always has `value_text=None` and a
    `reason` — never 0, never infinity."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    formula_id: str = Field(min_length=1)
    formula_version: int = Field(ge=1)
    status: FormulaResultStatus
    value_text: str | None = None
    unit: FormulaResultUnit
    reason: str | None = None

    @model_validator(mode="after")
    def _value_text_and_reason_match_status(self) -> Self:
        if self.status == "INCONCLUSIVE":
            if self.value_text is not None:
                raise ValueError("an INCONCLUSIVE result must have value_text=None")
            if self.reason is None:
                raise ValueError("an INCONCLUSIVE result requires a reason")
        else:
            if self.value_text is None:
                raise ValueError("value_text is None only when status is INCONCLUSIVE")
            if self.reason is not None:
                raise ValueError("reason is set only when status is INCONCLUSIVE")
        return self
