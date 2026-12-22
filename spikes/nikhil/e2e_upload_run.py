"""End to end, synthetic files only: upload six documents through the real API router and the real upload service, on a
real store file, then let the REAL worker analyse the case once, and print exactly what each file and the case ended as.

Nothing is tuned to make a case approvable: the documents are the generator's scenario A, uploaded as they are, and the
bank statement is sent with the account details an officer would state (R-HK-13). Run in the dev container from the repo
root; the files must live under `data/` (git-ignored):

    PYTHONPATH=.:src python spikes/nikhil/e2e_upload_run.py data/e2e.db data/e2e-originals

The API is driven in-process with FastAPI's TestClient (real routers, real login, real store, real upload service); the
worker is `orchestrator.main.serve` with the real ingestion port, as in spikes/rishith/upload_run_helper.py.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

if (
    len(sys.argv) != 3
    or Path(sys.argv[1]).parts[0] != "data"
    or Path(sys.argv[2]).parts[0] != "data"
):
    raise SystemExit("usage: e2e_upload_run.py data/<file>.db data/<originals-dir>")
DB, ORIGINALS = (
    sys.argv[1],
    str(Path(sys.argv[2]).resolve()),
)  # the upload service wants an absolute directory
for leftover in (Path(DB), Path(DB + "-wal"), Path(DB + "-shm")):
    leftover.unlink(missing_ok=True)
Path(ORIGINALS).mkdir(parents=True, exist_ok=True)
Path(ORIGINALS).chmod(0o700)
os.environ.update(
    SAAKSHYA_ENV="dev",
    SAAKSHYA_SERVICES="store",
    SAAKSHYA_DB_PATH=DB,
    SAAKSHYA_ORIGINALS_DIR=ORIGINALS,
)
os.environ.pop("SAAKSHYA_DEMO_DATA", None)

from fastapi.testclient import TestClient  # noqa: E402
from synthetic.renderers.bank_statement import render_bank_statement  # noqa: E402
from synthetic.renderers.bureau_report import render_bureau_report  # noqa: E402
from synthetic.renderers.financial_statements import render_financial_statements  # noqa: E402
from synthetic.renderers.kyc_pack import render_kyc_pack  # noqa: E402
from synthetic.renderers.loan_application import render_loan_application  # noqa: E402
from synthetic.renderers.udyam import render_udyam  # noqa: E402
from synthetic.scenarios import build_scenario_a  # noqa: E402

import saakshya.api.app as api_app  # noqa: E402
from saakshya.orchestrator import ingestion_wiring, main  # noqa: E402
from saakshya.store import db, lifecycle  # noqa: E402
from saakshya.store.clock import SystemClock  # noqa: E402
from saakshya.store.repos import objections, risk_assessments  # noqa: E402

captured: dict[str, str] = {}
_original = api_app._announce_dev_credentials


def _capture(credentials, **kwargs):  # type: ignore[no-untyped-def]
    captured.update({str(k): str(v) for k, v in dict(credentials).items()})
    return _original(credentials, **kwargs)


api_app._announce_dev_credentials = (
    _capture  # the password of the throw-away dev officer, never printed here
)

clock = SystemClock()
conn = db.connect_and_migrate(DB)
case = lifecycle.create_case(
    conn,
    clock,
    applicant_name="SYNTHETIC e2e upload run",
    created_by="e2e-run",
    synthetic=True,
    request_id="req-e2e-run",
)
case_id = case.case_id

app = api_app.create_app()
client = TestClient(app, raise_server_exceptions=False)
login = client.post(
    "/api/v1/auth/login", json={"username": "officer1", "password": captured["officer1"]}
)
assert login.status_code == 200, login.status_code
headers = {"Authorization": "Bearer " + login.json()["access_token"]}

bundle = build_scenario_a(1)[0]
BANK_SLOT = {
    "role": "APPLICANT",
    "account_type": "CURRENT",
    "holder": "Synthetic Traders",
    "bank_ifsc": "SYNT0000001",
}
FILES = [
    (
        "BANK_STATEMENT",
        "bank statement (with its slot)",
        render_bank_statement(bundle.bank_statements[0]).pdf,
        BANK_SLOT,
    ),
    ("KYC", "KYC record", render_kyc_pack(bundle.kyc_packs[0]).pdf, None),
    ("UDYAM", "Udyam certificate", render_udyam(bundle.udyam_records[0]).pdf, None),
    ("BUREAU_REPORT", "bureau report", render_bureau_report(bundle.bureau_reports[0]).pdf, None),
    (
        "FINANCIAL_STATEMENTS",
        "financial statements",
        render_financial_statements(bundle.financial_statements[0]).pdf,
        None,
    ),
    (
        "LOAN_APPLICATION",
        "loan application",
        render_loan_application(bundle.loan_applications[0]).pdf,
        None,
    ),
]

print(f"case {case_id}; uploads through the real router")
for slot, label, pdf, bank_slot in FILES:
    body = {
        "case_id": case_id,
        "slot": slot,
        "expected_size_bytes": len(pdf),
        "expected_sha256": hashlib.sha256(pdf).hexdigest(),
    }
    if bank_slot is not None:
        body["bank_slot"] = bank_slot
    created = client.post("/api/v1/uploads", json=body, headers=headers)
    if created.status_code != 201:
        print(
            f"  {label}: create refused {created.status_code} {created.json().get('error', {}).get('code')}"
        )
        continue
    session = created.json()
    size = session["chunk_size_bytes"]
    for index in range(session["chunk_count"]):
        part = pdf[index * size : (index + 1) * size]
        put = client.put(
            f"/api/v1/uploads/{session['session_id']}/chunks/{index}",
            content=part,
            headers=headers | {"X-Chunk-SHA256": hashlib.sha256(part).hexdigest()},
        )
        assert put.status_code == 200, put.status_code
    done = client.post(f"/api/v1/uploads/{session['session_id']}/finalise", headers=headers)
    code = done.json().get("error", {}).get("code") if done.status_code >= 400 else None
    print(f"  {label}: finalise {done.status_code}{' ' + code if code else ''}")

print("documents stored:")
for row in conn.execute(
    "SELECT doc_type, page_count FROM documents WHERE case_id = ? ORDER BY doc_type", (case_id,)
):
    print("  " + " | ".join(str(v) for v in tuple(row)))
print(
    "officer-stated bank slots:",
    conn.execute("SELECT count(*) FROM document_slots WHERE case_id = ?", (case_id,)).fetchone()[0],
)

lifecycle.start_run(conn, clock, case_id, request_id="req-e2e-run-1")
ingest = ingestion_wiring.ingest_port_from_env(conn, clock, {"SAAKSHYA_ORIGINALS_DIR": ORIGINALS})
ran = main.serve(
    conn, clock, main.prepare(), until_idle=True, worker_id="worker-e2e-run", ingest=ingest
)
status = lifecycle.get_status(conn, case_id)
print(
    f"the real worker ran {ran} job(s); case status: {status.status.value if status else 'missing'}"
)
print("what the worker made of each document (type, status, code, classified by, confidence):")
for row in conn.execute(
    "SELECT d.doc_type, p.parse_status, p.error_code, json_extract(p.payload_json, '$.classified_by'), "
    "json_extract(p.payload_json, '$.classifier_confidence_pct') "
    "FROM document_profiles p JOIN documents d USING (doc_id) WHERE p.case_id = ? ORDER BY d.doc_type",
    (case_id,),
):
    print("  " + " | ".join(str(v) for v in tuple(row)))
print("parsed documents written (type, count):")
for row in conn.execute(
    "SELECT doc_type, count(*) FROM parsed_docs WHERE case_id = ? GROUP BY doc_type ORDER BY doc_type",
    (case_id,),
):
    print("  " + " | ".join(str(v) for v in tuple(row)))
run_no = (status.current_run_no or 0) if status else 0
grade = risk_assessments.get_risk_assessment(conn, case_id, run_no)
print(f"risk assessment: {f'grade {grade.grade}, {grade.score_points}/100' if grade else 'none'}")
open_codes = sorted(
    o.code for o in objections.list_objections(conn, case_id, run_no) if o.status == "OPEN"
)
print(f"open objections: {open_codes if open_codes else 'none'}")
conn.close()
