"""The officer's helpers over the real store: they answer, and they change nothing."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from synthetic.lab.make import Choice, make

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.enums import DocType
from saakshya.ingestion.identify import identify, printed
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.store import audit_chain, db
from saakshya.store.chain_trial import try_to_change

AT = datetime(2026, 12, 24, 9, 0, tzinfo=UTC)


def _log(tmp_path: Path, lines: int) -> sqlite3.Connection:
    conn = db.connect_and_migrate(str(tmp_path / "x.db"))
    for i in range(lines):
        with conn:
            audit_chain.append_event(conn, at=AT, action=AuditAction.CASE_CREATED, actor_kind=ActorKind.USER, actor_user_id=f"u{i}", request_id=f"request-{i}")  # fmt: skip
    return conn


def test_a_changed_line_is_found_and_the_real_log_stays_as_it_was(tmp_path: Path) -> None:
    conn = _log(tmp_path, 5)
    before = [tuple(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY seq")]
    done = try_to_change(conn, 2)
    assert done is not None
    assert (done.changed_seq, done.found_at, done.found_at_with_new_code) == (2, 2, 3)
    assert [tuple(r) for r in conn.execute("SELECT * FROM audit_log ORDER BY seq")] == before
    assert audit_chain.verify_chain(conn) is None


def test_the_last_line_with_a_fresh_code_is_the_weak_one_and_we_say_so(tmp_path: Path) -> None:
    done = try_to_change(_log(tmp_path, 3), 3)
    assert done is not None and done.found_at == 3 and done.found_at_with_new_code is None


def test_an_unknown_line_or_an_empty_log_gives_nothing(tmp_path: Path) -> None:
    conn = _log(tmp_path, 1)
    assert try_to_change(conn, 9) is None
    assert try_to_change(db.connect_and_migrate(str(tmp_path / "y.db"))) is None


@pytest.mark.parametrize("trick", ["none", "circle", "hide"])
def test_every_file_of_the_lab_is_known_without_its_name(trick: str) -> None:
    files, _ = make(Choice(trick=trick, seed=4))
    warned = 0
    for f in files:
        found = identify(f.pdf, IngestLimits())
        assert (found.doc_type.value, found.sure) == (f.slot, True), f.name
        assert found.name is not None
        warned += bool(found.warnings)
    assert warned == (1 if trick == "hide" else 0)


def test_something_that_is_not_a_pdf_is_never_guessed() -> None:
    found = identify(b"hello", IngestLimits())
    assert found.doc_type is DocType.UNKNOWN and not found.sure and found.error_code


def test_the_ifsc_of_a_payment_line_is_not_taken_for_the_banks_own() -> None:
    assert printed(["Name : A B\n01-04 NEFT ICIC0000456 X 10.00"]) == ("A B", None, None)
    assert printed(["IFSC Code : HDFC0001234"])[2] == "HDFC0001234"
