"""The scoring engine: facts in, explainable grade out. Pure and deterministic (no I/O, no clock, no randomness).

Owner: Rishith. Steps (scorecard design note section 4-7):
1. Choose the card: thin-file when bureau history is missing or shorter than `thin_file_min_history_months`.
2. Score each factor from its band; a missing fact scores 0, is listed as MISSING and is never imputed.
3. If the present factors carry less than `min_scored_weight_pct` of the points: INCONCLUSIVE (no grade, no caps).
4. Knock-outs: a knock-out whose fact is missing and says `if_missing: inconclusive` also gives INCONCLUSIVE.
5. Grade from the cut-offs, then caps: the card's best grade (thin-file: B) and every triggered knock-out.
`ScoreResult` is local until contracts v1.0 defines `RiskAssessment` (CCR-004 item 1); a thin adapter follows.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

from saakshya.kernel.scoring.loader import LoadedScorecard
from saakshya.kernel.scoring.schema import Card, Grade, Scorecard, grade_rank, worse_grade

GradeOrInconclusive = Grade | Literal["INCONCLUSIVE"]


@dataclass(frozen=True)
class Fact:
    """One input value with the evidence it came from. `value` is int (paise, counts, bp, months) or Decimal."""

    value: int | Decimal
    ev_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int | Decimal):
            raise TypeError("fact values must be int or Decimal")
        if isinstance(self.value, Decimal) and not self.value.is_finite():
            raise TypeError("fact values must be finite")


@dataclass(frozen=True)
class FactorResult:
    factor_id: str
    fact: str
    status: Literal["OK", "MISSING"]
    observed_text: str | None
    band_label: str | None
    points: int
    max_points: int
    ev_ids: tuple[str, ...]


@dataclass(frozen=True)
class CapResult:
    cap_code: str
    capped_at: Grade
    fact: str | None


@dataclass(frozen=True)
class ScoreResult:
    scorecard_id: str
    scorecard_version: str
    scorecard_hash: str
    card: Literal["standard", "thin_file"]
    thin_file: bool
    grade: GradeOrInconclusive
    raw_grade: Grade | None  # grade from points alone, before caps; None when INCONCLUSIVE
    score_points: int
    max_points: int
    scored_weight_pct: int
    factors: tuple[FactorResult, ...]
    caps: tuple[CapResult, ...]
    inconclusive_reason: str | None


def choose_card(scorecard: Scorecard, facts: Mapping[str, Fact]) -> Card:
    history = facts.get("BUREAU_HISTORY_MONTHS")
    if history is None or history.value < scorecard.thin_file_min_history_months:
        return scorecard.thin_file
    return scorecard.standard


def grade_for_points(scorecard: Scorecard, points: int) -> Grade:
    for cut in scorecard.grades:
        if points >= cut.min_points:
            return cut.grade
    raise AssertionError("validated cut-offs end at 0")  # unreachable


def score(loaded: LoadedScorecard, facts: Mapping[str, Fact]) -> ScoreResult:
    """Score one applicant. Unknown fact codes in `facts` are ignored. Raises only for invalid Fact objects."""
    scorecard = loaded.scorecard
    card = choose_card(scorecard, facts)
    results: list[FactorResult] = []
    for factor in card.factors:
        fact = facts.get(factor.fact)
        if fact is None:
            results.append(
                FactorResult(
                    factor.id, factor.fact, "MISSING", None, None, 0, factor.max_points, ()
                )
            )
            continue
        band = factor.band_for(fact.value)
        results.append(
            FactorResult(
                factor.id,
                factor.fact,
                "OK",
                str(fact.value),
                band.label,
                band.points,
                factor.max_points,
                fact.ev_ids,
            )
        )

    points = sum(r.points for r in results)
    max_points = sum(r.max_points for r in results)
    present_weight = sum(r.max_points for r in results if r.status == "OK")
    scored_weight_pct = present_weight * 100 // max_points

    def result(
        grade: GradeOrInconclusive,
        raw: Grade | None,
        caps: tuple[CapResult, ...],
        reason: str | None,
    ) -> ScoreResult:
        return ScoreResult(
            scorecard_id=scorecard.scorecard_id,
            scorecard_version=scorecard.version,
            scorecard_hash=loaded.hash,
            card=card.id,
            thin_file=card.id == "thin_file",
            grade=grade,
            raw_grade=raw,
            score_points=points,
            max_points=max_points,
            scored_weight_pct=scored_weight_pct,
            factors=tuple(results),
            caps=caps,
            inconclusive_reason=reason,
        )

    if scored_weight_pct < scorecard.min_scored_weight_pct:
        return result("INCONCLUSIVE", None, (), "INSUFFICIENT_DATA")
    for knockout in scorecard.knockouts:
        if knockout.fact not in facts and knockout.if_missing == "inconclusive":
            return result("INCONCLUSIVE", None, (), f"MISSING_{knockout.fact}")

    raw = grade_for_points(scorecard, points)
    grade: Grade = raw
    caps: list[CapResult] = []
    if grade_rank(card.best_grade) > grade_rank(grade):
        caps.append(
            CapResult(
                "CAP_THIN_FILE" if card.id == "thin_file" else "CAP_CARD", card.best_grade, None
            )
        )
    grade = worse_grade(grade, card.best_grade)
    for knockout in scorecard.knockouts:
        fact = facts.get(knockout.fact)
        if fact is not None and knockout.triggered_by(fact.value):
            caps.append(CapResult(knockout.code, knockout.cap, knockout.fact))
            grade = worse_grade(grade, knockout.cap)
    return result(grade, raw, tuple(caps), None)
