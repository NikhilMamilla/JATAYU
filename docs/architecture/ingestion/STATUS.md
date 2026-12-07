# Ingestion and Intake: STATUS

Owner: Hansika. Version: **v1 (Thu 3 Dec 2026), updated Fri 4 Dec 2026**. Contracts on `integration`: 1.0.0, frozen (tag
`contracts-v1.0`, checked Fri 4 Dec 2026 16:30 IST). The only ingestion-facing change in 0.2.4/0.2.5 is the optional `UdyamRecord.nic_code`, which the
Week 2 Udyam parser fills. Decision record: `docs/contracts/decisions/CCR-001-decisions.md` (accepted Thu 3 Dec).

Labels: **DONE** (implemented and tested), **STUB** (placeholder that returns honest, contract-valid "nothing"),
**PLANNED** (not started), **BLOCKED** (cannot start; reason given), **DEFERRED** (moved to a later week, reason
given).

## `ingestion/validate/`

| Item | Status | Tests | Notes |
|---|---|---|---|
| `limits.py` `IngestLimits` | DONE | `test_limits.py` | Defaults equal `config/app.yaml` for every key config has; a test compares them. Two PROVISIONAL caps added Thu 3 Dec (decision item 13): `max_decompressed_stream_bytes` = 104,857,600 (100 MiB) and `max_pdf_objects` = 200,000. These are the conservative values proposed in CCR-001, not measurements. Spike S1 (Thu 3 Dec) measured them; Nikhil accepted 134,217,728 (128 MiB, every decoded stream) and 200,000 (CCR-001 Addendum B.1, B.2). `config/app.yaml` has 134,217,728 since contracts 0.2.4, and the `IngestLimits` default moved to the same value on Fri 4 Dec (after the merge of `integration`); `test_limits.py` now compares every limit, with no exemption. Not enforced yet (the child-process wrapper enforces them, PLANNED Week 2). Building `IngestLimits` from config is the caller's job (orchestrator / upload router), per item 13. `ocr_page_timeout_s` = 30 added Fri 4 Dec 2026 (CCR-001 Addendum D.1, in config since PR #59); tested equal to config and rejecting 0, negative and non-int values; not enforced yet (Week 2 OCR child wrapper). |
| `hashing.py` `sha256_hex`, `verify_chunk`, `doc_short` | DONE | `test_hashing.py`, T-VAL-10 | `doc_short` is derived through `contracts.ids` (no helper exists there). |
| `filename.py` `sanitize_display_name` | DONE | `test_filename.py`, T-VAL-11 | The only producer of `display_name` (J1, accepted). The field itself is `DocumentProfile.display_name` (contracts 0.2.3); the default `"{doc_type} #{n}"` is applied by the upload stage (PLANNED Week 2). |
| `file_checks.py` `check_pdf_bytes` | DONE | `test_file_checks.py`, T-VAL-01..09 | Runs in-process today; the child-process wrapper (R-ING-01, Q10) is PLANNED, Week 2. |
| `password.py` `decrypt_in_memory` | DONE | `test_password.py`, T-VAL-06 | Attempt counting and `E-UPL-009`: PLANNED Week 2 (caller side, upload service). `DOCUMENT_UNLOCK_FAILED` audit action: in contracts 0.2.3 (`AuditAction`). |
| Error codes from `ERROR_CATALOGUE` | DONE (Thu 3 Dec 2026) | `test_error_codes.py`, plus literals in the tests above | `_temp_codes.py` deleted; `file_checks.py` and `password.py` read `contracts.ERROR_CATALOGUE` (0.2.3), so a missing code fails at import. Empty file is `E-UPL-007`. Every emitted code is non-retryable (CCR-001 A.5). Meanings: design note section 6b. |
| `synthetic/renderers/bank_statement.py` (W2-HK-03) | DONE (Mon 7 Dec 2026), one layout | `tests/ingestion/renderers/` (T-REN-01..18), 100 % line and branch | Renders a contract `BankStatement` to a PDF: one layout, variants CLEAN, TAMPERED (printed amount changed, balances kept), DELETED (row left out, balances kept), HIDDEN_TEXT (white text, for scenario C). Every PDF of scenarios A, B (3 statements) and C passes `check_pdf_bytes`; rows read back by column equal the fixture; the same statement gives the same bytes in two processes with different hash seeds. Pinned limit: deleting the LAST row shows only in the closing balance, not row by row. Not built: shifted-columns variant (with W2-HK-05), other layouts. Claim: synthetic layouts we render ourselves, not real bank formats. |
| Hygiene: no `float` in `ingestion/` (T-VAL-14), no content in logs (T-VAL-15) | DONE | `test_hygiene.py` | |
| `_quiet_libraries.py`: parser library loggers silenced at import | DONE | `test_library_logging.py`, T-VAL-16 | pypdf logged raw document fragments to the root logger on corrupt input; now `propagate=False`, an exact `NullHandler`, `CRITICAL`. Every library logger added later goes on `SILENCED_LOGGERS`. |

