"""Backup and restore of the database and the original files (scripts/backup.py)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock
from tests.store.policy_seed import SEEDED_RULES
from tests.store.test_decisions import _CASE_ID, _request, _seed_ready_case

from saakshya.contracts.enums import CaseStatus
from saakshya.store import audit_chain, db
from saakshya.store.decisions import finalize_decision
from saakshya.store.original_files import FileOriginalStore
from saakshya.store.repos import cases

pytestmark = pytest.mark.integration
SCRIPT = Path(__file__).parents[2] / "scripts" / "backup.py"
PDF = b"%PDF-1.4 synthetic"


def _run(*args: str | Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *map(str, args)], capture_output=True, text=True, check=False
    )


class Place:
    """A live database with a decided case and one original file, and the folders around it."""

    def __init__(self, root: Path) -> None:
        self.db, self.originals = root / "live data" / "live.db", root / "live data" / "originals"
        self.out, self.new_db, self.new_originals = (
            root / "backup",
            root / "new.db",
            root / "new-originals",
        )
        self.originals.mkdir(parents=True)
        self.conn = db.connect_and_migrate(str(self.db))
        clock = FakeClock()
        _seed_ready_case(self.conn, clock)
        finalize_decision(
            self.conn,
            clock,
            _request(),
            actor_user_id="officer-1",
            request_id="req-1",
            required_rule_ids=SEEDED_RULES,
        )
        self.key = FileOriginalStore(self.originals).put_original(_CASE_ID, PDF)

    def backup(self) -> subprocess.CompletedProcess[str]:
        return _run("backup", "--db", self.db, "--originals", self.originals, "--out", self.out)

    def restore(self) -> subprocess.CompletedProcess[str]:
        return _run(
            "restore", "--from", self.out, "--db", self.new_db, "--originals", self.new_originals
        )  # fmt: skip

    def nothing_restored(self) -> bool:
        return not self.new_db.exists() and not self.new_originals.exists()


@pytest.fixture
def place(tmp_path: Path) -> Place:
    return Place(tmp_path)


def test_a_decided_case_and_its_file_come_back(place: Place) -> None:
    made = place.backup()
    assert made.returncode == 0, made.stderr
    manifest = json.loads((place.out / "manifest.json").read_text())
    assert manifest["schema_version"] == db._schema_version(place.conn)
    assert manifest["checkpoint"]["seq"] == 1
    assert set(manifest["files"]) == {
        "saakshya.db",
        f"originals/{_CASE_ID}/{place.key[:2]}/{place.key}",
    }
    assert manifest["files"]["saakshya.db"] == (
        hashlib.sha256((place.out / "saakshya.db").read_bytes()).hexdigest()
    )

    back = place.restore()
    assert back.returncode == 0, back.stderr
    conn = db.connect_and_migrate(str(place.new_db))  # as the app opens it
    case = cases.get_case(conn, _CASE_ID)
    assert case is not None and case.status == CaseStatus.APPROVED
    assert conn.execute("SELECT status FROM ledger_drafts").fetchone()["status"] == "SANCTIONED"
    assert audit_chain.verify_chain(conn) is None
    assert FileOriginalStore(place.new_originals).get_original(_CASE_ID, place.key) == PDF


def test_only_the_owner_can_read_a_backup_and_a_restored_copy(place: Place) -> None:
    place.backup()
    place.restore()
    for folder in (place.out, place.new_originals):
        assert folder.stat().st_mode & 0o077 == 0
    for file in (place.out / "saakshya.db", place.new_db):
        assert file.stat().st_mode & 0o077 == 0


@pytest.mark.parametrize("which", ["db", "original"])
def test_a_changed_file_in_the_backup_is_caught(place: Place, which: str) -> None:
    place.backup()
    file = place.out / (
        "saakshya.db" if which == "db" else f"originals/{_CASE_ID}/{place.key[:2]}/{place.key}"
    )
    data = bytearray(file.read_bytes())
    data[-1] ^= 1
    file.write_bytes(data)
    back = place.restore()
    assert back.returncode == 1 and "changed" in back.stderr
    assert place.nothing_restored()


def test_a_missing_or_an_extra_file_is_caught(place: Place) -> None:
    place.backup()
    extra = place.out / "originals" / "extra"
    extra.write_bytes(b"x")
    assert place.restore().returncode == 1 and place.nothing_restored()
    extra.unlink()
    (place.out / f"originals/{_CASE_ID}/{place.key[:2]}/{place.key}").unlink()
    assert place.restore().returncode == 1 and place.nothing_restored()


def test_a_log_cut_off_before_the_checksums_were_made_again_is_caught(place: Place) -> None:
    """Somebody removes the last line and also writes the new checksum. The checkpoint still tells."""
    place.backup()
    copy = sqlite3.connect(place.out / "saakshya.db")
    copy.execute("DROP TRIGGER audit_log_no_delete")
    copy.execute("DELETE FROM audit_log")
    copy.commit()
    copy.close()
    manifest = json.loads((place.out / "manifest.json").read_text())
    manifest["files"]["saakshya.db"] = hashlib.sha256(
        (place.out / "saakshya.db").read_bytes()
    ).hexdigest()
    (place.out / "manifest.json").write_text(json.dumps(manifest))
    back = place.restore()
    assert back.returncode == 1 and "TRUNCATED" in back.stderr
    assert place.nothing_restored()


@pytest.mark.parametrize("name", ["../outside", "/etc/passwd", "originals/../../outside"])
def test_a_manifest_cannot_point_outside_the_backup(place: Place, name: str) -> None:
    place.backup()
    file = place.out / "manifest.json"
    manifest = json.loads(file.read_text())
    manifest["files"][name] = "0" * 64
    file.write_text(json.dumps(manifest))
    assert place.restore().returncode == 1 and place.nothing_restored()


@pytest.mark.parametrize("which", ["new_db", "new_originals"])
def test_restore_never_writes_over_something(place: Place, which: str) -> None:
    place.backup()
    target: Path = getattr(place, which)
    if which == "new_db":
        target.write_text("something of mine")
    else:
        target.mkdir()
    back = place.restore()
    assert back.returncode == 2 and "already there" in back.stderr
    assert target.is_dir() or target.read_text() == "something of mine"
    assert not (place.new_originals if which == "new_db" else place.new_db).exists()


def test_backup_never_writes_over_something_and_creates_no_database(place: Place) -> None:
    assert place.backup().returncode == 0
    before = (place.out / "manifest.json").read_text()
    assert place.backup().returncode == 2
    assert (place.out / "manifest.json").read_text() == before
    gone = place.db.with_name("no-such.db")
    out = place.out.with_name("other")
    missing = _run("backup", "--db", gone, "--originals", place.originals, "--out", out)
    assert missing.returncode == 2 and not gone.exists() and not out.exists()


def test_a_backup_while_somebody_writes_holds_only_what_was_finished(place: Place) -> None:
    place.conn.execute("BEGIN IMMEDIATE")
    place.conn.execute(
        "UPDATE cases SET applicant_name = 'half done' WHERE case_id = ?", (_CASE_ID,)
    )
    try:
        made = place.backup()
    finally:
        place.conn.execute("ROLLBACK")
    assert made.returncode == 0, made.stderr
    assert place.restore().returncode == 0
    row = sqlite3.connect(place.new_db).execute("SELECT applicant_name FROM cases").fetchone()
    assert row[0] == "Dec Co"


def test_a_half_written_upload_is_left_out(place: Place) -> None:
    (place.originals / _CASE_ID / place.key[:2] / ".tmp-0123").write_bytes(b"half")
    assert place.backup().returncode == 0
    assert not list(place.out.rglob(".tmp-*"))
    assert place.restore().returncode == 0
