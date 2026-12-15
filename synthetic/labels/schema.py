"""Ground-truth label schema for synthetic scenarios. Labels are written by the generator from
the defect it planted, never by running a detector against the generated case (so the
detector's own accuracy is never graded against its own answer key).

Owner: Nikhil. No `float` anywhere; money is paise, ratios are Decimal-as-string.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

ExpectedOutcome = Literal["ELIGIBLE", "BLOCKED", "NEEDS_REVIEW", "MULTIHOP_NOT_ASSESSABLE"]


class CycleEdge(BaseModel):
    """One leg of a planted circular-trading cycle: the debit on the paying statement and the
    matching credit on the receiving statement."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    debit_ev_id: str
    credit_ev_id: str
    amount_paise: int


class PlantedDefect(BaseModel):
    """One defect the generator injected, with the evidence that proves it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    kind: str
    ev_ids: tuple[str, ...] = ()
    cycle_edges: tuple[CycleEdge, ...] = ()
    description: str


class ExpectedFinding(BaseModel):
    """A finding code a correct detector must raise against this case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    min_severity: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"]
    ev_ids: tuple[str, ...] = ()


class ExpectedMetricRange(BaseModel):
    """A tolerance band a correctly computed metric must fall inside. Only set when the
    authoritative formula/policy already exists (finance_design.md); never a guess."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    code: str
    min_paise: int | None = None
    max_paise: int | None = None
    min_ratio: str | None = None
    max_ratio: str | None = None


class CreditBuyer(BaseModel):
    """Ground truth for one sales credit of the applicant: who the true buyer is and how the printed
    name was varied. Additive (generator 0.7.0); a detector never produces it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ev_id: str
    buyer_id: str
    buyer_name: str
    variant_kind: str


class ScenarioLabel(BaseModel):
    """One scenario+seed's ground truth. Produced by the generator alongside the case it
    describes; never by running any agent or detector."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    scenario_id: str
    seed: int
    generator_version: str
    case_id: str
    synthetic: Literal[True] = True
    planted_defects: tuple[PlantedDefect, ...] = ()
    expected_findings: tuple[ExpectedFinding, ...] = ()
    expected_absent_codes: tuple[str, ...] = ()
    expected_metric_ranges: tuple[ExpectedMetricRange, ...] = ()
    expected_outcome: ExpectedOutcome
    credit_buyers: tuple[CreditBuyer, ...] = ()
    notes: str = ""
