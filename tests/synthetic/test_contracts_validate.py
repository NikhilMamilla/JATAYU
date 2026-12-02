"""Every generated object validates against the frozen contracts (construction itself raises
on an invalid object), and the rendered JSON files and labels round-trip identically."""

from __future__ import annotations

import json
from pathlib import Path

from synthetic.generator.bundle import CaseBundle
from synthetic.labels import ScenarioLabel


def test_every_document_has_a_parsed_model(built_case: tuple[CaseBundle, ScenarioLabel]) -> None:
    bundle, _ = built_case
    assert bundle.documents, "scenario produced no documents"
    for doc in bundle.documents:
        assert bundle.model_for(doc.doc_id) is not None


def test_rendered_json_round_trips(
    built_case: tuple[CaseBundle, ScenarioLabel], tmp_path: Path
) -> None:
    bundle, _ = built_case
    manifest = bundle.to_json_files(tmp_path)
    assert set(manifest) == {d.doc_id for d in bundle.documents}
    for doc_id, rel_path in manifest.items():
        payload = json.loads((tmp_path / rel_path).read_text(encoding="utf-8"))
        assert payload["synthetic"] is True
        assert payload["document"]["doc_id"] == doc_id


def test_scenario_label_round_trips(built_case: tuple[CaseBundle, ScenarioLabel]) -> None:
    _, label = built_case
    dumped = label.model_dump_json()
    assert ScenarioLabel.model_validate_json(dumped) == label
