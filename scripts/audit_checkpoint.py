"""Save a checkpoint of the audit trail, or compare the audit trail with one that was kept somewhere else.

    python scripts/audit_checkpoint.py export --db PATH --out FILE
    python scripts/audit_checkpoint.py verify --db PATH --checkpoint FILE

Exit code 0 only when all is well; 1 when lines are missing or changed; 2 when a file cannot be used. The database is
opened for reading only. A checkpoint protects only the lines written before it, and only if it is kept elsewhere.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from saakshya.store.audit_chain import (
    Checkpoint,
    check_against,
    checkpoint,
    verify_chain,
)

WORDS = {
    "OK": "every line up to the checkpoint is still there and unchanged",
    "TRUNCATED": "lines were cut off the end; the last line now is",
    "CHANGED": "the log was written again; another seal is on line",
    "BROKEN": "a line was changed; the first one that does not fit is",
}


def _export(conn: sqlite3.Connection, out: Path) -> int:
    broken = verify_chain(conn)
    if broken is not None:
        print(f"BROKEN: {WORDS['BROKEN']} {broken}. No checkpoint was written.")
        return 1
    taken = checkpoint(conn, datetime.now(UTC))
    with out.open("x", encoding="utf-8") as file:  # never over an older checkpoint
        file.write(taken.to_json() + "\n")
    print(f"Saved line {taken.seq} of the audit trail in {out}. Keep the file somewhere else.")
    return 0


def _verify(conn: sqlite3.Connection, file: Path) -> int:
    found = check_against(conn, Checkpoint.from_json(file.read_text(encoding="utf-8")))
    print(f"{found.status}: {WORDS[found.status]}{'' if found.seq is None else f' {found.seq}'}")
    return 0 if found.status == "OK" else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Checkpoint of the audit trail")
    commands = parser.add_subparsers(dest="command", required=True)
    export = commands.add_parser("export")
    export.add_argument("--db", type=Path, required=True)
    export.add_argument("--out", type=Path, required=True)
    verify = commands.add_parser("verify")
    verify.add_argument("--db", type=Path, required=True)
    verify.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()
    try:
        conn = sqlite3.connect(f"{args.db.resolve().as_uri()}?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        try:
            if args.command == "export":
                return _export(conn, args.out)
            return _verify(conn, args.checkpoint)
        finally:
            conn.close()
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
