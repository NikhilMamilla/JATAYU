"""The "Test results" page: our measured numbers, misses included, as the measurement wrote them. Owner: Rishith.

It reads `docs/results/benchmark_summary.json` (written by the measurement, Sathwik) and checks its shape. Each set stays
on its own: sets are never added together. Precision and recall are worked out here with whole numbers only, in basis
points rounded down (never up), and left out when there is nothing to divide by. A file that is missing or does not
have the right shape gives "no results yet", never a guess. These are made-up documents, not real-world accuracy.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Annotated, Final, Self

import structlog
from pydantic import Field, StringConstraints, ValidationError, model_validator

from saakshya.api.schemas import ApiModel

log = structlog.get_logger(__name__)

RESULTS: Final = Path("docs/results/benchmark_summary.json")
MAX_BYTES: Final = 256 * 1024
NO_FILE: Final = "No results yet: the measurement has not been written down."
BAD_FILE: Final = "No results yet: the results file could not be read."

Count = Annotated[int, Field(ge=0, le=1_000_000, strict=True)]
Commit = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,40}$")]
Words = Annotated[str, StringConstraints(min_length=1, max_length=400, strip_whitespace=True)]
SetId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,64}$")]


# ---------------------------------------------------------------- the file, as written
class _SetFile(ApiModel):
    id: SetId
    title: Words
    made_by: Words
    cases: Count
    tricks: Count
    caught: Count
    honest: Count
    false_alarms: Count
    generated_on: date | None = None  # left out: measured with the rest of the file
    commit: Commit | None = None
    notes: list[Words] = Field(default=[], max_length=20)

    @model_validator(mode="after")
    def _counts_fit(self) -> Self:
        if (self.generated_on is None) != (self.commit is None):
            raise ValueError("a set measured on its own needs both its day and its commit")
        if self.caught > self.tricks:
            raise ValueError("more tricks caught than tried")
        if self.false_alarms > self.honest:
            raise ValueError("more false alarms than honest cases")
        if self.tricks + self.honest > self.cases:
            raise ValueError("more tricks and honest cases than cases")
        return self


class _MissFile(ApiModel):
    set: SetId
    what: Words
    count: Annotated[int, Field(ge=1, le=1_000_000, strict=True)]


class _SummaryFile(ApiModel):
    generated_on: date
    commit: Commit
    sets: list[_SetFile] = Field(min_length=1, max_length=20)
    misses: list[_MissFile] = Field(default=[], max_length=100)

    @model_validator(mode="after")
    def _misses_name_a_set(self) -> Self:
        ids = [s.id for s in self.sets]
        if len(set(ids)) != len(ids):
            raise ValueError("two sets with one id")
        if any(m.set not in ids for m in self.misses):
            raise ValueError("a miss names no set")
        return self


# ---------------------------------------------------------------- what the page gets
class ResultSetView(ApiModel):
    id: str
    title: str
    made_by: str
    cases: int
    tricks: int = Field(description="Tricks tried")
    caught: int
    missed: int
    honest: int = Field(description="Cases with no trick")
    false_alarms: int = Field(description="Honest cases that were accused")
    precision_bp: int | None = Field(
        description="caught / (caught + false alarms), basis points rounded down; null with nothing to divide"
    )
    recall_bp: int | None = Field(
        description="caught / tricks, basis points rounded down; null with nothing to divide"
    )
    notes: list[str]
    generated_on: date = Field(description="The day this set was measured")
    commit: str = Field(description="The commit this set was measured at")


class ResultMissView(ApiModel):
    set_id: str
    set_title: str
    what: str
    count: int


class ResultsView(ApiModel):
    available: bool
    problem: str | None = Field(
        default=None, description='Why there is nothing to show ("No results yet: ...")'
    )
    generated_on: date | None = None
    commit: str | None = None
    sets: list[ResultSetView] = Field(default=[])
    misses: list[ResultMissView] = Field(default=[])


def share_bp(part: int, whole: int) -> int | None:
    """part / whole in basis points, rounded down; None when whole is 0."""
    return None if whole == 0 else part * 10_000 // whole


def _set_view(s: _SetFile, summary: _SummaryFile) -> ResultSetView:
    return ResultSetView(
        id=s.id,
        title=s.title,
        made_by=s.made_by,
        cases=s.cases,
        tricks=s.tricks,
        caught=s.caught,
        missed=s.tricks - s.caught,
        honest=s.honest,
        false_alarms=s.false_alarms,
        precision_bp=share_bp(s.caught, s.caught + s.false_alarms),
        recall_bp=share_bp(s.caught, s.tricks),
        notes=list(s.notes),
        generated_on=s.generated_on or summary.generated_on,
        commit=s.commit or summary.commit,
    )


def results_view(path: Path | None = None) -> ResultsView:
    source = path if path is not None else RESULTS
    try:
        raw = source.read_bytes()
    except FileNotFoundError:
        return ResultsView(available=False, problem=NO_FILE)
    except OSError as exc:
        log.warning("results_file_unreadable", error=type(exc).__name__)
        return ResultsView(available=False, problem=BAD_FILE)
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError("results file too large")
        summary = _SummaryFile.model_validate(json.loads(raw.decode("utf-8")))
    except (
        ValueError,
        ValidationError,
    ) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        log.warning("results_file_bad_shape", error=type(exc).__name__)
        return ResultsView(available=False, problem=BAD_FILE)
    titles = {s.id: s.title for s in summary.sets}
    return ResultsView(
        available=True,
        generated_on=summary.generated_on,
        commit=summary.commit,
        sets=[_set_view(s, summary) for s in summary.sets],
        misses=[
            ResultMissView(set_id=m.set, set_title=titles[m.set], what=m.what, count=m.count)
            for m in summary.misses
        ],
    )
