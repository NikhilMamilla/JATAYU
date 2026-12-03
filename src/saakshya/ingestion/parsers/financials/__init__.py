"""ingestion.parsers.financials: balance sheet and P&L -> `FinancialStatements`.

`audited` is `None` unless the document states it (PENDING contracts 0.2.3, F-6).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2 or Week 3, see design note section 13).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
