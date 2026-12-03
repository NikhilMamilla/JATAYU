"""ingestion.parsers.bureau: credit bureau reports -> `BureauReport`.

`report_kind`, `history_months`, `dpd30_12m_count`, `dpd90_24m_count` are read as printed or left
`UNKNOWN`/`None` (PENDING contracts 0.2.3, F-17).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2 or Week 3, see design note section 13).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
