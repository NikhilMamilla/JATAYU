"""Agent 1: Intake. Classifies documents, reports validation results and scan findings, and passes
parsed documents on. Rule-based; the only LLM use is a doc-type suggestion when rule confidence is
below 80, and the officer confirms if still unsure.

Owner: Hansika
Layer: L3 (agents)
Allowed imports: contracts, kernel, ports. Never ingestion: Intake reaches ingestion only through
`ctx.ingest` (PENDING contracts 0.2.3, F-14).
Status: no `agent.py` yet, so the orchestrator registry uses its generic fallback. An honest stub
(`IS_STUB = True`) lands in a separate PR after the orchestrator registry test change; the real agent
is Week 2.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
