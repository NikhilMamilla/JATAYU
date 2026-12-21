"""benchmarks.accuracy.run: run scenarios through the real graph and score them (W2-SW-11).

Owner: Sathwik. Design: docs/architecture/benchmarks/accuracy_report_design.md.

    python -m benchmarks.accuracy.run --seeds 1-20 --out-dir <dir> --date 2026-12-15 --commit <sha>

Each case: built in memory by `synthetic.scenarios`, seeded into an in-memory store with the same
helper the orchestrator tests use, run through `graph.run_once` with the active policy bundle to the
human gate, then read back through `StoreCaseReader`. No network, no LLM, no file but the two
reports. The clock is the tests' fixed clock (2026-12-02 20:00 UTC), so date rules are judged then.
Hold-out seeds 1000 to 1019 are refused (`scoring.select_seeds`).
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Final

from synthetic.generator.bundle import CaseBundle
from synthetic.labels.schema import ScenarioLabel
from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from benchmarks.accuracy.labels_adapter import NOT_SCORED, to_case_labels
from benchmarks.accuracy.recalc import NOT_RECALCULATED, recalculate
from benchmarks.accuracy.scoring import (
    ActualFinding,
    ActualMetric,
    BenchReport,
    ScoringInputError,
    render_markdown,
    score,
    select_seeds,
    to_dict,
)
from saakshya.contracts.findings import Finding
from saakshya.contracts.metrics import Metric
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.policy import PolicyResult
from saakshya.orchestrator import graph
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader

Builder = Callable[[int], tuple[CaseBundle, ScenarioLabel]]
SCENARIOS: Final[dict[str, Builder]] = {
    "A_clean": build_scenario_a,
    "B_circular": build_scenario_b,
    "B_circular_single_account": lambda seed: build_scenario_b(
        seed, include_related_statements=False
    ),
    "C_hidden_instruction": build_scenario_c,
}
RUN_NO: Final = 1
SCORED_AGENTS: Final = frozenset({"intake", "cash_flow", "fraud"})
"""Only the detecting agents' findings are scored. Policy, Credit-Risk, Structuring and Challenger
findings are consequences of a case, not detections: they are listed in the report, not scored."""

NOT_MEASURED: Final = (
    "Recall of ROUND_TRIPPING, REVERSAL_PATTERN and RELATED_PARTY: no scenario plants them (n/a).",
    "Recall of WINDOW_DRESSING: only its false positives are measured (absent on A).",
    "GST_BANK_MISMATCH: recall on B only (one planted shape, label since generator 0.6.1); "
    "false positives on A and C.",
    "Payer-name variants (generator 0.7.0): same-author, fixed schedules; INFLOW_CONCENTRATION "
    "on A and C is a lower bound, because POSSIBLE links never merge in the Cash-Flow path "
    "(decision 68).",
    "Real bank statements, real counterparty strings, real GST, ITR or financial documents.",
    "Hold-out seeds 1000 to 1019 (Nikhil, Week 4).",
    "The GST-3B and financial-statement parsers (their own tests, same-author layouts G1 and F1).",
    "LLM-written text and the CAM wording.",
)


@dataclass(frozen=True, slots=True)
class CaseRun:
    """What one case's run left in the store, plus its label."""

    scenario_id: str
    seed: int
    label: ScenarioLabel
    statements: tuple[BankStatement, ...]
    findings: tuple[Finding, ...]
    metrics: tuple[Metric, ...]
    policy_results: tuple[PolicyResult, ...]
    final_status: str


def run_case(scenario_id: str, seed: int, *, attempt: int = 1) -> CaseRun:
    """Run one case to the human gate in a fresh in-memory store. `attempt` only changes the run
    id (the consistency check runs the same case with fresh run ids)."""
    select_seeds([seed])  # refuses a hold-out seed
    if scenario_id not in SCENARIOS:
        raise ScoringInputError(f"unknown scenario {scenario_id!r}")
    bundle, label = SCENARIOS[scenario_id](seed)
    conn = db.connect_and_migrate(":memory:")
    try:
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id=f"req-{attempt}")
        graph.run_once(
            conn,
            clock,
            case_id=case_id,
            run_no=RUN_NO,
            run_id=f"RUN-{case_id}-{attempt:04d}",
            correlation_id=f"bench-{attempt}",
            policy_bundle=load_active_bundle(),
        )
        return _read(conn, scenario_id, seed, label, case_id)
    finally:
        conn.close()


