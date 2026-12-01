"""Scorecard DTOs: the validated shape of `config/scoring/scorecard_v1.yaml`.

Owner: Rishith. Pure (pydantic only). Every rule in the scorecard design note section 9 that can be checked on the
data alone is a validator here; the YAML-level rules (duplicate keys, no floats, size) live in `safe_yaml.py`/`loader.py`.
Numbers are `int` or `Decimal` (at most 4 decimal places); anything else is refused (FC-1: no binary floating point).
"""

from __future__ import annotations

import re
from decimal import Decimal
from itertools import pairwise
from typing import Annotated, Literal, Self

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

Grade = Literal["A", "B", "C", "D", "E"]
GRADE_ORDER: tuple[Grade, ...] = ("A", "B", "C", "D", "E")  # best -> worst
MAX_FACTORS_PER_CARD = 30
MAX_BANDS_PER_FACTOR = 12
TOTAL_POINTS = 100
MAX_DECIMAL_PLACES = 4
_DECIMAL_TEXT = re.compile(r"^-?\d{1,18}(\.\d+)?$")  # no exponent, no spaces, no "NaN"/"Infinity"

# Facts the scorecard may read, with their unit. Sources: CCR-003/5 (Sathwik's metric codes), CCR-004 item 8
# (bureau fields from Hansika's parsed BureauReport), Credit-Risk agent outputs (KYC_MATCH) and Fraud finding counts.
KNOWN_FACTS: dict[str, str] = {
    "BUREAU_SCORE": "COUNT",  # bureau score, e.g. 300-900; absent when the bureau reports "no history"
    "BUREAU_HISTORY_MONTHS": "MONTHS",  # age of the oldest tradeline; drives the thin-file switch
    "BUREAU_DPD30_12M": "COUNT",  # accounts 30+ days past due in the last 12 months
    "BUREAU_DPD90_24M": "COUNT",  # accounts 90+ days past due in the last 24 months
    "BUREAU_UTILISATION_BP": "BPS",  # revolving utilisation, basis points
    "BUREAU_ENQUIRIES_6M": "COUNT",  # credit enquiries in the last 6 months
    "VINTAGE_MONTHS": "MONTHS",  # business age from the date of commencement
    "ABB": "PAISE",  # average bank balance (Cash-Flow)
    "BOUNCE_COUNT": "COUNT",  # bounces in the last 6 months (Cash-Flow)
    "CASH_DEPOSIT_SHARE": "BPS",  # cash credits / business credits (Cash-Flow)
    "MONTHS_COVERED": "MONTHS",  # statement coverage (Cash-Flow)
    "DSCR": "RATIO",  # from financial statements only; never DSCR_BANK_PROXY (Cash-Flow)
    "BANK_TO_GST_RATIO": "RATIO",  # bank credits / GST turnover (Fraud)
    "FRAUD_CRITICAL_COUNT": "COUNT",  # open CRITICAL fraud findings
    "FRAUD_HIGH_COUNT": "COUNT",  # open HIGH fraud findings
    "KYC_MATCH": "BOOL",  # 1 match, 0 mismatch (Credit-Risk identity check, rule KYC-01)
}


def _number(value: object) -> int | Decimal:
    """Accept int (not bool), Decimal, or a decimal string with at most 4 places. Refuse everything else."""
    if isinstance(value, bool):
        raise ValueError("booleans are not numbers here")
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        if not _DECIMAL_TEXT.fullmatch(value):
            raise ValueError(f'not a decimal number (plain digits only, e.g. "1.25"): {value!r}')
        value = Decimal(value)
    if isinstance(value, Decimal):
        exponent = value.as_tuple().exponent
        if not value.is_finite() or not isinstance(exponent, int):
            raise ValueError("decimal must be finite")
        if -exponent > MAX_DECIMAL_PLACES:
            raise ValueError(f"at most {MAX_DECIMAL_PLACES} decimal places")
        return value
    raise ValueError(f"numbers must be integers or decimal strings, got {type(value).__name__}")


