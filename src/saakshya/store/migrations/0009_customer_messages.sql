-- 0009_customer_messages.sql: the e-mail address of a business and the messages an officer sent it.
--
-- Purely additive: two new tables. The address is a contact detail: it is in no contract, no log and no audit event.
-- A message is stored as SENDING before the mail server is called, so a crash can never send it twice: a row that is
-- still SENDING after `store.customer_messages.STALE_S` means that nobody knows, and the page says so.
CREATE TABLE customer_contacts (
    case_id     TEXT PRIMARY KEY REFERENCES cases(case_id),
    email       TEXT NOT NULL,
    updated_by  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE customer_messages (
    message_id       TEXT PRIMARY KEY,
    case_id          TEXT NOT NULL REFERENCES cases(case_id),
    run_no           INTEGER,
    kind             TEXT NOT NULL CHECK (kind IN ('APPROVED', 'REJECTED', 'SENT_BACK', 'PAPERS')),
    language         TEXT NOT NULL CHECK (language IN ('en', 'te', 'hi')),
    to_address       TEXT NOT NULL,
    subject          TEXT NOT NULL,
    body             TEXT NOT NULL,
    status           TEXT NOT NULL CHECK (status IN ('SENDING', 'SENT', 'FAILED', 'UNSURE')),
    problem          TEXT,
    idempotency_key  TEXT NOT NULL,
    sent_by          TEXT NOT NULL,
    created_at       TEXT NOT NULL,
    finished_at      TEXT,
    UNIQUE (case_id, idempotency_key)
);
