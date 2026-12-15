"""ingestion.parsers.gst: GSTR-3B returns -> `GstReturn`.

Owner: Hansika (package skeleton and its test). Parser author: Sathwik (`parse.py`, the G1 renderer and
their tests; parsers/gst/ assigned to Sathwik by Nikhil on 15 Dec 2026, R-HK-08, CODEOWNERS pending).
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: `parse.py` WORKING on the synthetic G1 layout only (same-author renderer
`synthetic/renderers/gst_return.py`); the child report (`report.py`, models in `child/results.py`) and
the conversion to `GstReturn` with evidence (`ingestion/gst_evidence.py`) WORKING; the child task wire
and the service branch are PLANNED (Hansika, PARSER_GUIDE section 6). GSTR-1 is not built.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
