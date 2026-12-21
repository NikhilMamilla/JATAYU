"""Browser-run helper for the upload screen (W3-RS-03): a fresh case, synthetic PDFs to upload, and what the store holds.

Synthetic data only. Run in the dev container from the repo root; the database and the files live under `data/` (git-ignored):
    PYTHONPATH=.:src python spikes/rishith/upload_run_helper.py prepare data/up.db data/up-files
    PYTHONPATH=.:src python spikes/rishith/upload_run_helper.py report data/up.db /workspace/data/up-originals
`prepare` prints the id of a new, unseeded case. The password of the protected file comes from the environment variable
UPLOAD_RUN_PDF_PASSWORD, made up by the caller for one run; it is never printed or written to a file.
`report` prints what the uploads left behind, then lets the REAL worker analyse the case once.
"""

import io
import os
import sys
from pathlib import Path

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.renderers.udyam import render_udyam
from synthetic.scenarios import build_scenario_a
from tests.ingestion.conftest import make_pdf

from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store import db, lifecycle
from saakshya.store.clock import SystemClock

mode, database = sys.argv[1], sys.argv[2]
if mode not in ("prepare", "report") or Path(database).parts[0] != "data":
    raise SystemExit("usage: upload_run_helper.py prepare|report data/<file>.db <directory>")
clock = SystemClock()
conn = db.connect_and_migrate(database)

if mode == "prepare":
    out = Path(sys.argv[3])
    out.mkdir(parents=True, exist_ok=True)
    bundle = build_scenario_a(1)[0]
    (out / "udyam.pdf").write_bytes(render_udyam(bundle.udyam_records[0]).pdf)
    (out / "bank.pdf").write_bytes(render_bank_statement(bundle.bank_statements[0]).pdf)
    (out / "not-a-pdf.pdf").write_bytes(b"this is plain text")
    (out / "protected.pdf").write_bytes(
        make_pdf(pages=2, encrypt_password=os.environ["UPLOAD_RUN_PDF_PASSWORD"])
    )
    noise = Image.frombytes("RGB", (1600, 1400), os.urandom(1600 * 1400 * 3))
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer)
    page.drawString(72, 800, "SYNTHETIC large file")
    page.drawImage(ImageReader(noise), 72, 100, 400, 350)
    page.save()
    (out / "large.pdf").write_bytes(buffer.getvalue())  # more than one 5 MiB part
    record = lifecycle.create_case(
        conn,
        clock,
        applicant_name="SYNTHETIC upload run",
        created_by="browser-run",
        synthetic=True,
        request_id="req-upload-run",
    )
    print(f"large.pdf is {len(buffer.getvalue())} bytes")
    print(record.case_id)
else:
    case_id = conn.execute(
        "SELECT case_id FROM cases WHERE created_by = 'browser-run' ORDER BY created_at DESC"
    ).fetchone()[0]

    def show(title: str, sql: str) -> None:
        print(title)
        for row in conn.execute(sql, (case_id,)):
            print("  " + " | ".join(str(value) for value in tuple(row)))

    print(
        f"originals stored: {sum(1 for p in Path(sys.argv[3]).rglob('*') if p.is_file())} file(s)"
    )
    show(
        "documents (type, pages, bytes):",
        "SELECT doc_type, page_count, size_bytes FROM documents WHERE case_id = ?",
    )
    show("officer-stated bank slots:", "SELECT doc_id FROM document_slots WHERE case_id = ?")
    show(
        "audit (action, count):",
        "SELECT action, count(*) FROM audit_log WHERE case_id = ? GROUP BY action",
    )
    lifecycle.start_run(conn, clock, case_id, request_id="req-upload-run-1")
    ingest = ingestion_wiring.ingest_port_from_env(
        conn, clock, {"SAAKSHYA_ORIGINALS_DIR": sys.argv[3]}
    )
    ran = main.serve(
        conn, clock, main.prepare(), until_idle=True, worker_id="worker-upload-run", ingest=ingest
    )
    status = lifecycle.get_status(conn, case_id)
    print(f"the real worker ran {ran} job(s): {status.status.value if status else 'missing'}")
    show(
        "what the worker made of each document (type, status, code):",
        "SELECT d.doc_type, p.parse_status, p.error_code FROM document_profiles p JOIN documents d USING (doc_id) "
        "WHERE p.case_id = ? ORDER BY d.doc_type",
    )
conn.close()