def _read(
    conn: sqlite3.Connection, scenario_id: str, seed: int, label: ScenarioLabel, case_id: str
) -> CaseRun:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=RUN_NO)
    record = lifecycle.get_status(conn, case_id)
    return CaseRun(
        scenario_id=scenario_id,
        seed=seed,
        label=label,
        statements=reader.bank_statements(),
        findings=reader.findings(),
        metrics=reader.metrics(),
        policy_results=reader.policy_results(),
        final_status="MISSING" if record is None else str(record.status),
    )


def actual_findings(run: CaseRun) -> list[ActualFinding]:
    return [
        ActualFinding(f.finding_id, f.code, str(f.severity), tuple(f.ev_ids))
        for f in run.findings
        if str(f.agent) in SCORED_AGENTS
    ]


def not_scored(runs: Iterable[CaseRun]) -> list[tuple[str, str, str, str, int]]:
    """(scenario, agent, code, severity, count) of every finding outside `SCORED_AGENTS`."""
    counts: dict[tuple[str, str, str, str], int] = {}
    for r in runs:
        for f in r.findings:
            if str(f.agent) not in SCORED_AGENTS:
                key = (r.scenario_id, str(f.agent), f.code, str(f.severity))
                counts[key] = counts.get(key, 0) + 1
    return [(*key, n) for key, n in sorted(counts.items())]


def actual_metrics(run: CaseRun) -> list[ActualMetric]:
    return [
        ActualMetric(
            m.code, None if m.value is None else Decimal(m.value), str(m.status), m.period.label
        )
        for m in run.metrics
    ]


@dataclass(frozen=True, slots=True)
class RecalcCheck:
    scenario_id: str
    seed: int
    code: str
    recalculated: int | None
    stored: str | None
    result: str
    """MATCH, DIFFERENT, NOT_RECALCULATED (with the reason) or NOT_STORED."""
    reason: str = ""


def recalc_checks(run: CaseRun) -> list[RecalcCheck]:
    checks: list[RecalcCheck] = []
    for rc in recalculate(run.statements):
        stored = [m for m in run.metrics if m.code == rc.code and m.period.kind == "RANGE"]
        value = None if len(stored) != 1 or stored[0].value is None else str(stored[0].value)
        if rc.value is None:
            result, reason = "NOT_RECALCULATED", rc.reason
        elif len(stored) != 1:
            result, reason = "NOT_STORED", f"{len(stored)} RANGE rows"
        elif value is not None and Decimal(value) == rc.value:
            result, reason = "MATCH", ""
        else:
            result, reason = "DIFFERENT", ""
        checks.append(
            RecalcCheck(run.scenario_id, run.seed, rc.code, rc.value, value, result, reason)
        )
    return checks


@dataclass(frozen=True, slots=True)
class Meta:
    command: str
    date: str
    commit: str


