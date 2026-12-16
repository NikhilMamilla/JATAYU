"""T-RUN-01..10: the W2-SW-11 runner through the real graph (accuracy_report_design.md 2)."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from benchmarks.accuracy.run import (
    SCENARIOS,
    Meta,
    actual_findings,
    build_report,
    main,
    not_scored,
    parse_seeds,
    recalc_checks,
    run_case,
)
from benchmarks.accuracy.scoring import ScoringInputError
from synthetic.generator import GENERATOR_VERSION

pytestmark = pytest.mark.unit

META = Meta("python -m benchmarks.accuracy.run --seeds 1", "2026-12-15", "test")


@pytest.mark.parametrize("scenario", sorted(SCENARIOS))
def test_t_run_01_recalculation_matches_the_stored_metrics_on_seed_1(scenario: str) -> None:
    # Acceptance of the recalculation: an independent calculator equals the agent exactly.
    checks = recalc_checks(run_case(scenario, 1))
    assert {c.code: c.result for c in checks} == {
        "ABB": "MATCH",
        "MONTHS_COVERED": "MATCH",
        "TOTAL_INFLOW": "MATCH",
        "TOTAL_OUTFLOW": "MATCH",
    }


def test_t_run_02_scenario_b_cycle_is_a_true_positive() -> None:
    markdown, data = build_report([run_case("B_circular", 1)], META)
    report = json.loads(data)
    assert report["per_code"]["CIRCULAR_TRADING"] == {"tp": 1, "fn": 0, "fp": 0}
    assert report["data"] == "synthetic"
    assert "## Misses (always listed)" in markdown


def test_t_run_03_only_detecting_agents_are_scored_the_rest_is_listed() -> None:
    run = run_case("B_circular", 1)
    scored = {f.code for f in actual_findings(run)}
    assert not any(code.startswith("POLICY_") for code in scored)
    listed = {(agent, code) for _s, agent, code, _sev, _n in not_scored([run])}
    assert ("policy", "POLICY_HARD_FAIL") in listed  # listed in the report, never dropped
    markdown, _ = build_report([run], META)
    assert "| B_circular | policy | POLICY_HARD_FAIL | CRITICAL | 1 |" in markdown


def test_t_run_04_the_report_is_deterministic_and_order_free() -> None:
    a, b = run_case("A_clean", 1), run_case("B_circular", 1)
    assert build_report([a, b], META) == build_report([b, a], META)
    assert build_report([a, b], META) == build_report([run_case("A_clean", 1), b], META)


def test_t_run_05_misses_are_listed_even_when_rates_look_good() -> None:
    markdown, data = build_report([run_case("C_hidden_instruction", 1)], META)
    # Measured 15 Dec 2026: the ingestion service has no scanner yet, so HIDDEN_TEXT is not raised.
    assert "FN HIDDEN_TEXT (NOT_FOUND" in markdown
    assert json.loads(data)["per_code"]["HIDDEN_TEXT"] == {"tp": 0, "fn": 1, "fp": 0}


@pytest.mark.parametrize(
    ("text", "seeds"), [("1-3", (1, 2, 3)), ("5", (5,)), ("2,1,2", (1, 2)), ("1-2,4", (1, 2, 4))]
)
def test_t_run_06_seed_lists(text: str, seeds: tuple[int, ...]) -> None:
    assert parse_seeds(text) == seeds


@pytest.mark.parametrize("text", ["1000", "999-1001", "a", "1-b", ""])
def test_t_run_07_hold_out_seeds_and_bad_lists_are_refused(text: str) -> None:
    with pytest.raises(ScoringInputError):
        parse_seeds(text)
    if text == "1000":
        with pytest.raises(ScoringInputError):
            run_case("A_clean", 1000)


def test_t_run_08_main_writes_markdown_and_json(tmp_path: Path) -> None:
    out = tmp_path / "report"
    code = main(
        [
            "--seeds",
            "1",
            "--scenarios",
            "A_clean",
            "--out-dir",
            str(out),
            "--date",
            "2026-12-15",
            "--commit",
            "abc1234",
        ]
    )
    assert code == 0
    markdown = (out / "accuracy_report.md").read_text(encoding="utf-8")
    data = json.loads((out / "accuracy_report.json").read_text(encoding="utf-8"))
    assert "Date: 2026-12-15; `integration` commit: abc1234" in markdown
    assert data["meta"]["seeds"] == [1] and data["meta"]["scenarios"] == ["A_clean"]
    with pytest.raises(ScoringInputError):
        main(
            [
                "--scenarios",
                "Z_unknown",
                "--seeds",
                "1",
                "--out-dir",
                str(out),
                "--date",
                "d",
                "--commit",
                "c",
            ]
        )


def test_t_run_09_every_run_is_labelled_with_its_generator_version() -> None:
    # The run carries the version it was generated with (0.6.0 for run 1, 0.6.1 since Nikhil's
    # label change #265); the header and the JSON print exactly that version.
    run = run_case("A_clean", 1)
    assert run.label.generator_version == GENERATOR_VERSION
    markdown, data = build_report([run], META)
    assert f"- Generator version(s): {GENERATOR_VERSION}" in markdown
    assert json.loads(data)["meta"]["generator_versions"] == [GENERATOR_VERSION]


def test_t_run_10_a_label_with_an_unknown_field_fails_the_run() -> None:
    from tests.benchmarks.test_labels_adapter import _LabelWithANewField

    run = run_case("A_clean", 1)
    extended = replace(run, label=_LabelWithANewField(**run.label.model_dump()))
    with pytest.raises(ScoringInputError, match="neither scored nor named"):
        build_report([extended], META)
