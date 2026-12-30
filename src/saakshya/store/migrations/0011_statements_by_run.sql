-- 0011_statements_by_run.sql: a bank statement is stored once for each run, not once for each case.
--
-- With the key (case_id, statement_id) a second run of a case could not store a statement that the first run had
-- already read: INSERT OR IGNORE dropped it without a word, the run saw no bank statement and asked for papers. So a
-- case that was sent back for any other paper could never be finished. SQLite can't change a primary key in place.
BEGIN IMMEDIATE;
CREATE TABLE bank_statements_new (
    statement_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, run_no, statement_id)
);
INSERT INTO bank_statements_new (statement_id, case_id, run_no, payload_json, created_at)
    SELECT statement_id, case_id, run_no, payload_json, created_at FROM bank_statements ORDER BY rowid;
DROP INDEX idx_bank_statements_case_run;
DROP TABLE bank_statements;
ALTER TABLE bank_statements_new RENAME TO bank_statements;
CREATE INDEX idx_bank_statements_case_run ON bank_statements(case_id, run_no);
COMMIT;
