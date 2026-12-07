"""ingestion.parsers.bank: bank statements -> `BankStatement` and `Transaction`.

Layout-profile parser plus a generic fallback that is accepted only if every row passes balance
validation (design note section 8; spike S4).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE (W2-HK-04 and W2-HK-05, Mon 7 Dec 2026): extraction, header-anchored columns, one named
profile and the generic fallback, rows, summary or closing line, and balance breaks, as an
ingestion-internal `ParsedBankStatement` (`profile_id` is the named profile's id or `GENERIC`). PLANNED:
the conversion to `BankStatement` with evidence ids (W2-HK-06), which fills the 0.2.3 fields (`field_ev_ids`, `account_no_masked`, `bank_name`,
`layout_profile_id`).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
