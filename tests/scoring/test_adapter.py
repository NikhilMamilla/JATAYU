"""T-SCR-90..: ScoreResult -> contracts RiskAssessment adapter (checked against contracts 1.0.0, risk.py)."""

from __future__ import annotations

import ast
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from tests.scoring.helpers import real, strong_facts

import saakshya.kernel.scoring as scoring_pkg
from saakshya.contracts.enums import AgentName, FactBasis
from saakshya.contracts.risk import RiskAssessment, RiskFactorStatus, RiskGrade, risk_grade_rank
from saakshya.kernel.scoring import Fact, score
from saakshya.kernel.scoring.adapter import ScorecardHashMismatch, to_risk_assessment

CASE = "CASE-A001"
AVERAGE = {  # R4 profile P03 "average trader": 53 points -> C on the standard card
    "BUREAU_HISTORY_MONTHS": 40,
    "BUREAU_SCORE": 690,
    "BUREAU_DPD30_12M": 1,
    "BUREAU_DPD90_24M": 0,
    "BUREAU_UTILISATION_BP": 6500,
    "BUREAU_ENQUIRIES_6M": 4,
    "VINTAGE_MONTHS": 30,
    "ABB": 30_000_000,
    "BOUNCE_COUNT": 2,
    "CASH_DEPOSIT_SHARE": 3000,
    "DSCR": Decimal("1.20"),
    "BANK_TO_GST_RATIO": Decimal("0.80"),
}


def _assess(facts: dict[str, Fact], **kwargs: object) -> RiskAssessment:
    return to_risk_assessment(score(real(), facts), case_id=CASE, run_no=1, **kwargs)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("facts", "grade", "caps"),
    [
        (strong_facts(), RiskGrade.A, []),
        (
            strong_facts(BUREAU_HISTORY_MONTHS=None, MONTHS_COVERED=12),
            RiskGrade.B,
            ["CAP_THIN_FILE"],
        ),
        (strong_facts(**AVERAGE), RiskGrade.C, []),
        (strong_facts(FRAUD_HIGH_COUNT=1), RiskGrade.D, ["CAP_HIGH_FRAUD"]),
        (strong_facts(KYC_MATCH=0), RiskGrade.E, ["CAP_KYC_MISMATCH"]),
        (strong_facts(FRAUD_CRITICAL_COUNT=2), RiskGrade.E, ["CAP_CRITICAL_FRAUD"]),
    ],
)
def test_t_scr_90_every_grade_maps_to_a_valid_assessment(
    facts: dict[str, Fact], grade: RiskGrade, caps: list[str]
) -> None:
    result = score(real(), facts)
    ra = to_risk_assessment(result, case_id=CASE, run_no=1)
    assert ra.grade == grade
    assert [c.cap_code for c in ra.caps_applied] == caps
    assert (ra.agent, ra.basis) == (AgentName.CREDIT_RISK, FactBasis.CALCULATED)
    assert (ra.score_points, ra.max_points, ra.scored_weight_pct) == (
        result.score_points,
        result.max_points,
        result.scored_weight_pct,
    )
    assert ra.thin_file is result.thin_file
    assert [f.factor_code for f in ra.factors] == [f.factor_id for f in result.factors]
    if ra.caps_applied:
        assert risk_grade_rank(ra.grade) >= max(
            risk_grade_rank(c.capped_at) for c in ra.caps_applied
        )


def test_t_scr_91_inconclusive_has_no_caps_and_lists_missing_factors() -> None:
    ra = _assess(strong_facts(BUREAU_SCORE=None, BUREAU_DPD30_12M=None, KYC_MATCH=0))
    assert ra.grade == RiskGrade.INCONCLUSIVE
    assert ra.caps_applied == ()
    missing = [f for f in ra.factors if f.status == RiskFactorStatus.MISSING]
    assert {f.fact_code for f in missing} == {"BUREAU_SCORE", "BUREAU_DPD30_12M"}
    assert all(f.points == 0 and f.ev_ids == () and f.observed_text is None for f in missing)


