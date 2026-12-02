-- 0001_init.sql — Store schema, part 1 (W1-07 Task B).
--
-- Covers: users, cases, runs, documents, evidence, bank statements, generic parsed documents,
-- metrics, findings, objections, messages, risk assessments, policy results, proposals, CAM
-- versions, and the append-only audit log.
--
-- NOT in this migration (deliberately out of scope for this pass, see store/lifecycle.py's
-- module docstring): ledger_drafts, decisions, jobs, llm_cache, llm_calls. Those belong to the
-- approval invariant / job queue (W1-07 part 2) and are not touched here.
--
-- Money is integer paise; no float column anywhere. Every run-scoped table carries case_id and
-- run_no. Most record types are stored as a typed, queryable set of columns plus the full
-- contract model as canonical JSON in payload_json, so a read is always `Model.model_validate_json
-- (row["payload_json"])` — never a hand-assembled reconstruction that could drift from the
-- contract.

CREATE TABLE users (
    user_id TEXT PRIMARY KEY,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    last_login_at TEXT
);

CREATE TABLE cases (
    case_id TEXT PRIMARY KEY,
    applicant_name TEXT NOT NULL,
    status TEXT NOT NULL,
    case_version INTEGER NOT NULL DEFAULT 1,
    current_run_no INTEGER,
    policy_hash TEXT,
    created_by TEXT NOT NULL,
    synthetic INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE runs (
    run_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    policy_hash TEXT,
    model_digest TEXT,
    UNIQUE (case_id, run_no)
);
CREATE INDEX idx_runs_case ON runs(case_id);

CREATE TABLE documents (
    doc_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    sha256 TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    size_bytes INTEGER NOT NULL,
    original_name_hash_only TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (case_id, sha256)
);
CREATE INDEX idx_documents_case ON documents(case_id);

CREATE TABLE evidence (
    ev_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    page INTEGER NOT NULL,
    row INTEGER NOT NULL,
    kind TEXT NOT NULL,
    extraction_source TEXT NOT NULL,
    confidence_pct INTEGER,
    text_excerpt TEXT NOT NULL,
    created_run_no INTEGER NOT NULL
);
CREATE INDEX idx_evidence_case ON evidence(case_id);

-- One row per BankStatement; its transactions travel inside payload_json (the full, validated
-- BankStatement model). case_reader.transactions() flattens every statement's transactions.
CREATE TABLE bank_statements (
    statement_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_bank_statements_case_run ON bank_statements(case_id, run_no);

-- Generic store for the other parsed-document types (GstReturn, ItrReturn, FinancialStatements,
-- KycPack, UdyamRecord, BureauReport, LoanApplication): doc_type selects which contract model
-- payload_json deserialises as.
CREATE TABLE parsed_docs (
    parsed_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    doc_type TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_parsed_docs_case_run ON parsed_docs(case_id, run_no, doc_type);

CREATE TABLE metrics (
    metric_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    agent TEXT NOT NULL,
    code TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_metrics_case_run ON metrics(case_id, run_no);

CREATE TABLE findings (
    finding_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    agent TEXT NOT NULL,
    code TEXT NOT NULL,
    severity TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_findings_case_run ON findings(case_id, run_no);

CREATE TABLE objections (
    objection_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    owner_agent TEXT NOT NULL,
    code TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX idx_objections_case_run ON objections(case_id, run_no);

-- Append-only: no UPDATE/DELETE trigger needed at this layer (messages are never edited by any
-- writer; routing only ever appends).
CREATE TABLE messages (
    msg_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    frm TEXT NOT NULL,
    to_agent TEXT NOT NULL,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    seq INTEGER NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_messages_case_run ON messages(case_id, run_no);

CREATE TABLE risk_assessments (
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, run_no)
);

-- No AgentWriter method writes this yet (contracts/ports.py's AgentWriter protocol does not
-- list one); the table and repo exist so get_review_packet can read policy results once a
-- policy-engine writer exists (W1-09/Saket's agent). Not wired to agent_writer.py in this pass.
CREATE TABLE policy_results (
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    rule_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, run_no, rule_id)
);

CREATE TABLE proposals (
    proposal_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    proposal_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX idx_proposals_case_run ON proposals(case_id, run_no);

CREATE TABLE cam_versions (
    cam_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    version_no INTEGER NOT NULL,
    cam_hash TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE (case_id, run_no, version_no)
);
CREATE INDEX idx_cam_versions_case_run ON cam_versions(case_id, run_no);

-- Append-only audit log: BEFORE UPDATE/DELETE triggers RAISE(ABORT) so no row can ever be
-- altered or removed, by any caller, including a bug (master.md 8.2).
CREATE TABLE audit_log (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    actor_kind TEXT NOT NULL,
    actor_user_id TEXT,
    case_id TEXT,
    run_no INTEGER,
    subject_ref TEXT,
    error_code TEXT,
    request_id TEXT NOT NULL,
    client_ip TEXT,
    prev_hash TEXT,
    hash TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX idx_audit_log_case ON audit_log(case_id);

CREATE TRIGGER audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: UPDATE is forbidden');
END;

CREATE TRIGGER audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only: DELETE is forbidden');
END;
