"""T-APP-01..: the API creates the upload service at startup (R-HK-10, R-HK-11, decision 65).

`create_app` sets `app.state.upload_service` from `SAAKSHYA_DB_PATH` and an absolute `SAAKSHYA_ORIGINALS_DIR`. With
the service present the upload routes work end to end through the real router and the real store; without it they
still answer 503 `E-SYS-002` (fail closed, never a guessed path)."""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from tests.api.helpers import Harness

from saakshya.ingestion.upload.service import UploadService
from saakshya.store import db
from saakshya.store.repos import cases

from tests.ingestion.conftest import make_pdf  # isort: skip

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-APP-0001"
PDF = make_pdf(pages=2, text="hello")
CHUNK = 1024  # the router reads the chunk size from the session; the service default is 5 MiB, so one chunk here


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def configure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *, db_path: bool = True, originals: bool = True
) -> str:
    path = str(tmp_path / "store.sqlite3")
    for name in ("SAAKSHYA_DB_PATH", "SAAKSHYA_ORIGINALS_DIR"):
        monkeypatch.delenv(name, raising=False)
    if db_path:
        monkeypatch.setenv("SAAKSHYA_DB_PATH", path)
    if originals:
        monkeypatch.setenv("SAAKSHYA_ORIGINALS_DIR", str(tmp_path / "originals"))
    return path


def add_case(path: str) -> None:
    conn = db.connect_and_migrate(path)
    try:
        from datetime import UTC, datetime

        with db.transaction(conn):
            cases.insert_case(
                conn,
                case_id=CASE,
                applicant_name="Synthetic",
                created_by="u-officer",
                synthetic=True,
                at=datetime(2026, 12, 22, 9, 0, tzinfo=UTC),
            )
    finally:
        conn.close()


def test_app_01_the_app_starts_with_the_upload_service_wired(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    configure(monkeypatch, tmp_path)
    harness = Harness()
    assert isinstance(harness.app.state.upload_service, UploadService)


def test_app_02_a_chunked_upload_round_trips_through_the_real_router_and_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    path = configure(monkeypatch, tmp_path)
    add_case(path)
    harness = Harness()
    client: TestClient = harness.client
    headers = harness.bearer(harness.login("officer1"))
    created = client.post(
        "/api/v1/uploads",
        json={
            "case_id": CASE,
            "slot": "BANK_STATEMENT",
            "expected_size_bytes": len(PDF),
            "expected_sha256": sha(PDF),
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text  # not 503: the service is there
    sid = created.json()["session_id"]
    chunk = created.json()["chunk_size_bytes"]
    for index in range(0, len(PDF), chunk):
        piece = PDF[index : index + chunk]
        put = client.put(
            f"/api/v1/uploads/{sid}/chunks/{index // chunk}",
            content=piece,
            headers=headers | {"X-Chunk-SHA256": sha(piece)},
        )
        assert put.status_code == 200, put.text
    done = client.post(f"/api/v1/uploads/{sid}/finalise", headers=headers)
    assert done.status_code == 200, done.text
    assert done.json()["document"]["sha256"] == sha(PDF)
    conn = db.connect(path)
    try:
        assert (
            conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0] == 1
        )  # registered in the real store
        assert (
            conn.execute("SELECT COUNT(*) FROM upload_chunks").fetchone()[0] == 0
        )  # chunks gone after assembly
    finally:
        conn.close()
    assert (tmp_path / "originals" / CASE).is_dir()  # the original is on disk, by hash


@pytest.mark.parametrize(("db_path", "originals"), [(False, False), (True, False), (False, True)])
def test_app_03_with_the_service_unset_the_upload_routes_still_answer_503(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, db_path: bool, originals: bool
) -> None:
    configure(monkeypatch, tmp_path, db_path=db_path, originals=originals)
    harness = Harness()
    assert harness.app.state.upload_service is None
    headers = harness.bearer(harness.login("officer1"))
    got = harness.client.get("/api/v1/uploads/SES-none", headers=headers)
    assert got.status_code == 503 and got.json()["error"]["code"] == "E-SYS-002"
    made = harness.client.post(
        "/api/v1/uploads",
        json={
            "case_id": CASE,
            "slot": "BANK_STATEMENT",
            "expected_size_bytes": 5,
            "expected_sha256": "0" * 64,
        },
        headers=headers,
    )
    assert made.status_code == 503 and made.json()["error"]["code"] == "E-SYS-002"


def test_app_04_a_relative_originals_directory_is_refused_so_the_service_is_unset(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    configure(monkeypatch, tmp_path, originals=False)
    monkeypatch.setenv("SAAKSHYA_ORIGINALS_DIR", "relative/dir")
    assert Harness().app.state.upload_service is None
