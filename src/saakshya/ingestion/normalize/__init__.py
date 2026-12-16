"""ingestion.normalize: amounts, dates, periods, narrations, and balance validation.

Indian number formats to integer paise via `Decimal` (never float); ambiguous strings are rejected
with `E-ING-008`, never guessed. Running, opening and closing balance checks report breaks and
never correct them.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE for amounts, dates and balance validation (W2-HK-04, Mon 7 Dec 2026). `party_key.py` (`PARTY_KEY_V1`) is
WORKING as a function, not wired into the parser. PLANNED: periods and narration normalisation
(`narration_norm`).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
