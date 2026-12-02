"""Tests for benchmarks.accuracy.scoring (T-SCORE-xx), design: benchmark_design.md section 7."""

from __future__ import annotations

import json
import random
from decimal import Decimal

import pytest
from benchmarks.accuracy.scoring import (
    ActualFinding,
    ActualMetric,
    CaseLabels,
    ExpectedFinding,
    MetricRange,
    Rate,
    ScoringInputError,
    render_json,
    render_markdown,
    score,
    score_case,
    select_seeds,
)

pytestmark = pytest.mark.unit

CYCLE_IDS = (
    "ev:AA0001:T:p001:r001",
    "ev:AA0001:T:p001:r002",
    "ev:BB0002:T:p003:r010",
    "ev:CC0003:T:p002:r004",
)
GST_F = "ev:DD0004:F:p001:r000"


def cycle_label(**kw: object) -> CaseLabels:
    base: dict[str, object] = {
        "scenario_id": "B_circular",
        "seed": 3,
        "expected_findings": (ExpectedFinding("CIRCULAR_TRADING", "HIGH", CYCLE_IDS, ("T",)),),
        "expected_absent_codes": ("WINDOW_DRESSING",),
        "expected_metric_ranges": (MetricRange("CASH_DEPOSIT_SHARE", Decimal(0), Decimal(2000)),),
    }
    base.update(kw)
    return CaseLabels(**base)  # type: ignore[arg-type]


def cycle_finding(
    fid: str = "f1", severity: str = "HIGH", ids: tuple[str, ...] = CYCLE_IDS
) -> ActualFinding:
    return ActualFinding(fid, "CIRCULAR_TRADING", severity, ids)


GOOD_METRIC = ActualMetric("CASH_DEPOSIT_SHARE", Decimal(1200), "OK")


def test_t_score_01_perfect_match() -> None:
    report = score([(cycle_label(), [cycle_finding()], [GOOD_METRIC])])
    assert report.recall.text() == "1/1 (100.0 %)"
    assert report.precision.text() == "1/1 (100.0 %)"
    assert report.evidence_recall.text() == "4/4 (100.0 %)"
    assert report.metric_accuracy.text() == "1/1 (100.0 %)"
    assert report.per_code == {"CIRCULAR_TRADING": (1, 0, 0)}
    assert "- none" in render_markdown(report)


def test_t_score_02_expected_finding_missing() -> None:
    case = score_case(cycle_label(), [], [GOOD_METRIC])
    assert (case.tp, case.fn, case.fp) == (0, 1, 0)
    assert case.misses[0].reason == "NOT_FOUND"
    report = score([(cycle_label(), [], [GOOD_METRIC])])
    assert report.recall.text() == "0/1 (0.0 %)"
    assert report.precision.text() == "n/a (0/0)"
    assert report.evidence_recall.text() == "0/4 (0.0 %)"
    assert "FN CIRCULAR_TRADING (NOT_FOUND" in render_markdown(report)


def test_t_score_03_extra_high_finding_is_a_false_positive() -> None:
    extra = ActualFinding("f9", "ROUND_TRIPPING", "HIGH", ("ev:AA0001:T:p009:r001",))
    case = score_case(cycle_label(), [cycle_finding(), extra], [])
    assert (case.tp, case.fp) == (1, 1)


def test_t_score_04_right_code_wrong_severity_is_a_near_miss_not_fp() -> None:
    case = score_case(cycle_label(), [cycle_finding(severity="MEDIUM")], [])
    assert (case.tp, case.fn, case.fp) == (0, 1, 0)
    assert case.misses[0].reason == "WRONG_SEVERITY"
    assert case.misses[0].finding_id == "f1"


def test_t_score_05_cycle_citing_three_of_four_edges_is_partial_evidence() -> None:
    case = score_case(cycle_label(), [cycle_finding(ids=CYCLE_IDS[:3])], [])
    assert case.misses[0].reason == "PARTIAL_EVIDENCE"
    assert case.misses[0].evidence_bp == 7500  # 3/4


def test_t_score_05b_gst_mismatch_needs_only_half_and_the_f_kind() -> None:
    label = CaseLabels(
        "A_genuine",
        1,
        (ExpectedFinding("GST_BANK_MISMATCH", "MEDIUM", CYCLE_IDS, ("F",)),),
    )
    half = ActualFinding("g1", "GST_BANK_MISMATCH", "MEDIUM", (GST_F, *CYCLE_IDS[:2]))
    assert score_case(label, [half], []).tp == 1
    no_f = ActualFinding("g1", "GST_BANK_MISMATCH", "MEDIUM", CYCLE_IDS[:2])
    assert score_case(label, [no_f], []).misses[0].reason == "MISSING_EV_KIND"


def test_t_score_06_flagged_noise_trap_is_a_false_positive() -> None:
    noise = ActualFinding("f5", "WINDOW_DRESSING", "LOW", ("ev:AA0001:T:p004:r001",))
    case = score_case(cycle_label(), [cycle_finding(), noise], [])
    assert case.fp == 1 and case.false_positives[0].code == "WINDOW_DRESSING"


