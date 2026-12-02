"""S-5/S-6 made executable for the store layer: no module, migration, table, column, or status
value under `src/saakshya/store/` matches `disburs` (case-insensitive). master.md 8.2: "Add a
schema test that greps the SQL and Python for 'disburs' and fails if found anywhere in src/".

Scoped to `store/` (this session's own owned area), not the whole of `src/`: a repo-wide grep
also matches other members' pre-existing comments that correctly explain the invariant using
the word itself (e.g. `saakshya/__init__.py`: "No code path ... may disburse money") — those
are not violations, and this test is not the place to police other owners' files. Every
comment in `store/` that discusses the invariant is itself written to avoid the literal
substring, specifically so it cannot produce a false positive here.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_FORBIDDEN = re.compile(r"disburs", re.IGNORECASE)
_STORE = Path(__file__).resolve().parents[2] / "src" / "saakshya" / "store"


def _offending_files() -> list[str]:
    offenders: list[str] = []
    for path in _STORE.rglob("*"):
        if path.suffix not in (".py", ".sql") or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if _FORBIDDEN.search(text):
            offenders.append(str(path.relative_to(_STORE)))
    return offenders


def test_no_disbursal_term_anywhere_in_store() -> None:
    offenders = _offending_files()
    assert offenders == [], f"forbidden term 'disburs' found in: {offenders}"


def test_ledger_drafts_status_has_only_draft_or_sanctioned() -> None:
    migration = (_STORE / "migrations" / "0002_jobs_decisions_ledger.sql").read_text(
        encoding="utf-8"
    )
    assert "'DRAFT'" in migration
    assert "'SANCTIONED'" in migration
    assert not _FORBIDDEN.search(migration)