Coverage of `ingestion/validate/` (branch coverage, measured with `pytest --cov=saakshya.ingestion.validate
--cov-branch tests/ingestion` in the dev container): **100 %** (190 statements, 36 branches) on Thu 3 Dec 2026.

Behaviour worth knowing:
- AES-256 PDFs (PDF 2.0) normalise passwords with SASLprep (NFKC), so a fullwidth digit unlocks the same file as the
  ASCII digit. That is the PDF standard, pinned by a test.
- A PDF encrypted with an empty user password (permissions only) is reported as `ENCRYPTED`, as the brief says; the
  upload flow can try the empty password first (Week 2 decision).

## Design and contracts

| Item | Status | Notes |
|---|---|---|
| CCR-001 | DONE | Accepted with edits (decision record, Thu 3 Dec). Addendum A (Thu 3 Dec): Nikhil's four answers plus A1-A3, all decided (section A.6). Spike findings that need a contract change go into a further addendum before Fri 4 Dec 12:00. |
| Design note `ingestion.md` | v1 (Thu 3 Dec 2026) | All 13 sections; decisions applied; error-code table (section 6b) FINAL FOR FREEZE unless Nikhil objects; OPEN items R6-R8, R11, R13, R14 with owners; all contract questions to Nikhil answered. |
| Error-code table `E-UPL-001..010`, `E-ING-001..011` | DONE (design), FINAL | 21 codes (10 `E-UPL`, 11 `E-ING`), final Thu 3 Dec 2026 after Nikhil's answers Q2-Q4 and A1-A3. All 21 are in `ERROR_CATALOGUE` (contracts 0.2.3, F-12); the validators read the five `E-UPL` codes they emit from it. |
| New contract types (`DocumentProfile`, `UploadSession`, `ScanSignal`, ports, `AgentContext.ingest`, new finding codes, audit actions, parsed-field changes) | DONE in contracts 0.2.3 (F-1..F-15, F-17..F-19) | Merged into `integration`. Ingestion code uses only `ERROR_CATALOGUE` so far; the rest is used from Week 2. F-16 (config): both caps are in `config/app.yaml`; the `scan:` block waits for spike S3's measured numbers. |

## Everything else

