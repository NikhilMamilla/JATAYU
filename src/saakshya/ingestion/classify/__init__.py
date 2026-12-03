"""ingestion.classify: rule-based document-type classifier.

Scores visible-text and structural cues per `DocType` (design note section 7). Hidden text never
steers classification. The LLM tie-break lives in the Intake agent, not here.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Writes `classifier_confidence_pct`/`classified_by` on `DocumentProfile`
(PENDING contracts 0.2.3, F-1).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
