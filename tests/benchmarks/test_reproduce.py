"""T-REP-01..05: the reproducibility check (night build S4). Synthetic data, development seed 1."""

from __future__ import annotations

from pathlib import Path

import pytest
from benchmarks.accuracy.scoring import ScoringInputError
from benchmarks.consistency import reproduce
from benchmarks.consistency.reproduce import (
    CaseResult,
    Difference,
    check_case,
    clean,
    compare,
    render,
)

pytestmark = pytest.mark.unit
RUN = "RUN-SYN-CASE-X-0007"


def test_t_rep_01_ids_times_and_hashes_are_left_out_evidence_ids_are_kept() -> None:
    value = {
        "finding_id": "F-1",
        "created_at": "2026-12-02T20:00:00Z",
        "cam_hash": "0" * 64,
        "claim_ids": ["C-1"],
        "ev_ids": ["ev:AAAAAA:T:p001:r001"],
        "input_ev_ids": ["ev:AAAAAA:T:p001:r002"],
        "code": "CIRCULAR_TRADING",
        "summary": f"seen in {RUN}",
        "nested": [{"sentence_id": "S-1", "rendered_text": "text", "run_no": 1}],
    }
    assert clean(value, RUN) == {
        "code": "CIRCULAR_TRADING",
        "ev_ids": ["ev:AAAAAA:T:p001:r001"],
        "input_ev_ids": ["ev:AAAAAA:T:p001:r002"],
        "nested": [{"rendered_text": "text", "run_no": 1}],
        "summary": "seen in <run>",
    }


def _snap(**parts: tuple[str, ...]) -> dict[str, tuple[str, ...]]:
    base: dict[str, tuple[str, ...]] = dict.fromkeys(reproduce.PARTS, ())
    return {**base, **parts}


def test_t_rep_02_every_difference_is_listed_with_both_sides() -> None:
    first = _snap(findings=("a", "b"), final_status=("AWAITING_APPROVAL",))
    other = _snap(findings=("a", "c"), final_status=("AWAITING_APPROVAL",))
    assert compare("X", "restart", 3, first, other) == [
        Difference("X", "restart", 3, "findings", ("b",), ("c",))
    ]
    assert compare("X", "in memory", 2, first, first) == []


def test_t_rep_03_the_report_lists_differences_and_says_none_when_there_are_none() -> None:
    sizes = dict.fromkeys(reproduce.PARTS, 1)
    clean_result = CaseResult("A_clean", 10, 10, 10, sizes, ())
    text = render([clean_result], "python -m benchmarks.consistency.reproduce", "abc1234")
    assert "| A_clean | 10 of 10 | 10 of 10 |" in text
    assert "10 of 10 in-memory runs and 10 of 10 restart runs" in text
    assert "## Differences (always listed)\n- none\n" in text
    assert "## Not covered" in text
    diff = Difference("A_clean", "restart", 4, "memo", ("old",), ("new",))
    broken = CaseResult("A_clean", 10, 10, 9, sizes, (diff,))
    text = render([broken], "cmd", "abc1234")
    assert "- A_clean, restart run 4, memo:" in text
    assert "  - only in run 1: `old`" in text and "  - only in this run: `new`" in text


def test_t_rep_04_fewer_than_two_runs_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ScoringInputError):
        check_case("A_clean", 1, tmp_path)


@pytest.mark.parametrize("case", ["A_clean", "demo_talari_traders"])
def test_t_rep_05_two_runs_each_way_are_identical_and_the_restart_runs_use_files(
    case: str, tmp_path: Path
) -> None:
    result = check_case(case, 2, tmp_path)
    assert result.differences == ()
    assert (result.same_in_memory, result.same_after_restarts) == (2, 2)
    assert result.sizes["findings"] > 0 and result.sizes["metrics"] > 0
    assert result.sizes["policy_results"] > 0 and result.sizes["memo"] > 0
    assert result.sizes["proposal"] == 1 and result.sizes["risk_assessment"] == 1
    assert sorted(p.name for p in (tmp_path / case).iterdir() if p.suffix == ".db") == [
        "run-001.db",
        "run-002.db",
    ]
