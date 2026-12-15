"""The `llm_cache` and `llm_calls` repositories. Owner: Nikhil (W3-SK-04 part 2 written by Saket,
reviewed by Nikhil). Allowed imports: contracts, stdlib only.

No SQL for these two tables lives anywhere else. `llm_calls` is append-only (database triggers);
`llm_cache` keeps the first answer for a key and never overwrites it.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime

from saakshya.contracts.llm import CachedResponse, LLMCallRecord


def get_cached(conn: sqlite3.Connection, key: str) -> CachedResponse | None:
    row = conn.execute("SELECT response_json FROM llm_cache WHERE cache_key = ?", (key,)).fetchone()
    return None if row is None else CachedResponse.model_validate_json(row["response_json"])


def put_cached(
    conn: sqlite3.Connection, key: str, response: CachedResponse, *, at: datetime
) -> bool:
    """Insert unless the key exists. True when a row was written. Must run in a transaction."""
    cursor = conn.execute(
        "INSERT OR IGNORE INTO llm_cache (cache_key, model_digest, prompt_hash, response_json, "
        "created_at) VALUES (?, ?, ?, ?, ?)",
        (
            key,
            response.model_digest,
            response.prompt_hash,
            response.model_dump_json(),
            at.isoformat(),
        ),
    )
    return cursor.rowcount > 0


def insert_call(
    conn: sqlite3.Connection,
    *,
    case_id: str,
    run_no: int,
    agent: str,
    model_name: str,
    call: LLMCallRecord,
    at: datetime,
) -> int:
    """Append one call row. Must run in a transaction. Returns the new `call_id`."""
    cursor = conn.execute(
        "INSERT INTO llm_calls (case_id, run_no, agent, prompt_id, prompt_version, model_name, "
        "model_digest, input_hash, status, cached, tokens_in, tokens_out, duration_ms, "
        "error_code, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            case_id,
            run_no,
            agent,
            call.prompt_id,
            call.prompt_version,
            model_name,
            call.model_digest,
            call.prompt_hash,
            call.status.value,
            1 if call.cached else 0,
            call.tokens_in,
            call.tokens_out,
            call.duration_ms,
            call.error_code,
            at.isoformat(),
        ),
    )
    call_id = cursor.lastrowid
    if call_id is None:  # pragma: no cover - sqlite always sets it after an INSERT
        raise RuntimeError("insert returned no row id")
    return call_id
