"""T-CAM-150..: the inflow concentration limitation line (Priority A, Nikhil 15 Dec).

The line appears only when the case has an INFLOW_CONCENTRATION metric or a POL-CON-001 result.
Nothing else in the memo changes: sentences, figures and evidence ids are the same with or
without the line."""

from __future__ import annotations

from dataclasses import replace

import pytest
from tests.cam.test_claims import runs  # noqa: F401  (module fixture)

from saakshya.agents.cam_writer import writer
from saakshya.agents.cam_writer.claims import ClaimInputs
from saakshya.agents.cam_writer.writer import (
    INFLOW_LIMITATION,
    LIMITATIONS,
    build_cam,
    limitations_for,
)

pytestmark = pytest.mark.unit

METRIC = "INFLOW_CONCENTRATION"
RULE = "POL-CON-001"


def _without_both(inp: ClaimInputs) -> ClaimInputs:
    return replace(
        inp,
        metrics=[m for m in inp.metrics if m.code != METRIC],
        policy_results=[r for r in inp.policy_results if r.rule_id != RULE],
    )


def test_t_cam_150_the_line_says_lower_bound_and_what_happens_without_payer_names() -> None:
    text = INFLOW_LIMITATION.lower()
    assert "too low" in text and "payer" in text
    assert "no payer name can be read" in text and "stays unknown" in text
    assert "uploaded statement gives no" not in text  # uploaded statements do give payer names now


def test_t_cam_151_the_line_has_no_digit_and_is_plain_ascii() -> None:
    """A limitation is read by an officer, but the memo's own rule is no numerals in prose."""
    assert INFLOW_LIMITATION.isascii() and not any(ch.isdigit() for ch in INFLOW_LIMITATION)
    assert len(INFLOW_LIMITATION) <= 300


def test_t_cam_152_it_appears_after_the_three_existing_lines_when_the_case_has_the_metric_or_the_rule(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    inp = runs["A"]
    assert any(m.code == METRIC for m in inp.metrics) or any(
        r.rule_id == RULE for r in inp.policy_results
    )
    assert limitations_for(inp) == (*LIMITATIONS, INFLOW_LIMITATION)
    assert build_cam(inp, ()).version.limitations == (*LIMITATIONS, INFLOW_LIMITATION)


def test_t_cam_153_metric_alone_or_rule_alone_is_enough(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    inp = runs["A"]
    only_metric = replace(inp, policy_results=[r for r in inp.policy_results if r.rule_id != RULE])
    only_rule = replace(inp, metrics=[m for m in inp.metrics if m.code != METRIC])
    assert any(m.code == METRIC for m in only_metric.metrics)
    assert any(r.rule_id == RULE for r in only_rule.policy_results)
    assert limitations_for(only_metric)[-1] == INFLOW_LIMITATION
    assert limitations_for(only_rule)[-1] == INFLOW_LIMITATION


def test_t_cam_154_neither_means_the_three_base_lines_only(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    for name in ("A", "B", "C"):
        inp = _without_both(runs[name])
        assert limitations_for(inp) == LIMITATIONS
        assert build_cam(inp, ()).version.limitations == LIMITATIONS


def test_t_cam_155_only_the_limitations_change_no_sentence_figure_or_evidence_id(
    runs: dict[str, ClaimInputs],  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for name in ("A", "B", "C"):
        inp = runs[name]
        with_line = build_cam(inp, ()).version
        monkeypatch.setattr(writer, "limitations_for", lambda _inp: LIMITATIONS)
        without = build_cam(inp, ()).version
        monkeypatch.undo()
        assert with_line.sentences == without.sentences
        assert with_line.deleted_count == without.deleted_count
        assert with_line.total_candidate_sentences == without.total_candidate_sentences
        assert with_line.limitations[:3] == without.limitations == LIMITATIONS
        assert with_line.cam_hash != without.cam_hash  # the hash covers the limitations


def test_t_cam_156_the_line_is_added_once_and_the_memo_stays_deterministic(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    for name in ("A", "B", "C"):
        first = build_cam(runs[name], ()).version
        second = build_cam(runs[name], ()).version
        assert first.model_dump_json() == second.model_dump_json()
        assert first.limitations.count(INFLOW_LIMITATION) == 1
