"""JSON-schema snapshot tests for every public contract model (master.md 177, W1-10/CCR-003
section D's schedule). NON-BLOCKING until the v1.0 freeze (W1-06, Sun 6 Dec — not yet
performed, see `STATUS.md`): marked `contract_snapshot`, excluded from `make check`'s
`test-unit` (`Makefile`), run instead by its own CI step
(`.github/workflows/ci.yml`) that is allowed to fail. At the freeze, making these blocking is
removing that allowance, not changing anything here.

Regenerate after a deliberate, CCR-backed contract change:
    docker compose -f docker/docker-compose.yml run --rm -e SAAKSHYA_UPDATE_SNAPSHOTS=1 dev \
        pytest tests/contracts/test_contract_snapshots.py
then review every diff under `tests/contracts/snapshots/` before committing, and reference the
CCR in the commit message (architecture.md 142: "after v1.0 each accepted CCR means a semver
bump and an updated JSON-schema snapshot test in the same PR").
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from pydantic import BaseModel

import saakshya.contracts as contracts

pytestmark = pytest.mark.contract_snapshot

SNAPSHOTS_DIR = Path(__file__).parent / "snapshots"


def _public_models() -> dict[str, type[BaseModel]]:
    """Every `pydantic.BaseModel` subclass `saakshya.contracts` exports publicly — not enums,
    functions, Protocols, or the plain `AgentContext` dataclass."""
    models: dict[str, type[BaseModel]] = {}
    for name in contracts.__all__:
        obj = getattr(contracts, name)
        if isinstance(obj, type) and issubclass(obj, BaseModel):
            models[name] = obj
    return models


def _schema_text(model: type[BaseModel]) -> str:
    return json.dumps(model.model_json_schema(), indent=2, sort_keys=True, ensure_ascii=True) + "\n"


@pytest.mark.parametrize("name", sorted(_public_models()), ids=lambda n: n)
def test_model_schema_matches_snapshot(name: str) -> None:
    model = _public_models()[name]
    current = _schema_text(model)
    snapshot = SNAPSHOTS_DIR / f"{name}.json"
    if os.environ.get("SAAKSHYA_UPDATE_SNAPSHOTS") == "1":
        SNAPSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        snapshot.write_text(current, encoding="utf-8")
    assert snapshot.exists(), (
        f"snapshot missing for {name}: run with SAAKSHYA_UPDATE_SNAPSHOTS=1 (see module docstring)"
    )
    assert current == snapshot.read_text(encoding="utf-8"), (
        f"{name}'s JSON schema changed. If deliberate and CCR-backed, regenerate the snapshot "
        "(see module docstring), review the diff, and reference the CCR in the commit message."
    )


def test_every_public_model_has_a_snapshot_file() -> None:
    """Catches a model added to `contracts.__all__` with no snapshot generated for it yet."""
    missing = [name for name in _public_models() if not (SNAPSHOTS_DIR / f"{name}.json").exists()]
    assert not missing, f"no snapshot yet for: {missing} (see module docstring)"
