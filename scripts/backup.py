"""Back up the database and the original files while the app runs, and restore them to a new place.

    python scripts/backup.py backup --db PATH --originals DIR --out DIR
    python scripts/backup.py restore --from DIR --db NEWPATH --originals NEWDIR

Neither command writes over anything. `restore` checks every file before and after copying, then the database, the
audit trail and its checkpoint, and removes its own copies when something does not fit. Exit code 0 only when all is
well; 1 when the backup is damaged; 2 when a path cannot be used. See docs/runbooks/backup.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from saakshya.store.audit_chain import Checkpoint, check_against, checkpoint

FORMAT = "saakshya-backup-1"
DB, ORIGINALS, MANIFEST = "saakshya.db", "originals", "manifest.json"


class DamagedError(Exception):
    """The backup is not what was saved."""


class PathProblemError(Exception):
    """A path that is missing or already used."""


def _read_only(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def _files(root: Path) -> list[Path]:
    """Every file under `root`. Links are refused: one could bring in a file from elsewhere."""
    found = sorted(root.rglob("*"))
    if any(p.is_symlink() for p in found):
        raise DamagedError(f"there is a link in {root}")
    return [p for p in found if p.is_file()]


def _checksums(root: Path) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): _sha256(p) for p in _files(root) if p != root / MANIFEST
    }


def _copy(source: Path, target: Path) -> None:
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(source, target)
    target.chmod(0o600)


def _check_database(path: Path, taken: Checkpoint) -> None:
    conn = _read_only(path)
    try:
        answer = conn.execute("PRAGMA integrity_check").fetchone()[0]
        if answer != "ok":
            raise DamagedError(f"the database is damaged: {answer}")
        found = check_against(conn, taken)  # this checks the whole chain too
        if found.status != "OK":
            raise DamagedError(f"the audit trail does not match its checkpoint: {found.status}")
    except sqlite3.DatabaseError as exc:
        raise DamagedError(f"the database cannot be read: {exc}") from exc
    finally:
        conn.close()


def backup(db: Path, originals: Path, out: Path) -> str:
    if not db.is_file() or not originals.is_dir():
        raise PathProblemError(f"{originals if db.is_file() else db} is not there")
    if out.exists():
        raise PathProblemError(f"{out} is already there")
    out.mkdir(mode=0o700, parents=True)
    # The database first: a file is stored before the database speaks of it, so every file it names is there afterwards.
    source, copy = _read_only(db), sqlite3.connect(out / DB)
    try:
        source.backup(copy)
        copy.execute("PRAGMA journal_mode = DELETE")  # one file, nothing beside it
        copy.row_factory = sqlite3.Row
        now = datetime.now(UTC)
        taken = checkpoint(copy, now)
        version = copy.execute("SELECT MAX(version) FROM schema_version").fetchone()[0]
    finally:
        copy.close()
        source.close()
    (out / DB).chmod(0o600)
    (out / ORIGINALS).mkdir(mode=0o700)
    for file in _files(originals):
        if not file.name.startswith(".tmp-"):  # an upload that is being written
            _copy(file, out / ORIGINALS / file.relative_to(originals))
    _check_database(out / DB, taken)
    files = _checksums(out)
    manifest = {
        "format": FORMAT,
        "taken_at": now.isoformat(),
        "schema_version": version,
        "checkpoint": json.loads(taken.to_json()),
        "files": files,
    }
    # Last, so a backup that was stopped half way has none and cannot be restored.
    with os.fdopen(os.open(out / MANIFEST, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(json.dumps(manifest, indent=2) + "\n")
    return f"Saved the database and {len(files) - 1} original files in {out}. Keep a copy on another computer."


def _read_manifest(folder: Path) -> tuple[Checkpoint, dict[str, str]]:
    try:
        data = json.loads((folder / MANIFEST).read_text(encoding="utf-8"))
        if data["format"] != FORMAT or DB not in data["files"]:
            raise ValueError("it is not a manifest of this app")
        return Checkpoint.from_json(json.dumps(data["checkpoint"])), dict(data["files"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise DamagedError(f"{MANIFEST} cannot be used: {exc}") from exc


def _compare(found: dict[str, str], expected: dict[str, str]) -> None:
    """The names come from the files that are there, never from the manifest, so it cannot point elsewhere."""
    wrong = sorted(n for n in found.keys() | expected.keys() if found.get(n) != expected.get(n))
    if wrong:
        raise DamagedError(f"{len(wrong)} files were changed, added or removed, first: {wrong[0]}")


def restore(folder: Path, db: Path, originals: Path) -> str:
    if not folder.is_dir():
        raise PathProblemError(f"{folder} is not there")
    for target in (db, Path(f"{db}-wal"), Path(f"{db}-shm"), originals):
        if target.exists() or target.is_symlink():
            raise PathProblemError(f"{target} is already there")
    taken, expected = _read_manifest(folder)
    _compare(_checksums(folder), expected)
    try:
        _copy(folder / DB, db)
        originals.mkdir(mode=0o700, parents=True)
        for file in _files(folder / ORIGINALS):
            _copy(file, originals / file.relative_to(folder / ORIGINALS))
        copied = {f"{ORIGINALS}/{name}": sha for name, sha in _checksums(originals).items()}
        _compare({DB: _sha256(db), **copied}, expected)
        _check_database(db, taken)
    except BaseException:  # both targets are ours: they were not there when we began
        db.unlink(missing_ok=True)
        shutil.rmtree(originals, ignore_errors=True)
        raise
    return f"Restored {len(expected) - 1} original files and the database. The audit trail matches line {taken.seq}."


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup and restore")
    commands = parser.add_subparsers(dest="command", required=True)
    save = commands.add_parser("backup")
    save.add_argument("--db", type=Path, required=True)
    save.add_argument("--originals", type=Path, required=True)
    save.add_argument("--out", type=Path, required=True)
    back = commands.add_parser("restore")
    back.add_argument("--from", type=Path, required=True, dest="folder")
    back.add_argument("--db", type=Path, required=True)
    back.add_argument("--originals", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.command == "backup":
            print(backup(args.db, args.originals, args.out))
        else:
            print(restore(args.folder, args.db, args.originals))
    except DamagedError as exc:
        print(f"Stopped, this is not safe to use: {exc}", file=sys.stderr)
        return 1
    except (PathProblemError, OSError, sqlite3.Error) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
