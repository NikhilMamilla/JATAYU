"""Metric: one calculated or inconclusive figure, with its formula lineage.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Supersedes the master-prompt-verbatim v0.1 shape per CCR-003 item 5 and CCR-004 item 2
(decisions A5, B2, v0.2): `period` is now the `Period` type (CCR-003 item 7), not a plain `str`
label; `unit` drops `PERCENT_BP`/`DAYS` and adds `BPS`/`MONTHS`/`BOOL`; `value` may be `None` only
when `status == INCONCLUSIVE`, alongside a required `inconclusive_reason`; `related_finding_ids`
is new.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import validate_code
from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus
from saakshya.contracts.ids import EvidenceId, FindingId, MetricId
from saakshya.contracts.money import DecimalAsString
from saakshya.contracts.period import Period

MetricUnit = Literal["PAISE", "BPS", "RATIO", "COUNT", "MONTHS", "BOOL"]
MetricInconclusiveReason = Literal[
    "ZERO_DENOMINATOR",
    "MISSING_INPUT",
    "NO_FINANCIALS",
    "INSUFFICIENT_PERIOD",
    "NEGATIVE_INPUT",
    "OVERFLOW",
    "NON_FINITE",
    "OUT_OF_RANGE",
]
MetricValue = int | DecimalAsString | None


class Metric(BaseModel):
    """One calculated figure. Producer: the agent named in `agent` (its kernel). Consumer:
    downstream agents and the CAM. `CALCULATED` requires `formula_id` and non-empty
    `input_ev_ids` unless `status == INCONCLUSIVE`. `value` is `None` if and only if
    `status == INCONCLUSIVE`, which then requires `inconclusive_reason`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    metric_id: MetricId
    code: str = Field(min_length=1)
    value: MetricValue
    unit: MetricUnit
    formula_id: str | None = None
    formula_version: int | None = None
    input_ev_ids: tuple[EvidenceId, ...] = ()
    period: Period
    status: MetricStatus
    inconclusive_reason: MetricInconclusiveReason | None = None
    related_finding_ids: tuple[FindingId, ...] = ()
    basis: FactBasis = FactBasis.CALCULATED
    agent: AgentName
    run_no: int = Field(ge=1)

    @model_validator(mode="before")
    @classmethod
    def _reject_bool_value_before_int_coercion(cls, data: object) -> object:
        if (
            isinstance(data, dict)
            and data.get("unit") == "BOOL"
            and isinstance(data.get("value"), bool)
        ):
            raise ValueError("a BOOL metric's value must be the int 0 or 1, not a bool")
        return data

    @model_validator(mode="after")
    def _code_is_registered(self) -> Self:
        if not validate_code("metric", self.code):
            raise ValueError(f"unknown metric code: {self.code!r}")
        return self

    @model_validator(mode="after")
    def _value_and_inconclusive_reason_match_status(self) -> Self:
        if self.status == MetricStatus.INCONCLUSIVE:
            if self.value is not None:
                raise ValueError("an INCONCLUSIVE metric must have value=None")
            if self.inconclusive_reason is None:
                raise ValueError("an INCONCLUSIVE metric requires inconclusive_reason")
        else:
            if self.value is None:
                raise ValueError("value is None only when status is INCONCLUSIVE")
            if self.inconclusive_reason is not None:
                raise ValueError("inconclusive_reason is set only when status is INCONCLUSIVE")
        return self

    @model_validator(mode="after")
    def _calculated_requires_formula_and_evidence(self) -> Self:
        must_have_formula = (
            self.basis == FactBasis.CALCULATED and self.status != MetricStatus.INCONCLUSIVE
        )
        if must_have_formula and (not self.formula_id or not self.input_ev_ids):
            raise ValueError(
                "a CALCULATED metric requires formula_id and non-empty input_ev_ids "
                "unless status is INCONCLUSIVE"
            )
        return self

    @model_validator(mode="after")
    def _bool_unit_value_is_0_or_1(self) -> Self:
        if self.unit != "BOOL" or self.value is None:
            return self
        if type(self.value) is not int or self.value not in (0, 1):
            raise ValueError("a BOOL metric's value must be the int 0 or 1, not a bool")
        return self

    @model_validator(mode="after")
    def _ratio_unit_has_at_most_4_decimal_places(self) -> Self:
        if self.unit == "RATIO" and isinstance(self.value, Decimal):
            exponent = self.value.as_tuple().exponent
            if isinstance(exponent, int) and exponent < -4:
                raise ValueError("a RATIO metric's value must have at most 4 decimal places")
        return self
