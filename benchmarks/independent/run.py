"""benchmarks.independent.run: the 14 independent cases through the real upload and the real worker, judged against
``expected.json`` (written and committed before the first run).

Owner: Sathwik (night build S2). Synthetic data only.

    python -m benchmarks.independent.run run OUT_DIR       one JSON line per case in OUT_DIR/results.jsonl
    python -m benchmarks.independent.run report OUT_DIR    docs/results/independent_benchmark.md from those lines
    python -m benchmarks.independent.run report OUT_DIR COMMIT REPORT NOTES
                                                           the same, into another report with other notes

Each run makes its own new database in a temporary folder and never opens another one. The path is the one an
officer's upload takes: create the case, one upload session per paper in chunks, finalise, start the run, let the
worker serve it, then read what it left. The rules for "right" are the ones in ``expected.json``; this file only
applies them, it never decides what a case should give.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Any, Final

from benchmarks.independent.documents import BUILDERS, Case
from saakshya.contracts.enums import DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store import db, lifecycle
from saakshya.store.case_reader import StoreCaseReader
from saakshya.store.clock import SystemClock
from saakshya.store.repos import bank_statements, risk_assessments

HERE: Final = Path(__file__).resolve().parent
EXPECTED: Final = HERE / "expected.json"
RESULTS: Final = "results.jsonl"
REPORT: Final = HERE.parents[1] / "docs" / "results" / "independent_benchmark.md"
NOTES: Final = HERE / "notes.md"
# Pending cases whose change has been merged, with the pull request that merged it. expected.json keeps its
# "pending" note as it was committed; its words "until it is merged" are met here, and the case is scored by
# the same rule from then on.
LANDED: Final = {"S2": "#442"}
ACTOR: Final = "independent-benchmark"
READ: Final = frozenset({"PARSED", "PARTIAL"})
REFUSED: Final = frozenset({"FAILED", "REJECTED"})
SENTENCE: Final = "Built by the same team. Constructed documents, not real bank files. 14 cases is a small sample."


def expected() -> dict[str, dict[str, Any]]:
    data = json.loads(EXPECTED.read_text(encoding="utf-8"))
    return {c["id"]: c for c in data["cases"]}


def _documents(conn: sqlite3.Connection, case_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT d.doc_type, p.parse_status, p.error_code FROM document_profiles p "
        "JOIN documents d ON d.doc_id = p.doc_id WHERE p.case_id = ? AND p.run_no = 1 "
        "ORDER BY d.doc_type, p.parse_status",
        (case_id,),
    ).fetchall()
    return [{"slot": r[0], "status": r[1], "error": r[2]} for r in rows]


def facts(conn: sqlite3.Connection, case_id: str) -> dict[str, Any]:
    """What the run left, in plain values: the judge reads only these."""
    reader = StoreCaseReader(conn, case_id=case_id, run_no=1)
    risk = risk_assessments.get_risk_assessment(conn, case_id, 1)
    record = lifecycle.get_status(conn, case_id)
    return {
        "status": record.status.value if record else None,
        "grade": risk.grade.value if risk else None,
        "findings": sorted(
            f"{f.agent.value}:{f.code}:{f.severity.value}" for f in reader.findings()
        ),
        "objections": sorted({o.code for o in reader.objections()}),
        "policy": {p.rule_id: str(p.outcome) for p in reader.policy_results()},
        "documents": _documents(conn, case_id),
        "bank_statements": len(bank_statements.list_bank_statements(conn, case_id, 1)),
    }


def judge(case: dict[str, Any], got: dict[str, Any]) -> tuple[str, str]:
    """(verdict, reason). Verdict: right, wrong or pending. Applies the case's rule from expected.json."""
    rule = case["should"]
    codes = {f.split(":")[1] for f in got["findings"]} | set(got["objections"])
    if rule == "LEFT_ALONE":
        unread = [d["slot"] for d in got["documents"] if d["status"] not in READ]
        serious = [
            f
            for f in got["findings"]
            if f.startswith("fraud:") and f.endswith((":HIGH", ":CRITICAL"))
        ]
        ok = not unread and not serious
        why = "left alone" if ok else f"not read: {unread}; serious fraud findings: {serious}"
    elif rule == "CAUGHT":
        hit = sorted(codes & set(case["codes"]))
        ok, why = bool(hit), (f"caught by {', '.join(hit)}" if hit else "missed")
    elif rule == "REFUSED":
        docs = [d for d in got["documents"] if d["slot"] == case["document"]]
        refused = bool(docs) and all(
            d["status"] in REFUSED and d["error"] == case["error_code"] for d in docs
        )
        ok = refused and got["bank_statements"] == 0
        why = f"{case['document']}: {docs}; bank statements stored: {got['bank_statements']}"
    elif rule == "NOT_PASS":
        outcome = got["policy"].get(case["rule_id"])
        ok, why = outcome != "PASS", f"{case['rule_id']}: {outcome}"
    else:  # pragma: no cover - expected.json names only the rules above
        raise ValueError(f"unknown rule {rule!r}")
    if case.get("pending"):
        if case.get("id") not in LANDED:
            return "pending", why
        why += f" (scored: the change it waited for was merged in {LANDED[case['id']]})"
    return ("right" if ok else "wrong"), why


