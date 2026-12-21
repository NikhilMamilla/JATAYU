"""benchmarks.accuracy.labels_adapter: the generator's `ScenarioLabel` to the scoring `CaseLabels`.

Owner: Sathwik. Design: docs/architecture/benchmarks/accuracy_report_design.md section 2, step 1.

Rules
- Every label field is either mapped or listed in `NOT_SCORED` with the reason. A label carrying any
  other field fails the run (`to_case_labels` refuses it), so no field is ever dropped silently.
- An expected finding's evidence ids are the ids it must cite, and their kinds (T, S, F...) are the
  kinds it must cite.
- A metric range has paise bounds or ratio bounds, never both and never neither. A missing bound is
  open (Decimal infinity), never 0. A minimum above the maximum is refused.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Final

from synthetic.labels.schema import ExpectedMetricRange, ScenarioLabel

from benchmarks.accuracy.scoring import (
    CaseLabels,
    ExpectedFinding,
    MetricRange,
    ScoringInputError,
)

MAPPED: Final = frozenset(
    {
        "scenario_id",
        "seed",
        "synthetic",
        "expected_findings",
        "expected_absent_codes",
        "expected_metric_ranges",
    }
)
NOT_SCORED: Final = {
    "schema_version": "metadata",
    "generator_version": "metadata, printed in the report header",
    "case_id": "metadata, used to run the case",
    "planted_defects": "the generator's own description; expected_findings is what is scored",
    "expected_outcome": "listed next to the case's final status in the report, not scored",
    "notes": "free text",
    "credit_buyers": "the true buyer of each sales credit (generator 0.7.0), used for the INFLOW lower-bound note, not a finding",
}
OPEN_LOW: Final = Decimal("-Infinity")
OPEN_HIGH: Final = Decimal("Infinity")


def _ev_kind(ev_id: str) -> str:
    parts = ev_id.split(":")
    if len(parts) != 5 or parts[0] != "ev":
        raise ScoringInputError(f"not an evidence id: {ev_id!r}")
    return parts[2]


def _bound(value: int | str | None, open_value: Decimal, code: str) -> Decimal:
    if value is None:
        return open_value
    try:
        bound = Decimal(value)
    except InvalidOperation as exc:
        raise ScoringInputError(f"metric range {code}: bound {value!r} is not a number") from exc
    if not bound.is_finite():
        raise ScoringInputError(f"metric range {code}: bound {value!r} is not finite")
    return bound


def _range(r: ExpectedMetricRange) -> MetricRange:
    paise = r.min_paise is not None or r.max_paise is not None
    ratio = r.min_ratio is not None or r.max_ratio is not None
    if paise == ratio:
        raise ScoringInputError(
            f"metric range {r.code}: give paise bounds or ratio bounds, not both"
        )
    low, high = (r.min_paise, r.max_paise) if paise else (r.min_ratio, r.max_ratio)
    min_value = _bound(low, OPEN_LOW, r.code)
    max_value = _bound(high, OPEN_HIGH, r.code)
    if min_value > max_value:
        raise ScoringInputError(f"metric range {r.code}: minimum above maximum")
    return MetricRange(r.code, min_value, max_value)


def to_case_labels(label: ScenarioLabel) -> CaseLabels:
    """The scoring function's labels for one generated case. A field that is neither mapped nor
    named in `NOT_SCORED` fails the run."""
    unknown = sorted(set(type(label).model_fields) - MAPPED - set(NOT_SCORED))
    if unknown:
        raise ScoringInputError(f"label field(s) neither scored nor named: {', '.join(unknown)}")
    findings = tuple(
        ExpectedFinding(
            code=f.code,
            min_severity=f.min_severity,
            must_cite_txn_ids=tuple(f.ev_ids),
            must_cite_ev_kinds=tuple(sorted({_ev_kind(e) for e in f.ev_ids})),
        )
        for f in label.expected_findings
    )
    return CaseLabels(
        scenario_id=label.scenario_id,
        seed=label.seed,
        expected_findings=findings,
        expected_absent_codes=tuple(label.expected_absent_codes),
        expected_metric_ranges=tuple(_range(r) for r in label.expected_metric_ranges),
        synthetic=label.synthetic,
    )
