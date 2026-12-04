"""CLI: `python -m synthetic.generator --scenario B_circular --seed 7 --out data/fixtures/`.
Writes one JSON document per generated document plus `manifest.json` and `label.json` under
`<out>/<case_id>/`. See synthetic/README.md.

Owner: Nikhil.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

import structlog

from synthetic.generator.bundle import CaseBundle
from synthetic.labels import ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c

log = structlog.get_logger(__name__)

_BUILDERS: dict[str, Callable[[int], tuple[CaseBundle, ScenarioLabel]]] = {
    "A_clean": build_scenario_a,
    "B_circular": lambda seed: build_scenario_b(seed, include_related_statements=True),
    "B_circular_single_account": lambda seed: build_scenario_b(
        seed, include_related_statements=False
    ),
    "C_hidden_instruction": build_scenario_c,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m synthetic.generator")
    parser.add_argument("--scenario", required=True, choices=sorted(_BUILDERS))
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)

    bundle, label = _BUILDERS[args.scenario](args.seed)
    bundle.to_json_files(args.out)
    case_dir = args.out / bundle.case_id
    (case_dir / "label.json").write_text(label.model_dump_json(indent=2) + "\n", encoding="utf-8")
    log.info("synthetic_case_written", case_id=bundle.case_id, out_dir=str(case_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
