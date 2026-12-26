"""T-STO-LLM-01..: migration 0005 (llm_cache, llm_calls) and the store's LLM ports."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from tests.store.conftest import FakeClock, insert_case_as_plain_sql

from saakshya.contracts.audit import ActorKind, AuditAction
from saakshya.contracts.enums import AgentName
from saakshya.contracts.llm import CachedResponse, LLMCallRecord, LLMStatus
from saakshya.store import db, lifecycle
from saakshya.store.db import MIGRATIONS_DIR, connect, migrate
from saakshya.store.llm_ports import StoreLLMCache, StoreLLMCallLog

pytestmark = pytest.mark.unit
KEY = "a1" * 32
DIGEST = "sha256:test-model"


def _run(conn: sqlite3.Connection, clock: FakeClock) -> str:
    case = lifecycle.create_case(
        conn, clock, applicant_name="Synthetic Co", created_by="user-1", request_id="req-1"
    )
    lifecycle.start_run(conn, clock, case.case_id, request_id="req-2")
    return case.case_id


def _record(**kw: object) -> LLMCallRecord:
    base: dict[str, object] = {
        "prompt_id": "cam_reword",
        "prompt_version": 1,
        "model_digest": DIGEST,
        "prompt_hash": "b" * 64,
        "status": LLMStatus.OK,
        "cached": False,
        "tokens_in": 10,
        "tokens_out": 20,
        "duration_ms": 5,
    }
    return LLMCallRecord(**{**base, **kw})  # type: ignore[arg-type]


def _log(conn: sqlite3.Connection, clock: FakeClock, case_id: str) -> StoreLLMCallLog:
    return StoreLLMCallLog(
        conn,
        clock,
        case_id=case_id,
        run_no=1,
        agent=AgentName.CAM_WRITER,
        model_names={DIGEST: "small-model"},
    )


# ---- migration -------------------------------------------------------------------------------


def test_t_sto_llm_01_0005_applies_on_top_of_an_existing_version_4_database(tmp_path: Path) -> None:
    path = str(tmp_path / "old.db")
    conn = connect(path)
    conn.execute(
        "CREATE TABLE schema_version (version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    for number in range(1, 5):  # a database exactly as it was before this change
        (sql_path,) = list(MIGRATIONS_DIR.glob(f"{number:04d}_*.sql"))
        conn.executescript(sql_path.read_text(encoding="utf-8"))
        conn.execute("INSERT INTO schema_version VALUES (?, datetime('now'))", (number,))
    clock = FakeClock()
    case_id = "CASE-OLD"
    insert_case_as_plain_sql(conn, case_id)
    lifecycle.audit_auth_event(
        conn,
        clock,
        action=AuditAction.AUTH_LOGIN_SUCCEEDED,
        actor_kind=ActorKind.USER,
        actor_user_id="user-1",
        subject_ref=None,
        request_id="req-1",
    )
    before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    assert before > 0
    conn.close()

    reopened = connect(path)
    assert migrate(reopened) == 11
    assert reopened.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before  # untouched
    assert reopened.execute("SELECT case_id FROM cases").fetchone()["case_id"] == case_id
    tables = {
        r["name"] for r in reopened.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert {"llm_cache", "llm_calls"} <= tables
    assert migrate(reopened) == 11  # idempotent
    reopened.close()


def test_t_sto_llm_02_a_fresh_database_gets_both_tables(conn: sqlite3.Connection) -> None:
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(llm_calls)")}
    assert {"case_id", "agent", "prompt_id", "prompt_version", "model_name", "model_digest",
            "input_hash", "tokens_in", "tokens_out", "duration_ms", "cached"} <= columns  # fmt: skip
    assert not {c for c in columns if "text" in c or "prompt_text" in c or "document" in c}


def test_t_sto_llm_03_llm_calls_is_append_only(conn: sqlite3.Connection, clock: FakeClock) -> None:
    _log(conn, clock, _run(conn, clock)).record(_record())
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE llm_calls SET tokens_out = 0")
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("DELETE FROM llm_calls")


@pytest.mark.parametrize(
    "bad",
    [
        {"cache_key": "short"},
        {"model_digest": ""},
        {"prompt_hash": ""},
    ],
)
def test_t_sto_llm_04_the_cache_table_refuses_malformed_rows(
    conn: sqlite3.Connection, bad: dict[str, str]
) -> None:
    row = {"cache_key": KEY, "model_digest": DIGEST, "prompt_hash": "b" * 64, **bad}
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO llm_cache VALUES (?, ?, ?, '{}', '2026-12-15T00:00:00+00:00')",
            (row["cache_key"], row["model_digest"], row["prompt_hash"]),
        )


def test_t_sto_llm_05_a_call_for_an_unknown_run_is_refused(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    log = StoreLLMCallLog(conn, clock, case_id="CASE-NOPE", run_no=1, agent=AgentName.POLICY)
    with pytest.raises(sqlite3.IntegrityError):
        log.record(_record())


# ---- cache port ------------------------------------------------------------------------------


def _cached(text: str = "answer") -> CachedResponse:
    return CachedResponse(
        text=text, model_digest=DIGEST, prompt_hash="b" * 64, tokens_in=10, tokens_out=20
    )


def test_t_sto_llm_06_the_cache_round_trips_text_and_json(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    cache = StoreLLMCache(conn, clock)
    assert cache.get(KEY) is None
    structured = CachedResponse(
        parsed_json={"a": [1, "x", None]}, model_digest=DIGEST, prompt_hash="c" * 64,
        tokens_in=1, tokens_out=2,
    )  # fmt: skip
    cache.put(KEY, _cached())
    cache.put("b2" * 32, structured)
    assert cache.get(KEY) == _cached()
    assert cache.get("b2" * 32) == structured


def test_t_sto_llm_07_the_first_answer_for_a_key_wins(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    cache = StoreLLMCache(conn, clock)
    cache.put(KEY, _cached("first"))
    cache.put(KEY, _cached("second"))  # a different answer for the same key is ignored
    got = cache.get(KEY)
    assert got is not None and got.text == "first"
    cache.put(KEY, _cached("first"))  # an identical write is a no-op
    assert conn.execute("SELECT COUNT(*) FROM llm_cache").fetchone()[0] == 1


@pytest.mark.parametrize("key", ["", "x" * 64, "A1" * 32, "a1" * 31, "a1" * 33])
def test_t_sto_llm_08_a_malformed_key_is_rejected(
    conn: sqlite3.Connection, clock: FakeClock, key: str
) -> None:
    cache = StoreLLMCache(conn, clock)
    with pytest.raises(ValueError):
        cache.put(key, _cached())
    with pytest.raises(ValueError):
        cache.get(key)


def test_t_sto_llm_09_the_cache_survives_a_new_connection(tmp_path: Path) -> None:
    path = str(tmp_path / "c.db")
    first = db.connect_and_migrate(path)
    StoreLLMCache(first, FakeClock()).put(KEY, _cached())
    first.close()
    second = db.connect_and_migrate(path)
    got = StoreLLMCache(second, FakeClock()).get(KEY)
    assert got == _cached()
    second.close()


# ---- call log port ---------------------------------------------------------------------------


def test_t_sto_llm_10_a_call_is_logged_with_its_ids_names_and_sizes(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run(conn, clock)
    log = _log(conn, clock, case_id)
    log.record(_record())
    log.record(_record(cached=True, tokens_in=0, tokens_out=0, duration_ms=0))
    log.record(
        _record(status=LLMStatus.FAILED, model_digest="", prompt_hash="", error_code="E-LLM-005")
    )
    rows = conn.execute("SELECT * FROM llm_calls ORDER BY call_id").fetchall()
    assert [r["cached"] for r in rows] == [0, 1, 0]
    first = rows[0]
    assert (first["case_id"], first["run_no"], first["agent"]) == (case_id, 1, "cam_writer")
    assert (first["prompt_id"], first["prompt_version"]) == ("cam_reword", 1)
    assert (first["model_name"], first["model_digest"]) == ("small-model", DIGEST)
    assert first["input_hash"] == "b" * 64
    assert (first["tokens_in"], first["tokens_out"], first["duration_ms"]) == (10, 20, 5)
    assert rows[2]["status"] == "FAILED" and rows[2]["error_code"] == "E-LLM-005"
    assert rows[2]["model_name"] == "" and rows[2]["model_digest"] == ""


def test_t_sto_llm_11_an_unknown_digest_gets_an_empty_model_name(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run(conn, clock)
    _log(conn, clock, case_id).record(_record(model_digest="sha256:other"))
    assert conn.execute("SELECT model_name FROM llm_calls").fetchone()["model_name"] == ""


def test_t_sto_llm_12_logging_does_not_touch_the_audit_chain(
    conn: sqlite3.Connection, clock: FakeClock
) -> None:
    case_id = _run(conn, clock)
    before = conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0]
    _log(conn, clock, case_id).record(_record())
    StoreLLMCache(conn, clock).put(KEY, _cached())
    assert conn.execute("SELECT COUNT(*) FROM audit_log").fetchone()[0] == before
