# Hardening list

Owner: Nikhil. Opened Tue 15 Dec 2026. Items known today that are not fixed and are not on the critical path of a gate. Each has an owner and a trigger: do the item when its trigger happens, not before. Nothing here changes a safety rule; an item that would is a stop-and-ask for Nikhil, not a list entry.

Source is the PR or decision where the item was found. Where this list says "unverified", the owner confirms the detail before acting.

| # | Item | Source | Owner | Trigger |
|---|---|---|---|---|
| 1 | `CHK_AGENT_INCONCLUSIVE` should read Structuring's status. Today the Structuring reason codes ride in `AgentOutput.missing` as information only; nothing reads them and the store keeps none, so a case with no structure is stopped only by the missing proposal (E-DEC-001). | D-ST-3 (planner note section 10, known limit) | Saket (Challenger), decision by Nikhil | Step 8 is merged and a Structuring INCONCLUSIVE can occur in a real run |
| 2 | The 120 s waits: `tests/orchestrator/test_worker_process_kill9.py` (`deadline` and `communicate(timeout=120)`), `tests/orchestrator/test_worker_process_scenarios.py` (`DEADLINE_S = 120.0`) and `tests/api/test_real_worker.py` (it imports `_wait_for_gate` from the kill9 test, so it shares that wait). | #193 (worker SIGTERM wait) | Nikhil | Raise only if a check goes red on one of them; do not touch otherwise |
| 3 | First write wins, so a parser fix does not update an existing case. Re-ingest means a new case. | ingestion store writes (unverified: the exact rule is in the ingestion writer, not in one PR) | Hansika | A parser fix ships after real cases exist, or an officer-facing re-ingest is requested |
| 4 | `doc_id` is missing on `GstReturn`, `ItrReturn`, `FinancialStatements` and `KycPack`. Needs a contract change request (CCR). | #224, #229 and the KYC parser work | Nikhil (contracts); CCR by the parser owner | The next contract release window, or when evidence must be traced back to a document without a join |
| 5 | Label matching in the Rishith parsers is ASCII plus exact lowercase. | #208, #209, #210, #219 | Rishith | Before any non-synthetic layout is supported |
| 6 | `llm/budgeted.py` `_call` leaves `cache_key` and `clock.now()` unguarded, and `LlmEngine.prepare` must do no I/O (stated in its docstring, not enforced). | #214 | Saket | Before the LLM engine is wired into a live path |
| 7 | `put_original` keeps a same-size file without hashing it, and the directory `fsync` is POSIX only. | #227 | Hansika | Before real uploads, or before a Windows host runs the file store |
| 8 | NIC edition assumption: the generator and the sector map use NIC 2008; Udyam may issue NIC 2025. | #222 | Nikhil (generator), Saket (sector map) | Real Udyam certificates are parsed, or the sector map is revised |
| 9 | `worker.py` docstring says `AgentContext` has no ingestion port. That is stale since #216. | #216 | Nikhil | The next edit of `orchestrator/worker.py` |
| 10 | The planner's `_MAX_TENURE_MONTHS` of 360 duplicates the bundle validator's limit. | #215 | Sathwik | The bundle validator's limit changes |
| 11 | The case page shows "₹0 over N months, EMI ₹0" for a `NONE_FEASIBLE` proposal, with no label saying there is no structure. | step 8 (web reads a real `NONE_FEASIBLE`) | Rishith | Step 8 is merged |
| 12 | `docs/demo/DEMO_SCRIPT.md` 7.4, 7.5 and line 110 need a refresh. Measured on integration 2d220f8 (generator 0.6.0, before step 8): B grade E, 15 OPEN, 4 `CHK_POLICY_HARD`; B-single grade A; A has 3 OPEN HARD objections. | #222, #223 | Nikhil | After step 8 is merged, measure again, then edit |
