"""Metric: one calculated or inconclusive figure, with its formula lineage.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Master spec verbatim (NIKHIL_WEEK01_MASTER.md 7.2 #8). `period` is a plain `str` label (e.g.
`"2026-11"`, `"FY2026-27"`), not CCR-003 item 7's richer `Period` type — that is a pending CCR,
not pre-applied (DECISIONS_LOG 2026-12-01). `unit` is the master's exact 5-value list, not
CCR-003 item 5's wider set (`BPS`, `MONTHS`, ...).
"""

from __future__ import annotations

from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.codes import validate_code
from saakshya.contracts.enums import AgentName, FactBasis, MetricStatus
from saakshya.contracts.ids import EvidenceId, MetricId
from saakshya.contracts.money import DecimalAsString

MetricUnit = Literal["PAISE", "RATIO", "COUNT", "PERCENT_BP", "DAYS"]


class Metric(BaseModel):
    """One calculated figure. Producer: the agent named in `agent` (its kernel). Consumer:
    downstream agents and the CAM. `CALCULATED` requires `formula_id` and non-empty
    `input_ev_ids` unless `status == INCONCLUSIVE`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    metric_id: MetricId
    code: str = Field(min_length=1)
    value: DecimalAsString
    unit: MetricUnit
    formula_id: str | None = None
    formula_version: int | None = None
    input_ev_ids: tuple[EvidenceId, ...] = ()
    period: str = Field(min_length=1)
    status: MetricStatus
    basis: FactBasis = FactBasis.CALCULATED
    agent: AgentName
    run_no: int = Field(ge=1)

    @model_validator(mode="after")
    def _code_is_registered(self) -> Self:
        if not validate_code("metric", self.code):
            raise ValueError(f"unknown metric code: {self.code!r}")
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