def test_t_score_07_and_10_empty_inputs_give_na_never_100() -> None:
    report = score([(CaseLabels("empty", 1), [], [])])
    for rate in (report.recall, report.precision, report.evidence_recall, report.metric_accuracy):
        assert rate.tenths_of_percent is None
        assert rate.text().startswith("n/a")
    assert score([]).recall.text() == "n/a (0/0)"


def test_t_score_08_duplicate_findings_count_once() -> None:
    dup = [cycle_finding("f1"), cycle_finding("f2", severity="CRITICAL")]
    case = score_case(cycle_label(), dup, [])
    assert (case.tp, case.fp, case.duplicates_ignored) == (1, 0, ("f1",))
    # Findings without transaction evidence are never merged with each other.
    filings = [
        ActualFinding("m1", "MISSING_FILING", "HIGH", ()),
        ActualFinding("m2", "MISSING_FILING", "HIGH", ()),
    ]
    assert score_case(CaseLabels("x", 1), filings, []).fp == 2


def test_t_score_09_input_order_never_changes_the_report() -> None:
    cases = [
        (cycle_label(seed=s), [cycle_finding(f"f{s}")] if s % 2 else [], [GOOD_METRIC])
        for s in range(1, 9)
    ]
    expected = render_json(score(cases))
    for seed in range(5):
        shuffled = list(cases)
        random.Random(seed).shuffle(shuffled)
        assert render_json(score(shuffled)) == expected
    assert json.loads(expected)["recall"]["text"] == "4/8 (50.0 %)"


def test_t_score_11_unexpected_low_finding_is_listed_not_counted() -> None:
    low = ActualFinding("f7", "RELATED_PARTY", "LOW", ("ev:AA0001:T:p001:r099",))
    case = score_case(cycle_label(), [cycle_finding(), low], [])
    assert (case.fp, [f.finding_id for f in case.unexpected_low]) == (0, ["f7"])


def test_t_score_12_metric_checks() -> None:
    out_of_range = ActualMetric("CASH_DEPOSIT_SHARE", Decimal(2500), "OK")
    inconclusive = ActualMetric("CASH_DEPOSIT_SHARE", None, "INCONCLUSIVE")
    assert score_case(cycle_label(), [], [out_of_range]).metric_checks[0].reason == "OUT_OF_RANGE"
    assert score_case(cycle_label(), [], [inconclusive]).metric_checks[0].reason == "NOT_COMPUTED"
    assert score_case(cycle_label(), [], []).metric_checks[0].reason == "MISSING"
    by_period = cycle_label(
        expected_metric_ranges=(MetricRange("ABB", Decimal(10), Decimal(20), "2026-06"),)
    )
    metrics = [
        ActualMetric("ABB", Decimal(15), "OK", "2026-06"),
        ActualMetric("ABB", Decimal(99), "OK", "2026-07"),
    ]
    (check,) = score_case(by_period, [], metrics).metric_checks
    assert check.ok
    report = score([(cycle_label(), [], [out_of_range])])
    assert "metric CASH_DEPOSIT_SHARE OUT_OF_RANGE (value 2500, range 0..2000)" in render_markdown(
        report
    )


def test_t_score_13_holdout_seeds_are_refused_without_permission() -> None:
    assert select_seeds() == tuple(range(1, 21))
    assert select_seeds([3, 1, 3]) == (1, 3)
    with pytest.raises(ScoringInputError, match="hold-out"):
        select_seeds([1, 1005])
    assert select_seeds([1005], allow_holdout=True) == (1005,)


def test_t_score_14_bad_severity_and_rate_rounding() -> None:
    with pytest.raises(ScoringInputError):
        score_case(cycle_label(), [cycle_finding(severity="SEVERE")], [])
    assert Rate(2, 3).text() == "2/3 (66.7 %)"
    assert Rate(1, 8).tenths_of_percent == 125  # 12.5 % exactly
    assert Rate(1, 2000).tenths_of_percent == 0  # 0.05 % -> tie -> even 0
    assert Rate(3, 2000).tenths_of_percent == 2  # 0.15 % -> tie -> even 2
    mixed = score([(CaseLabels("real", 1, synthetic=False), [], [])])
    assert not mixed.synthetic_only
    assert render_markdown(mixed).startswith("# Accuracy benchmark\n")


def test_t_score_15_expectation_without_evidence_and_fp_in_the_report() -> None:
    # MISSING_FILING has no transaction evidence: the expectation needs only code and severity.
    label = CaseLabels(
        "C_hidden", 2, (ExpectedFinding("MISSING_FILING", "MEDIUM"),), ("CIRCULAR_TRADING",)
    )
    found = ActualFinding("m1", "MISSING_FILING", "HIGH", ())
    flagged = ActualFinding("c1", "CIRCULAR_TRADING", "MEDIUM", CYCLE_IDS)
    report = score([(label, [found, flagged], [])])
    assert report.per_code == {"CIRCULAR_TRADING": (0, 0, 1), "MISSING_FILING": (1, 0, 0)}
    assert report.evidence_recall.text() == "n/a (0/0)"
    assert "FP CIRCULAR_TRADING MEDIUM (c1)" in render_markdown(report)
    assert json.loads(render_json(report))["per_code"]["CIRCULAR_TRADING"] == {
        "tp": 0,
        "fn": 0,
        "fp": 1,
    }
