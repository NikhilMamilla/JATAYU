"""`ScoreResult` (this kernel's local result) -> `contracts.risk.RiskAssessment` (CCR-004 item 1).

Written against contracts 0.2.2 and checked against the frozen contracts 1.0.0 (tag `contracts-v1.0`).
The only `risk.py` change since then is `scored_weight_pct` becoming a strict int (0.2.3); the engine already
computes it with integer floor division, so no field mapping changed (tests T-SCR-90..99).
Owner: Rishith. Pure: no I/O, no clock, no float. Lives in the kernel because L1 `kernel` may import L0 `contracts`.
The mapping is 1:1; nothing is computed here:
- grade, points, max points, scored weight %, thin-file flag, scorecard id / version / hash are copied;
- each `FactorResult` becomes a `RiskFactorResult` (status OK/MISSING, observed text, band label, evidence ids);
- each `CapResult` becomes a `RiskCap`; the finding ids that triggered a knock-out are known only to the
  Credit-Risk agent, so the caller passes them in `cap_finding_ids` (cap code -> finding ids).
The contract's own validators are the final check (points sum, OK factors cite evidence, no caps on INCONCLUSIVE,
thin-file never A, grade not better than the worst cap); any violation raises pydantic's `ValidationError`.
`expected_scorecard_hash` pins the scorecard: when given and different, `ScorecardHashMismatch` is raised
(the worker must fail closed rather than grade a case with a scorecard it was not pinned to, D14).
"""

from __future__ import annotations

from collections.abc import Mapping

from saakshya.contracts.risk import (
    RiskAssessment,
    RiskCap,
    RiskFactorResult,
    RiskFactorStatus,
    RiskGrade,
)
from saakshya.kernel.scoring.engine import CapResult, FactorResult, ScoreResult


class ScorecardHashMismatch(ValueError):
    """The score was produced with a scorecard whose hash differs from the one pinned for the case."""


def _factor(result: FactorResult) -> RiskFactorResult:
    return RiskFactorResult(
        factor_code=result.factor_id,
        fact_code=result.fact,
        observed_text=result.observed_text,
        band_label=result.band_label,
        points=result.points,
        max_points=result.max_points,
        status=RiskFactorStatus(result.status),
        ev_ids=result.ev_ids,
    )


def _cap(cap: CapResult, cap_finding_ids: Mapping[str, tuple[str, ...]]) -> RiskCap:
    return RiskCap(
        cap_code=cap.cap_code,
        capped_at=RiskGrade(cap.capped_at),
        finding_ids=cap_finding_ids.get(cap.cap_code, ()),
    )


def to_risk_assessment(
    result: ScoreResult,
    *,
    case_id: str,
    run_no: int,
    cap_finding_ids: Mapping[str, tuple[str, ...]] | None = None,
    expected_scorecard_hash: str | None = None,
) -> RiskAssessment:
    """Build the contract `RiskAssessment` for one run. Raises `ScorecardHashMismatch` (pinning) or
    pydantic `ValidationError` (any contract rule, e.g. an OK factor without evidence ids)."""
    if expected_scorecard_hash is not None and result.scorecard_hash != expected_scorecard_hash:
        raise ScorecardHashMismatch(
            "score was computed with a scorecard that is not the case's pinned one"
        )
    findings = cap_finding_ids or {}
    return RiskAssessment(
        case_id=case_id,
        run_no=run_no,
        grade=RiskGrade(result.grade),
        score_points=result.score_points,
        max_points=result.max_points,
        scored_weight_pct=result.scored_weight_pct,
        thin_file=result.thin_file,
        scorecard_id=result.scorecard_id,
        scorecard_version=result.scorecard_version,
        scorecard_hash=result.scorecard_hash,
        factors=tuple(_factor(f) for f in result.factors),
        caps_applied=tuple(_cap(c, findings) for c in result.caps),
    )
