"""ingestion.parsers.kyc: KYC and Udyam documents -> `KycPack`, `UdyamRecord`.

`subject` comes from the officer's upload slot, never from document text; `UNKNOWN` when unclear
(PENDING contracts 0.2.3, F-18).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2 or Week 3, see design note section 13).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
