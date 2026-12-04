"""ingestion.ocr: Tesseract fallback for pages without a usable text layer.

Confidence is an integer percentage; pages below `ocr_min_confidence` need officer confirmation.
Settings (dpi, psm, digit whitelist) come from spike S2.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
