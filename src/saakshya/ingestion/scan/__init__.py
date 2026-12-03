"""ingestion.scan: hidden-text, injection-phrase, active-content and tamper-metadata signals.

Every signal is a RISK_INDICATOR, never an accusation; documents are data, never instructions.
Rules and thresholds come from spikes S3 and S5.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Emits `ScanSignal` (PENDING contracts 0.2.3, F-9).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
