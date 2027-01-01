"""How long one demo case takes, from its first upload to AWAITING_APPROVAL. Synthetic data only.

    PYTHONPATH=.:src python -m benchmarks.case_timing [ROUNDS]

Each round has a new database in a temporary folder and its own real worker process (`python -m
saakshya.orchestrator.main`, with the settings the app has). The three demo cases go one after the other: their PDFs
through the real upload service, then the run is queued and the worker's result is awaited. Palmora Agro, which the
demo leaves without a bank statement, has all its papers here. Not in the time: drawing the PDFs, creating the case,
starting the worker, the browser and the HTTP layer.

Results: `docs/results/case_timing.md`. Owner: Nikhil."""

from __future__ import annotations

import hashlib
import os
import platform
import statistics
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.scenarios import build_scenario_a, build_scenario_b

from saakshya.contracts.enums import CaseStatus, DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.orchestrator import ingestion_wiring
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock

# The same names, scenarios and seeds as the live demo (spikes/rishith/seed_live_demo.py).
CASES: tuple[tuple[str, Callable[[int], Any], int], ...] = (
    ("Meruva Textiles", build_scenario_a, 1),
    ("Talari Traders", build_scenario_b, 1),
    ("Palmora Agro", build_scenario_a, 2),
)
WAITING = {CaseStatus.QUEUED, CaseStatus.RUNNING}
LIMIT_S = 600.0
Paper = tuple[DocType, bytes, BankSlot | None]


def papers(name: str, build: Callable[[int], Any], seed: int) -> list[Paper]:
    bundle = demo_bundle(build(seed)[0], name)
    drawn, statements = sample_pdfs(bundle), iter(bundle.bank_statements)
    out: list[Paper] = []
    for doc in bundle.documents:
        slot = None
        if doc.doc_type is DocType.BANK_STATEMENT:
            statement = next(statements)
            slot = BankSlot.parse(
                role=statement.holder_role,
                account_type="CURRENT",
                holder=statement.account_holder_key.title(),
                bank_ifsc="SYNT0000001",
            )
        if doc.doc_type is not DocType.ITR:  # there is no reader for it; the demo does not send it
            out.append((doc.doc_type, drawn[doc.doc_id], slot))
    return out


def send(uploads: Any, case_id: str, paper: Paper) -> None:
    kind, pdf, slot = paper
    session = uploads.create_session(
        case_id=case_id,
        slot=kind,
        expected_size_bytes=len(pdf),
        expected_sha256=hashlib.sha256(pdf).hexdigest(),
        actor_user_id="case-timing",
        bank_slot=slot,
    )
    size = session.chunk_size_bytes
    for i in range(session.chunk_count):
        piece = pdf[i * size : (i + 1) * size]
        uploads.accept_chunk(session.session_id, i, piece, hashlib.sha256(piece).hexdigest())
    uploads.finalise(session.session_id, actor_user_id="case-timing", request_id="req-timing")


def one_round(folder: Path) -> list[tuple[str, int, float, float]]:
    """`(name, files, seconds of uploading, seconds in all)` for each case."""
    env = {
        **os.environ,
        "SAAKSHYA_DB_PATH": str(folder / "timing.db"),
        "SAAKSHYA_ORIGINALS_DIR": str(folder / "originals"),
    }
    clock, conn = SystemClock(), db.connect_and_migrate(folder / "timing.db")
    uploads = ingestion_wiring.upload_service_from_env(env, clock)
    with (folder / "worker.log").open("w+", encoding="utf-8") as log:
        worker = subprocess.Popen(
            [sys.executable, "-m", "saakshya.orchestrator.main"], env=env, stdout=log, stderr=log
        )
        try:
            deadline = time.monotonic() + LIMIT_S
            while "worker started" not in (folder / "worker.log").read_text(encoding="utf-8"):
                if worker.poll() is not None or time.monotonic() > deadline:
                    raise SystemExit("STOP: the worker did not start")
                time.sleep(0.2)
            out = []
            for name, build, seed in CASES:
                files = papers(name, build, seed)
                case_id = lifecycle.create_case(
                    conn,
                    clock,
                    applicant_name=name,
                    created_by="case-timing",
                    synthetic=True,
                    request_id="req-timing",
                ).case_id
                started = time.monotonic()
                for paper in files:
                    send(uploads, case_id, paper)
                uploaded = time.monotonic()
                lifecycle.start_run(conn, clock, case_id, request_id="req-timing-run")
                while (status := lifecycle.get_status(conn, case_id).status) in WAITING:  # type: ignore[union-attr]
                    if time.monotonic() - started > LIMIT_S:
                        break
                    time.sleep(0.1)
                ended = time.monotonic()
                if status is not CaseStatus.AWAITING_APPROVAL:
                    raise SystemExit(f"STOP: {name} ended as {status.value}")
                out.append((name, len(files), uploaded - started, ended - started))
            return out
        finally:
            worker.terminate()
            worker.wait(timeout=60)
            conn.close()


def _machine() -> str:
    cpu = next(
        (
            line.split(":", 1)[1].strip()
            for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines()
            if line.startswith("model name")
        ),
        "unknown processor",
    )
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 2**30
    return f"{cpu}, {os.cpu_count()} threads, {memory:.1f} GB for Linux, Python {platform.python_version()}"


def main(rounds: int) -> None:
    say = sys.stdout.write
    say(f"{_machine()}\n")
    totals: dict[str, list[float]] = {name: [] for name, _, _ in CASES}
    for number in range(1, rounds + 1):
        with tempfile.TemporaryDirectory(prefix="saakshya-timing-") as folder:
            for name, files, upload_s, total_s in one_round(Path(folder)):
                totals[name].append(total_s)
                say(
                    f"round {number} | {name} | {files} files | upload {upload_s:.1f} s | in all {total_s:.1f} s\n"
                )
                sys.stdout.flush()
    for name, seconds in totals.items():
        say(f"{name}: median {statistics.median(seconds):.1f} s, longest {max(seconds):.1f} s\n")


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
