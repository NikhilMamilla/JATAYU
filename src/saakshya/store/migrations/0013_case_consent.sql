-- 0013_case_consent.sql: a record of the applicant's consent, added to a case and never changed.
--
-- Purely additive: one new table. Rows are only added: two triggers refuse to change or to delete one, so a wrong
-- record is corrected by adding a new one. A row holds the basis, the purpose, the version of the notice the applicant
-- was shown, who recorded it and when. No document, no signature, no contact detail. It records; it blocks nothing.
BEGIN IMMEDIATE;
CREATE TABLE case_consents (
    consent_id      TEXT NOT NULL PRIMARY KEY,
    case_id         TEXT NOT NULL REFERENCES cases(case_id),
    basis           TEXT NOT NULL CHECK (basis IN ('SIGNED_FORM', 'ELECTRONIC', 'ON_A_CALL')),
    purpose         TEXT NOT NULL CHECK (length(purpose) BETWEEN 1 AND 200),
    notice_version  TEXT NOT NULL CHECK (length(notice_version) BETWEEN 1 AND 20),
    recorded_by     TEXT NOT NULL,
    recorded_at     TEXT NOT NULL
);
CREATE INDEX case_consents_by_case ON case_consents (case_id, recorded_at);
CREATE TRIGGER case_consents_never_changed BEFORE UPDATE ON case_consents
BEGIN
    SELECT RAISE(ABORT, 'a consent record is never changed');
END;
CREATE TRIGGER case_consents_never_deleted BEFORE DELETE ON case_consents
BEGIN
    SELECT RAISE(ABORT, 'a consent record is never deleted');
END;
COMMIT;
