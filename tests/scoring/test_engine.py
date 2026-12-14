"""T-SCR-40..60: the scoring engine on the real (synthetic) scorecard."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from tests.scoring.helpers import dump, real, real_data, strong_facts

from saakshya.kernel.scoring import Fact, load_scorecard_from_text, score


def _points(result: Any, factor_id: str) -> int:
    return int(next(f.points for f in result.factors if f.factor_id == factor_id))


def test_t_scr_40_strong_applicant_gets_a_with_explanation() -> None:
    result = score(real(), strong_facts())
    assert (result.card, result.thin_file, result.grade, result.raw_grade) == (
        "standard",
        False,
        "A",
        "A",
    )
    assert result.score_points == 97
    assert result.max_points == 100
    assert result.scored_weight_pct == 100
    assert result.caps == ()
    assert all(f.status == "OK" and f.band_label and f.ev_ids for f in result.factors)
    assert result.scorecard_hash == real().hash


# value exactly on an edge, one below, one above (integer facts) / the decimal edges for ratios
@pytest.mark.parametrize(
    ("fact", "factor_id", "value", "points"),
    [
        ("BUREAU_SCORE", "BUREAU_SCORE_F", 599, 0),
        ("BUREAU_SCORE", "BUREAU_SCORE_F", 600, 5),
        ("BUREAU_SCORE", "BUREAU_SCORE_F", 601, 5),
        ("BUREAU_SCORE", "BUREAU_SCORE_F", 749, 15),
        ("BUREAU_SCORE", "BUREAU_SCORE_F", 750, 20),
        ("BUREAU_DPD30_12M", "DPD30_12M_F", 0, 15),
        ("BUREAU_DPD30_12M", "DPD30_12M_F", 1, 8),
        ("BUREAU_DPD30_12M", "DPD30_12M_F", 3, 3),
        ("BUREAU_DPD30_12M", "DPD30_12M_F", 4, 0),
        ("BOUNCE_COUNT", "BOUNCE_F", 0, 10),
        ("BOUNCE_COUNT", "BOUNCE_F", 2, 5),
        ("BOUNCE_COUNT", "BOUNCE_F", 3, 2),
        ("BOUNCE_COUNT", "BOUNCE_F", 6, 0),
        ("ABB", "ABB_F", 9_999_999, 0),
        ("ABB", "ABB_F", 10_000_000, 4),
        ("ABB", "ABB_F", 199_999_999, 7),
        ("ABB", "ABB_F", 200_000_000, 10),
        ("CASH_DEPOSIT_SHARE", "CASH_SHARE_F", 1999, 5),
        ("CASH_DEPOSIT_SHARE", "CASH_SHARE_F", 2000, 3),
        ("DSCR", "DSCR_F", Decimal("0.9999"), 0),
        ("DSCR", "DSCR_F", Decimal("1.00"), 2),
        ("DSCR", "DSCR_F", Decimal("1.2499"), 2),
        ("DSCR", "DSCR_F", Decimal("1.25"), 4),
        ("DSCR", "DSCR_F", Decimal("1.5"), 5),
        ("BANK_TO_GST_RATIO", "BANK_GST_F", Decimal("0.6999"), 0),
        ("BANK_TO_GST_RATIO", "BANK_GST_F", Decimal("0.70"), 3),
        ("BANK_TO_GST_RATIO", "BANK_GST_F", Decimal("1.00"), 5),
        ("BANK_TO_GST_RATIO", "BANK_GST_F", Decimal("1.30"), 0),
        ("BUREAU_SCORE", "BUREAU_SCORE_F", -5, 0),
        ("ABB", "ABB_F", -1_000_000, 0),
    ],
)
def test_t_scr_41_band_boundaries(
    fact: str, factor_id: str, value: int | Decimal, points: int
) -> None:
    assert _points(score(real(), strong_facts(**{fact: value})), factor_id) == points


def test_t_scr_42_missing_fact_scores_zero_and_is_listed() -> None:
    result = score(real(), strong_facts(DSCR=None))
    dscr = next(f for f in result.factors if f.fact == "DSCR")
    assert (dscr.status, dscr.points, dscr.observed_text, dscr.band_label, dscr.ev_ids) == (
        "MISSING",
        0,
        None,
        None,
        (),
    )
    assert result.scored_weight_pct == 95
    assert result.score_points == 92


def test_t_scr_43_too_much_missing_weight_is_inconclusive_not_a_guess() -> None:
    result = score(
        real(), strong_facts(BUREAU_SCORE=None, BUREAU_DPD30_12M=None)
    )  # 35 points missing
    assert result.scored_weight_pct == 65
    assert (result.grade, result.raw_grade, result.inconclusive_reason, result.caps) == (
        "INCONCLUSIVE",
        None,
        "INSUFFICIENT_DATA",
        (),
    )


def test_t_scr_44_exactly_at_min_weight_is_graded() -> None:
    # Scorecard 1.1.0 (W2-RS-08, DECISIONS_LOG 47 n): the threshold moved from 70 to 80, so this test now sits on 80.
    assert real().scorecard.min_scored_weight_pct == 80
    result = score(real(), strong_facts(BUREAU_SCORE=None))  # 20 missing
    assert result.scored_weight_pct == 80
    assert result.grade != "INCONCLUSIVE"


def test_t_scr_44b_the_old_70_percent_case_is_now_inconclusive() -> None:
    """R4 P12 under 1.1.0: 30 % of the points missing no longer gets a grade."""
    result = score(real(), strong_facts(BUREAU_SCORE=None, BUREAU_DPD90_24M=None))  # 30 missing
    assert result.scored_weight_pct == 70
    assert (result.grade, result.inconclusive_reason, result.caps) == (
        "INCONCLUSIVE",
        "INSUFFICIENT_DATA",
        (),
    )


@pytest.mark.parametrize("history", [None, 0, 5])
def test_t_scr_45_thin_file_switch(history: int | None) -> None:
    result = score(real(), strong_facts(BUREAU_HISTORY_MONTHS=history))
    assert result.card == "thin_file"
    assert result.thin_file is True


def test_t_scr_46_history_at_threshold_uses_standard_card() -> None:
    assert score(real(), strong_facts(BUREAU_HISTORY_MONTHS=6)).card == "standard"


def test_t_scr_47_thin_file_best_grade_is_b() -> None:
    result = score(real(), strong_facts(BUREAU_HISTORY_MONTHS=None, MONTHS_COVERED=12))
    assert result.raw_grade == "A"
    assert result.grade == "B"
    assert [c.cap_code for c in result.caps] == ["CAP_THIN_FILE"]


@pytest.mark.parametrize(
    ("override", "cap_code", "grade"),
    [
        ({"KYC_MATCH": 0}, "CAP_KYC_MISMATCH", "E"),
        ({"FRAUD_CRITICAL_COUNT": 1}, "CAP_CRITICAL_FRAUD", "E"),
        ({"FRAUD_HIGH_COUNT": 2}, "CAP_HIGH_FRAUD", "D"),
    ],
)
def test_t_scr_48_knockouts_cap_regardless_of_points(
    override: dict[str, int], cap_code: str, grade: str
) -> None:
    result = score(real(), strong_facts(**override))
    assert result.raw_grade == "A"
    assert result.grade == grade
    assert cap_code in [c.cap_code for c in result.caps]


def test_t_scr_49_worst_cap_wins() -> None:
    result = score(real(), strong_facts(FRAUD_HIGH_COUNT=1, KYC_MATCH=0))
    assert result.grade == "E"
    assert {c.cap_code for c in result.caps} == {"CAP_HIGH_FRAUD", "CAP_KYC_MISMATCH"}


@pytest.mark.parametrize("missing", ["KYC_MATCH", "FRAUD_CRITICAL_COUNT", "FRAUD_HIGH_COUNT"])
def test_t_scr_50_missing_knockout_fact_is_inconclusive(missing: str) -> None:
    result = score(real(), strong_facts(**{missing: None}))
    assert result.grade == "INCONCLUSIVE"
    assert result.inconclusive_reason == f"MISSING_{missing}"


@pytest.mark.parametrize(
    ("points", "grade"),
    [
        (100, "A"),
        (80, "A"),
        (79, "B"),
        (65, "B"),
        (64, "C"),
        (50, "C"),
        (49, "D"),
        (35, "D"),
        (34, "E"),
        (0, "E"),
    ],
)
def test_t_scr_51_grade_cutoffs_at_exact_boundaries(points: int, grade: str) -> None:
    # A valid one-factor test card: fact value 1 lands in a middle band worth exactly `points`
    # (bands 0 / points / 100 stay non-decreasing and reach max_points, so the card passes validation).
    data = real_data()
    data["knockouts"] = []
    data["standard"]["factors"] = [
        {
            "id": "DIRECT_F",
            "fact": "BUREAU_SCORE",
            "max_points": 100,
            "direction": "higher_is_better",
            "rationale": "test card: value 1 scores exactly the points under test",
            "bands": [
                {"label": "LOW", "from": None, "to": 1, "points": 0},
                {"label": "UNDER_TEST", "from": 1, "to": 2, "points": points},
                {"label": "HIGH", "from": 2, "to": None, "points": 100},
            ],
        }
    ]
    loaded = load_scorecard_from_text(dump(data))
    result = score(loaded, {"BUREAU_HISTORY_MONTHS": Fact(48), "BUREAU_SCORE": Fact(1)})
    assert result.score_points == points
    assert result.grade == grade


def test_t_scr_52_deterministic() -> None:
    first = score(real(), strong_facts(BOUNCE_COUNT=2))
    for _ in range(5):
        assert score(real(), strong_facts(BOUNCE_COUNT=2)) == first


def test_t_scr_53_unknown_facts_are_ignored() -> None:
    facts = strong_facts()
    facts["SOMETHING_ELSE"] = Fact(1)
    assert score(real(), facts).score_points == 97


@pytest.mark.parametrize("value", [True, "12", None, Decimal("NaN"), Decimal("Infinity")])
def test_t_scr_54_invalid_fact_values_rejected(value: object) -> None:
    with pytest.raises(TypeError):
        Fact(value)  # type: ignore[arg-type]


def test_t_scr_55_binary_floating_point_fact_rejected() -> None:
    with pytest.raises(TypeError):
        Fact(1 / 3)  # type: ignore[arg-type]
