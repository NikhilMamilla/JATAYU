"""Scenario dry run: kernel values next to independent hand values, as a markdown table.

Owner: Sathwik. Spike code (never imported by src/). All data is synthetic.

Run in the dev container from the repo root (``data/`` is git-ignored, nothing is committed):

    for s in A_clean B_circular B_circular_single_account C_hidden_instruction; do
      python -m synthetic.generator --scenario $s --seed 1 --out data/scenario_dryrun
    done
    python spikes/sathwik/dryrun/compare.py data/scenario_dryrun

Exit status 1 if any kernel value differs from its hand value.
"""

from __future__ import annotations

import sys
from pathlib import Path

import hand_values
import kernel_values


def main(root: Path) -> int:
    print("| scenario | metric | kernel value | hand value | match |")
    print("|---|---|---|---|---|")
    mismatches = 0
    for case in sorted(p for p in root.iterdir() if p.is_dir()):
        scenario = case.name.removeprefix("SYN-CASE-").rsplit("-", 1)[0]
        kernel = kernel_values.kernel_values(case) | kernel_values.case_level_checks(case)
        hand = hand_values.hand_values(case) | hand_values.case_level_checks(case)
        for metric in hand:
            k, h = kernel.get(metric, "(missing)"), hand[metric]
            if h.startswith("n/a"):
                match = "n/a"
            else:
                match = "yes" if k == h else "NO"
                mismatches += match == "NO"
            print(f"| {scenario} | {metric} | {k} | {h} | {match} |")
    print(f"\nmismatches: {mismatches}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1] if len(sys.argv) > 1 else "data/scenario_dryrun")))
