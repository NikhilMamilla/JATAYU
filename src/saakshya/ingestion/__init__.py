"""ingestion: turns uploaded PDFs into evidence-tagged contract objects.

Upload service, validation, classification, parsers, OCR, hidden-text and tamper scanning,
normalisation and evidence ids. Design: docs/architecture/ingestion/ingestion.md.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: validate/ is implemented and tested; every other sub-package is PLANNED (Week 2).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
