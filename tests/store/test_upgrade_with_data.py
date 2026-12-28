"""A database of every older version, with real rows in it, is upgraded: nothing is lost and the audit trail holds."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType, Role
from saakshya.store import audit_chain, db
from saakshya.store.repos import documents, users

pytestmark = pytest.mark.integration
NEWEST = len(db._available_migrations())
TABLES = ("cases", "documents", "users", "runs", "audit_log")


@pytest.mark.parametrize("old", range(1, NEWEST))
def test_an_old_database_with_data_is_upgraded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, old: int
) -> None:
    path, clock, all_steps = str(tmp_path / "old.db"), FakeClock(), db._available_migrations()
    with monkeypatch.context() as patch:
        patch.setattr(db, "_available_migrations", lambda: all_steps[:old])
        conn = db.connect_and_migrate(path)
    at = clock.now()
    with db.transaction(conn):
        users.insert_user(
            conn, user_id="u-1", username="u-1", password_hash="x", role=Role.OFFICER, at=at
        )
        conn.execute(
            "INSERT INTO cases (case_id, applicant_name, status, case_version, current_run_no, "
            "synthetic, created_by, created_at, updated_at) "
            "VALUES ('CASE-1', 'SYNTHETIC Co', 'RUNNING', 2, 1, 1, 'u-1', ?, ?)",
            (at.isoformat(), at.isoformat()),
        )
        conn.execute(
            "INSERT INTO runs (run_id, case_id, run_no, status, started_at) "
            "VALUES ('RUN-1', 'CASE-1', 1, 'RUNNING', ?)",
            (at.isoformat(),),
        )
        paper = Document(
            doc_id="DOC-1",
            case_id="CASE-1",
            sha256="a" * 64,
            doc_type=DocType.BANK_STATEMENT,
            page_count=1,
            size_bytes=1,
        )
        documents.insert_document(conn, paper, at=at)
        for action in (AuditAction.CASE_CREATED, AuditAction.RUN_STARTED):
            audit_chain.append_event(
                conn,
                action=action,
                actor_kind=ActorKind.USER,
                actor_user_id="u-1",
                case_id="CASE-1",
                request_id="req-1",
                at=at,
            )
    before = {t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}")] for t in TABLES}
    conn.close()

    conn = db.connect_and_migrate(path)
    assert conn.execute("SELECT MAX(version) FROM schema_version").fetchone()[0] == NEWEST
    for table, rows in before.items():
        now = [dict(r) for r in conn.execute(f"SELECT * FROM {table}")]
        assert len(now) == len(rows) > 0
        for was, row in zip(rows, now, strict=True):
            assert was.items() <= row.items(), table  # a new column may come, no value changes
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert audit_chain.verify_chain(conn) is None
    assert documents.list_documents(conn, "CASE-1") == (paper,)
