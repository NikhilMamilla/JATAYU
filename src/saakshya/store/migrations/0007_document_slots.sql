-- 0007_document_slots.sql: what the officer states about a bank statement at upload (R-HK-13, decided
-- Tue 15 Dec 2026, Option A). Design: docs/architecture/ingestion/R-HK-13.md.
--
-- Purely additive: one new table, no change to an existing table, no data rewrite, so it applies on top of any
-- database at version 6. One row per document, written when the upload is finalised, read by the slot-based
-- `StatementContextProvider`. First write wins (INSERT OR IGNORE), like every ingestion row.
--
-- The values are the contract's: `role` is `HolderRole`, `account_type` is `AccountType`. `holder_key` is a short
-- printable-ASCII label chosen by the officer (never read from the document). `bank_ifsc` is the officer-stated
-- IFSC of the account's bank. The INTERIM account hash is NOT stored: it is recomputed from the case id, the
-- bank, the holder key and the masked account the statement prints (it is never a secret and never an identity).
CREATE TABLE document_slots (
    doc_id TEXT PRIMARY KEY REFERENCES documents(doc_id),
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    role TEXT NOT NULL CHECK (role IN ('APPLICANT', 'PROMOTER', 'RELATED_ENTITY', 'OTHER')),
    account_type TEXT NOT NULL CHECK (account_type IN ('CURRENT', 'SAVINGS', 'CC', 'OD', 'OTHER')),
    holder_key TEXT NOT NULL CHECK (length(holder_key) BETWEEN 1 AND 100),
    bank_ifsc TEXT NOT NULL CHECK (length(bank_ifsc) = 11),
    created_at TEXT NOT NULL
);
CREATE INDEX idx_document_slots_case ON document_slots(case_id);
