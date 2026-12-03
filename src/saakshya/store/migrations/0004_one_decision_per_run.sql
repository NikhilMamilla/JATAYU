-- 0004_one_decision_per_run.sql — the approval invariant's own database-level backstop: at
-- most one decision row per (case_id, run_no). `store/decisions.py`'s `finalize_decision` is
-- the primary guard (it checks for an existing decision on the run before writing a new one);
-- this index is defense in depth in case a future write path ever bypasses that check.
--
-- Plain additive, no data rewrite: every row written so far went through `finalize_decision`,
-- which already enforces one decision per run, so no existing data can violate this index.

CREATE UNIQUE INDEX idx_decisions_one_per_run ON decisions(case_id, run_no);
