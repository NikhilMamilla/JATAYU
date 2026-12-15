"""Committed label fixtures validate against the `ScenarioLabel` schema, and builder-produced
labels validate too (every label is produced by the generator, never by a detector)."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.labels import ScenarioLabel

LABELS_DIR = Path(__file__).resolve().parents[2] / "synthetic" / "labels"
COMMITTED_LABEL_FILES = sorted(LABELS_DIR.glob("*.json"))


def test_at_least_one_committed_label_exists() -> None:
    assert COMMITTED_LABEL_FILES, f"no committed label fixtures found in {LABELS_DIR}"


@pytest.mark.parametrize("path", COMMITTED_LABEL_FILES, ids=lambda p: p.name)
def test_committed_label_validates(path: Path) -> None:
    label = ScenarioLabel.model_validate_json(path.read_text(encoding="utf-8"))
    assert label.synthetic is True
    assert label.seed in range(1, 21), "committed labels must use a development seed (1-20)"


def test_builder_labels_validate(built_case: tuple[object, ScenarioLabel]) -> None:
    _, label = built_case
    assert ScenarioLabel.model_validate_json(label.model_dump_json()) == label


def test_committed_b_label_expects_gst_bank_mismatch_high() -> None:
    label = ScenarioLabel.model_validate_json(
        (LABELS_DIR / "B_circular_1.json").read_text(encoding="utf-8")
    )
    codes = {f.code: f.min_severity for f in label.expected_findings}
    assert codes == {"CIRCULAR_TRADING": "HIGH", "GST_BANK_MISMATCH": "HIGH"}
