"""ingestion.parsers: one sub-package per document family.

Every parser fills a field only from what the document prints; otherwise `None` or `UNKNOWN`
(design note section 4b). Extraction library: decided by spike S1.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
