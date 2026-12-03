# Ingestion and Intake: STATUS

Owner: Hansika. Updated: Thu 3 Dec 2026. Contracts: 0.2.2. Labels: **DONE** (implemented and tested), **STUB**
(placeholder that returns honest, contract-valid "nothing"), **PLANNED** (not started), **BLOCKED** (cannot start;
reason given), **PENDING CCR-001** (part of a DONE item that waits for Nikhil's decision file).

## `ingestion/validate/`

| Item | Status | Tests | Notes |
|---|---|---|---|
| `limits.py` `IngestLimits` | DONE | `test_limits.py` | Defaults equal `config/app.yaml` for every key config has; a test compares them. Two PROVISIONAL caps added Thu 3 Dec (CCR-001 decisions item 13): `max_decompressed_stream_bytes` = 104,857,600 (100 MiB) and `max_pdf_objects` = 200,000. These are the conservative values proposed in CCR-001, **not measurements**; spike S1 proposes final values and Nikhil adds them to `config/app.yaml` in contracts 0.2.3. Not enforced yet (the child-process wrapper enforces them, PLANNED Week 2). Building `IngestLimits` from config is the caller's job (orchestrator / upload router), per item 13. |
| `hashing.py` `sha256_hex`, `verify_chunk`, `doc_short` | DONE | `test_hashing.py`, T-VAL-10 | `doc_short` is derived through `contracts.ids` (no helper exists there). |
| `filename.py` `sanitize_display_name` | DONE | `test_filename.py`, T-VAL-11 | Display only. **PENDING CCR-001 Q1:** whether the sanitised name may be stored. |
| `file_checks.py` `check_pdf_bytes` | DONE | `test_file_checks.py`, T-VAL-01..09 | Runs in-process today; the child-process wrapper (R-ING-01) is PLANNED, Week 2. |
| `password.py` `decrypt_in_memory` | DONE | `test_password.py`, T-VAL-06 | **PENDING CCR-001 item 10 / Q8 and item 14:** attempt counting, the "attempts exhausted" code (requested `E-UPL-009`) and the `DOCUMENT_UNLOCK_FAILED` audit action. The caller will count attempts; not implemented. |
| `_temp_codes.py` | DONE (TEMP) | via the tests above (codes written as literals in tests) | TEMP until contracts 0.2.3 adds `E-UPL-*`/`E-ING-*` to `ERROR_CATALOGUE` (CCR-001 decisions item 10). Empty file is `E-UPL-007` (Thu 3 Dec). Delete this file when the catalogue lands. |
| Hygiene: no `float` in `ingestion/` (T-VAL-14), no content in logs (T-VAL-15) | DONE | `test_hygiene.py` | |
| `_quiet_libraries.py`: parser library loggers silenced at import | DONE | `test_library_logging.py`, T-VAL-16 | pypdf logged raw document fragments to the root logger on corrupt input; now `propagate=False`, `NullHandler`, `CRITICAL`. Every library logger added later goes on the same list. |

Coverage of `ingestion/validate/` (branch coverage, measured with `pytest --cov=saakshya.ingestion.validate
--cov-branch tests/ingestion`): **100 %** (190 statements, 36 branches) on Thu 3 Dec, after the E-UPL-007 and provisional-cap changes.

Behaviour worth knowing:
- AES-256 PDFs (PDF 2.0) normalise passwords with SASLprep (NFKC), so a fullwidth digit unlocks the same file as the
  ASCII digit. That is the PDF standard, pinned by a test.
- A PDF encrypted with an empty user password (permissions only) is reported as `ENCRYPTED`, as the brief says; the
  upload flow can try the empty password first (Week 2 decision).

## Everything else

Skeleton, Intake agent stub, spikes and the rest of the pipeline: see the design note
[`ingestion.md`](ingestion.md). Not started at this update; this file gains rows as each lands.
