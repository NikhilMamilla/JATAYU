"""T-CAM-140..: CAM assembly (W2-SK-05 part 3): version number, counts, the insufficient-evidence
rule at its boundary, byte-identical output, and no second write when nothing changed."""

from __future__ import annotations

import pytest
from tests.cam.test_claims import runs  # noqa: F401  (module fixture)

from saakshya.agents.cam_writer.claims import ClaimInputs, build_claims
from saakshya.agents.cam_writer.planner import TEMPLATES
from saakshya.agents.cam_writer.writer import build_cam, limitations_for
from saakshya.contracts.cam import compute_cam_hash

pytestmark = pytest.mark.unit

TAMPERED = "About 5 lakh."  # a numeral: the verifier deletes any sentence built on it


def _tamper(*codes: str) -> dict[str, str]:
    return {**TEMPLATES, **dict.fromkeys(codes, TAMPERED)}


def test_t_cam_140_scenario_a_first_version(runs: dict[str, ClaimInputs]) -> None:  # noqa: F811
    inp = runs["A"]
    result = build_cam(inp, ())
    cam = result.version
    assert result.write and cam.version_no == 1 and cam.run_no == 1 and cam.case_id == inp.case_id
    assert cam.total_candidate_sentences == len(build_claims(inp))
    assert cam.deleted_count == 0 and len(cam.sentences) == cam.total_candidate_sentences
    assert not cam.insufficient_evidence and not cam.fallback_used
    assert cam.limitations == limitations_for(inp)  # A has the inflow check, so the extra line
    assert cam.cam_hash == compute_cam_hash(cam)


def test_t_cam_141_same_inputs_give_a_byte_identical_memo(runs: dict[str, ClaimInputs]) -> None:  # noqa: F811
    for name in ("A", "B", "C"):
        first = build_cam(runs[name], ()).version
        second = build_cam(runs[name], ()).version
        assert first.model_dump_json() == second.model_dump_json()
        assert first.cam_hash == second.cam_hash
    assert build_cam(runs["A"], ()).version.cam_hash != build_cam(runs["B"], ()).version.cam_hash


def test_t_cam_142_identical_facts_write_nothing_new_changed_facts_get_the_next_version(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    inp = runs["A"]
    v1 = build_cam(inp, ()).version
    again = build_cam(inp, (v1,))
    assert not again.write and again.version == v1  # replay: nothing new
    changed = [m.model_copy(update={"value": 1}) if m.code == "ABB" else m for m in inp.metrics]
    from dataclasses import replace

    v2 = build_cam(replace(inp, metrics=changed), (v1,))
    assert v2.write and v2.version.version_no == 2 and v2.version.cam_hash != v1.cam_hash
    v3 = build_cam(replace(inp, metrics=changed), (v1, v2.version))
    assert not v3.write  # the latest (v2) is identical to what we would write


def test_t_cam_143_insufficient_evidence_triggers_only_above_the_ratio(
    runs: dict[str, ClaimInputs],  # noqa: F811
) -> None:
    inp = runs["A"]
    total = len(build_claims(inp))
    allowed = total * 20 // 100  # the most deletions that stay within 20 %
    codes = ["CLAIM_ABB", "CLAIM_INFLOW_TREND", "CLAIM_CASH_SHARE", "CLAIM_BOUNCES", "CLAIM_DSCR"]
    assert 1 <= allowed < len(codes)
    within = build_cam(inp, (), templates=_tamper(*codes[:allowed])).version
    assert within.deleted_count == allowed and not within.insufficient_evidence
    assert within.total_candidate_sentences == total
    over = build_cam(inp, (), templates=_tamper(*codes[: allowed + 1])).version
    assert over.deleted_count == allowed + 1 and over.insufficient_evidence
    assert over.total_candidate_sentences == total + 1  # the incompleteness sentence is counted
    assert "Evidence for a complete verified memo was not available." in {
        s.rendered_text for s in over.sentences
    }
    assert len(over.sentences) == over.total_candidate_sentences - over.deleted_count


def test_t_cam_144_exactly_the_ratio_is_not_over_it(runs: dict[str, ClaimInputs]) -> None:  # noqa: F811
    inp = runs["A"]
    everything_deleted = build_cam(inp, (), templates={}, max_deleted_ratio_pct=100).version
    assert everything_deleted.deleted_count == everything_deleted.total_candidate_sentences
    assert not everything_deleted.insufficient_evidence  # 100 % is exactly the limit, not over it
    assert build_cam(inp, (), templates={}, max_deleted_ratio_pct=99).version.insufficient_evidence