Number = Annotated[int | Decimal, BeforeValidator(_number)]
Code = Annotated[str, Field(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")]


class _Model(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class Band(_Model):
    """[from, to): lower edge inclusive, upper edge exclusive; `from` null = minus infinity, `to` null = plus infinity."""

    label: Code
    from_: Number | None = Field(alias="from")
    to: Number | None
    points: int = Field(ge=0, le=TOTAL_POINTS)

    def contains(self, value: int | Decimal) -> bool:
        return (self.from_ is None or value >= self.from_) and (self.to is None or value < self.to)


class Factor(_Model):
    id: Code
    fact: str
    max_points: int = Field(gt=0, le=TOTAL_POINTS)
    direction: Literal["higher_is_better", "lower_is_better", "banded"]
    rationale: str = Field(min_length=10, max_length=300)
    bands: tuple[Band, ...] = Field(min_length=2, max_length=MAX_BANDS_PER_FACTOR)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.fact not in KNOWN_FACTS:
            raise ValueError(f"unknown fact code {self.fact!r}")
        bands = self.bands
        if bands[0].from_ is not None:
            raise ValueError(f"{self.id}: first band must start open (from: null)")
        if bands[-1].to is not None:
            raise ValueError(f"{self.id}: last band must end open (to: null)")
        for i, band in enumerate(bands):
            if i > 0 and band.from_ != bands[i - 1].to:
                raise ValueError(
                    f"{self.id}: bands must be contiguous (gap or overlap before {band.label})"
                )
            if band.from_ is not None and band.to is not None and not band.from_ < band.to:
                raise ValueError(f"{self.id}: band {band.label} must have from < to")
            if band.points > self.max_points:
                raise ValueError(f"{self.id}: band {band.label} exceeds max_points")
        if max(b.points for b in bands) != self.max_points:
            raise ValueError(f"{self.id}: no band reaches max_points")
        if len({b.label for b in bands}) != len(bands):
            raise ValueError(f"{self.id}: band labels must be unique")
        points = [b.points for b in bands]
        if self.direction == "higher_is_better" and points != sorted(points):
            raise ValueError(f"{self.id}: higher_is_better needs non-decreasing points")
        if self.direction == "lower_is_better" and points != sorted(points, reverse=True):
            raise ValueError(f"{self.id}: lower_is_better needs non-increasing points")
        return self

    def band_for(self, value: int | Decimal) -> Band:
        for band in self.bands:
            if band.contains(value):
                return band
        raise AssertionError("validated bands cover every value")  # unreachable


class Card(_Model):
    id: Literal["standard", "thin_file"]
    best_grade: Grade
    factors: tuple[Factor, ...] = Field(min_length=1, max_length=MAX_FACTORS_PER_CARD)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if len({f.id for f in self.factors}) != len(self.factors):
            raise ValueError(f"card {self.id}: factor ids must be unique")
        if len({f.fact for f in self.factors}) != len(self.factors):
            raise ValueError(
                f"card {self.id}: a fact may feed only one factor (no double counting)"
            )
        if sum(f.max_points for f in self.factors) != TOTAL_POINTS:
            raise ValueError(f"card {self.id}: factor max_points must total {TOTAL_POINTS}")
        return self


class GradeCut(_Model):
    grade: Grade
    min_points: int = Field(ge=0, le=TOTAL_POINTS)


class Knockout(_Model):
    """Caps the grade when a fact meets a condition. `if_missing` says what an absent fact means."""

    code: Code
    fact: str
    op: Literal["gte", "lte", "eq"]
    value: int
    cap: Grade
    if_missing: Literal["inconclusive", "ignore"]
    rationale: str = Field(min_length=10, max_length=300)

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.fact not in KNOWN_FACTS:
            raise ValueError(f"unknown fact code {self.fact!r}")
        return self

    def triggered_by(self, value: int | Decimal) -> bool:
        if self.op == "gte":
            return value >= self.value
        if self.op == "lte":
            return value <= self.value
        return value == self.value


class Scorecard(_Model):
    scorecard_id: Code
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    synthetic: Literal[True]
    description: str = Field(min_length=10, max_length=500)
    min_scored_weight_pct: int = Field(ge=1, le=100)
    thin_file_min_history_months: int = Field(ge=0, le=600)
    grades: tuple[GradeCut, ...] = Field(min_length=len(GRADE_ORDER), max_length=len(GRADE_ORDER))
    knockouts: tuple[Knockout, ...] = Field(max_length=20)
    standard: Card
    thin_file: Card

    @model_validator(mode="after")
    def _check(self) -> Self:
        if tuple(g.grade for g in self.grades) != GRADE_ORDER:
            raise ValueError("grades must be listed A, B, C, D, E exactly once each, best first")
        mins = [g.min_points for g in self.grades]
        if any(not a > b for a, b in pairwise(mins)):
            raise ValueError("grade min_points must be strictly descending")
        if mins[-1] != 0:
            raise ValueError("the last grade must start at 0 points so every score has a grade")
        if self.standard.id != "standard" or self.thin_file.id != "thin_file":
            raise ValueError("cards must be named standard and thin_file")
        if self.standard.best_grade != "A":
            raise ValueError("the standard card must be able to reach grade A")
        if len({k.code for k in self.knockouts}) != len(self.knockouts):
            raise ValueError("knockout codes must be unique")
        return self


def grade_rank(grade: Grade) -> int:
    """A=1 (best) .. E=5 (worst)."""
    return GRADE_ORDER.index(grade) + 1


def worse_grade(a: Grade, b: Grade) -> Grade:
    return a if grade_rank(a) >= grade_rank(b) else b
