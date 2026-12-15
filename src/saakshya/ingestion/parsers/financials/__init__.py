"""ingestion.parsers.financials: balance sheet and P&L -> `FinancialStatements`.

`audited` is `None` unless the document states it.

Owner: Hansika (package skeleton and its test). Parser author: Sathwik (`parse.py`, the F1 renderer and
their tests; parsers/financials/ assigned to Sathwik by Nikhil on 15 Dec 2026, R-HK-08, CODEOWNERS
pending).
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: `parse.py` WORKING on the synthetic F1 layout only (same-author renderer
`synthetic/renderers/financial_statements.py`); the child report (`report.py`, models in
`child/results.py`) and the conversion to `FinancialStatements` with evidence
(`ingestion/financials_evidence.py`) WORKING; the child task wire and the service branch are PLANNED
(Hansika, PARSER_GUIDE section 6). A balance sheet is not read: only the lines `FinancialStatements`
needs.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