def test_t_scr_92_cap_finding_ids_are_carried() -> None:
    ra = _assess(
        strong_facts(FRAUD_CRITICAL_COUNT=1),
        cap_finding_ids={"CAP_CRITICAL_FRAUD": ("FIND-CASE-A001-1",)},
    )
    assert ra.caps_applied[0].finding_ids == ("FIND-CASE-A001-1",)


def test_t_scr_93_json_round_trip_is_lossless() -> None:
    for facts in (
        strong_facts(),
        strong_facts(FRAUD_HIGH_COUNT=1),
        strong_facts(BUREAU_SCORE=None, BUREAU_DPD30_12M=None),
    ):
        ra = _assess(facts)
        assert RiskAssessment.model_validate_json(ra.model_dump_json()) == ra


def test_t_scr_94_scorecard_hash_is_pinned() -> None:
    loaded = real()
    ra = to_risk_assessment(
        score(loaded, strong_facts()), case_id=CASE, run_no=1, expected_scorecard_hash=loaded.hash
    )
    assert (ra.scorecard_id, ra.scorecard_version, ra.scorecard_hash) == (
        loaded.scorecard.scorecard_id,
        loaded.scorecard.version,
        loaded.hash,
    )
    with pytest.raises(ScorecardHashMismatch):
        to_risk_assessment(
            score(loaded, strong_facts()), case_id=CASE, run_no=1, expected_scorecard_hash="0" * 64
        )


def test_t_scr_95_ok_factor_without_evidence_is_refused_by_the_contract() -> None:
    facts = strong_facts()
    facts["BUREAU_SCORE"] = Fact(760)  # no evidence ids
    with pytest.raises(ValidationError, match="OK factor requires non-empty ev_ids"):
        _assess(facts)


@pytest.mark.parametrize(("case_id", "run_no"), [("x", 1), ("bad id!", 1), (CASE, 0)])
def test_t_scr_96_invalid_case_id_or_run_refused(case_id: str, run_no: int) -> None:
    with pytest.raises(ValidationError):
        to_risk_assessment(score(real(), strong_facts()), case_id=case_id, run_no=run_no)


def test_t_scr_97_tampered_result_is_refused_by_the_contract() -> None:
    result = score(real(), strong_facts())
    with pytest.raises(ValidationError, match="score_points"):
        to_risk_assessment(
            replace(result, score_points=result.score_points + 1), case_id=CASE, run_no=1
        )
    with pytest.raises(ValidationError, match="thin_file"):
        to_risk_assessment(replace(result, thin_file=True), case_id=CASE, run_no=1)


def test_t_scr_98_local_grades_equal_contract_grades() -> None:
    from saakshya.kernel.scoring.schema import GRADE_ORDER

    assert [g.value for g in RiskGrade if g != RiskGrade.INCONCLUSIVE] == list(GRADE_ORDER)


def _numbers(value: object) -> list[object]:
    if isinstance(value, dict):
        return [n for v in value.values() for n in _numbers(v)]
    if isinstance(value, list):
        return [n for v in value for n in _numbers(v)]
    return [value] if isinstance(value, int | float) and not isinstance(value, bool) else []


def test_t_scr_99_no_float_in_scorecard_core_or_assessment_json() -> None:
    # The scorecard core (engine, schema, loader, adapter) never uses binary floating point:
    # no float literal and no `float` name anywhere in its source.
    offenders = []
    for path in sorted(Path(scoring_pkg.__file__).parent.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Constant) and isinstance(node.value, float)) or (
                isinstance(node, ast.Name) and node.id == "float"
            ):
                offenders.append(f"{path.name}:{node.lineno}")
    assert offenders == []
    # Every number in the contract JSON the adapter produces is an integer.
    for facts in (strong_facts(), strong_facts(**AVERAGE), strong_facts(FRAUD_HIGH_COUNT=1)):
        numbers = _numbers(json.loads(_assess(facts).model_dump_json()))
        assert numbers
        assert all(isinstance(n, int) for n in numbers)
