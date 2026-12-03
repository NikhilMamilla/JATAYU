"""ingestion.upload: chunked upload sessions and finalise.

Accepts chunks, verifies chunk and file SHA-256, runs the file checks in a limited child process,
stores the original by hash and registers the `Document`. Only `E-UPL-*` codes are raised here.

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and ports only (NOT store, llm, kernel, agents, orchestrator, api)
Status: PLANNED (Week 2). Needs `UploadSession`/`UploadChunkAck` and `OriginalFileStore`
(PENDING contracts 0.2.3, F-2 and F-13).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
