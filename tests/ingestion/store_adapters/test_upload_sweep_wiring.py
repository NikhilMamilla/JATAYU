"""T-SWP-01..: abandoned upload chunks are removed by the live worker loop (hardening item 23).

`sweep_expired_uploads` existed but nothing called it, so chunks of an abandoned upload stayed in the database for
ever. The worker's sweep step (the one that requeues silent jobs) now calls it too."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from structlog.testing import capture_logs
from tests.ingestion.store_adapters.test_upload_adapters import CASE, CHUNK, PDF, Rig, sha

from saakshya.contracts.enums import DocType
from saakshya.orchestrator import ingestion_wiring, main
from saakshya.store import db, lifecycle

pytestmark = pytest.mark.unit


def chunk_sessions(rig: Rig) -> list[str]:
    rows = rig.conn.execute(
        "SELECT DISTINCT session_id FROM upload_chunks ORDER BY session_id"
    ).fetchall()
    return [r["session_id"] for r in rows]


def open_session(rig: Rig, extra: bytes = b"") -> str:
    data = PDF + extra
    session = rig.service.create_session(
        case_id=CASE,
        slot=DocType.BANK_STATEMENT,
        expected_size_bytes=len(data),
        expected_sha256=sha(data),
        actor_user_id="u-officer",
    )
    for i in range(0, len(data), CHUNK):
        piece = data[i : i + CHUNK]
        rig.service.accept_chunk(session.session_id, i // CHUNK, piece, sha(piece))
    return session.session_id


def test_swp_01_the_worker_loop_removes_the_chunks_of_an_expired_upload_and_keeps_a_live_one(
    tmp_path: Path,
) -> None:
    rig = Rig(tmp_path)
    old = open_session(rig)
    rig.clock.advance(hours=23)
    fresh = open_session(rig, extra=b"\x00")
    rig.clock.advance(hours=2)  # `old` is 25 hours old, `fresh` is 2
    assert chunk_sessions(rig) == sorted([old, fresh])
    ran = main.serve(rig.conn, rig.clock, main.prepare(), until_idle=True, sweep_every_s=3600)  # type: ignore[arg-type]
    assert ran == 0  # no job was queued: the loop only swept
    assert chunk_sessions(rig) == [fresh]
    states = dict(rig.conn.execute("SELECT session_id, state FROM upload_sessions").fetchall())
    assert states[old] == "EXPIRED" and states[fresh] == "OPEN"


def test_swp_02_a_failing_upload_sweep_never_stops_the_jobs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = Rig(tmp_path)
    record = lifecycle.create_case(
        rig.conn,
        rig.clock,
        applicant_name="Synthetic",
        created_by="u-officer",
        request_id="req-c",  # type: ignore[arg-type]
    )
    lifecycle.start_run(rig.conn, rig.clock, str(record.case_id), request_id="req-r")  # type: ignore[arg-type]

    def boom(*_a: object, **_k: object) -> tuple[str, ...]:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(ingestion_wiring, "sweep_expired_uploads", boom)
    assert main.serve(rig.conn, rig.clock, main.prepare(), until_idle=True, sweep_every_s=3600) == 1  # type: ignore[arg-type]


def test_swp_03_the_sweep_is_not_called_between_sweep_intervals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = Rig(tmp_path)
    calls: list[int] = []
    monkeypatch.setattr(
        ingestion_wiring, "sweep_expired_uploads", lambda *_a, **_k: calls.append(1) or ()
    )
    main.serve(rig.conn, rig.clock, main.prepare(), until_idle=True, sweep_every_s=3600)  # type: ignore[arg-type]
    assert calls == [1]  # once at start, then the interval has not passed


MARKER = "synthetic-marker-8f3a"
SWEEP_EVENT = "worker.upload_sweep_failed"


def queue_one_job(rig: Rig) -> None:
    record = lifecycle.create_case(
        rig.conn,
        rig.clock,
        applicant_name="Synthetic",
        created_by="u-officer",
        request_id="req-c",  # type: ignore[arg-type]
    )
    lifecycle.start_run(rig.conn, rig.clock, str(record.case_id), request_id="req-r")  # type: ignore[arg-type]


def serve_once(rig: Rig) -> int:
    return main.serve(rig.conn, rig.clock, main.prepare(), until_idle=True, sweep_every_s=3600)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("payload", "error_type"),
    [
        (f"{{not json {MARKER}", "JSONDecodeError"),
        (f'{{"{MARKER}": 1}}', "KeyError"),
        (f'["{MARKER}"]', "TypeError"),
    ],
    ids=["not_json", "no_session", "wrong_type"],
)
def test_swp_04_a_corrupt_session_payload_is_logged_by_type_and_never_stops_the_jobs(
    tmp_path: Path, payload: str, error_type: str
) -> None:
    """Hardening item 35: `json.loads` and the payload lookups raise ValueError, KeyError or TypeError, not
    sqlite3.Error. The sweep step must log and go on, so the queued job still runs. Only the exception type is
    logged: no message, no traceback (`exc_info`), nothing from the row."""
    rig = Rig(tmp_path)
    open_session(rig)
    with db.transaction(rig.conn):
        rig.conn.execute("UPDATE upload_sessions SET payload_json = ?", (payload,))
    rig.clock.advance(
        hours=25
    )  # the session is past its expiry, so the sweep reads the corrupt payload
    queue_one_job(rig)
    with capture_logs() as entries:
        assert serve_once(rig) == 1
    assert entries == [{"event": SWEEP_EVENT, "error_type": error_type, "log_level": "error"}]
    assert MARKER not in repr(entries)


def test_swp_05_the_sqlite_case_is_still_logged_by_type_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = Rig(tmp_path)
    queue_one_job(rig)

    def boom(*_a: object, **_k: object) -> tuple[str, ...]:
        raise sqlite3.OperationalError(f"database is locked {MARKER}")

    monkeypatch.setattr(ingestion_wiring, "sweep_expired_uploads", boom)
    with capture_logs() as entries:
        assert serve_once(rig) == 1
    assert entries == [
        {"event": SWEEP_EVENT, "error_type": "OperationalError", "log_level": "error"}
    ]


def test_swp_06_an_error_message_that_carries_row_content_never_reaches_the_rendered_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The control for T-SWP-04: the real renderer, and an exception whose message and traceback hold the marker."""
    rig = Rig(tmp_path)
    queue_one_job(rig)

    def boom(*_a: object, **_k: object) -> tuple[str, ...]:
        raise ValueError(f"bad row {MARKER}")

    monkeypatch.setattr(ingestion_wiring, "sweep_expired_uploads", boom)
    assert serve_once(rig) == 1
    seen = capsys.readouterr()
    rendered = seen.out + seen.err
    assert SWEEP_EVENT in rendered  # the log line is there, so the capture is not vacuous
    assert MARKER not in rendered and "Traceback" not in rendered