| Item | Status | Notes |
|---|---|---|
| Skeleton packages (`upload`, `classify`, `parsers/{bank,gst,itr,financials,kyc,bureau}`, `ocr`, `scan`, `normalize`) | DONE as skeleton; contents PLANNED (Week 2) | Each `__init__.py` states purpose, owner, layer, allowed imports, status and its 0.2.3 dependencies; `tests/ingestion/test_skeleton.py` checks every docstring. No code inside yet. |
| `evidence_builder.py` | PLANNED (Week 2) | Five placeholder functions (P, T, R, F, S ids) that raise `NotImplementedError("PLANNED: ..., Week 2")` and never return an id; tested. Will call `contracts.ids.make_ev_id` only. |
| READMEs: `tests/redteam/documents/`, `synthetic/renderers/`, `spikes/hansika/` | DONE (Thu 3 Dec 2026) | Each lists what is PLANNED there; nothing in those folders is implemented yet. |
| Intake agent | STUB (honest, Week 1), PR #65 | `agents/intake/agent.py` (Fri 4 Dec 2026): `IS_STUB = True`; `run` returns `inconclusive` with `missing` = `AGENT_STUB`, reads nothing from `ctx`, writes nothing and invents no document, finding, fact or evidence id. The orchestrator registry now resolves Intake to it instead of the generic fallback. Tests: `tests/intake/test_intake_stub.py` (T-INT-90..94). No real Intake behaviour exists. Real agent: Week 2, needs `ctx.ingest` (F-14) and the 0.2.3 finding codes. |
| Spike S1 (extraction library) | DONE (Thu 3 Dec 2026) | Verdict: `docs/architecture/ingestion/spikes/S1-extraction.md`. pdfplumber for words and tables, pypdfium2 for rasters and the hidden-text scan, pypdf for validation only. Cap proposals CCR-001 Addendum B.1 and B.2 ACCEPTED by Nikhil (128 MiB for every decoded stream; 200,000 objects). |
| Spike S3 (hidden text and injection) | DONE (Thu 3 Dec 2026) | Verdict: `docs/architecture/ingestion/spikes/S3-hidden-text.md`. 19/19 tricks caught, 0 false positives on 2,406 benign text objects, 12.6 ms a page. Questions to Nikhil: CCR-001 Addendum C.1 (`ScanSignalKind` gaps) and C.2 (`scan:` thresholds), due Fri 4 Dec 12:00. Fri 4 Dec: the verdict's "PROPOSED config for Nikhil" section gives the full `scan:` block, each value's measured basis, the false positives on the two clean statements (0 / 0) and a severity for every signal kind (none HIGH or CRITICAL). **Config proposal ACCEPTED by Nikhil (Fri 4 Dec 2026, CCR-001 Addendum C.5):** C.1 option (a), no contract change; C.2's five values (250, 141, 117, 28, 0) as proposed; the severity table as written, in the contract's `Severity` enum. Nikhil adds the `ingestion.scan` block to `config/app.yaml` himself, in a separate PR. |
| Spike S2 (OCR) | DONE (Thu 3 Dec 2026) | Verdict: `docs/architecture/ingestion/spikes/S2-ocr.md`. Clean 200-300 dpi: 240/240 tokens. Keep confidence 70 together with the balance check (44/44 dangerous amount errors caught) and a new date check (58/59). Ruled tables need line removal. **Both questions decided by Nikhil (Fri 4 Dec 2026, CCR-001 Addendum D.4):** D.1 option (a): each OCR page gets its own child with `ocr_page_timeout_s` 30 (in `config/app.yaml` since PR #59, mirrored in `IngestLimits`; enforced by the Week 2 child wrapper); a page that times out is flagged, not the document rejected. D.2 option (a), no contract change: check-flagged pages count in `pages_low`, and `min_confidence_pct` can be 70 or more. `ocr_dpi` 300 and `ocr_min_confidence` 70 are unchanged. |
| Spike S4 (bank tables) | DONE (Fri 4 Dec 2026) | Verdict: `docs/architecture/ingestion/spikes/S4-bank-tables.md`. Header-anchored profiles: 0 substantive and 0 silent row errors on two layouts x six variants; every expected balance break found. Fixed x anchors rejected (84 silent wrong rows at a 25 pt shift). Generic fallback: 0 wrong rows accepted. No contract question. |
| Spike S5 (tamper metadata) | DEFERRED to Week 2 (decided Fri 4 Dec 2026) | Reason: S5 is P2 and is first in the agreed cut order. Nothing before the freeze needs one of its numbers: it adds no `config/app.yaml` key, and the three signal kinds it would measure (`METADATA_ANOMALY`, `EDITOR_PRODUCER`, `MULTIPLE_REVISIONS`) are already in contracts. The S3 proposal grades them LOW by design (D24, D25), marked as not measured. Week 1 time went to the last open freeze item (S3's `scan:` config) and to S2 and S4. Week 2: run S5 before the scanner implements D24/D25. Until then those signals stay LOW, and the verdicts say their false-positive rate is unmeasured. |
| Upload service, classifier, parsers, OCR, scanner, normalisation, child-process runner, persistence | PLANNED (Week 2) | Plan and estimate: design note section 13. |
