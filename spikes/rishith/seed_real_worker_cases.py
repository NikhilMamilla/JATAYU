"""Demo and browser-run helper: complete scenarios A, B and C with the REAL worker in a throw-away store file.

TEST INPUT, labelled: the documents are loaded with `seed_case_from_bundle`, not uploaded. Synthetic data only.
Run in the dev container from the repo root; the file must live under `data/` (git-ignored):
    PYTHONPATH=.:src python spikes/rishith/seed_real_worker_cases.py seed data/demo-rw.db
    PYTHONPATH=.:src python spikes/rishith/seed_real_worker_cases.py work data/demo-rw.db
`seed` starts a fresh file with CASE-RW-A, B, C, CASE-RW-N (A without its bank statement) and CASE-RW-I (A, whose
worker went silent, so the sweeper abandoned the job and the case is INTERRUPTED), and prints what the officer will see.
Each case carries a made-up business name (`DEMO_NAMES`); the case ids and the results do not depend on it.
`work` runs the worker loop once more until the queue is empty (after a run was started from the screen).
"""

import sys
from collections import Counter
from datetime import timedelta
from pathlib import Path

from synthetic.scenarios import build_scenario_a, build_scenario_b, build_scenario_c
from tests.orchestrator.conftest import seed_case_from_bundle

from saakshya.orchestrator import main
from saakshya.store import db, jobs, lifecycle
from saakshya.store.clock import SystemClock
from saakshya.store.repos import objections, risk_assessments


def _show(conn, case_id: str) -> None:  # type: ignore[no-untyped-def]
    record = lifecycle.get_status(conn, case_id)
    if record is None:
        print(f"{case_id}: missing")
        return
    run_no = record.current_run_no or 0
    grade = risk_assessments.get_risk_assessment(conn, case_id, run_no)
    opened = Counter(
        o.code for o in objections.list_objections(conn, case_id, run_no) if o.status == "OPEN"
    )
    points = f"grade {grade.grade} {grade.score_points}/100" if grade else "no grade"
    print(
        f"{case_id}: run {run_no} {record.status.value}; {points}; open objections {dict(opened)}"
    )


# Made-up names for the demo screens only. Case ids and every result stay the same as with the default names.
DEMO_NAMES = {
    "A": "Meruva Textiles",
    "B": "Talari Traders",
    "C": "Sonvara Foods",
    "N": "Palmora Agro",
    "I": "Arkotti Tools",
}

mode, path = sys.argv[1], Path(sys.argv[2])
if mode not in ("seed", "work") or path.parts[0] != "data":
    raise SystemExit("usage: seed_real_worker_cases.py seed|work data/<file>.db")
clock = SystemClock()
if mode == "seed":
    path.parent.mkdir(exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        Path(str(path) + suffix).unlink(missing_ok=True)
conn = db.connect_and_migrate(str(path))
if mode == "seed":
    interrupted = seed_case_from_bundle(
        conn, clock, build_scenario_a(1)[0], case_id="CASE-RW-I", applicant_name=DEMO_NAMES["I"]
    )
    lifecycle.start_run(conn, clock, interrupted, request_id="req-rw-I", max_job_attempts=1)
    with db.transaction(conn):
        jobs.claim_next(conn, worker_id="worker-gone", at=clock.now())
    with db.transaction(conn):  # the real sweep, told that two minutes have passed
        later = clock.now() + timedelta(seconds=120)
        jobs.sweep_abandoned(conn, at=later, abandoned_after_s=60, max_attempts=1)
    for name, builder in (
        ("A", build_scenario_a),
        ("B", build_scenario_b),
        ("C", build_scenario_c),
    ):
        seed_case_from_bundle(
            conn,
            clock,
            builder(1)[0],
            case_id=f"CASE-RW-{name}",
            applicant_name=DEMO_NAMES[name],
        )
        lifecycle.start_run(conn, clock, f"CASE-RW-{name}", request_id=f"req-rw-{name}")
    no_statement = build_scenario_a(1)[0]
    no_statement.bank_statements.clear()
    seed_case_from_bundle(
        conn, clock, no_statement, case_id="CASE-RW-N", applicant_name=DEMO_NAMES["N"]
    )
    lifecycle.start_run(conn, clock, "CASE-RW-N", request_id="req-rw-N")
ran = main.serve(conn, clock, main.prepare(), until_idle=True, worker_id="worker-browser-run")
print(f"the real worker ran {ran} job(s)")
for name in "ABCNI":
    _show(conn, f"CASE-RW-{name}")
conn.close()
