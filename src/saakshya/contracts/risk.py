"""RiskAssessment: the Credit-Risk agent's explainable, hash-pinned grade. CCR-004 item 1
(decisions B1, amended E2).

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

A dedicated type, not a `Metric`: a grade is ordinal-categorical (putting `"B"` in a Decimal
field breaks the type), and the grade needs data a `Metric` cannot carry — the per-factor
breakdown, the knock-out caps, the thin-file flag, and the scorecard hash pinned per case.
`RiskAssessment.agent` is fixed to `CREDIT_RISK` by a validator, so `AgentWriter
.write_risk_assessment`'s rejection of any other agent (amendment E2) is automatic at
construction, not a separate check. No grade `Metric` is ever also emitted (one source of
truth); `risk_grade_rank` lets Policy compare ranks instead of strings.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from saakshya.contracts.enums import AgentName, FactBasis
from saakshya.contracts.ids import CaseId, EvidenceId, FindingId

_FACTOR_OR_FACT_CODE_PATTERN = r"^[A-Z][A-Z0-9_]{1,39}$"
_SCORECARD_HASH_PATTERN = r"^[0-9a-f]{64}$"


class RiskGrade(StrEnum):
    """Ordered best to worst; `INCONCLUSIVE` is not a grade."""

    A = "A"
    B = "B"
    C = "C"
    D = "D"
    E = "E"
    INCONCLUSIVE = "INCONCLUSIVE"


_GRADE_RANK: dict[RiskGrade, int] = {
    RiskGrade.A: 1,
    RiskGrade.B: 2,
    RiskGrade.C: 3,
    RiskGrade.D: 4,
    RiskGrade.E: 5,
}


def risk_grade_rank(grade: RiskGrade) -> int:
    """`A` = 1 (best) .. `E` = 5 (worst). Raises `ValueError` for `INCONCLUSIVE`, which is not a
    grade and has no rank."""
    try:
        return _GRADE_RANK[grade]
    except KeyError as exc:
        raise ValueError(f"{grade!r} has no rank") from exc


class RiskFactorStatus(StrEnum):
    OK = "OK"
    MISSING = "MISSING"


class RiskFactorResult(BaseModel):
    """One scorecard factor's contribution. Producer: the Credit-Risk agent's scoring engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    factor_code: str = Field(pattern=_FACTOR_OR_FACT_CODE_PATTERN)
    fact_code: str = Field(pattern=_FACTOR_OR_FACT_CODE_PATTERN)
    observed_text: str | None = Field(default=None, max_length=64)
    band_label: str | None = Field(default=None, max_length=40)
    points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    status: RiskFactorStatus
    ev_ids: tuple[EvidenceId, ...] = ()

    @model_validator(mode="after")
    def _points_within_max(self) -> Self:
        if self.points > self.max_points:
            raise ValueError("points must not exceed max_points")
        return self

    @model_validator(mode="after")
    def _status_matches_missing_shape(self) -> Self:
        if self.status == RiskFactorStatus.MISSING:
            if (
                self.points != 0
                or self.ev_ids
                or self.observed_text is not None
                or self.band_label is not None
            ):
                raise ValueError(
                    "a MISSING factor must have points=0, ev_ids=(), observed_text=None, "
                    "band_label=None"
                )
        else:
            if not self.ev_ids or self.observed_text is None or self.band_label is None:
                raise ValueError(
                    "an OK factor requires non-empty ev_ids, observed_text and band_label"
                )
        return self


class RiskCap(BaseModel):
    """A knock-out that capped the grade. Producer: the Credit-Risk agent's scoring engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    cap_code: str = Field(min_length=1)
    capped_at: RiskGrade
    finding_ids: tuple[FindingId, ...] = ()

    @model_validator(mode="after")
    def _capped_at_is_a_grade(self) -> Self:
        if self.capped_at == RiskGrade.INCONCLUSIVE:
            raise ValueError("capped_at must be A..E, not INCONCLUSIVE")
        return self


class RiskAssessment(BaseModel):
    """The Credit-Risk agent's grade for one run. Producer: the Credit-Risk agent. Consumer:
    Policy, Structuring, the CAM claim builder, the API review packet."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    case_id: CaseId
    run_no: int = Field(ge=1)
    agent: AgentName = AgentName.CREDIT_RISK
    grade: RiskGrade
    score_points: int = Field(ge=0)
    max_points: int = Field(gt=0)
    scored_weight_pct: int = Field(ge=0, le=100, strict=True)
    thin_file: bool
    scorecard_id: str = Field(min_length=1)
    scorecard_version: str = Field(min_length=1)
    scorecard_hash: str = Field(pattern=_SCORECARD_HASH_PATTERN)
    factors: tuple[RiskFactorResult, ...] = Field(min_length=1)
    caps_applied: tuple[RiskCap, ...] = ()
    basis: FactBasis = FactBasis.CALCULATED

    @model_validator(mode="after")
    def _agent_is_credit_risk(self) -> Self:
        if self.agent != AgentName.CREDIT_RISK:
            raise ValueError("RiskAssessment.agent must be CREDIT_RISK")
        return self

    @model_validator(mode="after")
    def _basis_is_calculated(self) -> Self:
        if self.basis != FactBasis.CALCULATED:
            raise ValueError("RiskAssessment.basis must be CALCULATED")
        return self

    @model_validator(mode="after")
    def _factor_codes_are_unique(self) -> Self:
        codes = [f.factor_code for f in self.factors]
        if len(codes) != len(set(codes)):
            raise ValueError("factors must have unique factor_code values")
        return self

    @model_validator(mode="after")
    def _points_sum_to_totals(self) -> Self:
        if self.score_points != sum(f.points for f in self.factors):
            raise ValueError("score_points must equal the sum of factors' points")
        if self.max_points != sum(f.max_points for f in self.factors):
            raise ValueError("max_points must equal the sum of factors' max_points")
        return self

    @model_validator(mode="after")
    def _inconclusive_has_no_caps(self) -> Self:
        if self.grade == RiskGrade.INCONCLUSIVE and self.caps_applied:
            raise ValueError("an INCONCLUSIVE grade cannot carry caps_applied")
        return self

    @model_validator(mode="after")
    def _thin_file_caps_grade_below_a(self) -> Self:
        if self.thin_file and self.grade == RiskGrade.A:
            raise ValueError("thin_file is True but grade is A (best reachable is B)")
        return self

    @model_validator(mode="after")
    def _grade_not_better_than_worst_cap(self) -> Self:
        if not self.caps_applied or self.grade == RiskGrade.INCONCLUSIVE:
            return self
        worst_cap_rank = max(risk_grade_rank(cap.capped_at) for cap in self.caps_applied)
        if risk_grade_rank(self.grade) < worst_cap_rank:
            raise ValueError("grade must not be better than the worst capped_at")
        return self
