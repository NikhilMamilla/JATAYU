# Store: writer semantics (second write for an existing key)

Owner: Nikhil. Decided 4 Dec 2026 (contracts 0.2.6). Code: `src/saakshya/store/agent_writer.py`;
tests: `tests/store/test_agent_writer.py`. A first write inserts while the run is `RUNNING`. Identical content is
always a no-op. The table below is the rule for a second write with *different* content for the
same key, all in one transaction with its audit events.

| Table | Key | Different content on second write | Audit | Run must be RUNNING |
|---|---|---|---|---|
| `metrics` | `metric_id` | REPLACE | one `RECORD_REPLACED` per replaced metric, `error_code` = sha256 of old payload | yes |
| `risk_assessments` | `(case_id, run_no)` | REPLACE | `RECORD_REPLACED`, `subject_ref` = `risk_assessments` | yes |
| `proposals` | `proposal_id` (derived from case+run) | REPLACE | `RECORD_REPLACED`, `error_code` = old `proposal_hash` | yes |
| `policy_results` | `(case_id, run_no, rule_id)` | REPLACE per rule | `POLICY_RESULTS_REPLACED`, `error_code` = old outcome | yes |
| `cam_versions` | `(case_id, run_no, version_no)` | FAIL CLOSED: `ConflictingWriteError` | none | n/a |
| `objections` | `objection_id` | KEEP FIRST; a difference in a material field raises `ConflictingWriteError`, except `OPEN` to `SUPERSEDED` with nothing else changed, which REPLACES the row | `RECORD_REPLACED` for that one case only, `error_code` = sha256 of old payload | yes (supersede only) |
| `findings` | `finding_id` | REPLACE (changed 4 Dec 2026: the GST-versus-bank finding is legitimately re-checked on `TOTAL_INFLOW_ADJ`, so its params, severity and `ev_ids` can change under the same id) | `RECORD_REPLACED`, `error_code` = sha256 of old payload | yes |

## Rules

- **Determinism check.** Every other finding is deterministic, so a rewritten finding shows up as
  an unexpected `RECORD_REPLACED`; a test asserts that writing the same batch twice produces zero
  audit events.
- **Removal is not implemented yet.** Decided (DECISIONS_LOG entry 42): a finding that no longer
  applies is replaced with the same id and `status=SUPERSEDED` through the replace path.
  `list_findings` still returns it; `StoreCaseReader.findings()` will exclude it (Week 2).

- **Run guard.** Every replace path calls `lifecycle.require_running_run` first (case `RUNNING`
  at exactly this `run_no` and the run row `RUNNING`, the same checks as `reach_human_gate`).
  Otherwise `StaleRunError` is raised and nothing is replaced. A first write is guarded the same
  way, for every table and for `messages`, so a late worker cannot add rows to a finished or
  superseded run. The one exception is a case that never had a run (`current_run_no` is null).
- **`RECORD_REPLACED` `subject_ref`** is `<table>:<id>`; `risk_assessments` has no id, so it is
  the bare table name. The field is capped at 64 characters: a longer `<table>:<id>` keeps the
  whole table name and the first `64 - len(table) - 1` characters of the id. Real ids are 20-30
  characters, so the cap is never hit today. `error_code` carries the old content hash: detail,
  not an `E-` error, as for `POLICY_RESULTS_REPLACED`.
- **Objection material fields:** severity, blocker class (OVERRIDABLE/HARD), origin, status,
  phase. Free text (summary, evidence ids, basis) is ignored: the first is kept. A stored
  `CLEARED` objection re-raised as `OPEN` with the same id therefore raises; it is never
  overwritten, so an answer cannot be lost. The one allowed change is `OPEN` to `SUPERSEDED`
  (a later Challenger round no longer raises it) with every other material field unchanged:
  the row is replaced in one transaction with one `RECORD_REPLACED` event, only while the run
  is `RUNNING`. A `SUPERSEDED` objection does not block approval.
- **`ConflictingWriteError`** (raised for `cam_versions` and `objections`; `store/write_errors.py`, a `ValueError` like `StaleRunError`)
  carries `case_id`, `run_no`, `table`, `key`. It is raised before any write. No API error code
  is mapped to it: none of the existing codes fits, and no code was added.
- **Proposal tie-break.** `latest_proposal` orders by `created_at DESC, proposal_id DESC`;
  `list_proposals` by `created_at, proposal_id`.

## Note for the CAM Writer (Saket)

A rewrite of the CAM in the same run must write `version_no = max existing version_no + 1`
(`cam_versions.latest_cam_version` returns the highest). Writing the same `version_no` with a
different `cam_hash` raises `ConflictingWriteError`; with the same hash it is a no-op. (Placed
here, not in `cam/cam_design.md`, which has no open-questions list and is Saket's file.)

## Readers take the highest `version_no`

`lifecycle.get_review_packet` and the approval check (`decisions.finalize_decision`) use
`latest_cam_version`, which orders by `version_no DESC`. `CaseReader.cam_versions()` returns
every version of the run, oldest first (CCR-002 item 12), so the current CAM is the last
element.

## Week 2 items (owner: Nikhil)

- DONE (W2-NK-02, 7 Dec 2026): `write_objection` marks an `OPEN` objection `SUPERSEDED` when a
  later Challenger round no longer raises it. `StoreCaseReader.findings()` hides `SUPERSEDED`
  findings while `list_findings` keeps them (DECISIONS_LOG entry 42); both are pinned by tests.
  Nothing calls the objection step yet: the Challenger round loop is W2-NK-05.
- The graph does not loop yet (each node runs once), so none of these replace/conflict paths run
  in production code today; they are exercised by tests only.

## Log-only events

`call_id` in the `llm.tier_mismatch` log event is made by the Week 2 LLM client and appears only
in the log, never on a contract record. No contract change.

## LLM cache and call log (migration 0005, W3-SK-04)
`llm_cache(cache_key, model_digest, prompt_hash, response_json, created_at)`: one row per key, first write wins, never overwritten, so a replay always sees the first answer. The key is built by `llm/keys.py` (64 lowercase hex). It holds the model's own answer, not the prompt.
`llm_calls`: append-only (update and delete are refused by triggers). One row per call or refusal: case, run, agent, prompt id and version, model name and digest, `input_hash` (sha256 of the rendered prompt), status, cached flag, token counts, duration, error code. It never stores prompt text or document text. Foreign key to `runs(case_id, run_no)`.
Ports: `store/llm_ports.py` gives `StoreLLMCache` and `StoreLLMCallLog` (bound to one case, run and agent). `llm/` never imports `store`; the orchestrator builds these and passes them in. Neither writes to the audit chain: the call log is accounting, not a state change.
