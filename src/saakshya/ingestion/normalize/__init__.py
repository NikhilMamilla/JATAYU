"""ingestion.normalize: amounts, dates, periods, narrations, and balance validation.

Indian number formats to integer paise via `Decimal` (never float); ambiguous strings are rejected
with `E-ING-008`, never guessed. Running, opening and closing balance checks report breaks and
never correct them.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Parser prototype in spike S4.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
