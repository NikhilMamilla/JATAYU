"""T-CNS-01..05: the 5-run consistency check (benchmark_design.md 6)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from benchmarks.accuracy.run import CaseRun, run_case
from benchmarks.accuracy.scoring import ScoringInputError
from benchmarks.consistency.run import check, compare, fingerprint, main, render

pytestmark = pytest.mark.unit


def test_t_cns_01_five_real_runs_of_a_are_identical() -> None:
    rate, diffs = check(["A_clean"], 1, 5)
    assert rate.text() == "1/1 (100.0 %)" and diffs == []


def test_t_cns_02_a_changed_run_is_listed_part_by_part() -> None:
    base = run_case("B_circular", 1)
    changed = replace(base, findings=base.findings[1:], final_status="APPROVED")
    diffs = compare("B_circular", 1, [fingerprint(base), fingerprint(base), fingerprint(changed)])
    assert [(d.run, d.part) for d in diffs] == [(3, "findings"), (3, "final_status")]
    assert diffs[0].only_in_run_1 and not diffs[0].only_in_this_run
    assert diffs[1].only_in_this_run == (("APPROVED",),)


def test_t_cns_03_an_inconsistent_case_lowers_the_rate_and_is_rendered() -> None:
    base = run_case("A_clean", 1)
    calls: list[int] = []

    def flaky(name: str, seed: int, *, attempt: int) -> CaseRun:
        calls.append(attempt)
        return base if attempt < 3 else replace(base, final_status="FAILED")

    rate, diffs = check(["A_clean"], 1, 4, runner=flaky)
    assert calls == [1, 2, 3, 4]
    assert rate.text() == "0/1 (0.0 %)" and {d.run for d in diffs} == {3, 4}
    text = render(rate, diffs, 1, 4, "cmd")
    assert "only in run 3: FAILED" in text and "MEASURED" in text and "PROPOSED" in text


@pytest.mark.parametrize(("seed", "runs"), [(1, 1), (1000, 5)])
def test_t_cns_04_one_run_or_a_hold_out_seed_is_refused(seed: int, runs: int) -> None:
    with pytest.raises(ScoringInputError):
        check(["A_clean"], seed, runs)


def test_t_cns_05_main_writes_the_report(tmp_path: Path) -> None:
    out = tmp_path / "consistency.md"
    assert main(["--seed", "1", "--runs", "2", "--scenarios", "A_clean", "--out", str(out)]) == 0
    text = out.read_text(encoding="utf-8")
    assert "Cases identical across all runs: 1/1 (100.0 %)" in text and "- none" in text
