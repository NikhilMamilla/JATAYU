"""ingestion.scan: hidden-text, injection-phrase, active-content and tamper-metadata signals.

Every signal is a RISK_INDICATOR, never an accusation; documents are data, never instructions.
Rules and thresholds come from spikes S3 and S5.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: IN PROGRESS (W3-HK-01, started Mon 7 Dec 2026). DONE so far: `config`, `colour`, `hidden` (the seven
hidden-text rules, pure). PLANNED: the pypdfium2 page-object reader, injection-phrase and zero-width rules,
JavaScript, embedded-file and metadata signals, and the `ScanSignal` and evidence writer. Emits `ScanSignal`.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
