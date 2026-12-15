"""ingestion.parsers.udyam: a Udyam certificate -> the fields of `UdyamRecord`, each with where it was printed.

`parse.py` runs in the child (it reads the PDF); `report.py` is the strict answer the parent re-validates and
imports no PDF library. This `__init__` imports neither, so importing `report` never loads `parse`.

Owner: Rishith (W3-RS-07, on Hansika's parser guide, R-HK-03)
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-RS-07): renderer, parser, report and conversion. PLANNED: the child task, the report
import in `child/results.py` and the service branch (Hansika's three wires, PARSER_GUIDE section 6).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