def _upload(uploads: Any, case_id: str, built: Case) -> None:
    for paper in built.papers:
        session = uploads.create_session(
            case_id=case_id,
            slot=DocType(paper.slot),
            expected_size_bytes=len(paper.pdf),
            expected_sha256=hashlib.sha256(paper.pdf).hexdigest(),
            actor_user_id=ACTOR,
            bank_slot=BankSlot.parse(
                role=paper.role or "APPLICANT",
                account_type="CURRENT",
                holder=paper.holder,
                bank_ifsc="SYNB0000412",
            )
            if paper.holder
            else None,
        )
        size = session.chunk_size_bytes
        for i in range(session.chunk_count):
            piece = paper.pdf[i * size : (i + 1) * size]
            uploads.accept_chunk(session.session_id, i, piece, hashlib.sha256(piece).hexdigest())
        uploads.finalise(session.session_id, actor_user_id=ACTOR, request_id="req-independent")


def run(out: Path, only: list[str] | None = None) -> None:
    out.mkdir(parents=True, exist_ok=True)
    cases = expected()
    folder = Path(tempfile.mkdtemp(prefix="saakshya-independent-"))
    env = {
        **os.environ,
        "SAAKSHYA_DB_PATH": str(folder / "independent.db"),
        "SAAKSHYA_ORIGINALS_DIR": str(folder / "originals"),
    }
    clock = SystemClock()
    conn = db.connect_and_migrate(str(folder / "independent.db"))
    uploads = ingestion_wiring.upload_service_from_env(env, clock)
    assert uploads is not None
    port = ingestion_wiring.ingest_port_from_env(conn, clock, env)
    for case_id in only or list(BUILDERS):
        started, built = time.monotonic(), BUILDERS[case_id]()
        record = lifecycle.create_case(
            conn,
            clock,
            applicant_name=built.business.name.title(),
            created_by=ACTOR,
            synthetic=True,
            request_id=f"req-{case_id}",
        )
        _upload(uploads, record.case_id, built)
        lifecycle.start_run(conn, clock, record.case_id, request_id=f"req-run-{case_id}")
        main.serve(
            conn, clock, main.prepare(), until_idle=True, worker_id="independent", ingest=port
        )
        got = facts(conn, record.case_id)
        verdict, why = judge(cases[case_id], got)
        line = {
            "id": case_id,
            "verdict": verdict,
            "why": why,
            **got,
            "seconds": round(time.monotonic() - started),
        }
        with (out / RESULTS).open("a", encoding="utf-8") as f_out:
            f_out.write(json.dumps(line, ensure_ascii=False) + "\n")
        sys.stdout.write(f"{case_id}: {verdict} ({why})\n")


def saved(out: Path) -> dict[str, dict[str, Any]]:
    lines = (out / RESULTS).read_text(encoding="utf-8").splitlines()
    return {r["id"]: r for r in map(json.loads, lines) if r}  # a later line for a case wins


GOT_WORDS: Final = {"right": "Right", "wrong": "Wrong", "pending": "Pending (not scored)"}


