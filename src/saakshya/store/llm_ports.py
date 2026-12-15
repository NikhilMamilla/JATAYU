"""The store's implementation of the LLM layer's two storage ports.

Owner: Nikhil (W3-SK-04 part 2 written by Saket, reviewed by Nikhil). Allowed imports: contracts,
stdlib only. The `llm` package never imports this module: the orchestrator builds these objects
and hands them to the budgeted port as `LLMCachePort` and `LLMCallLogPort` (CCR-002 item 2).

- `StoreLLMCache`: keyed by a 64-hex cache key. First write wins. Each write is its own
  transaction. A malformed key raises `ValueError` (the caller builds the key, so this is a bug).
- `StoreLLMCallLog`: bound to one `(case_id, run_no, agent)`, like `StoreAgentWriter`. It adds the
  case, run, agent and model name that `LLMCallRecord` does not carry. `model_names` maps a model
  digest to its name; an unknown or empty digest gives an empty name.

Neither writes to the audit chain: the call log is accounting, not a state change. Neither stores
prompt text or document text.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Mapping
from typing import Final

from saakshya.contracts.enums import AgentName
from saakshya.contracts.llm import CachedResponse, LLMCallRecord
from saakshya.contracts.ports import Clock
from saakshya.store import db
from saakshya.store.repos import llm as llm_repo

_KEY_RE: Final = re.compile(r"^[0-9a-f]{64}$")


def _check_key(key: str) -> None:
    if not _KEY_RE.fullmatch(key):
        raise ValueError("cache key must be 64 lowercase hex characters")


class StoreLLMCache:
    """`LLMCachePort` over the `llm_cache` table."""

    def __init__(self, conn: sqlite3.Connection, clock: Clock) -> None:
        self._conn = conn
        self._clock = clock

    def get(self, key: str) -> CachedResponse | None:
        _check_key(key)
        return llm_repo.get_cached(self._conn, key)

    def put(self, key: str, response: CachedResponse) -> None:
        _check_key(key)
        at = self._clock.now()
        with db.transaction(self._conn):
            llm_repo.put_cached(self._conn, key, response, at=at)


class StoreLLMCallLog:
    """`LLMCallLogPort` over the append-only `llm_calls` table, for one agent call."""

    def __init__(
        self,
        conn: sqlite3.Connection,
        clock: Clock,
        *,
        case_id: str,
        run_no: int,
        agent: AgentName,
        model_names: Mapping[str, str] | None = None,
    ) -> None:
        self._conn = conn
        self._clock = clock
        self._case_id = case_id
        self._run_no = run_no
        self._agent = agent
        self._model_names = dict(model_names or {})

    def record(self, call: LLMCallRecord) -> None:
        at = self._clock.now()
        name = self._model_names.get(call.model_digest, "")
        with db.transaction(self._conn):
            llm_repo.insert_call(
                self._conn,
                case_id=self._case_id,
                run_no=self._run_no,
                agent=self._agent.value,
                model_name=name,
                call=call,
                at=at,
            )
