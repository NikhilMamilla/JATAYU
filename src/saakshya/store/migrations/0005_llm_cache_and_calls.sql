-- 0005_llm_cache_and_calls.sql: the LLM layer's cache and call log (W3-SK-04, part 2).
--
-- Purely additive: two new tables, no change to an existing table, no data rewrite, so it applies
-- on top of any database at version 4.
--
-- llm_cache: one row per cache key. The key is sha256 over the model digest, the prompt id and
-- version and the rendered input (built by llm/keys.py, never here). It holds the model's own
-- answer so a run can be replayed without a model. First write wins: the same key is never
-- overwritten, so a replay always sees the first answer.
--
-- llm_calls: append-only accounting, one row per call or refusal. It stores ids, sizes, hashes,
-- the model name and digest, and status. It does NOT store prompt text or document text:
-- `input_hash` is the sha256 of the rendered prompt, nothing more.

CREATE TABLE llm_cache (
    cache_key TEXT PRIMARY KEY CHECK (length(cache_key) = 64),
    model_digest TEXT NOT NULL CHECK (length(model_digest) > 0),
    prompt_hash TEXT NOT NULL CHECK (length(prompt_hash) > 0),
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE llm_calls (
    call_id INTEGER PRIMARY KEY AUTOINCREMENT,
    case_id TEXT NOT NULL,
    run_no INTEGER NOT NULL,
    agent TEXT NOT NULL,
    prompt_id TEXT NOT NULL,
    prompt_version INTEGER NOT NULL CHECK (prompt_version >= 1),
    model_name TEXT NOT NULL DEFAULT '',
    model_digest TEXT NOT NULL DEFAULT '',
    input_hash TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('OK', 'FALLBACK', 'FAILED')),
    cached INTEGER NOT NULL CHECK (cached IN (0, 1)),
    tokens_in INTEGER NOT NULL CHECK (tokens_in >= 0),
    tokens_out INTEGER NOT NULL CHECK (tokens_out >= 0),
    duration_ms INTEGER NOT NULL CHECK (duration_ms >= 0),
    error_code TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (case_id, run_no) REFERENCES runs (case_id, run_no)
);
CREATE INDEX idx_llm_calls_run ON llm_calls(case_id, run_no);

CREATE TRIGGER llm_calls_no_update
BEFORE UPDATE ON llm_calls
BEGIN
    SELECT RAISE(ABORT, 'llm_calls is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER llm_calls_no_delete
BEFORE DELETE ON llm_calls
BEGIN
    SELECT RAISE(ABORT, 'llm_calls is append-only: DELETE is forbidden');
END;
