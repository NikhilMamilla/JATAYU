"""The API and the worker open the same new database at the same moment, and a migration that stops halfway."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from tests.store.conftest import insert_case_as_plain_sql

from saakshya.store import db

pytestmark = pytest.mark.integration
PROGRAMS = 4
ROUNDS = 3
_OPEN = "import sys; sys.stdin.read(1); from saakshya.store import db; db.connect_and_migrate(sys.argv[1]).close()"


def test_programs_that_open_a_new_database_together_all_start(tmp_path: Path) -> None:
    newest = db._available_migrations()[-1][0]
    for n in range(ROUNDS):
        path = str(tmp_path / f"{n}.db")
        started = [
            subprocess.Popen(
                [sys.executable, "-c", "import saakshya.store.db; " + _OPEN, path],
                stdin=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            for _ in range(PROGRAMS)
        ]
        for program in started:  # let all of them go at once
            assert program.stdin is not None
            program.stdin.write("x")
            program.stdin.flush()
        errors = [program.communicate(timeout=60)[1] for program in started]
        assert [p.returncode for p in started] == [0] * PROGRAMS, errors
        conn = db.connect(path)
        assert db._schema_version(conn) == newest
        conn.close()


def test_a_migration_that_stops_halfway_leaves_nothing_behind_and_can_be_repeated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = db._available_migrations()
    number = good[-1][0] + 1
    conn = db.connect_and_migrate(str(tmp_path / "a.db"))
    insert_case_as_plain_sql(conn, "CASE-0001")
    script = tmp_path / f"{number:04d}_next.sql"
    script.write_text("CREATE TABLE half (a TEXT);\nINSERT INTO no_such_table VALUES (1);\n")
    monkeypatch.setattr(db, "_available_migrations", lambda: [*good, (number, script)])
    with pytest.raises(Exception, match="no_such_table"):
        db.migrate(conn)
    assert db._schema_version(conn) == number - 1
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'half'").fetchall()
    script.write_text("CREATE TABLE half (a TEXT);\n")
    assert db.migrate(conn) == number  # not "table half already exists"
    assert conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0] == 1
    conn.close()
