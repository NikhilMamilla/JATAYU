"""ingestion.parsers.bank: bank statements -> `BankStatement` and `Transaction`.

Layout-profile parser plus a generic fallback that is accepted only if every row passes balance
validation (design note section 8; spike S4).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Fills the `BankStatement` fields added in contracts 0.2.3
(`field_ev_ids`, `account_no_masked`, `bank_name`, `layout_profile_id`).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
