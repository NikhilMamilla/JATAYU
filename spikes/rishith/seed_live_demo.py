"""The three cases of the live demo, in a new store file. Synthetic data only: the businesses are made up.

    PYTHONPATH=.:src SAAKSHYA_DB_PATH=data/demo-live.db SAAKSHYA_ORIGINALS_DIR=/abs/originals \
        python spikes/rishith/seed_live_demo.py data/demo-live.db

Every case is made of PDF files that go through the real upload service: the same checks, hashes and slots as a file an
officer sends. The real worker then reads them and runs every agent. Nothing is loaded as data.

1. Palmora Agro, not enough documents: the bank statement is left out, so the case stops at Intake. Adding the bank
   statement on the upload screen lets the agents finish.
2. Talari Traders, fraud: scenario B, with the statements of the business and of the two companies in the circle.
3. Meruva Textiles, clean: scenario A.
"""

import hashlib
import os
import sys
from pathlib import Path

from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.scenarios import build_scenario_a, build_scenario_b

from saakshya.contracts.enums import DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock
from saakshya.store.repos import risk_assessments

if len(sys.argv) != 2 or Path(sys.argv[1]).parts[0] != "data":
    raise SystemExit("usage: seed_live_demo.py data/<file>.db")
path = Path(sys.argv[1])
clock = SystemClock()
path.parent.mkdir(exist_ok=True)
for suffix in ("", "-wal", "-shm"):
    Path(str(path) + suffix).unlink(missing_ok=True)
conn = db.connect_and_migrate(str(path))
env = {**os.environ, "SAAKSHYA_DB_PATH": str(path)}
uploads = ingestion_wiring.upload_service_from_env(env, clock)
if uploads is None:
    raise SystemExit("STOP: SAAKSHYA_ORIGINALS_DIR is not set")

SEEDER = "demo-setup"  # not "synthetic": that marker makes the worker skip reading the files
READ = frozenset(
    {
        DocType.BANK_STATEMENT,
        DocType.FINANCIAL_STATEMENTS,
        DocType.KYC,
        DocType.UDYAM,
        DocType.BUREAU_REPORT,
        DocType.LOAN_APPLICATION,
        DocType.GST_RETURN_3B,
    }
)


def send(case_id: str, slot: DocType, pdf: bytes, bank: BankSlot | None) -> None:
    session = uploads.create_session(
        case_id=case_id,
        slot=slot,
        expected_size_bytes=len(pdf),
        expected_sha256=hashlib.sha256(pdf).hexdigest(),
        actor_user_id=SEEDER,
        bank_slot=bank,
    )
    size = session.chunk_size_bytes
    for index in range(session.chunk_count):
        chunk = pdf[index * size : (index + 1) * size]
        uploads.accept_chunk(session.session_id, index, chunk, hashlib.sha256(chunk).hexdigest())
    uploads.finalise(session.session_id, actor_user_id=SEEDER, request_id="req-demo-n")


def upload_case(
    name: str, build, *, seed: int = 1, without: frozenset[DocType] = frozenset()
) -> str:  # type: ignore[no-untyped-def]
    """`seed` draws the papers. Two cases with the same seed get the same bank statement, which the Tools tab warns about."""
    bundle = demo_bundle(build(seed)[0], name)
    drawn = sample_pdfs(bundle)
    case = lifecycle.create_case(
        conn, clock, applicant_name=name, created_by=SEEDER, synthetic=True, request_id="req-demo-n"
    )
    statements = iter(bundle.bank_statements)
    for doc in bundle.documents:
        bank = None
        if doc.doc_type is DocType.BANK_STATEMENT:
            statement = next(statements)
            bank = BankSlot.parse(
                role=statement.holder_role,
                account_type="CURRENT",
                holder=statement.account_holder_key.title(),
                bank_ifsc="SYNT0000001",
            )
        if doc.doc_type in READ - without:
            send(case.case_id, doc.doc_type, drawn[doc.doc_id], bank)
    return case.case_id


# The last one made is listed first: Meruva, Talari, Palmora.
cases = [
    (
        upload_case(
            "Palmora Agro",
            build_scenario_a,
            seed=2,
            without=frozenset({DocType.BANK_STATEMENT}),
        ),
        "Palmora Agro",
    ),
    (upload_case("Talari Traders", build_scenario_b), "Talari Traders"),
    (upload_case("Meruva Textiles", build_scenario_a), "Meruva Textiles"),
]
for case_id, _ in cases:
    lifecycle.start_run(conn, clock, case_id, request_id=f"req-{case_id}")
main.serve(
    conn,
    clock,
    main.prepare(),
    until_idle=True,
    worker_id="worker-demo-setup",
    ingest=ingestion_wiring.ingest_port_from_env(conn, clock, env),
)
EXPECTED = {
    "Palmora Agro": ("NEEDS_DOCS", None),
    "Talari Traders": ("AWAITING_APPROVAL", "E"),
    "Meruva Textiles": ("AWAITING_APPROVAL", "A"),
}
for case_id, name in cases:
    record = lifecycle.get_status(conn, case_id)
    risk = risk_assessments.get_risk_assessment(conn, case_id, 1)
    got = (record.status.value if record else "missing", None if risk is None else str(risk.grade))
    print(f"{name}: {got[0]}, grade {got[1] or '-'}")
    if got != EXPECTED[name]:
        raise SystemExit(f"STOP: {name} should be {EXPECTED[name]}")
conn.close()