def render(
    results: dict[str, dict[str, Any]],
    commit: str,
    notes: str = "",
    title: str = "Independent document benchmark (14 cases)",
) -> str:
    cases = expected()
    lines = [
        f"# {title}",
        "",
        SENTENCE,
        "",
        f"- Commit: `{commit}`. Command: `python -m benchmarks.independent.run run <dir>`, then `report <dir>`.",
        "- The documents are drawn by `benchmarks/independent/documents.py`, with its own layouts. It imports nothing "
        "from our generator, its renderers, the lab or the scenarios (a test fails if it does).",
        "- What each case should give was committed in `benchmarks/independent/expected.json` before the first run. "
        "It was not changed afterwards.",
        "- Every paper went through the real upload (chunks, finalise) and the real worker, as an officer's would.",
        "",
        "| Case | What was planted | Expected | Got | Result |",
        "|---|---|---|---|---|",
    ]
    tally: Counter[tuple[str, str]] = Counter()
    for case_id, case in cases.items():
        got = results.get(case_id)
        verdict = got["verdict"] if got else "not run"
        tally[(case["group"], verdict)] += 1
        want = case["should"] + (f" ({', '.join(case['codes'])})" if case.get("codes") else "")
        if case.get("expected_miss"):
            want += "; we expected to miss it"
        lines.append(
            f"| {case_id} {case['title']} | {case['planted']} | {want} | "
            f"{got['why'] if got else 'not run'} | {GOT_WORDS.get(verdict, verdict)} |"
        )
    groups = ["honest", "fraud", "changed_papers", "safety"]
    lines += ["", "## Totals", "", "| Group | Right | Wrong | Pending |", "|---|---|---|---|"]
    for g in groups:
        lines.append(
            f"| {g.replace('_', ' ')} | {tally[(g, 'right')]} | {tally[(g, 'wrong')]} | {tally[(g, 'pending')]} |"
        )
    right = sum(v for (_, verdict), v in tally.items() if verdict == "right")
    scored = sum(v for (_, verdict), v in tally.items() if verdict in ("right", "wrong"))
    lines += [
        "",
        f"In all: {right} of {scored} scored cases right. Pending cases are run and listed, not scored.",
        "",
        "## Each case in full",
        "",
    ]
    for case_id in cases:
        got = results.get(case_id)
        if not got:
            continue
        docs = ", ".join(
            f"{d['slot']} {d['status']}" + (f" {d['error']}" if d["error"] else "")
            for d in got["documents"]
        )
        lines += [
            f"- **{case_id}**: status {got['status']}, grade {got['grade']}, {got['seconds']} s.",
            f"  - Findings: {', '.join(got['findings']) or 'none'}.",
            f"  - Objections: {', '.join(got['objections']) or 'none'}.",
            f"  - Documents: {docs}.",
        ]
    if notes.strip():
        # Written by hand after the run; they explain results and never change a verdict.
        lines += ["", "## Notes written after the run", "", notes.strip()]
    return "\n".join(lines) + "\n"


def title_for(report: Path) -> str:
    """The report's heading; a file named ``..._run2.md`` says "run 2"."""
    title = "Independent document benchmark (14 cases)"
    number = re.search(r"_run(\d+)$", report.stem)
    return f"{title}, run {number.group(1)}" if number else title


def main_cli(argv: list[str]) -> int:
    if len(argv) >= 2 and argv[0] == "run":
        run(Path(argv[1]), argv[2].split(",") if len(argv) > 2 else None)
        return 0
    if len(argv) >= 2 and argv[0] == "report":
        commit = argv[2] if len(argv) > 2 else "(not given)"
        report = Path(argv[3]) if len(argv) > 3 else REPORT
        notes_file = Path(argv[4]) if len(argv) > 4 else NOTES
        notes = notes_file.read_text(encoding="utf-8") if notes_file.exists() else ""
        report.write_text(
            render(saved(Path(argv[1])), commit, notes, title_for(report)), encoding="utf-8"
        )
        return 0
    sys.stderr.write(__doc__ or "")
    return 2


if __name__ == "__main__":
    raise SystemExit(main_cli(sys.argv[1:]))
