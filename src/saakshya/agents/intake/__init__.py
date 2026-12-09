"""Agent 1: Intake. Classifies documents, reports validation results and scan findings, and passes
parsed documents on. Rule-based; the only LLM use is a doc-type suggestion when rule confidence is
below 80, and the officer confirms if still unsure.

Owner: Hansika
Layer: L3 (agents)
Allowed imports: contracts, kernel, ports. Never ingestion: Intake reaches ingestion only through
`ctx.ingest`.
Status: REAL (`IS_STUB = False`, W2-HK-06, Mon 7 Dec 2026): runs ingestion through `ctx.ingest`
and turns its report into findings; see `agent.py`. The orchestrator still has to wire `ctx.ingest`
(R-HK-01); until then the agent reports `INGESTION_NOT_WIRED` and checks only the applicant statement.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
