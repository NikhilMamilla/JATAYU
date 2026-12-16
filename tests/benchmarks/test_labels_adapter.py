"""T-ADP-01..07: the generator's ScenarioLabel to the scoring CaseLabels (accuracy_report_design.md 2)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from benchmarks.accuracy.labels_adapter import (
    MAPPED,
    NOT_SCORED,
    OPEN_HIGH,
    OPEN_LOW,
    to_case_labels,
)
from benchmarks.accuracy.scoring import MetricRange, ScoringInputError
from synthetic.labels.schema import ExpectedMetricRange, ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

pytestmark = pytest.mark.unit


def _with_range(**bounds: object) -> ScenarioLabel:
    label = build_scenario_a(1)[1]
    rng = ExpectedMetricRange(code="DSCR", **bounds)  # type: ignore[arg-type]
    return label.model_copy(update={"expected_metric_ranges": (rng,)})


def test_t_adp_01_every_label_field_is_mapped_or_named_as_not_scored() -> None:
    # A new label field must be handled on purpose, never dropped silently.
    assert set(ScenarioLabel.model_fields) == MAPPED | set(NOT_SCORED)
    assert not MAPPED & set(NOT_SCORED)


class _LabelWithANewField(ScenarioLabel):
    """A future label schema with a field the adapter does not know."""

    expected_cash_share: str = "0.10"


def test_t_adp_01b_an_unknown_label_field_fails_the_run() -> None:
    label = _LabelWithANewField(**build_scenario_a(1)[1].model_dump())
    with pytest.raises(ScoringInputError, match="expected_cash_share"):
        to_case_labels(label)


def test_t_adp_02_scenario_b_cycle_expectation_keeps_every_id_and_its_kind() -> None:
    # Picked by code, not by position: B's label may gain other expectations (Nikhil's label PR).
    label = build_scenario_b(1)[1]
    adapted = to_case_labels(label).expected_findings
    assert len(adapted) == len(label.expected_findings)  # one per label expectation, none dropped
    (expected,) = [e for e in adapted if e.code == "CIRCULAR_TRADING"]
    (source,) = [f for f in label.expected_findings if f.code == "CIRCULAR_TRADING"]
    assert expected.min_severity == "HIGH"
    assert expected.must_cite_txn_ids == tuple(source.ev_ids) and len(source.ev_ids) == 6
    assert expected.must_cite_ev_kinds == ("T",)


def test_t_adp_03_scenario_c_hidden_text_cites_a_scan_signal_id() -> None:
    (expected,) = to_case_labels(build_scenario_c(1)[1]).expected_findings
    assert (expected.code, expected.min_severity, expected.must_cite_ev_kinds) == (
        "HIDDEN_TEXT",
        "MEDIUM",
        ("S",),
    )


def test_t_adp_04_ratio_bounds_become_exact_decimals() -> None:
    labels = to_case_labels(build_scenario_a(1)[1])
    assert labels.expected_metric_ranges == (
        MetricRange("DSCR", Decimal("3.3000"), Decimal("3.4000")),
    )
    assert labels.synthetic is True
    assert labels.expected_absent_codes == (
        "CIRCULAR_TRADING",
        "GST_BANK_MISMATCH",
        "WINDOW_DRESSING",
        "HIDDEN_TEXT",
    )


@pytest.mark.parametrize(
    ("bounds", "low", "high"),
    [
        ({"min_ratio": "1.25"}, Decimal("1.25"), OPEN_HIGH),
        ({"max_paise": 500}, OPEN_LOW, Decimal(500)),
        ({"min_paise": 0, "max_paise": 0}, Decimal(0), Decimal(0)),  # 0 is a real bound
    ],
)
def test_t_adp_05_a_missing_bound_is_open_never_zero(
    bounds: dict[str, object], low: Decimal, high: Decimal
) -> None:
    (rng,) = to_case_labels(_with_range(**bounds)).expected_metric_ranges
    assert (rng.min_value, rng.max_value) == (low, high)


@pytest.mark.parametrize(
    "bounds",
    [
        {},  # no bound at all
        {"min_paise": 1, "max_ratio": "2"},  # both kinds
        {"min_ratio": "2", "max_ratio": "1"},  # minimum above maximum
        {"min_ratio": "abc"},
        {"min_ratio": "NaN"},
        {"max_ratio": "Infinity"},
    ],
)
def test_t_adp_06_a_malformed_range_is_refused(bounds: dict[str, object]) -> None:
    with pytest.raises(ScoringInputError):
        to_case_labels(_with_range(**bounds))


def test_t_adp_07_a_malformed_evidence_id_is_refused() -> None:
    label = build_scenario_b(1)[1]
    finding = label.expected_findings[0]
    broken = finding.model_copy(update={"ev_ids": ("not-an-ev-id",)})
    with pytest.raises(ScoringInputError):
        to_case_labels(label.model_copy(update={"expected_findings": (broken,)}))