def build_report(runs: Sequence[CaseRun], meta: Meta) -> tuple[str, str]:
    """(markdown, json) for the runs; deterministic for the same runs and meta."""
    ordered = sorted(runs, key=lambda r: (r.scenario_id, r.seed))
    bench: BenchReport = score(
        (to_case_labels(r.label), actual_findings(r), actual_metrics(r)) for r in ordered
    )
    checks = [c for r in ordered for c in recalc_checks(r)]
    unscored = not_scored(ordered)
    versions = sorted({r.label.generator_version for r in ordered})
    seeds = sorted({r.seed for r in ordered})
    scenarios = sorted({r.scenario_id for r in ordered})
    outcomes = [(r.scenario_id, r.seed, r.label.expected_outcome, r.final_status) for r in ordered]
    md = [
        "# W2-SW-11 accuracy report (SYNTHETIC data, development seeds only)",
        "",
        f"- Command: `{meta.command}`",
        f"- Date: {meta.date}; `integration` commit: {meta.commit}",
        f"- Generator version(s): {', '.join(versions)}",
        f"- Scenarios: {', '.join(scenarios)}; seeds: {_seed_text(seeds)}",
        "- Clock: 2026-12-02 20:00 UTC (the orchestrator tests' fixed clock)",
        "- Every number below is MEASURED by this command on synthetic data. Targets stay PROPOSED.",
        "",
        render_markdown(bench).replace("# Accuracy benchmark (SYNTHETIC data)\n", "## Scoring\n"),
        "## Findings not scored (agents outside Intake, Cash-Flow and Fraud), all seeds together",
        "| Scenario | Agent | Code | Severity | Count |",
        "|---|---|---|---|---|",
        *(f"| {s} | {a} | {c} | {sev} | {n} |" for s, a, c, sev, n in unscored),
        "",
        "## Independent recalculation (exact match required)",
        "| Scenario | Seed | Metric | Recalculated | Stored | Result |",
        "|---|---|---|---|---|---|",
        *(
            f"| {c.scenario_id} | {c.seed} | {c.code} | {_text(c.recalculated)} | {_text(c.stored)} "
            f"| {c.result}{' (' + c.reason + ')' if c.reason else ''} |"
            for c in checks
        ),
        "",
        "Not recalculated: "
        + "; ".join(f"{code} ({why})" for code, why in sorted(NOT_RECALCULATED.items())),
        "",
        "## Expected outcome and final status (listed, not scored)",
        "| Scenario | Seed | Expected outcome (label) | Final case status |",
        "|---|---|---|---|",
        *(f"| {s} | {seed} | {exp} | {got} |" for s, seed, exp, got in outcomes),
        "",
        "## Not measured",
        *(f"- {line}" for line in NOT_MEASURED),
        "- Label fields not scored: "
        + "; ".join(f"`{k}` ({v})" for k, v in sorted(NOT_SCORED.items())),
        "",
    ]
    data = to_dict(bench)
    data["meta"] = {
        "command": meta.command,
        "date": meta.date,
        "commit": meta.commit,
        "generator_versions": versions,
        "seeds": seeds,
        "scenarios": scenarios,
    }
    data["recalc"] = [
        {
            "scenario_id": c.scenario_id,
            "seed": c.seed,
            "code": c.code,
            "recalculated": c.recalculated,
            "stored": c.stored,
            "result": c.result,
            "reason": c.reason,
        }
        for c in checks
    ]
    data["not_scored"] = [
        {"scenario_id": s, "agent": a, "code": c, "severity": sev, "count": n}
        for s, a, c, sev, n in unscored
    ]
    data["outcomes"] = [
        {"scenario_id": s, "seed": seed, "expected": exp, "final_status": got}
        for s, seed, exp, got in outcomes
    ]
    return "\n".join(md), json.dumps(data, sort_keys=True, indent=2) + "\n"


def _text(value: object) -> str:
    return "-" if value is None else str(value)


def _seed_text(seeds: Sequence[int]) -> str:
    if seeds and seeds == list(range(seeds[0], seeds[-1] + 1)) and len(seeds) > 2:
        return f"{seeds[0]} to {seeds[-1]}"
    return ", ".join(str(s) for s in seeds)


def parse_seeds(text: str) -> tuple[int, ...]:
    """`1-20`, `1,3,5` or `7`; hold-out seeds are refused."""
    seeds: list[int] = []
    for part in text.split(","):
        start, _, end = part.strip().partition("-")
        if not start.isdigit() or (end and not end.isdigit()):
            raise ScoringInputError(f"bad seed list {text!r}")
        seeds.extend(range(int(start), int(end or start) + 1))
    return select_seeds(seeds)


def run_all(scenarios: Iterable[str], seeds: Iterable[int]) -> list[CaseRun]:
    return [run_case(s, seed) for s in scenarios for seed in seeds]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.accuracy.run")
    parser.add_argument("--seeds", default="1-20")
    parser.add_argument("--scenarios", default=",".join(SCENARIOS))
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--date", required=True, help="the run date, written in the header")
    parser.add_argument("--commit", required=True, help="the integration commit, for the header")
    args = parser.parse_args(argv)
    seeds = parse_seeds(args.seeds)
    scenarios = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    runs = run_all(scenarios, seeds)
    given = list(argv if argv is not None else sys.argv[1:])
    command = " ".join(["python -m benchmarks.accuracy.run", *given])
    markdown, data = build_report(runs, Meta(command, args.date, args.commit))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "accuracy_report.md").write_text(markdown, encoding="utf-8")
    (args.out_dir / "accuracy_report.json").write_text(data, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
