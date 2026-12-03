"""ingestion.parsers.bank: bank statements -> `BankStatement` and `Transaction`.

Layout-profile parser plus a generic fallback that is accepted only if every row passes balance
validation (design note section 8; spike S4).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). New `BankStatement` fields are PENDING contracts 0.2.3, F-5.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
