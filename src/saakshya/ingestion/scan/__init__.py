"""ingestion.scan: hidden-text, injection-phrase, active-content and tamper-metadata signals.

Every signal is a RISK_INDICATOR, never an accusation; documents are data, never instructions.
Rules and thresholds come from spikes S3 and S5.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: DONE for the scanner (W3-HK-01, Mon 7 Dec 2026): the seven hidden-text rules, injection-phrase,
zero-width and mixed-script rules, JavaScript, embedded-file, revision, editor and metadata signals, and
`scan_pdf` / `to_scan_signals`. PLANNED: writing the signals through the service and the Intake mapping (after
the service PR merges), spike S5 (until it runs, metadata signals stay LOW and are design-based), image-background
contrast (S3-R3). Emits `ScanSignal`.
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
