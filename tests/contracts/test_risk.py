"""Round-trip and invalid-example tests for risk.py (CCR-004 item 1, decisions B1/E2)."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import AgentName, FactBasis
from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.risk import (
    RiskAssessment,
    RiskCap,
    RiskFactorResult,
    RiskFactorStatus,
    RiskGrade,
    risk_grade_rank,
)

pytestmark = pytest.mark.unit

_CASE_ID = "11111111-1111-1111-1111-111111111111"
_SHA = "a" * 64
_HASH = "b" * 64


def _ok_factor(**overrides: object) -> RiskFactorResult:
    fields: dict[str, object] = {
        "factor_code": "BUREAU_SCORE",
        "fact_code": "BUREAU_SCORE",
        "observed_text": "720",
        "band_label": "GOOD",
        "points": 20,
        "max_points": 20,
        "status": RiskFactorStatus.OK,
        "ev_ids": (make_ev_id(_SHA, "F", 0, 0),),
    }
    fields.update(overrides)
    return RiskFactorResult.model_validate(fields)


def _missing_factor(**overrides: object) -> RiskFactorResult:
    fields: dict[str, object] = {
        "factor_code": "UDYAM_VALID",
        "fact_code": "UDYAM_VALID",
        "points": 0,
        "max_points": 10,
        "status": RiskFactorStatus.MISSING,
    }
    fields.update(overrides)
    return RiskFactorResult.model_validate(fields)


def _assessment(**overrides: object) -> RiskAssessment:
    fields: dict[str, object] = {
        "case_id": _CASE_ID,
        "run_no": 1,
        "agent": AgentName.CREDIT_RISK,
        "grade": RiskGrade.B,
        "score_points": 20,
        "max_points": 30,
        "scored_weight_pct": 67,
        "thin_file": False,
        "scorecard_id": "standard",
        "scorecard_version": "1.0.0",
        "scorecard_hash": _HASH,
        "factors": (_ok_factor(), _missing_factor()),
        "caps_applied": (),
        "basis": FactBasis.CALCULATED,
    }
    fields.update(overrides)
    return RiskAssessment.model_validate(fields)


def test_risk_assessment_round_trip() -> None:
    original = _assessment()
    restored = RiskAssessment.model_validate_json(original.model_dump_json())
    assert restored == original


def test_risk_factor_missing_requires_zero_points_and_no_evidence() -> None:
    with pytest.raises(ValueError, match="MISSING"):
        _missing_factor(points=1)


def test_risk_factor_ok_requires_evidence_and_text() -> None:
    with pytest.raises(ValueError, match="OK factor"):
        _ok_factor(ev_ids=())


def test_points_must_not_exceed_max_points() -> None:
    with pytest.raises(ValueError, match="exceed"):
        _ok_factor(points=21)


def test_agent_must_be_credit_risk() -> None:
    with pytest.raises(ValueError, match="CREDIT_RISK"):
        _assessment(agent=AgentName.FRAUD)


def test_basis_must_be_calculated() -> None:
    with pytest.raises(ValueError, match="CALCULATED"):
        _assessment(basis=FactBasis.INFERRED)


def test_factor_codes_must_be_unique() -> None:
    with pytest.raises(ValueError, match="unique"):
        _assessment(factors=(_ok_factor(), _ok_factor()))


def test_score_points_must_equal_sum_of_factor_points() -> None:
    with pytest.raises(ValueError, match="score_points"):
        _assessment(score_points=99)


def test_max_points_must_equal_sum_of_factor_max_points() -> None:
    with pytest.raises(ValueError, match="max_points"):
        _assessment(max_points=99)


def test_inconclusive_grade_rejects_caps_applied() -> None:
    cap = RiskCap(cap_code="CAP_THIN_FILE", capped_at=RiskGrade.C, finding_ids=())
    with pytest.raises(ValueError, match="INCONCLUSIVE"):
        _assessment(grade=RiskGrade.INCONCLUSIVE, caps_applied=(cap,))


def test_thin_file_rejects_grade_a() -> None:
    with pytest.raises(ValueError, match="thin_file"):
        _assessment(thin_file=True, grade=RiskGrade.A)


def test_cap_rejects_inconclusive_capped_at() -> None:
    with pytest.raises(ValueError):
        RiskCap(cap_code="CAP_X", capped_at=RiskGrade.INCONCLUSIVE, finding_ids=())


def test_grade_cannot_be_better_than_worst_cap() -> None:
    cap = RiskCap(cap_code="CAP_HIGH_FRAUD", capped_at=RiskGrade.D, finding_ids=())
    with pytest.raises(ValueError, match="worst capped_at"):
        _assessment(grade=RiskGrade.B, caps_applied=(cap,))


def test_grade_at_or_worse_than_cap_is_allowed() -> None:
    cap = RiskCap(cap_code="CAP_HIGH_FRAUD", capped_at=RiskGrade.D, finding_ids=())
    assessment = _assessment(grade=RiskGrade.D, caps_applied=(cap,))
    assert assessment.grade == RiskGrade.D


def test_risk_grade_rank_order() -> None:
    assert (
        risk_grade_rank(RiskGrade.A) < risk_grade_rank(RiskGrade.B) < risk_grade_rank(RiskGrade.E)
    )


def test_risk_grade_rank_raises_for_inconclusive() -> None:
    with pytest.raises(ValueError):
        risk_grade_rank(RiskGrade.INCONCLUSIVE)
