"""A checkpoint of the audit trail, kept outside the database, shows what the chain alone cannot: lines cut off the end."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.store import audit_chain, db
from saakshya.store.audit_chain import Checkpoint, check_against, checkpoint

pytestmark = pytest.mark.unit
SCRIPT = Path(__file__).parents[2] / "scripts" / "audit_checkpoint.py"


def _add(conn: sqlite3.Connection, clock: FakeClock, count: int) -> None:
    with db.transaction(conn):
        for i in range(count):
            audit_chain.append_event(
                conn,
                action=AuditAction.CASE_CREATED,
                actor_kind=ActorKind.USER,
                actor_user_id=f"user-{i}",
                request_id=f"req-{i}",
                at=clock.now(),
            )


def _open_the_log(conn: sqlite3.Connection) -> None:
    """The attacker is somebody who got past the triggers that forbid a change."""
    conn.execute("DROP TRIGGER audit_log_no_update")
    conn.execute("DROP TRIGGER audit_log_no_delete")


def _seal_again(conn: sqlite3.Connection) -> None:
    """Write new hashes over the whole log, so the chain itself is fine again."""
    rows = [dict(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY seq")]
    conn.execute("DELETE FROM audit_log")
    conn.execute("DELETE FROM sqlite_sequence WHERE name = 'audit_log'")
    clock = FakeClock()
    with db.transaction(conn):
        for row in rows:
            audit_chain.append_event(
                conn,
                action=AuditAction(row["action"]),
                actor_kind=ActorKind(row["actor_kind"]),
                actor_user_id=row["actor_user_id"],
                request_id=row["request_id"],
                at=clock.now(),
            )


def test_a_checkpoint_names_the_last_line(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _add(conn, clock, 3)
    last = conn.execute("SELECT seq, hash FROM audit_log ORDER BY seq DESC LIMIT 1").fetchone()
    at = clock.now()
    taken = checkpoint(conn, at)
    assert (taken.seq, taken.hash, taken.count, taken.taken_at) == (3, last["hash"], 3, at)
    assert check_against(conn, taken).status == "OK"


def test_more_events_after_the_checkpoint_are_fine(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 3)
    taken = checkpoint(conn, clock.now())
    _add(conn, clock, 4)
    assert check_against(conn, taken).status == "OK"


def test_the_last_line_cut_off_is_found_although_the_chain_is_fine(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 3)
    taken = checkpoint(conn, clock.now())
    _open_the_log(conn)
    conn.execute("DELETE FROM audit_log WHERE seq = 3")
    assert audit_chain.verify_chain(conn) is None  # the gap this feature closes
    assert check_against(conn, taken).status == "TRUNCATED"


def test_the_whole_log_removed_is_truncated(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _add(conn, clock, 2)
    taken = checkpoint(conn, clock.now())
    _open_the_log(conn)
    conn.execute("DELETE FROM audit_log")
    assert check_against(conn, taken).status == "TRUNCATED"


def test_an_edited_line_breaks_the_chain_and_is_named(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 3)
    taken = checkpoint(conn, clock.now())
    _open_the_log(conn)
    conn.execute("UPDATE audit_log SET actor_user_id = 'somebody-else' WHERE seq = 2")
    found = check_against(conn, taken)
    assert (found.status, found.seq) == ("BROKEN", 2)


def test_an_edited_log_with_new_seals_is_changed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 3)
    taken = checkpoint(conn, clock.now())
    _open_the_log(conn)
    conn.execute("UPDATE audit_log SET actor_user_id = 'somebody-else' WHERE seq = 1")
    _seal_again(conn)
    assert audit_chain.verify_chain(conn) is None
    found = check_against(conn, taken)
    assert (found.status, found.seq) == ("CHANGED", 3)


def test_lines_cut_off_and_written_again_are_changed(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 3)
    taken = checkpoint(conn, clock.now())
    _open_the_log(conn)
    conn.execute("DELETE FROM audit_log WHERE seq > 1")
    conn.execute("UPDATE sqlite_sequence SET seq = 1 WHERE name = 'audit_log'")
    _add(conn, clock, 5)
    assert audit_chain.verify_chain(conn) is None
    assert check_against(conn, taken).status == "CHANGED"


def test_an_empty_log_has_a_checkpoint_and_can_grow(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    taken = checkpoint(conn, clock.now())
    assert (taken.seq, taken.hash, taken.count) == (0, "", 0)
    assert check_against(conn, taken).status == "OK"
    _add(conn, clock, 1)
    assert check_against(conn, taken).status == "OK"


@pytest.mark.parametrize("change", ["action = 'NOT_AN_ACTION'", "at = 'not a time'"])
def test_a_line_that_can_no_longer_be_read_is_a_broken_line(
    conn: sqlite3.Connection, clock: FakeClock, change: str
) -> None:
    _add(conn, clock, 3)
    _open_the_log(conn)
    conn.execute(f"UPDATE audit_log SET {change} WHERE seq = 2")
    assert audit_chain.verify_chain(conn) == 2


def test_a_checkpoint_file_is_read_back_as_written(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    _add(conn, clock, 2)
    taken = checkpoint(conn, clock.now())
    assert Checkpoint.from_json(taken.to_json()) == taken


@pytest.mark.parametrize(
    "over",
    [
        {"format": "something-else"},
        {"seq": -1},
        {"seq": "2"},
        {"seq": True},
        {"hash": "abc"},
        {"hash": ""},
        {"count": None},
        {"taken_at": "yesterday"},
        {"seq": 0},
    ],
)
def test_a_file_that_is_no_checkpoint_is_refused(
    conn: sqlite3.Connection, clock: FakeClock, over: dict[str, object]
) -> None:
    _add(conn, clock, 2)
    good = json.loads(checkpoint(conn, clock.now()).to_json())
    with pytest.raises(ValueError):
        Checkpoint.from_json(json.dumps({**good, **over}))


@pytest.mark.parametrize("text", ["", "[]", "{}", "null", "{not json"])
def test_text_that_is_no_checkpoint_is_refused(text: str) -> None:
    with pytest.raises(ValueError):
        Checkpoint.from_json(text)


# ---------------------------------------------------------------- the script


def _run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, check=False
    )


def test_the_script_exports_and_verifies(tmp_path: Path, clock: FakeClock) -> None:
    path, out = tmp_path / "a b.db", tmp_path / "checkpoint.json"  # a space in the path on purpose
    conn = db.connect_and_migrate(str(path))
    _add(conn, clock, 3)
    exported = _run("export", "--db", path, "--out", out)
    assert exported.returncode == 0, exported.stderr
    assert json.loads(out.read_text())["seq"] == 3

    fine = _run("verify", "--db", path, "--checkpoint", out)
    assert fine.returncode == 0 and fine.stdout.startswith("OK:")

    _open_the_log(conn)
    conn.execute("DELETE FROM audit_log WHERE seq = 3")
    cut = _run("verify", "--db", path, "--checkpoint", out)
    assert cut.returncode == 1 and cut.stdout.startswith("TRUNCATED")
    conn.close()


def test_the_script_never_creates_or_overwrites(tmp_path: Path, clock: FakeClock) -> None:
    path, out = tmp_path / "a.db", tmp_path / "checkpoint.json"
    missing = _run("export", "--db", path, "--out", out)
    assert missing.returncode == 2 and not path.exists() and not out.exists()

    conn = db.connect_and_migrate(str(path))
    _add(conn, clock, 1)
    conn.close()
    out.write_text("an older checkpoint")
    assert _run("export", "--db", path, "--out", out).returncode == 2
    assert out.read_text() == "an older checkpoint"
    assert _run("verify", "--db", path, "--checkpoint", out).returncode == 2  # not a checkpoint
