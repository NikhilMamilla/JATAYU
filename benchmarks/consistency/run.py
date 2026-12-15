"""benchmarks.consistency.run: the 5-run consistency check (W2-SW-11).

Owner: Sathwik. Design: docs/architecture/benchmarks/benchmark_design.md section 6 and
accuracy_report_design.md section 2, step 4.

    python -m benchmarks.consistency.run --seed 1 --runs 5 --out <file>

The same case runs N times, each in a fresh in-memory store with a fresh run id. What each run left
is reduced to a fingerprint:
- findings: id, code, severity, cited evidence ids;
- metrics: id, code, period, value, status;
- policy results: rule, outcome, value shown;
- the final case status.

A case is consistent only if every run's fingerprint equals the first run's. Every difference is
listed, never summarised away. No LLM runs in this graph today, so there is no wording to exclude.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from benchmarks.accuracy.run import SCENARIOS, CaseRun, run_case
from benchmarks.accuracy.scoring import Rate, ScoringInputError, select_seeds

Row = tuple[str, ...]
PARTS: Final = ("findings", "metrics", "policy_results", "final_status")


def fingerprint(run: CaseRun) -> dict[str, frozenset[Row]]:
    """What must be identical across runs, as sets of plain-text rows."""
    return {
        "findings": frozenset(
            (f.finding_id, f.code, str(f.severity), ",".join(f.ev_ids)) for f in run.findings
        ),
        "metrics": frozenset(
            (m.metric_id, m.code, m.period.label, str(m.value), str(m.status)) for m in run.metrics
        ),
        "policy_results": frozenset(
            (p.rule_id, str(p.outcome), p.value_shown) for p in run.policy_results
        ),
        "final_status": frozenset({(run.final_status,)}),
    }


@dataclass(frozen=True, slots=True)
class Difference:
    scenario_id: str
    seed: int
    run: int
    """1-based run number compared with run 1."""
    part: str
    only_in_run_1: tuple[Row, ...]
    only_in_this_run: tuple[Row, ...]


def compare(
    scenario_id: str, seed: int, prints: Sequence[dict[str, frozenset[Row]]]
) -> list[Difference]:
    """Every difference between run 1 and each later run, part by part."""
    diffs: list[Difference] = []
    first = prints[0]
    for number, other in enumerate(prints[1:], start=2):
        for part in PARTS:
            if first[part] != other[part]:
                diffs.append(
                    Difference(
                        scenario_id,
                        seed,
                        number,
                        part,
                        tuple(sorted(first[part] - other[part])),
                        tuple(sorted(other[part] - first[part])),
                    )
                )
    return diffs


def check(
    scenarios: Iterable[str],
    seed: int,
    runs: int,
    runner: Callable[..., CaseRun] = run_case,
) -> tuple[Rate, list[Difference]]:
    """(share of consistent cases, every difference) for `runs` runs of each scenario's case."""
    if runs < 2:
        raise ScoringInputError("a consistency check needs at least 2 runs")
    select_seeds([seed])
    names = list(scenarios)
    diffs: list[Difference] = []
    consistent = 0
    for name in names:
        prints = [fingerprint(runner(name, seed, attempt=n)) for n in range(1, runs + 1)]
        found = compare(name, seed, prints)
        consistent += not found
        diffs.extend(found)
    return Rate(consistent, len(names)), diffs


def render(rate: Rate, diffs: Sequence[Difference], seed: int, runs: int, command: str) -> str:
    lines = [
        "# Consistency check (SYNTHETIC data, development seed only)",
        "",
        f"- Command: `{command}`",
        f"- Seed {seed}, {runs} runs per case, each in a fresh store with a fresh run id.",
        f"- Cases identical across all runs: {rate.text()} (MEASURED). Target >= 95 % is PROPOSED.",
        "",
        "## Differences (always listed)",
    ]
    for d in diffs:
        lines.append(f"- {d.scenario_id}/seed {d.seed}, run {d.run} vs run 1, {d.part}:")
        lines.extend(f"  - only in run 1: {' | '.join(row)}" for row in d.only_in_run_1)
        lines.extend(f"  - only in run {d.run}: {' | '.join(row)}" for row in d.only_in_this_run)
    if not diffs:
        lines.append("- none")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.consistency.run")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--scenarios", default=",".join(SCENARIOS))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    scenarios = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    rate, diffs = check(scenarios, args.seed, args.runs)
    given = list(argv if argv is not None else sys.argv[1:])
    command = " ".join(["python -m benchmarks.consistency.run", *given])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(rate, diffs, args.seed, args.runs, command), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
