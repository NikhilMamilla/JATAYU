-- 0003_scope_evidence_keys_by_case.sql — scope evidence/bank_statements/parsed_docs primary
-- keys by case_id, so the same file (same content hash, same ev_id) uploaded to two different
-- cases no longer collides and silently loses the second case's row via INSERT OR IGNORE.
--
-- SQLite cannot ALTER a PRIMARY KEY in place, so each table is recreated with a composite key
-- and its rows copied across.

CREATE TABLE evidence_new (
    ev_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    page INTEGER NOT NULL,
    row INTEGER NOT NULL,
    kind TEXT NOT NULL,
    extraction_source TEXT NOT NULL,
    confidence_pct INTEGER,
    text_excerpt TEXT NOT NULL,
    created_run_no INTEGER NOT NULL,
    PRIMARY KEY (case_id, ev_id)
);
INSERT INTO evidence_new SELECT * FROM evidence;
DROP INDEX idx_evidence_case;
DROP TABLE evidence;
ALTER TABLE evidence_new RENAME TO evidence;

CREATE TABLE bank_statements_new (
    statement_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, statement_id)
);
INSERT INTO bank_statements_new SELECT * FROM bank_statements;
DROP INDEX idx_bank_statements_case_run;
DROP TABLE bank_statements;
ALTER TABLE bank_statements_new RENAME TO bank_statements;
CREATE INDEX idx_bank_statements_case_run ON bank_statements(case_id, run_no);

CREATE TABLE parsed_docs_new (
    parsed_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    doc_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, parsed_id)
);
INSERT INTO parsed_docs_new SELECT * FROM parsed_docs;
DROP INDEX idx_parsed_docs_case_run;
DROP TABLE parsed_docs;
ALTER TABLE parsed_docs_new RENAME TO parsed_docs;
CREATE INDEX idx_parsed_docs_case_run ON parsed_docs(case_id, run_no, doc_type);
