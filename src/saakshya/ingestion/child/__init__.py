"""ingestion.child: run one parsing step on hostile bytes in a limited child process (R-ING-01).

Owner: Hansika
Layer: L2 (ingestion)
Allowed imports: contracts and the standard library in `parent` and `results` (the parent never
imports a PDF library). `worker` and `tasks` run only in the child and may import parsing libraries,
but only after the child has set its memory cap.
Status: DONE for the runner and its first task (`validate_pdf`: file check plus structure check).
Not built: the parse tasks themselves (Week 2, W2-HK-04 onward), the password channel (added with the
upload service) and per-page OCR children (Week 4).
STATUS: see docs/architecture/ingestion/STATUS.md.
"""
