-- 0002_jobs_decisions_ledger.sql — W1-07 part 2: job queue, the approval invariant's own
-- tables, and the mock ledger.
--
-- `ledger_drafts.status` is CHECK-constrained to exactly 'DRAFT' or 'SANCTIONED' — there is no
-- payout status value and no payout column anywhere (S-5); a store test greps this file for
-- the forbidden word too.

CREATE TABLE jobs (
    job_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    kind TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED', 'ABANDONED')),
    attempt INTEGER NOT NULL DEFAULT 1,
    max_attempts INTEGER NOT NULL,
    heartbeat_at TEXT,
    locked_by TEXT,
    available_at TEXT NOT NULL,
    last_error_code TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
-- Partial unique index: at most one QUEUED-or-RUNNING job per (case_id, run_no) — master.md 8.6.
CREATE UNIQUE INDEX idx_jobs_one_active_per_run ON jobs(case_id, run_no)
    WHERE status IN ('QUEUED', 'RUNNING');
CREATE INDEX idx_jobs_claimable ON jobs(status, available_at);
CREATE INDEX idx_jobs_running_heartbeat ON jobs(status, heartbeat_at);

CREATE TABLE decisions (
    decision_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    kind TEXT NOT NULL,
    case_version INTEGER NOT NULL,
    run_no INTEGER NOT NULL,
    proposal_hash TEXT NOT NULL,
    cam_hash TEXT NOT NULL,
    reason_text TEXT,
    idempotency_key TEXT NOT NULL UNIQUE,
    decided_by TEXT NOT NULL,
    decided_by_role TEXT NOT NULL,
    decided_at TEXT NOT NULL,
    payload_json TEXT NOT NULL
);
CREATE INDEX idx_decisions_case ON decisions(case_id);

-- The mock ledger (S-5): no money ever leaves it. 'SANCTIONED' is written only by
-- store.decisions.finalize_decision on APPROVE; REJECT/SEND_BACK never write SANCTIONED.
CREATE TABLE ledger_drafts (
    draft_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    run_no INTEGER NOT NULL,
    payload_json TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status = 'DRAFT' OR status = 'SANCTIONED'),
    created_at TEXT NOT NULL
);
CREATE INDEX idx_ledger_drafts_case_run ON ledger_drafts(case_id, run_no);
