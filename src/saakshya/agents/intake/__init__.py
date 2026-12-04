"""Agent 1: Intake. Classifies documents, reports validation results and scan findings, and passes
parsed documents on. Rule-based; the only LLM use is a doc-type suggestion when rule confidence is
below 80, and the officer confirms if still unsure.

Owner: Hansika
Layer: L3 (agents)
Allowed imports: contracts, kernel, ports. Never ingestion: Intake reaches ingestion only through
`ctx.ingest`.
Status: STUB. `agent.py` is an honest stub (`IS_STUB = True`, Fri 4 Dec 2026) that returns
`inconclusive` with `missing` = AGENT_STUB and writes nothing; the orchestrator registry resolves
Intake to it. The real agent is Week 2.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
