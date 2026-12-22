"""T-UPA-01..: the upload service on the real store (W3 Row 3f, R-HK-10, R-HK-11).

Real SQLite file, real adapters, real `UploadService`; only the clock is ours. Decisions (Nikhil, Tue 15 Dec):
chunks are BLOBs, they are deleted when the file is assembled or rejected, nothing is logged, and an expiry
sweep removes the chunks of an expired session. Also: the same service works from another thread."""

from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from synthetic.renderers.bank_statement import render_bank_statement
from synthetic.scenarios import build_scenario_a
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.upload.fakes import MutableClock, in_process_runner

from saakshya.contracts.enums import DocType
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService
from saakshya.orchestrator.ingestion_wiring import (
    ThreadConnections,
    build_upload_service,
    sweep_expired_uploads,
    upload_service_from_env,
)
from saakshya.store import db
from saakshya.store.original_files import FileOriginalStore
from saakshya.store.repos import cases

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPA-0001"
CHUNK = 1024
A = build_scenario_a(1)[0].bank_statements[0]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Rig:
    def __init__(self, tmp_path: Path) -> None:
        self.path = str(tmp_path / "store.sqlite3")
        self.clock = MutableClock()
        self.conn = db.connect_and_migrate(self.path)
        with db.transaction(self.conn):
            cases.insert_case(
                self.conn,
                case_id=CASE,
                applicant_name="Synthetic",
                created_by="u-officer",
                synthetic=True,
                at=self.clock.now(),
            )
        self.connections = ThreadConnections(self.path)
        self.originals = FileOriginalStore(tmp_path / "originals")
        self.service: UploadService = build_upload_service(
            self.connections,
            self.clock,
            self.originals,
            chunk_bytes=CHUNK,
            runner=in_process_runner,
        )

    def count(self, table: str) -> int:
        return int(self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])

    def upload(self, data: bytes, *, send: bool = True, case: str = CASE) -> str:
        session = self.service.create_session(
            case_id=case,
            slot=DocType.BANK_STATEMENT,
            expected_size_bytes=len(data),
            expected_sha256=sha(data),
            actor_user_id="u-officer",
        )
        if send:
            for i in range(0, len(data), CHUNK):
                piece = data[i : i + CHUNK]
                self.service.accept_chunk(session.session_id, i // CHUNK, piece, sha(piece))
        return session.session_id

    def audit_actions(self) -> list[str]:
        rows = self.conn.execute("SELECT action FROM audit_log ORDER BY seq").fetchall()
        return [r["action"] for r in rows]


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    r = Rig(tmp_path)
    try:
        yield r
    finally:
        r.conn.close()


PDF = render_bank_statement(A).pdf


def test_upa_01_a_session_and_its_chunks_survive_a_new_connection(rig: Rig) -> None:
    sid = rig.upload(PDF)
    other = build_upload_service(
        ThreadConnections(rig.path),
        rig.clock,
        rig.originals,
        chunk_bytes=CHUNK,
        runner=in_process_runner,
    )
    session = other.get_session(sid)
    assert session.state == "OPEN"
    assert list(session.chunks_received) == list(range((len(PDF) + CHUNK - 1) // CHUNK))
    assert rig.count("upload_chunks") == len(session.chunks_received)


def test_upa_02_finalise_registers_the_document_audits_once_and_deletes_the_chunks(
    rig: Rig,
) -> None:
    sid = rig.upload(PDF)
    assert rig.count("upload_chunks") > 0
    done = rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-1")
    assert done.session.state == "VERIFIED" and not done.duplicate
    assert rig.count("upload_chunks") == 0  # decision 3: deleted on assemble
    assert rig.count("documents") == 1
    assert rig.originals.get_original(CASE, done.document.sha256) == PDF
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED"]
    again = rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-2")
    assert again.document == done.document
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED"]  # the replay audits nothing


def test_upa_03_a_rejected_file_stores_nothing_audits_the_rejection_and_deletes_its_chunks(
    rig: Rig,
) -> None:
    garbage = b"this is not a pdf" * 200
    sid = rig.upload(garbage)
    with pytest.raises(UploadError) as raised:
        rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-1")
    assert raised.value.code == "E-UPL-002"
    assert rig.count("upload_chunks") == 0
    assert rig.count("documents") == 0
    rows = rig.conn.execute("SELECT action, error_code FROM audit_log").fetchall()
    assert [(r["action"], r["error_code"]) for r in rows] == [("DOCUMENT_REJECTED", "E-UPL-002")]
    assert rig.service.get_session(sid).state == "REJECTED"


def test_upa_04_the_expiry_sweep_removes_the_chunks_of_an_expired_session_only(rig: Rig) -> None:
    old = rig.upload(PDF)
    rig.clock.advance(hours=23)
    fresh = rig.upload(PDF + b"\x00")  # a different file, so a different session
    before = rig.count("upload_chunks")
    assert before > 0
    assert sweep_expired_uploads(rig.connections, rig.clock) == ()  # nothing has expired yet
    rig.clock.advance(hours=2)  # `old` is now 25 h old, `fresh` is 2 h old
    swept = sweep_expired_uploads(rig.connections, rig.clock)
    assert swept == (old,)
    left = rig.conn.execute("SELECT DISTINCT session_id FROM upload_chunks").fetchall()
    assert [r["session_id"] for r in left] == [fresh]
    assert rig.service.get_session(fresh).state == "OPEN"
    with pytest.raises(UploadError) as raised:
        rig.service.get_session(old)
    assert raised.value.code == "E-UPL-001"  # an expired session is gone for the client


def test_upa_05_an_expired_session_found_by_a_request_also_drops_its_chunks(rig: Rig) -> None:
    sid = rig.upload(PDF)
    rig.clock.advance(hours=25)
    with pytest.raises(UploadError):
        rig.service.accept_chunk(sid, 0, PDF[:CHUNK], sha(PDF[:CHUNK]))
    assert rig.count("upload_chunks") == 0


def test_upa_06_nothing_is_logged_and_no_password_reaches_the_audit_log(
    rig: Rig, caplog: pytest.LogCaptureFixture
) -> None:
    key = synthetic_key("upload-adapters")
    wrong = synthetic_key("upload-adapters-wrong")
    data = make_pdf(pages=1, encrypt_password=key)
    with caplog.at_level(logging.DEBUG):
        sid = rig.upload(data)
        with pytest.raises(UploadError):
            rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-1")  # E-UPL-003
        with pytest.raises(UploadError):
            rig.service.submit_password(sid, wrong, actor_user_id="u-officer", request_id="req-2")
        done = rig.service.submit_password(sid, key, actor_user_id="u-officer", request_id="req-3")
    assert caplog.records == []
    assert done.document.page_count == 1
    dump = repr(
        [
            tuple(r)
            for table in ("audit_log", "upload_sessions")
            for r in rig.conn.execute(f"SELECT * FROM {table}")
        ]
    )
    assert key not in dump and wrong not in dump
    assert rig.audit_actions() == ["DOCUMENT_UNLOCK_FAILED", "DOCUMENT_REGISTERED"]


def test_upa_07_the_service_works_from_another_thread(rig: Rig) -> None:
    sid = rig.upload(PDF)
    result: dict[str, object] = {}

    def work() -> None:
        try:
            result["done"] = rig.service.finalise(
                sid, actor_user_id="u-officer", request_id="req-t"
            )
        except BaseException as exc:  # reported to the main thread below
            result["error"] = exc

    thread = threading.Thread(target=work)
    thread.start()
    thread.join()
    assert "error" not in result, result.get("error")
    assert rig.count("documents") == 1


def test_upa_08_the_wrong_password_count_persists_across_connections(rig: Rig) -> None:
    key = synthetic_key("upload-count")
    sid = rig.upload(make_pdf(pages=1, encrypt_password=key))
    with pytest.raises(UploadError):
        rig.service.finalise(
            sid, actor_user_id="u-officer", request_id="r"
        )  # E-UPL-003: not an attempt
    codes = []
    for i in range(
        4
    ):  # a fresh service and fresh connections every time: only the database remembers
        other = build_upload_service(
            ThreadConnections(rig.path),
            rig.clock,
            rig.originals,
            chunk_bytes=CHUNK,
            runner=in_process_runner,
        )
        with pytest.raises(UploadError) as raised:
            other.submit_password(
                sid, synthetic_key(f"w{i}"), actor_user_id="u-officer", request_id="r"
            )
        codes.append(raised.value.code)
    assert codes == [
        "E-UPL-003",
        "E-UPL-003",
        "E-UPL-009",
        "E-UPL-009",
    ]  # the third says so; then locked
    row = rig.conn.execute("SELECT wrong_passwords FROM upload_sessions").fetchone()
    assert row["wrong_passwords"] == 3  # the fourth was refused without being tried
    assert rig.audit_actions() == ["DOCUMENT_UNLOCK_FAILED"] * 3


def test_upa_09_a_duplicate_upload_is_the_same_document_with_no_second_audit_event(
    rig: Rig,
) -> None:
    first = rig.service.finalise(rig.upload(PDF), actor_user_id="u-officer", request_id="r1")
    second = rig.service.finalise(rig.upload(PDF), actor_user_id="u-officer", request_id="r2")
    assert second.duplicate and second.document == first.document
    assert rig.count("documents") == 1
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED"]


def test_upa_10_session_rows_hold_no_file_bytes_or_names(rig: Rig) -> None:
    rig.upload(PDF)
    payload = rig.conn.execute("SELECT payload_json FROM upload_sessions").fetchone()[
        "payload_json"
    ]
    assert "%PDF" not in payload and len(payload) < 4000


def test_upa_11_the_service_is_built_from_the_environment_or_not_at_all(
    tmp_path: Path, rig: Rig
) -> None:
    env = {"SAAKSHYA_DB_PATH": rig.path, "SAAKSHYA_ORIGINALS_DIR": str(tmp_path / "o")}
    assert upload_service_from_env(env, rig.clock) is not None
    for broken in (
        {},
        {"SAAKSHYA_DB_PATH": rig.path},  # no originals directory
        {"SAAKSHYA_ORIGINALS_DIR": str(tmp_path / "o")},  # no database
        {**env, "SAAKSHYA_ORIGINALS_DIR": "relative/dir"},  # not absolute
    ):
        assert upload_service_from_env(broken, rig.clock) is None  # the router then answers 503


def test_upa_12_over_http_the_router_stops_answering_503_and_registers_the_document(
    rig: Rig,
) -> None:
    from tests.api.helpers import Harness

    harness = Harness()
    harness.app.state.upload_service = rig.service
    headers = harness.bearer(harness.login("officer1"))
    body = {
        "case_id": CASE,
        "slot": "BANK_STATEMENT",
        "expected_size_bytes": len(PDF),
        "expected_sha256": sha(PDF),
    }
    created = harness.client.post("/api/v1/uploads", json=body, headers=headers)
    assert created.status_code == 201, created.text
    sid = created.json()["session_id"]
    for i in range(0, len(PDF), CHUNK):
        piece = PDF[i : i + CHUNK]
        put = harness.client.put(
            f"/api/v1/uploads/{sid}/chunks/{i // CHUNK}",
            content=piece,
            headers=headers | {"X-Chunk-SHA256": sha(piece)},
        )
        assert put.status_code == 200, put.text
    done = harness.client.post(f"/api/v1/uploads/{sid}/finalise", headers=headers)
    assert done.status_code == 200, done.text
    assert done.json()["document"]["sha256"] == sha(PDF)
    assert rig.count("documents") == 1 and rig.count("upload_chunks") == 0
    unwired = Harness()  # no service on the app: still the documented 503
    assert (
        unwired.client.get(
            f"/api/v1/uploads/{sid}", headers=unwired.bearer(unwired.login("officer1"))
        ).status_code
        == 503
    )


def test_upa_13_an_unknown_session_is_e_upl_001(rig: Rig) -> None:
    with pytest.raises(UploadError) as raised:
        rig.service.get_session("SES-does-not-exist")
    assert raised.value.code == "E-UPL-001"


def test_upa_14_two_different_files_in_one_case_are_two_documents(rig: Rig) -> None:
    first = rig.service.finalise(rig.upload(PDF), actor_user_id="u-officer", request_id="r1")
    second = rig.service.finalise(
        rig.upload(make_pdf(pages=2)), actor_user_id="u-officer", request_id="r2"
    )
    assert first.document.doc_id != second.document.doc_id and not second.duplicate
    assert rig.count("documents") == 2
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED", "DOCUMENT_REGISTERED"]


def test_upa_16_the_same_bytes_into_two_cases_are_two_documents(rig: Rig) -> None:
    """Hardening 46: `documents.doc_id` is one global primary key and `INSERT OR IGNORE` dropped the second case's
    row, so its finalise raised RuntimeError. The id now covers the case."""
    other = "SYN-CASE-UPA-0002"
    with db.transaction(rig.conn):
        cases.insert_case(
            rig.conn,
            case_id=other,
            applicant_name="Synthetic",
            created_by="u-officer",
            synthetic=True,
            at=rig.clock.now(),
        )
    first = rig.service.finalise(rig.upload(PDF), actor_user_id="u-officer", request_id="r1")
    second = rig.service.finalise(
        rig.upload(PDF, case=other), actor_user_id="u-officer", request_id="r2"
    )
    assert (first.document.case_id, second.document.case_id) == (CASE, other)
    assert first.document.doc_id != second.document.doc_id and not second.duplicate
    assert first.document.sha256 == second.document.sha256
    assert rig.count("documents") == 2
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED", "DOCUMENT_REGISTERED"]
    assert rig.originals.get_original(other, second.document.sha256) == PDF


def test_upa_15_no_file_content_reaches_the_audit_log_or_the_session_rows(rig: Rig) -> None:
    sid = rig.upload(PDF)
    rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-1")
    audit = repr([tuple(r) for r in rig.conn.execute("SELECT * FROM audit_log")])
    sessions = repr([tuple(r) for r in rig.conn.execute("SELECT * FROM upload_sessions")])
    for blob in (audit, sessions):
        assert "%PDF" not in blob
        assert PDF[200:240].decode("latin-1") not in blob  # no slice of the file's own bytes
