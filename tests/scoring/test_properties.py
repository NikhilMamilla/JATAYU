"""T-SCR-70..75: property tests (hypothesis) on the real synthetic scorecard."""

from __future__ import annotations

from decimal import Decimal

from hypothesis import given, settings
from hypothesis import strategies as st
from tests.scoring.helpers import real, strong_facts

from saakshya.kernel.scoring import Fact, score
from saakshya.kernel.scoring.schema import GRADE_ORDER, grade_rank

LOADED = real()
counts = st.integers(min_value=0, max_value=50)
ratios = st.decimals(
    min_value=Decimal("0"), max_value=Decimal("5"), places=4, allow_nan=False, allow_infinity=False
)


def _rank(grade: str) -> int:
    return 6 if grade == "INCONCLUSIVE" else grade_rank(grade)  # type: ignore[arg-type]


@settings(max_examples=150, deadline=None)
@given(a=counts, b=counts)
def test_t_scr_70_more_delinquency_never_raises_the_score(a: int, b: int) -> None:
    low, high = sorted((a, b))
    for fact in ("BUREAU_DPD30_12M", "BUREAU_DPD90_24M"):
        assert (
            score(LOADED, strong_facts(**{fact: high})).score_points
            <= score(LOADED, strong_facts(**{fact: low})).score_points
        )


@settings(max_examples=150, deadline=None)
@given(a=counts, b=counts, thin=st.booleans())
def test_t_scr_71_more_bounces_never_raises_the_score(a: int, b: int, thin: bool) -> None:
    low, high = sorted((a, b))
    history = None if thin else 48
    worse = score(LOADED, strong_facts(BOUNCE_COUNT=high, BUREAU_HISTORY_MONTHS=history))
    better = score(LOADED, strong_facts(BOUNCE_COUNT=low, BUREAU_HISTORY_MONTHS=history))
    assert worse.score_points <= better.score_points


@settings(max_examples=150, deadline=None)
@given(bounces=counts, dpd=counts, score_value=st.integers(300, 900), critical=st.integers(1, 5))
def test_t_scr_72_a_critical_finding_never_improves_the_grade(
    bounces: int, dpd: int, score_value: int, critical: int
) -> None:
    base = strong_facts(BOUNCE_COUNT=bounces, BUREAU_DPD30_12M=dpd, BUREAU_SCORE=score_value)
    flagged = strong_facts(
        BOUNCE_COUNT=bounces,
        BUREAU_DPD30_12M=dpd,
        BUREAU_SCORE=score_value,
        FRAUD_CRITICAL_COUNT=critical,
    )
    assert _rank(score(LOADED, flagged).grade) >= _rank(score(LOADED, base).grade)
    assert score(LOADED, flagged).grade == "E"


@settings(max_examples=200, deadline=None)
@given(a=st.integers(0, 100), b=st.integers(0, 100))
def test_t_scr_73_grade_is_monotonic_in_points(a: int, b: int) -> None:
    from saakshya.kernel.scoring.engine import grade_for_points

    low, high = sorted((a, b))
    assert grade_rank(grade_for_points(LOADED.scorecard, high)) <= grade_rank(
        grade_for_points(LOADED.scorecard, low)
    )


fact_values = st.one_of(
    st.integers(min_value=-(10**15), max_value=10**15),
    st.decimals(
        min_value=Decimal("-1000"),
        max_value=Decimal("1000"),
        places=4,
        allow_nan=False,
        allow_infinity=False,
    ),
)


@settings(max_examples=300, deadline=None)
@given(
    present=st.dictionaries(
        st.sampled_from([*sorted(strong_facts().keys()), "UNRELATED"]), fact_values, max_size=17
    )
)
def test_t_scr_74_never_raises_and_is_deterministic_on_random_facts(
    present: dict[str, int | Decimal],
) -> None:
    facts = {name: Fact(value) for name, value in present.items()}
    first = score(LOADED, facts)
    assert first == score(LOADED, facts)
    assert first.grade in (*GRADE_ORDER, "INCONCLUSIVE")
    assert 0 <= first.score_points <= first.max_points == 100
    assert first.grade == "INCONCLUSIVE" or first.raw_grade is not None
