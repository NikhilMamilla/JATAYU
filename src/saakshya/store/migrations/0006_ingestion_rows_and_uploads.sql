-- 0006_ingestion_rows_and_uploads.sql: the rows the ingestion port writes that had no table, and the
-- upload service's session and chunk storage (W3 Row 3b/3c, R-HK-01, R-HK-10). Design note:
-- docs/architecture/ingestion/MIGRATION_0006_NOTE.md (approved by Nikhil, Tue 15 Dec 2026).
--
-- Purely additive: three new ingestion tables, two new upload tables, one new nullable column and one partial
-- index. No existing row is rewritten, so it applies on top of any database at version 5.
--
-- First write wins everywhere here: the writer uses INSERT OR IGNORE, so replaying the same document
-- changes nothing. Nothing in these tables holds a file name, a password or document text beyond the
-- contract models themselves (whose untrusted strings stay inside `payload_json`).

-- One row per DocumentProfile, key (doc_id, run_no). The checked columns are the ones filtered on.
CREATE TABLE document_profiles (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL CHECK (run_no >= 1),
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    parse_status TEXT NOT NULL
        CHECK (parse_status IN ('PARSED', 'PARTIAL', 'FAILED', 'NEEDS_PASSWORD', 'REJECTED')),
    error_code TEXT,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (doc_id, run_no)
);
CREATE INDEX idx_document_profiles_case_run ON document_profiles(case_id, run_no);

-- One row per ScanSignal, key (case_id, ev_id). The signal's kind-S evidence row is written to
-- `evidence` by the same port call, so a finding that cites the signal resolves.
CREATE TABLE scan_signals (
    ev_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL CHECK (run_no >= 1),
    signal_kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, ev_id)
);
CREATE INDEX idx_scan_signals_case_run ON scan_signals(case_id, run_no);

-- The document checkpoint, written LAST for a document (after every row of it). Its presence for
-- (doc_id, run_no) means the document was finished in that run, whatever its status.
CREATE TABLE document_checkpoints (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL CHECK (run_no >= 1),
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    status TEXT NOT NULL
        CHECK (status IN ('PARSED', 'PARTIAL', 'FAILED', 'NEEDS_PASSWORD', 'REJECTED')),
    done_at TEXT NOT NULL,
    PRIMARY KEY (doc_id, run_no)
);
CREATE INDEX idx_document_checkpoints_case_run ON document_checkpoints(case_id, run_no);

-- parsed_docs: a content-hash key so writing the same parsed document twice in one run is one row
-- (the models for GST, ITR, financial statements and KYC carry no document id; a CCR for one is
-- planned). Rows written before this migration, and seeded fixtures, keep a NULL hash and are
-- read exactly as before.
ALTER TABLE parsed_docs ADD COLUMN payload_sha256 TEXT
    CHECK (payload_sha256 IS NULL OR length(payload_sha256) = 64);
CREATE UNIQUE INDEX idx_parsed_docs_payload
    ON parsed_docs(case_id, run_no, doc_type, payload_sha256)
    WHERE payload_sha256 IS NOT NULL;

-- Upload sessions and chunks (R-HK-10). Chunks are BLOBs so a chunk, its hash and the session move in
-- one transaction; they are deleted when the file is assembled, and by the expiry sweep.
CREATE TABLE upload_sessions (
    session_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    actor_user_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('OPEN', 'ASSEMBLED', 'VERIFIED', 'REJECTED', 'EXPIRED')),
    expires_at TEXT NOT NULL,
    doc_id TEXT,
    wrong_passwords INTEGER NOT NULL DEFAULT 0 CHECK (wrong_passwords >= 0),
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_upload_sessions_case ON upload_sessions(case_id);

CREATE TABLE upload_chunks (
    session_id TEXT NOT NULL REFERENCES upload_sessions(session_id),
    chunk_index INTEGER NOT NULL CHECK (chunk_index >= 0),
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    data BLOB NOT NULL,
    PRIMARY KEY (session_id, chunk_index)
);
