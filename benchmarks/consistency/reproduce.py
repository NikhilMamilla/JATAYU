"""benchmarks.consistency.reproduce: same input, same output, also across a restart (night build S4).

Owner: Sathwik. Extends the 5-run check in ``run.py`` (which stays as it is).

    python -m benchmarks.consistency.reproduce --runs 10 --out docs/results/reproducibility.md

Each case runs ``--runs`` times in two ways, always with the same inputs and a fresh run id:

1. **In memory:** a fresh in-memory store per run (as ``run.py``).
2. **Restart:** a fresh SQLite *file* per run, closed and opened again between every step: load the case, close;
   open, queue the run, close; open, run the graph, close; open, read what it left, close. This is what an API or
   worker restart between the steps does to the store.

What each run left is compared with in-memory run 1, part by part: findings, metrics, policy results, objections,
risk assessment (the grade), the loan proposal, the memo (every sentence, its template and its text, and what it
cites) and the final status. Ids, times and hashes are left out (keys ending in ``_id``, ``_at`` or ``_hash``, and
the claim and sentence id lists); evidence ids are kept, because they are inputs. Any difference is listed in full and
is a bug to report, never summarised away.

Cases: the four benchmark scenarios (seed 1) and the two prepared demo cases built from them (Talari Traders,
Meruva Textiles). Palmora Agro, the third demo case, stops at Intake for a missing bank statement and is not built
here. Development seeds only; no LLM runs in this graph.
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from pydantic import BaseModel
from synthetic.demo import demo_bundle
from synthetic.generator.bundle import CaseBundle
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.orchestrator.conftest import FakeClock, seed_case_from_bundle

from benchmarks.accuracy.run import SCENARIOS
from benchmarks.accuracy.scoring import ScoringInputError, select_seeds
from saakshya.orchestrator import graph
from saakshya.orchestrator.policy_wiring import load_active_bundle
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader

SEED: Final = 1
RUN_NO: Final = 1
PARTS: Final = (
    "findings",
    "metrics",
    "policy_results",
    "objections",
    "risk_assessment",
    "proposal",
    "memo",
    "final_status",
)
DROPPED_KEYS: Final = frozenset(
    {"claim_ids", "rationale_claim_ids", "sentence_ids", "correlation_id"}
)
DROPPED_SUFFIXES: Final = ("_id", "_at", "_hash")

NOT_COVERED: Final = (
    "One seed (1) of each case. Other seeds are covered by the 280-case lab, which checks results, not sameness.",
    "Palmora Agro, the third demo case (it stops at Intake for a missing bank statement).",
    "A worker killed in the middle of a run: `tests/orchestrator/test_worker_process_kill9.py` covers that.",
    "Uploaded PDFs: these cases are loaded from the generator's parsed data, not read from files.",
    "LLM wording: no LLM runs in this graph.",
)
Snapshot = dict[str, tuple[str, ...]]
Builder = Callable[[], CaseBundle]


def _scenario(name: str) -> Builder:
    return lambda: SCENARIOS[name](SEED)[0]


CASES: Final[dict[str, Builder]] = {
    **{name: _scenario(name) for name in SCENARIOS},
    "demo_talari_traders": lambda: demo_bundle(build_scenario_b(SEED)[0], "Talari Traders"),
    "demo_meruva_textiles": lambda: demo_bundle(build_scenario_a(SEED)[0], "Meruva Textiles"),
}


def clean(value: Any, run_id: str) -> Any:
    """``value`` without ids, times and hashes; the run id inside any text becomes ``<run>``."""
    if isinstance(value, Mapping):
        return {
            k: clean(v, run_id)
            for k, v in sorted(value.items())
            if k not in DROPPED_KEYS and not k.endswith(DROPPED_SUFFIXES)
        }
    if isinstance(value, list | tuple):
        return [clean(v, run_id) for v in value]
    if isinstance(value, str):
        return value.replace(run_id, "<run>")
    return value


def _rows(models: Iterable[BaseModel | None], run_id: str) -> tuple[str, ...]:
    return tuple(
        sorted(
            json.dumps(clean(m.model_dump(mode="json"), run_id), sort_keys=True, ensure_ascii=False)
            for m in models
            if m is not None
        )
    )


def snapshot(conn: sqlite3.Connection, case_id: str, run_id: str) -> Snapshot:
    reader = StoreCaseReader(conn, case_id=case_id, run_no=RUN_NO)
    record = lifecycle.get_status(conn, case_id)
    return {
        "findings": _rows(reader.findings(), run_id),
        "metrics": _rows(reader.metrics(), run_id),
        "policy_results": _rows(reader.policy_results(), run_id),
        "objections": _rows(reader.objections(), run_id),
        "risk_assessment": _rows([reader.get_risk_assessment(case_id, RUN_NO)], run_id),
        "proposal": _rows(reader.proposals(), run_id),
        "memo": _rows(reader.cam_versions(), run_id),
        "final_status": ("MISSING" if record is None else str(record.status),),
    }


def _run_id(case_id: str, attempt: int) -> str:
    return f"RUN-{case_id}-{attempt:04d}"


def _run_graph(conn: sqlite3.Connection, clock: FakeClock, case_id: str, attempt: int) -> None:
    graph.run_once(
        conn,
        clock,
        case_id=case_id,
        run_no=RUN_NO,
        run_id=_run_id(case_id, attempt),
        correlation_id=f"repro-{attempt}",
        policy_bundle=load_active_bundle(),
    )


def in_memory(bundle: CaseBundle, attempt: int) -> Snapshot:
    conn = db.connect_and_migrate(":memory:")
    try:
        clock = FakeClock()
        case_id = seed_case_from_bundle(conn, clock, bundle)
        lifecycle.start_run(conn, clock, case_id, request_id=f"req-{attempt}")
        _run_graph(conn, clock, case_id, attempt)
        return snapshot(conn, case_id, _run_id(case_id, attempt))
    finally:
        conn.close()


def with_restarts(bundle: CaseBundle, attempt: int, folder: Path) -> Snapshot:
    """One run on a fresh database file, closed and opened again between every step."""
    path = str(folder / f"run-{attempt:03d}.db")
    clock = FakeClock()  # one clock across the restarts, as one machine's
    steps: list[Callable[[sqlite3.Connection], object]] = [
        lambda conn: seed_case_from_bundle(conn, clock, bundle),
        lambda conn: lifecycle.start_run(conn, clock, bundle.case_id, request_id=f"req-{attempt}"),
        lambda conn: _run_graph(conn, clock, bundle.case_id, attempt),
    ]
    conn = db.connect_and_migrate(path)
    try:
        steps[0](conn)
    finally:
        conn.close()
    for step in steps[1:]:
        conn = db.connect(path)
        try:
            step(conn)
        finally:
            conn.close()
    conn = db.connect(path)
    try:
        return snapshot(conn, bundle.case_id, _run_id(bundle.case_id, attempt))
    finally:
        conn.close()


@dataclass(frozen=True, slots=True)
class Difference:
    case: str
    mode: str
    run: int
    part: str
    only_in_run_1: tuple[str, ...]
    only_in_this_run: tuple[str, ...]


def compare(case: str, mode: str, run: int, first: Snapshot, other: Snapshot) -> list[Difference]:
    out: list[Difference] = []
    for part in PARTS:
        a, b = set(first[part]), set(other[part])
        if a != b:
            out.append(
                Difference(case, mode, run, part, tuple(sorted(a - b)), tuple(sorted(b - a)))
            )
    return out


@dataclass(frozen=True, slots=True)
class CaseResult:
    case: str
    runs: int
    same_in_memory: int
    """In-memory runs 2..N identical to run 1, plus run 1 itself."""
    same_after_restarts: int
    """Restart runs identical to in-memory run 1."""
    sizes: Mapping[str, int]
    """Rows per part in run 1, so an empty part is visible."""
    differences: tuple[Difference, ...]


def check_case(case: str, runs: int, folder: Path) -> CaseResult:
    if runs < 2:
        raise ScoringInputError("a reproducibility check needs at least 2 runs")
    select_seeds([SEED])
    bundle = CASES[case]()
    first = in_memory(bundle, 1)
    diffs: list[Difference] = []
    same_memory = 1
    for n in range(2, runs + 1):
        found = compare(case, "in memory", n, first, in_memory(bundle, n))
        same_memory += not found
        diffs.extend(found)
    same_restart = 0
    case_folder = folder / case
    case_folder.mkdir(parents=True, exist_ok=True)
    for n in range(1, runs + 1):
        found = compare(case, "restart", n, first, with_restarts(bundle, n, case_folder))
        same_restart += not found
        diffs.extend(found)
    sizes = {part: len(first[part]) for part in PARTS}
    return CaseResult(case, runs, same_memory, same_restart, sizes, tuple(diffs))


def render(results: Sequence[CaseResult], command: str, commit: str) -> str:
    runs = results[0].runs if results else 0
    total = sum(r.runs for r in results)
    lines = [
        "# Same input, same output (SYNTHETIC data, development seed 1)",
        "",
        f"- Command: `{command}`",
        f"- Commit: `{commit}`",
        f"- {runs} runs of each case in memory, and {runs} more on a database file that is closed and opened again "
        "between every step (load, queue, run, read). Each run has a fresh run id.",
        "- Compared with in-memory run 1: findings, metrics, policy results, objections, the risk assessment (grade), "
        "the loan proposal, the memo (every sentence, its template, its text and what it cites) and the final status. "
        "Ids, times and hashes are left out; evidence ids are kept.",
        "",
        "| Case | In memory: same as run 1 | After restarts: same as run 1 | Findings | Metrics | Rules | "
        "Objections | Memo versions |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in results:
        s = r.sizes
        lines.append(
            f"| {r.case} | {r.same_in_memory} of {r.runs} | {r.same_after_restarts} of {r.runs} | {s['findings']} | "
            f"{s['metrics']} | {s['policy_results']} | {s['objections']} | {s['memo']} |"
        )
    same = sum(r.same_in_memory for r in results)
    restarted = sum(r.same_after_restarts for r in results)
    lines += [
        "",
        f"In all: {same} of {total} in-memory runs and {restarted} of {total} restart runs gave exactly what run 1 "
        "gave (MEASURED).",
        "",
        "## Differences (always listed)",
    ]
    diffs = [d for r in results for d in r.differences]
    for d in diffs:
        lines.append(f"- {d.case}, {d.mode} run {d.run}, {d.part}:")
        lines.extend(f"  - only in run 1: `{row}`" for row in d.only_in_run_1)
        lines.extend(f"  - only in this run: `{row}`" for row in d.only_in_this_run)
    if not diffs:
        lines.append("- none")
    lines += ["", "## Not covered", *(f"- {item}" for item in NOT_COVERED)]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m benchmarks.consistency.reproduce")
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--cases", default=",".join(CASES))
    parser.add_argument("--commit", default="(not given)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    names = [c.strip() for c in args.cases.split(",") if c.strip()]
    unknown = [c for c in names if c not in CASES]
    if unknown:
        raise ScoringInputError(f"unknown cases: {unknown}")
    with tempfile.TemporaryDirectory(prefix="saakshya-repro-") as tmp:
        results = []
        for name in names:
            results.append(check_case(name, args.runs, Path(tmp)))
            done = results[-1]
            sys.stdout.write(
                f"{name}: {done.same_in_memory}/{done.runs} in memory, "
                f"{done.same_after_restarts}/{done.runs} after restarts\n"
            )
    given = list(argv if argv is not None else sys.argv[1:])
    command = " ".join(["python -m benchmarks.consistency.reproduce", *given])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render(results, command, args.commit), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
