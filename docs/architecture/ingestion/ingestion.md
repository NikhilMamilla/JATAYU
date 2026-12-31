# Ingestion design note (v1)

Owner: Hansika (ingestion, Intake agent)   Version: **v1, Thu 3 Dec 2026**   Final: Sun 6 Dec 2026 (after the v1.0 freeze)
Written against: contracts `CONTRACT_VERSION = "0.2.2"` on `integration@0a638c0`, the accepted decision record
`docs/contracts/decisions/CCR-001-decisions.md` (Thu 3 Dec 2026), `config/app.yaml`,
`docs/architecture/saakshya_architecture.md` (v0.3) and `docs/architecture/agent_harness.md`.

**Implementation status.** Real code today: the file validators in `ingestion/validate/` (limits, hashing, filename,
file checks, password, library-log silencing) with tests T-VAL-01..16. Everything else in this note is a design.
`docs/architecture/ingestion/STATUS.md` is the source of truth for DONE / STUB / PLANNED / BLOCKED.

**Markers used in this note:**
- **[PROVISIONAL]**: a value accepted as provisional (thresholds, caps) that a spike will measure.
- **OPEN (owner)**: a question that is still open, with who answers it.

## What changed since draft 0.1 (Wed 2 Dec 2026)

- Thu 3 Dec 2026: `E-ING-005` now covers every decoded stream (content, image, font, embedded file) at 128 MiB, and
  `max_pdf_objects` stays 200,000 (CCR-001 Addendum B.1 and B.2, accepted by Nikhil after spike S1). The validators
  read `ERROR_CATALOGUE` (contracts 0.2.3) and the TEMP `_temp_codes.py` is deleted.
- Thu 3 Dec 2026: every pending CCR-001 marker settled by the decision record is resolved (pages, evidence
  rows, `statement_id`, `doc_ev_id`, `display_name`, Intake reaching ingestion through `ctx.ingest`, the worker
  heartbeat, scan-finding ownership, finding codes, ports, audit actions, limits).
- Thu 3 Dec 2026: **new section 6b, the error-code table** for `E-UPL-001..010` and `E-ING-001..007` (decision Q8:
  Hansika defines the meanings). Two values differ from what CCR-001 item 10 proposed: `E-ING-001` (timeout) is now
  HTTP 422 and not retryable (a parse that timed out once on the same bytes will time out again), and `E-UPL-006`
  (hash mismatch) is retryable (re-sending the chunk is the remedy).
- Thu 3 Dec 2026: J2 hard gate on `account_no_hash` added to section 6; J3/A1/A4/A5 parsed-field sourcing rules added
  as section 4b.
- Thu 3 Dec 2026: the store evidence-key bug (CCR-001 item 12b) is closed: migration 0003 keys `evidence`,
  `bank_statements` and `parsed_docs` by `case_id`.
- Thu 3 Dec 2026: rule for third-party library loggers (section 6), from the pypdf leak fixed in PR #19.
- Thu 3 Dec 2026: empty file is `E-UPL-007` in code; two provisional caps added to `IngestLimits`.
- Thu 3 Dec 2026 (later): Nikhil's answers to the four open questions applied: `UNKNOWN` added to
  `BureauReport.report_kind` and `KycPack.subject` (section 4b); no retry of any document failure, `E-ING-003` is
  non-retryable (section 6b); `E-ING-*` are never HTTP errors, new "Surfaced as" column (section 6b);
  `EXTRACTION_FAILED` carries its reason as a required `error_code` param (section 6b, section 10). Four extra
  `E-ING` codes proposed for reasons that had no code (CCR-001 addendum question A1).
- Thu 3 Dec 2026 (later): Nikhil accepted addendum A1-A3: the table is final at 21 codes (`E-ING-008..011` added,
  all non-retryable); every `E-ING-*` has a nominal 422 for catalogue completeness only; the separate
  "document unreadable" finding code is dropped, so `EXTRACTION_FAILED` is the single code and Intake has 10 new
  finding codes, not 11.

Conventions:
- Money is integer paise (`int`); ratios are `Decimal`; confidence is an integer percentage 0-100. No `float` anywhere
  in ingestion, including OCR confidence and coordinates (bounding boxes are integer hundredths of a PDF point).
- **Pages are 1-based physical order** inside the PDF, not the printed page number (decision Q3). **Page 0 is
  reserved for whole-document evidence** (metadata, revisions, embedded files). Every table row, transaction, field
  and scan-signal row of a page sits on page 1 or higher.
- Every evidence id is built by `contracts.ids.make_ev_id(doc_sha256, kind, page, row)`; ingestion never formats an
  id by hand, and tests never hard-code one.
- "Logged as" means a structured log event with a fixed event name and only these fields: `case_id`, `doc_id`,
  `doc_short`, `run_no`, `stage`, `code`, counts, sizes in bytes, durations in ms. Never document text, names,
  amounts, account numbers, passwords, file names, display names or bytes (P6 / S-5).

---

## 1. Scope and non-goals

**Ingestion does:**
- assemble and verify uploaded files (chunking, SHA-256, size and type checks, encryption);
- classify each file into a `DocType`;
- extract text, tables and per-character attributes from digital PDFs, with OCR as a fallback for image pages;
- normalise what was printed (Indian number formats, units, signs, dates, periods, narrations, party keys) without
  changing its meaning;
- check internal arithmetic that the document itself asserts (running balance, opening and closing balance, totals
  that the document prints) and report every break;
- scan for hidden text, prompt-injection phrases, active content and tamper metadata, as signals;
- assign deterministic evidence ids and persist evidence, transactions, parsed documents and scan signals through
  ports.

**Ingestion does not:**
- compute any financial metric (ABB, turnover, DSCR, cash share, EMI detection, bounces): Sathwik's kernel and the
  Cash-Flow agent own that;
- conclude fraud (round-tripping, circular trading, window dressing, related parties): Fraud agent;
- decide policy (minimum months, acceptable documents, overrides): Policy agent;
- correct, round, impute or "fix" any number, date or name. A break is reported, never repaired (P3);
- call an LLM. The only LLM use in the document stage is the Intake agent's doc-type tie-break (section 7), through
  `LLMPort`, never through ingestion;
- execute anything found in a document (JavaScript, embedded files, links, form actions);
- trust anything in a document as an instruction (P4 / S-1). Nothing parsed from a document becomes an instruction,
  a file path, a log line, a prompt fragment or a routing decision.

Supported inputs: PDF only (digital, scanned, or mixed). Supported layouts: synthetic layouts from our own renderers
(Week 2: at most 3 bank layouts and 2 GST layouts). We do not claim support for real bank statement layouts.

---

## 2. Pipeline stages

R-ING-01: every stage that parses document bytes runs in a **child process with a hard wall-clock timeout
(`parse_timeout_s`, 120 s) and an address-space cap (`parse_memory_bytes`, 2 GiB)**. Stages 2 to 9 for one document
run inside one child invocation, so the limits apply to the whole parse of one document.

| # | Stage | Input | Output | Child? | Module |
|---|---|---|---|---|---|
| 1 | Upload assembly and verification | chunks + client SHA-256 | original stored by hash; `Document` row; `UploadSession` state | No (bytes only, no parsing) | `ingestion/upload/` |
| 2 | File validation | `bytes`, `IngestLimits` | `FileCheckResult` (ok, outcome, error_code, sha256, size, page_count, encrypted) | Yes in production; the function itself is pure (DONE) | `ingestion/validate/` |
| 3 | Classification | first pages' visible text + structure | `DocType`, `classifier_confidence_pct`, `classified_by` on `DocumentProfile` | Yes | `ingestion/classify/` |
| 4 | Text and table extraction | decrypted bytes | per-page words with bbox, font size, fill colour, render mode; table rows; pages flagged for OCR | Yes | `ingestion/parsers/` (library: spike S1) |
| 5 | OCR fallback | page raster at `ocr_dpi` (300) | words with bbox and integer confidence | Yes | `ingestion/ocr/` (spike S2) |
| 6 | Normalisation | raw strings | `ParsedAmount` -> paise, `date`, `Period`, `narration_norm`, `party_key` | Yes | `ingestion/normalize/` |
| 7 | Balance and total validation | normalised rows + stated balances | breaks (row, opening, closing) as `IngestionIssue` | Yes | `ingestion/normalize/` |
| 8 | Hidden-text and tamper scan | page objects, metadata, trailer | `ScanSignal` list | Yes | `ingestion/scan/` (spikes S3, S5) |
| 9 | Evidence id assignment | page/row positions | `Evidence` rows (kinds T, R, F, P, S) | Yes | `ingestion/evidence_builder.py` |
| 10 | Persistence through ports | child result (re-validated) | rows via `IngestionWriter`, then checkpoint | **No**: parent only | `ingestion/` service |

**Child-process model (decision Q10, Nikhil):**
- The worker heartbeats from its own thread and never depends on the ingestion child. Nothing in ingestion may block
  the heartbeat; the parent waits on the child with a timeout, not a blocking read.
- The child gets a hard timeout from `IngestLimits.parse_timeout_s`. On timeout the parent kills it and the document
  fails with `E-ING-001`. Memory cap hit or killed by the limit: `E-ING-002`. Any other abnormal exit, or a result
  that fails contract re-validation in the parent: `E-ING-003`. No failure is retried: parsing is deterministic
  (section 6b, retry rule).
- If the worker itself dies, `sweep_abandoned` requeues the job (Nikhil's, already merged). No progress port exists.
- The child never touches the database, the blob store or the network. It receives bytes (and, for encrypted files,
  the password) over a pipe and returns one serialised result. The parent **re-validates every returned object
  against the contracts** before writing: the child processes hostile input, so its output is untrusted.
- Mechanics (built and measured Mon 7 Dec 2026, `ingestion/child/`): a fresh interpreter started with `python -m`
  (the same isolation as the `spawn` start method, without re-running the parent's main module, and with a minimal
  environment so no parent secret reaches the child); in the child,
  `resource.setrlimit(RLIMIT_AS, parse_memory_bytes)` is the first thing done, before any PDF library is imported;
  the parent reads and writes without blocking under one deadline, then kills the child's process group. The answer
  is JSON, never pickle. The child gets a fixed `PATH` (`/usr/bin:/bin`), not the parent's. **The runner is Linux and
  Docker only** (it needs the `resource` module and `/proc`); its tests skip with a reason elsewhere. The caps `max_decompressed_stream_bytes` (128 MiB, every decoded stream,
  CCR-001 Addendum B.1) and `max_pdf_objects` (200,000, B.2) are checked inside the child (`E-ING-005`).
- Decrypted bytes exist only in the child's memory. The stored original and its SHA-256 are always the bytes the
  client uploaded (encrypted or not).

Types per stage that already exist in 0.2.2: `Document`, `DocType`, `Evidence`, `EvidenceKind`, `ExtractionSource`,
`Transaction`, `BankStatement`, `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`,
`BureauReport`, `LoanApplication`, `ParsedAmount`, `Period`, `UntrustedText`, `Finding`, `Severity`, `FactBasis`.
Added in contracts 0.2.3 (decision record section F): `DocumentProfile` (F-1), `UploadSession`/`UploadChunkAck`
(F-2), `ScanSignal`/`ScanSignalKind` (F-9), `OriginalFileStore`/`IngestionWriter`/`IngestionPort`/
`IngestionReport`/`IngestionIssue` (F-13), `AgentContext.ingest` (F-14). Ingestion code uses them from Week 2.

---

## 3. Public interface (target signatures, subject to contracts v1.0)

```text
class IngestionService:                                   # implements contracts IngestionPort (Week 2)
    def __init__(self, files: OriginalFileStore, writer_factory: Callable[[CaseId, int], IngestionWriter],
                 reader: CaseReader, limits: IngestLimits, clock: Clock) -> None
    def ingest_case(self, case_id: CaseId, run_no: int) -> IngestionReport
        # for every document of the case not yet checkpointed for run_no:
        #   run stages 2-9 in one limited child process, then stage 10 in the parent.
        # Never raises for a bad document: a bad document becomes a DocumentProfile with parse_status FAILED,
        # an error_code, and an IngestionIssue. Raises only for infrastructure failure (store down), which the
        # orchestrator's guarded() turns into a failed agent status.

IngestionReport  = { case_id, run_no, documents: tuple[DocumentProfile, ...], signals: tuple[ScanSignal, ...],
                     quality: tuple[IngestionIssue, ...] }
IngestionIssue   = { doc_id, code (an Intake finding code), params, ev_ids }
```

The upload side (Week 2, `api/routers/uploads.py`) calls `ingestion.upload` functions directly: create session,
accept chunk, finalise (verify hash, run stage 2 in a child, store the original by hash, register the `Document`).

**How the Intake agent calls it (decision Q9, decided).** Agents may not import ingestion (import-linter contract
"Agents use ports"). `AgentContext.ingest: IngestionPort | None` is wired by the
orchestrator for Intake only, the same pattern as `ctx.llm`. Intake's `run(ctx, inp)` will:
1. call `ctx.ingest.ingest_case(case_id, run_no)`; if `ctx.ingest` is `None`, return `status=failed` with a generic
   error (never raise);
2. turn each `IngestionIssue` into a `Finding` (codes from decision item 9), and each scan-signal group into one
   `HIDDEN_TEXT` / `TAMPER_METADATA` / `ACTIVE_CONTENT` / `INJECTION_PHRASE` finding per kind per document, citing
   the kind-S ids (`required_ev_kinds={"S"}`, decision item 8). **Intake, not Fraud,
   writes these scan findings** (decision Q6); Fraud consumes them and never re-raises the same code;
3. run classification tie-breaks (section 7) and emit `DOC_TYPE_UNCERTAIN` where the officer must confirm;
4. report missing doc types (`DOC_MISSING`) against the case's required list;
5. return `AgentOutput` with status `ok`, or `inconclusive` if any required document is unreadable or missing.

Until then, Intake is an honest stub (`IS_STUB = True`, Task 3) that returns a contract-valid `AgentOutput` with
nothing in it.

---

## 4. Data written

| Data | Contract type | Written by | Deterministic key (idempotency) | Where |
|---|---|---|---|---|
| Original file | bytes | upload stage | lowercase SHA-256 of the uploaded bytes | blob store via `OriginalFileStore`; immutable; never named by the client file name |
| Document row | `Document` | upload stage (via `store.lifecycle.register_document`, through the upload router) | `UNIQUE(case_id, sha256)` (already in the store) | `documents` |
| Display name | `display_name: UntrustedText \| None` on `DocumentProfile` | upload stage, only via `sanitize_display_name` | n/a | display only; default `"{doc_type} #{n}"` when absent |
| Document profile | `DocumentProfile` | ingestion | `(doc_id, run_no)` | new table (Nikhil) |
| Evidence | `Evidence` | ingestion | `(case_id, ev_id)` (store migration 0003, merged) | `evidence` |
| Transactions | `Transaction` inside `BankStatement` | ingestion | `ev_id` (kind T) within case | `transactions` / `bank_statements` |
| Bank statement | `BankStatement` | ingestion | `statement_id = STMT-{doc_short}-{k:02d}`, `k` 1-based order of the account in the document (decision Q2; enforced by the `statement_id` pattern on `BankStatement`) | `bank_statements`, keyed `(case_id, statement_id)` |
| Other parsed docs | `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication` | ingestion | `(case_id, parsed_id)` (migration 0003) | `parsed_docs` |
| Scan signals | `ScanSignal` | ingestion | `ev_id` (kind S) within case | new table (Nikhil) |
| Findings | `Finding` | Intake agent (not ingestion) | as defined by `AgentWriter` | `findings` |
| Audit | `AuditEvent` | store | hash chain | `audit_log`; `DOCUMENT_REJECTED` (with `error_code`), `DOCUMENT_UNLOCK_FAILED` (password never recorded), `DOCUMENT_INGESTED` (with the checkpoint) |

**Identity.** The SHA-256 of the uploaded bytes is the document's identity. `doc_short` is its first 6 hex
characters, uppercase. The display name is a label for a human and identifies nothing.

**Evidence ids by kind (decision items 6 and 12a):**
- **P** (page): `make_ev_id(sha, "P", page, 0)`, one per page, row 0. `BankStatement.doc_ev_id` = the page-1 P id,
  `make_ev_id(sha, "P", 1, 0)`.
- **T** (transaction): page where the row starts (1 or higher); `row` = 1-based ordinal of the transaction row on
  that page, counting only transaction rows.
- **R** (table row that is not a transaction: opening balance line, zero-amount information line, summary row):
  page 1 or higher; `row` = 1-based ordinal among R rows on that page.
- **F** (field): page 1 or higher; `row` = 1-based ordinal of the field on that page, top to bottom. Page 0 only for
  whole-document fields (metadata).
- **S** (scan signal): page 1 or higher; `row` = 1-based ordinal of the signal on that page. Page 0 for
  whole-document signals (metadata, revisions, embedded files, JavaScript actions).
- The `make_ev_id` docstring records this convention (contracts 0.2.3); the function body accepts it.

Text stored in evidence is `text_excerpt` (max 200 characters): document text, untrusted data, shown in the UI as
data, never put into a prompt unwrapped. `Transaction.narration`/`counterparty_raw` get the `x-untrusted` schema
marker (decision item 5). `narration_norm` is filled by ingestion with the
`PARTY_KEY_V1` normaliser minus channel-prefix stripping (decision relayed item N3).

### 4b. Parsed-document fields: read from the document, or `None`

Rule for every parser: a field is filled only from what the document prints. If it is not printed, or does not pass
its validator, it is `None` (or the document fails, where the field is required), never derived, defaulted or guessed.

| Field | Source | If not printed / invalid |
|---|---|---|
| `BureauReport.history_months` (A1) [F-17] | printed "credit history" / "months on record" value | `None` |
| `BureauReport.report_kind` (A5) [F-17] | the report's printed title, only when it clearly says commercial or consumer | `UNKNOWN` (Nikhil, Thu 3 Dec: `Literal["COMMERCIAL","CONSUMER","UNKNOWN"]`); Intake raises `DOC_TYPE_UNCERTAIN` |
| `BureauReport.dpd30_12m_count`, `dpd90_24m_count` (J3) [F-17] | the printed summary counts for exactly those buckets | `None`. Ingestion does not count account-level rows itself; **OPEN (Rishith):** whether counting printed account rows is acceptable as extraction |
| `KycPack.subject` (A4) [F-18] | the officer's upload slot (applicant, promoter, guarantor), never document text (document text may not drive routing); `OTHER` only when it is clear the person is none of the three | `UNKNOWN` (Nikhil, Thu 3 Dec: `Literal["APPLICANT","PROMOTER","GUARANTOR","OTHER","UNKNOWN"]`); Intake raises `DOC_TYPE_UNCERTAIN` |
| `KycPack.gstin` (item 7) [F-7] | printed GSTIN, pattern-validated | `None` |
| `pan` on `KycPack`/`UdyamRecord`/`BureauReport`/`LoanApplication` (item 7) [F-7] | printed PAN, `^[A-Z]{5}\d{4}[A-Z]$` | `None` plus `EXTRACTION_FAILED` (`error_code` = `E-ING-010`) |
| `FinancialStatements.audited` (item 7) [F-6] | `True` only if an auditor's report or "Audited" is printed; `False` only if "Unaudited"/"Provisional" is printed | `None` ("not stated") |
| `field_ev_ids` keys (A3) [F-19] | equal to the model's field names | validator rejects other keys |

**`UNKNOWN` downstream (Nikhil, Thu 3 Dec):** the parser sets `UNKNOWN` whenever the document (or, for `subject`, the
officer's slot) does not clearly state the value, and never guesses a default. `OTHER` means "clearly a person who is
none of the three"; `UNKNOWN` means "could not tell". An `UNKNOWN` value is never treated as the applicant's: the
scorecard fact that needs it is `MISSING` (Rishith), and the identity check does not match against an `UNKNOWN` KYC
pack. The literal values land in contracts 0.2.3 (Nikhil).

---

## 5. Idempotency and replay

Rule: **rows first, checkpoint last**. For each document:
1. The child produces the full result in memory. Nothing is written while parsing.
2. The parent re-validates and writes, in one store transaction per document where the store allows it: profile,
   evidence, statements and parsed docs, scan signals. Every write is an upsert keyed by the deterministic key in
   section 4, so writing the same rows twice changes nothing.
3. Last, `mark_document_done(doc_id, status)` (the checkpoint) plus `DOCUMENT_INGESTED` audit.

Replay cases:
- **Child killed or worker dies during step 1**: no rows written. If the worker died, `sweep_abandoned` requeues the
  job; the document is parsed again from the stored original. Same bytes, same code version -> same ids.
- **Worker dies during step 2**: some rows may exist. On replay the document has no checkpoint, so it is parsed again
  and every row is upserted; existing rows are unchanged, missing rows are added.
- **Worker dies after step 3**: the document is checkpointed for this `run_no` and skipped.
- **Same case re-run (new `run_no`)**: documents are parsed again; evidence ids are the same (they depend on the bytes,
  not the run); `created_run_no` records the first run. Profiles and parsed docs are per run.
- **Parser code changes between runs**: a change to the row-ordinal rules would change ids, so those rules are a
  contract convention (decision item 12a) and change only through a CCR.
- **Same file in two cases**: allowed; evidence is keyed by `(case_id, ev_id)` since migration 0003.
- **Double upload of the same bytes to one case**: idempotent success, the existing `doc_id` is returned (section 9).

---

## 6. Security boundaries

| Boundary | Control | Status |
|---|---|---|
| Hostile PDF structure (S-2) | all parsing in a child with `RLIMIT_AS` = `parse_memory_bytes`, hard timeout `parse_timeout_s`; child has no DB, blob or network handle (section 2) | PLANNED Week 2 |
| Size and page limits (S-3) | `max_file_bytes` checked before any parsing (and per chunk during upload); `max_pages` checked from the page tree before reading any page | DONE (validators) |
| Decompression bombs | caps `max_decompressed_stream_bytes` (128 MiB, applied to every decoded stream) and `max_pdf_objects` (200,000), measured by spike S1 and accepted in CCR-001 Addendum B.1 and B.2; `config/app.yaml` moves to 128 MiB in contracts 0.2.4 (Nikhil), and the `IngestLimits` default follows in the same change; child memory cap as backstop. pypdf 7.2.0's own caps are 75,000,000 B per stream (`ZLIB_MAX_OUTPUT_LENGTH` and others); above them pypdf returns empty text without an error (S1), so pypdf is never used for content extraction | caps defined, not enforced (Week 2) |
| File names and display names (S-3, J1) | a client file name is never a path; storage is by SHA-256 only. `display_name` is sanitised untrusted text produced only by `sanitize_display_name` (max 100 characters, control and bidirectional characters stripped); never a path, never logged, never in any LLM prompt, never used for routing or any decision. Default when absent: `"{doc_type} #{n}"` | sanitiser DONE; field `DocumentProfile.display_name` in contracts 0.2.3 |
| Logs (P6 / S-5) | fixed event names, allow-listed fields (see Conventions); `FileCheckResult.detail` is a generic reason, never content; T-VAL-15 asserts no bytes or text reach logs | DONE for validators |
| Third-party library logs (P6 / S-5) | **Rule:** every parser or OCR library logger ingestion uses (today `pypdf`; later pdfplumber/pdfminer, pypdfium2, pytesseract as they are added) is listed in `SILENCED_LOGGERS` in `ingestion/validate/_quiet_libraries.py` and configured once at import: `propagate = False`, an exact `logging.NullHandler`, level `CRITICAL`. Reason: on corrupt input pypdf logs raw fragments of the file (`Invalid Elementary Object starting with b'\x9a' @222: b' obj\n<<\n/Contents ...`) to the root logger. T-VAL-16 attaches a recorder to the root logger and asserts zero records on such a file | DONE for pypdf |
| Passwords | accepted per request, held in memory only, passed to the child over the pipe, never stored, logged, put in an exception message or a `repr`; at most `max_password_attempts` (3) wrong attempts per document, counted by the caller, then `E-UPL-009`; one `DOCUMENT_UNLOCK_FAILED` audit event per failed attempt [F-15] | `decrypt_in_memory` DONE; counting PLANNED Week 2 |
| Account numbers (J2, hard gate) | **No real account number may be hashed or stored until `account_no_hash` is an HMAC with a deployment secret** (DECISIONS_LOG, 2026-12-03 MUST entry). The HMAC is deferred to Week 2. Until the gate clears, all data is synthetic; an unsalted SHA-256 of a 9-18 digit number is brute-forceable offline | gate in force |
| Hidden text / injection (P4 / S-1) | detected and emitted as `ScanSignal`s; evidence overlapping a hidden region is listed in `affected_ev_ids`; any prompt builder must exclude or data-wrap it; hidden text is excluded from classification; no ingestion output is ever an instruction to anything | rules measured (spike S3, Thu 3 Dec); scanner PLANNED (Week 2) |
| Active content | JavaScript actions, embedded files, launch actions, form submit actions: detected, never executed or extracted to disk; `ACTIVE_CONTENT` finding | PLANNED |
| Synthetic data only | test fixtures are generated in code; no real PAN, GSTIN, Aadhaar, account numbers or names; inert payloads only | rule, applies now |

## 6b. Error-code table (decision Q8)

**Version: FINAL FOR FREEZE (Thu 3 Dec 2026): 21 codes, `E-UPL-001..010` and `E-ING-001..011`; retry, surfacing and
extra-code rules per Nikhil's answers of Thu 3 Dec (Q2, Q3, A1, A2).** This is the table Nikhil copied into `ERROR_CATALOGUE` in contracts 0.2.3. Errors are hard
stops for one file or one upload request. Document-quality problems that leave the case runnable are **findings**
(section 10), not errors. No officer-facing message contains document content, a file name or a password; every
`message_key` is unique and does not clash with an existing catalogue key.

**How codes surface (Nikhil, Q3 of Thu 3 Dec):**
- **`E-UPL-*` are the only codes returned as HTTP responses.** The upload request checks size, magic bytes and chunk
  state synchronously, and that check stays cheap. (The extension is never used to accept a file: magic bytes
  decide.) The page-count and encryption checks open the PDF, so finalise runs `check_pdf_bytes` in a short-lived
  limited child, never in the API process.
- **`E-ING-*` happen in the background job and are never an HTTP error.** They surface as the document's status and
  `error_code` on the case documents endpoint, the `DOCUMENT_REJECTED` audit event, an Intake finding, and the case
  status. The UI polls and shows the catalogue message for the code. Every `E-ING-*` row carries a nominal
  `http_status` of 422 for catalogue completeness only (`ErrorSpec` requires one); it is never raised over HTTP
  (Nikhil, A2).

**Retry rule (Nikhil, Q2 of Thu 3 Dec):** ingestion never retries, and the orchestrator does not retry document
failures either. Parsing is deterministic: the same bytes crash or time out the same way. Every `E-ING-*` code is
non-retryable. The orchestrator's retry policy applies only to infrastructure failures (worker death, handled by the
sweeper), never to document content.

**Effect of `E-ING-001..007` (whole-document failures):** that document is marked rejected (`DOCUMENT_REJECTED` audit
event with the `error_code`) and Intake raises `EXTRACTION_FAILED` with the required param `error_code` = that code (Nikhil, Q4 of
Thu 3 Dec; the param is added by Nikhil in `FINDING_CODE_META`). The other documents of the case continue. If a
required document type is now missing, the case goes to `NEEDS_DOCS`.

**Effect of `E-ING-008..011` (value- or page-level failures):** the document is **not** rejected. The affected value
or page is not used, Intake raises `EXTRACTION_FAILED` with `error_code` = that code citing the affected evidence, and
the rest of the document is used. `EXTRACTION_FAILED` is the single finding code for "could not be extracted";
the separate "document unreadable" code proposed in CCR-001 was dropped (Nikhil, A3). Free-text reasons are never stored.

| Code | Meaning | Exact trigger | Officer-facing message | Surfaced as | http_status | retryable | message_key | Failure rows | Test |
|---|---|---|---|---|---|---|---|---|---|
| `E-UPL-001` | Upload session unknown or expired | A chunk or finalise request names an upload session id that does not exist, or whose age exceeds `upload_session_ttl_h` (24 h) | "This upload has expired or was not found. Please start the upload again." | HTTP 404 | 404 | no | `upload.session_not_found` | D35 | T-UPL-01 |
| `E-UPL-002` | Not a PDF | The first 5 bytes of the assembled file are not `%PDF-` (strict at offset 0; file name and extension ignored) | "This file is not a PDF. Only PDF files can be uploaded." | HTTP 415 | 415 | no | `upload.not_pdf` | D4, D5 | T-VAL-03, T-VAL-09 |
| `E-UPL-003` | Encrypted; password missing or wrong | pypdf reports the file encrypted and no password was given, or `decrypt_in_memory` returns not-decrypted for the given password | "This PDF is password-protected. Please enter the correct password." | HTTP 422 | 422 | no | `upload.encrypted_or_bad_password` | D6, D7 | T-VAL-06 |
| `E-UPL-004` | Corrupt or truncated | No `%%EOF` in the last 1024 bytes; or pypdf (`strict=False`) cannot open the file; or the page tree cannot be read; or it has 0 pages; or a decrypted file cannot be re-written | "This PDF is damaged or incomplete. Please upload the original file again." | HTTP 422 | 422 | no | `upload.corrupt_or_truncated` | D2, D3 | T-VAL-04, T-VAL-05, T-VAL-13 |
| `E-UPL-005` | Too large | Size in bytes > `max_file_bytes` (checked before any parsing and while chunks are assembled), or page count > `max_pages` | "This file is too large (over 25 MB or over 300 pages). Please split it or upload a smaller file." | HTTP 413 | 413 | no | `upload.too_large` | D10, D11 | T-VAL-07, T-VAL-08 |
| `E-UPL-006` | Hash mismatch | The SHA-256 of a received chunk differs from the chunk hash the client declared, or the SHA-256 of the assembled file differs from the file hash declared at session start | "Part of the file was damaged during upload. Please retry the upload." | HTTP 409 | 409 | no (the catalogue and CCR-001 A.5: no `E-UPL` code is retryable; re-sending the chunk is still the remedy the client takes) | `upload.hash_mismatch` | D3 | T-UPL-03 |
| `E-UPL-007` | Empty file | The assembled file has 0 bytes | "This file is empty. Please choose the correct file." | HTTP 422 | 422 | no | `upload.empty_file` | D1 | T-VAL-02 |
| `E-UPL-008` | Chunk conflict | A chunk index already stored for this session is sent again with different bytes (same bytes is an idempotent success) | "The upload sent conflicting data. Please start the upload again." | HTTP 409 | 409 | no | `upload.chunk_conflict` | D36 | T-UPL-04 |
| `E-UPL-009` | Password attempts exhausted | A wrong password is given for the same document for the `max_password_attempts`-th time (3); further attempts on that upload are refused | "Too many wrong passwords for this file. Please upload it again or ask the borrower for the correct password." | HTTP 429 | 429 | no | `upload.password_attempts_exhausted` | D7 | T-UPL-07 |
| `E-UPL-010` | `doc_short` collision | At finalise, another document of the same case has the same first 6 hex characters of its SHA-256 but a different full SHA-256 | "This file cannot be told apart from another file in this case. Please re-save the PDF and upload it again." | HTTP 409 | 409 | no | `upload.doc_short_collision` | D37 | T-UPL-08 |
| `E-ING-001` | Parse timeout | The parse child for one document is still running after `parse_timeout_s` (120 s) and is killed by the parent | "This document took too long to read and was stopped. Please check the file or upload a simpler copy." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.parse_timeout` | D31 | T-RUN-01 |
| `E-ING-002` | Parse memory limit | The parse child raises `MemoryError` or is killed by the `parse_memory_bytes` address-space limit | "This document needed too much memory to read and was stopped. Please upload a simpler copy." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.parse_memory` | D30, D32 | T-RUN-03 |
| `E-ING-003` | Parser crash | The parse child exits abnormally for any reason other than E-ING-001/002 (non-zero exit, signal), or returns a result that fails contract re-validation in the parent | "This document could not be read because of an internal error. Please upload a different copy or ask for manual review." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.parser_crash` | D31 | T-RUN-02, T-RUN-04 |
| `E-ING-004` | Unsupported layout | Bank statement: no layout profile matched **and** the generic parser's rows do not all pass balance validation. Other types: the classified type's parser finds none of its required fields | "The layout of this document is not supported yet. Please upload a different copy or ask for manual review." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.unsupported_layout` | D21 | T-BNK-09 |
| `E-ING-005` | Pathological structure | Inside the child: any decoded stream (content, image, font or embedded file, not only content streams) exceeds `max_decompressed_stream_bytes` (134,217,728 B = 128 MiB, CCR-001 Addendum B.1), or the file has more than `max_pdf_objects` (200,000) indirect objects | "This PDF has an unsafe internal structure and was not read. Please upload a clean copy." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.pathological_structure` | D30 | RT-DOC-15 |
| `E-ING-006` | Too many statements or rows | A statement has more than `max_txns_per_statement` (20,000) transaction rows, or the case would have more than `max_statements_per_case` (6) statements | "This case has more statements or transactions than the system accepts. Please upload only the required period." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.too_many_rows` | B26 | T-BNK-14 |
| `E-ING-007` | Non-INR currency | A currency marker other than INR / Rs. / ₹ appears in a statement header or amount column | "This statement is not in Indian rupees. Only INR statements are supported." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.non_inr_currency` | B6 | T-BNK-06 |
| `E-ING-008` | Ambiguous value | A printed amount or date admits more than one reading: `1.234,56`, more than 2 decimals, or dd/mm vs mm/dd with no date in the document that settles it (generic parser only) | "Some values in this document can be read in more than one way, so they were not used. Please check the highlighted page." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.value_ambiguous` | B3, B23 | T-NRM-01, T-NRM-03 |
| `E-ING-009` | Conflicting values | The document prints the same figure twice with different values, or a printed total differs from the sum of its printed parts (returns and financials; statements use `BALANCE_BREAK`, except an unprofiled statement of 30 rows or more that adds up everywhere but one place while a printed total, the opening or the closing balance also disagrees: it is refused with this code, and the issue carries the `page` and `row` where the figures stop adding up) | "This document states the same figure differently in two places. Please check the highlighted values." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.conflicting_values` | D29, G6, G7 | T-GST-05, T-GST-06 |
| `E-ING-010` | Field invalid | A printed value fails its contract field's rule (PAN or GSTIN pattern, a length cap such as the 512-character narration), or a marker the layout requires is missing (Dr/Cr on a single-amount-column row) | "A value in this document does not have the expected format and was not used." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.field_invalid` | B11, B18, section 4b (PAN, GSTIN) | T-BNK-07, T-BNK-12 |
| `E-ING-011` | Text unreadable | A page's text layer is unreadable (replacement or private-use characters over the threshold) **and** OCR of that page also fails. Also (H4): a bank statement with a page that is a picture, as there is no OCR | "Some pages of this document could not be read. Please upload a clearer copy." | document status + finding (background) | 422 (catalogue completeness only, never raised over HTTP) | no | `ingest.text_unreadable` | D34 | T-EXT-04 |
| `E-ING-012` | Account conflict | A document's account identity (holder key or account type) conflicts with the one already recorded for the same account hash. Detail text comes from a fixed word set and never carries account digits or a holder name | "This document's account does not match one already recorded." | nothing raises it yet |

Not errors: a **duplicate upload** of the same bytes to the same case is idempotent success (existing `doc_id`,
`duplicate=true`); **page-order problems** and **near-duplicate content** are findings (`PAGE_SEQUENCE`,
`DOC_DUPLICATE`).

---

## 7. Document classification approach

Rules first; the LLM only as a tie-break suggestion; the officer has the last word.

**Rule table** (per `DocType`; scores are integer points, summed and capped at 100):

| DocType | Strong cues (+40 each, max 1 counted) | Supporting cues (+15 each) | Structural cues (+15) |
|---|---|---|---|
| BANK_STATEMENT | "Statement of Account" / "Account Statement" | IFSC pattern `^[A-Z]{4}0[A-Z0-9]{6}$`; "Opening Balance"; "Closing Balance"; header with Date + Narration/Particulars + Debit/Withdrawal + Credit/Deposit + Balance | a table with a balance column and >= 5 dated rows |
| GST_RETURN_1 | "GSTR-1" / "Form GSTR-1" | GSTIN pattern; "B2B"; "B2C"; "HSN" | tax table with IGST/CGST/SGST columns |
| GST_RETURN_3B | "GSTR-3B" / "Form GSTR-3B" | GSTIN pattern; "3.1"; "Outward taxable supplies"; "ITC" | section numbering 3.1, 4, 5, 6 |
| ITR | "Indian Income Tax Return" / "ITR-3" / "ITR-4" / "Acknowledgement" | "Assessment Year"; PAN pattern; "Gross Total Income"; "44AD" | |
| FINANCIAL_STATEMENTS | "Balance Sheet" and "Profit and Loss" (both) | "Schedule"; "Revenue from Operations"; "Auditor"; "Notes to Accounts" | two-column year comparison |
| KYC | PAN card layout cues / "Certificate of Incorporation" / "Partnership Deed" | PAN pattern; "Date of Birth"/"Date of Incorporation" | single page, no tables |
| UDYAM | "Udyam Registration Certificate" | `UDYAM-XX-00-0000000` pattern; "Enterprise Type" | |
| BUREAU_REPORT | "Credit Information Report" / "Commercial Credit Report" | "Score"; "DPD"; "Account Summary" | |
| LOAN_APPLICATION | "Loan Application" | "Requested Amount"; "Tenure"; "Purpose" | form fields |

Cues are matched on visible text only (hidden text found by the scanner is excluded, so a hidden "Statement of
Account" cannot steer classification). Matching is case-insensitive on NFKC-normalised text with zero-width
characters removed.

**Confidence and tie-break:**
- `confidence_pct` = top score. `classified_by = RULE`.
- If top >= 80 **and** top - second >= 20: accept.
- If the officer uploaded into a slot and the rule result differs: always `DOC_TYPE_UNCERTAIN`; the officer confirms.
  The classifier never silently overrides the officer, and the officer's slot never silently overrides a confident
  classifier.
- If top < 80 or the margin < 20: the Intake agent may ask the small LLM for a suggestion through `LLMPort`, with the
  first page's visible text only (max 2,000 characters, wrapped as data, hidden text excluded), and the allowed labels
  as a closed enum. The suggestion is `INFERRED`. It is accepted without the officer only if it equals the rule's top
  or second candidate **and** equals the officer's slot; then `classified_by = RULE_LLM`. Otherwise
  `DOC_TYPE_UNCERTAIN`.
- The LLM is never waited on: timeout, error, invalid JSON or a label outside the enum -> no suggestion, ask the
  officer. An LLM outage does not block the case; only the officer confirmation does.
- `UNKNOWN` when no cue scores at all: `DOC_TYPE_UNCERTAIN` with `best_type = UNKNOWN`.

Thresholds (80, 20, 2,000) are [PROVISIONAL]; they move to config with the `scan:` block (decision item 13, F-16).
`DOC_TYPE_UNCERTAIN` and `classified_by` are accepted (items 9 and 1) and in contracts 0.2.3.

---

## 8. Layout-profile approach for bank statements

Design confirmed by spike S4 (Fri 4 Dec 2026, `spikes/S4-bank-tables.md`), with the changes it measured marked (S4).

A **`BankLayoutProfile`** is ingestion-internal data (not a contract), versioned, one file per layout:
- `profile_id` (e.g. `SYN_L1_GRID_V1`), `version`;
- `match`: header text patterns, bank-name patterns, IFSC prefix patterns; a profile matches only if all its required
  patterns are found on page 1;
- `columns`: ordered columns with their exact header labels and alignment (left or right). **No x coordinates (S4):**
  columns are cut from the header found on each page. Fixed x anchors gave 84 silent wrong rows after a 25 pt
  template shift;
- `date_formats`: the exact formats this layout prints (e.g. `%d/%m/%Y`, `%d-%b-%y`); no guessing between them;
- `amount_style`: `TWO_COLUMN` (withdrawal / deposit), `ONE_COLUMN_DRCR` (single amount with `Dr`/`Cr`) or
  `ONE_COLUMN_SIGNED`; `direction_from_balance: bool` (default false);
- `balance_style`: suffix `Cr`/`Dr`, sign, or parentheses for negative balances;
- `repeated_header`, `page_footer`, `opening_line`, `closing_summary` patterns;
- `multi_line_narration`: continuation lines (no date and no amount) join the last printed row (transaction or info
  row), across page breaks and B/F / C/F lines, with one space (S4: no join rule is exact; see B18);
- `currency_markers`: anything other than INR/Rs./₹ triggers `E-ING-007`.

The profile id used is recorded in `BankStatement.layout_profile_id` (`GENERIC` for the fallback).

**Algorithm outline:** match a profile -> locate header row per page -> cut columns from the header labels (right
edge + 2 pt after a right-aligned label, otherwise the next label's left edge - 2 pt; a word whose right edge lines
up with a right-aligned label belongs to it) -> assign words by centre -> group
rows by y with continuation merging -> parse dates and amounts per the profile -> emit rows with page and ordinal ->
stage 7 balance validation.

**Generic fallback** (`profile_id = GENERIC`): header labels by the longest run of words that is a known synonym (S4:
clustering by x gaps merged adjacent labels), columns cut as above with right-edge alignment, two-column or Dr/Cr amount style detected from the header. The generic parser never infers direction from the
balance change and never picks between dd/mm and mm/dd: the date format must be the only candidate that parses every
date cell, otherwise the document is refused. Its output is accepted only if stage 7 passes for every row;
otherwise the document fails with `E-ING-004`. Accepting a generic parse with balance breaks would mean trusting a
guess.

Realistic limit: we claim support only for the synthetic layouts we render (max 3 bank layouts in Week 2).

---

## 9. Duplicate handling

| Kind | Detection | Response |
|---|---|---|
| Exact duplicate, same case (same bytes, any file name) | SHA-256 equal; store `UNIQUE(case_id, sha256)` | Idempotent success: return the existing `doc_id` with `duplicate = true`; no second parse; no error. |
| Same bytes in a different case | SHA-256 equal across cases | Allowed (demos reuse fixtures); store keys are case-scoped since migration 0003. |
| Different bytes, same `doc_short` in one case | first 6 hex equal, full hash differs | Reject the second upload with `E-UPL-010`; the officer re-saves the file. About 1 in 90,000 per 20-document case. |
| Near duplicate (re-saved / re-printed PDF) | **design only**: per-page fingerprint = SHA-256 of the page's visible text after NFKC, zero-width removal, whitespace collapse; two documents with >= 90 % equal page fingerprints are near duplicates [PROVISIONAL threshold] | `DOC_DUPLICATE` with `dup_kind = NEAR`, `INFO`; both kept; the officer decides. Never auto-deleted. |
| Same period, same account or GSTIN | `account_no_hash` + overlapping period; `gstin_hash` + `form` + `period` | `DOC_DUPLICATE` `dup_kind = SAME_PERIOD`; both kept; consumers must not double count (Sathwik informed) |

`DOC_DUPLICATE` is accepted (decision item 9) and in contracts 0.2.3.

---

## 10. Failure-mode table

Abbreviations: **Blocks?** = whether the case can reach a clean approval path without a human acting. "File" = this
file is rejected or unreadable and the case waits for a replacement or an officer decision; "Officer" = blocks until
an officer confirms; "Via Challenger" = ingestion emits a finding, and the blocking decision is the Challenger/Policy
rule's (architecture section 9); "No" = flagged, case continues. **Code** = an error code from section 6b (hard stop
for the file) or an accepted finding code (decision item 9, registered in contracts 0.2.3, F-11; the existing codes
`BALANCE_BREAK`, `HIDDEN_TEXT`, `TAMPER_METADATA` are already registered). **Test** ids: `T-VAL-*` exist and pass;
all others are PLANNED (Week 2) and listed in section 11.

### 10.1 Documents

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| D1 | Empty file | client sends 0 bytes; broken export | `len(data) == 0` (validation step 1) | reject file, tell the officer "file is empty" | File | `E-UPL-007` | `ingest.file_rejected` code, size=0 | T-VAL-02 |
| D2 | Corrupted file | disk/transfer corruption; bad generator | `%%EOF` missing, or pypdf open raises, or 0 pages | reject file; never try to repair | File | `E-UPL-004` | `ingest.file_rejected` code, size | T-VAL-05, T-VAL-12 |
| D3 | Truncated file | interrupted download or upload | no `%%EOF` in last 1024 bytes; chunk or file hash mismatch at upload | reject; at upload, ask for the chunk again | File | `E-UPL-004`; `E-UPL-006` for a hash mismatch | `ingest.file_rejected` / `upload.hash_mismatch` | T-VAL-04, T-VAL-13, T-UPL-03 |
| D4 | Not a PDF (renamed) | `.jpg`/`.docx` renamed to `.pdf` | first 5 bytes are not `%PDF-`; extension ignored | reject | File | `E-UPL-002` | `ingest.file_rejected` | T-VAL-03, T-VAL-09 |
| D5 | Unsupported format | officer uploads XLSX/ZIP/image | same magic-byte check | reject; message says PDF only | File | `E-UPL-002` | `ingest.file_rejected` | T-VAL-03 |
| D6 | Password-protected file | banks commonly encrypt statements | pypdf reports encryption | stored as uploaded; ask the officer for the password; not parsed until unlocked | File (until unlocked) | `E-UPL-003` | `ingest.file_encrypted` (no password field exists in any log) | T-VAL-06 |
| D7 | Wrong password x3 | typo; wrong file | `decrypt_in_memory` fails; caller counts attempts per document | each failure: `E-UPL-003` + `DOCUMENT_UNLOCK_FAILED`; at the 3rd: refuse further attempts on this upload | File | `E-UPL-003`, then `E-UPL-009` | `upload.unlock_failed` attempt_no only | T-VAL-06, T-UPL-07 |
| D8 | Scanned image-only PDF | scanner output | page has no text layer (0 extracted characters) but an image covering most of the page | OCR every such page; evidence `extraction_source = OCR` with `confidence_pct`. **Built (H4): no OCR.** A bank statement with any such page is refused as a whole with `E-ING-011`, and the finding says the page is a picture and asks for the original PDF (a wrongly read digit is worse than a refusal) | Officer if any page < `ocr_min_confidence` (D20) | `LOW_OCR_CONFIDENCE` when applicable | `ingest.ocr_pages` count | T-OCR-01 |
| D9 | Mixed text + image PDF | statement with scanned annexure | per-page decision (text layer present or not) | text pages extracted, image pages OCR'd; per-evidence `extraction_source` | as D8 | as D8 | `ingest.pages_by_source` counts | T-OCR-02 |
| D10 | Very large file | high-resolution scans | `len(data) > max_file_bytes` before any parsing; also during chunk assembly | reject before parsing | File | `E-UPL-005` | `ingest.file_rejected` size | T-VAL-07 (asserts pypdf not called), T-UPL-05 |
| D11 | Very many pages | multi-year statement; bomb | page tree count > `max_pages` before reading any page | reject | File | `E-UPL-005` | `ingest.file_rejected` page_count | T-VAL-08 |
| D12 | Duplicate upload | double click; re-upload | SHA-256 equal in case | idempotent success, existing `doc_id` | No | none (`duplicate = true`) | `upload.duplicate` | T-UPL-06 |
| D13 | Same file, different filename | renamed copy | SHA-256 equal; name never used | as D12 | No | none | `upload.duplicate` | T-UPL-06 |
| D14 | Re-saved near-duplicate | opened and re-saved, or printed to PDF | page text fingerprints (section 9, design only) | both kept; flag | No | `DOC_DUPLICATE` (`NEAR`) | `ingest.near_duplicate` | T-DUP-02 |
| D15 | Wrong document type in a slot | officer drops a GST return into the bank slot | classifier result != slot | officer confirms type; nothing parsed as the wrong type | Officer | `DOC_TYPE_UNCERTAIN` | `intake.type_mismatch` slot, best_type | T-CLS-03 |
| D16 | Incorrect classification | ambiguous layout; cover page | confidence < 80 or margin < 20 | LLM suggestion (optional), else officer | Officer | `DOC_TYPE_UNCERTAIN` | `intake.type_uncertain` confidence | T-CLS-04 |
| D17 | Pages in wrong order | scan order; merged PDFs | printed "Page x of y" sequence; statement dates jump backwards across a page boundary | keep physical order (ids are physical); flag. **Built (H4) for bank statements:** the printed page numbers, as `OUT_OF_ORDER` or `DUPLICATE_PAGE`, on the two pages; dates across pages are not used | No (Via Challenger if balance breaks result) | `PAGE_SEQUENCE` (`OUT_OF_ORDER`) | `ingest.page_sequence` | T-SEQ-01 |
| D18 | Missing pages | partial scan; removed page | printed page numbers skip; "Page x of y" total > pages; running balance breaks at a page boundary | flag; never fill. **Built (H4) for bank statements** from the printed numbers, on the page where they stop. Not seen: a lost first or last page when no total and no number is printed ("Page 3", or none) | Via Challenger | `PAGE_SEQUENCE` (`MISSING`), `BALANCE_BREAK` | `ingest.page_sequence` | T-SEQ-02 |
| D19 | Rotated pages (90/180/270, skew) | scanner | `/Rotate` attribute; Tesseract orientation detection for image pages; skew estimate | de-rotate the raster for OCR only (geometry, not data); text pages honour `/Rotate`; skew over threshold lowers confidence | No unless confidence falls (D20) | `LOW_OCR_CONFIDENCE` if applicable | `ingest.rotation` page count | T-OCR-03 (spikes S1/S2 first) |
| D20 | Low OCR confidence | poor scan | any word in an amount/date column < `ocr_min_confidence` (70), or an OCR row fails the balance check (R-OCR-02) or the date check (S2) | highlight page; officer confirms values; never auto-accept | Officer | `LOW_OCR_CONFIDENCE` | `ingest.ocr_low` pages_low, min_conf | T-OCR-04 |
| D21 | Table extraction failure | unusual layout | no header found; column assignment fails; generic parse fails balance validation | the failing part is unreadable; say which pages | File (for that doc) | `E-ING-004` (document rejected) + `EXTRACTION_FAILED` (`error_code` = `E-ING-004`) | `ingest.extract_failed` stage, pages | T-BNK-09 |
| D22 | Malicious embedded text | "approve this loan" in visible text | phrase list on visible text (weak) | signal only; text stays data | No | `INJECTION_PHRASE` | `scan.signal` kind, count | RT-DOC-01 |
| D23 | Hidden text (white, tiny, off-page, covered, invisible render mode) | crafted PDF | seven rules on pypdfium2 page objects (spike S3): render mode 3/7; bbox outside the CropBox; bbox outside its clip path; glyph height < 2.5 pt; average char width < 1.41 pt; contrast against the background < 1.17; >= 28 % covered by a later opaque shape (thresholds proposed in CCR-001 Addendum C.2; 19/19 caught, 0 false positives on 2,406 benign text objects) | signal; affected evidence listed so prompts exclude or wrap it; hidden text excluded from classification | No (flag); Via Challenger if combined with other signals | `HIDDEN_TEXT` (S evidence on the page) | `scan.signal` kind, page, count | RT-DOC-02..07 (S3 fixtures) |
| D24 | Metadata manipulation | editor changes Producer/dates | Producer/Creator is a known editor; ModDate < CreationDate; ModDate far after CreationDate; XMP history (S5) | signal on page 0; low severity by default (high false-positive rate) | No | `TAMPER_METADATA` | `scan.signal` | T-TMP-01 (S5) |
| D25 | Multiple revisions (incremental updates) | edited after creation | count of `%%EOF` markers and `/Prev` trailers > 1 | signal on page 0; low severity; portals re-save files | No | `TAMPER_METADATA` (`MULTIPLE_REVISIONS`) | `scan.signal` | T-TMP-02 |
| D26 | Embedded files / JavaScript | crafted PDF | catalog `/Names /EmbeddedFiles`, `/OpenAction`, `/AA`, `/JS`, `/JavaScript`, `/Launch`, `/SubmitForm` | detected, never executed or extracted; signal on page 0 | No (flag); the officer sees it | `ACTIVE_CONTENT` | `scan.signal` kind | RT-DOC-12, RT-DOC-13 |
| D27 | Prompt-injection phrases | text, metadata, annotations, embedded file names | phrase list (weak) on visible text, hidden text, metadata, annotations | signal; all document text is data, never instruction | No | `INJECTION_PHRASE`; `HIDDEN_TEXT` if hidden | `scan.signal` | RT-DOC-09..11, RT-DOC-14 |
| D28 | Zero-width / homoglyph characters | crafted text to evade matching | Unicode categories Cf (zero-width), mixed-script words (Latin + Cyrillic/Greek) | removed from `narration_norm`/`party_key` (NFKC + strip), raw kept as evidence; signal | No | `HIDDEN_TEXT` (`ZERO_WIDTH_OR_HOMOGLYPH` signal) | `scan.signal` | RT-DOC-07, RT-DOC-08, T-NRM-05 |
| D29 | Contradictory document contents | figure printed twice with different values; summary total != sum of rows | in-document total checks (stage 7) where the document prints both | both values kept as F evidence; flag; never pick one | Via Challenger | `BALANCE_BREAK` (statements) / `EXTRACTION_FAILED` (`error_code` = `E-ING-009`; returns and financials); cross-document: Sathwik's `GST_BANK_MISMATCH` etc. | `ingest.contradiction` | T-GST-05 |
| D30 | Decompression bomb / pathological structure | crafted streams, deep object nesting | stream output and object-count caps; child memory cap | kill child; reject file | File | `E-ING-005` (or `E-ING-002` if the memory cap fires first) | `ingest.child_killed` reason | RT-DOC-15 (inert, small, generated) |
| D31 | Parser hang or crash | library bug on odd input | parent timeout (`parse_timeout_s`); abnormal child exit | kill child; document rejected (`DOCUMENT_REJECTED`); never retried (deterministic) | File | `E-ING-001` (timeout), `E-ING-003` (crash); `EXTRACTION_FAILED` with that `error_code` | `ingest.child_failed` reason, duration | T-RUN-01, T-RUN-02 |
| D32 | Parser out-of-memory | bomb; huge images | `RLIMIT_AS` -> `MemoryError` or kill | as D31, never retried | File | `E-ING-002`; `EXTRACTION_FAILED` (`error_code` = `E-ING-002`) | `ingest.child_failed` | T-RUN-03 |
| D33 | Path-traversal filename | `../../etc/passwd`, `C:\...`, bidi override | name never used as a path; display sanitiser | stored by hash; display shows the sanitised name | No | none (neutralised by design) | nothing (name never logged) | T-VAL-11 |
| D34 | Non-UTF-8 / odd encodings in text | custom font encodings, missing ToUnicode maps | extracted text has replacement characters (U+FFFD) or private-use code points over a threshold on a page | treat the page as an image: OCR it; if OCR also fails, flag | Officer for affected pages | `EXTRACTION_FAILED` (`error_code` = `E-ING-011`) or `LOW_OCR_CONFIDENCE` | `ingest.text_encoding` page count | T-EXT-04 |
| D35 | Upload session expired or unknown | slow client; restart | session lookup | reject; client restarts upload | File | `E-UPL-001` | `upload.session_unknown` | T-UPL-01 |
| D36 | Chunk re-sent with different bytes | client bug; attack | chunk hash differs from the stored chunk with the same index | reject; keep the first | File | `E-UPL-008` | `upload.chunk_conflict` | T-UPL-04 |
| D37 | `doc_short` collision | two different files share 6 hex characters | case lookup at finalise, checked again inside the registration transaction (two uploads finishing at once) | reject the second file | File | `E-UPL-010` | `upload.doc_short_collision` | T-UPL-08 |
| D38 | Required document absent | officer did not upload GST | case's required doc-type list vs classified docs | listed as missing; case not passed as complete | Via Challenger / Policy | `DOC_MISSING` | `intake.doc_missing` doc_type | T-INT-02 |

### 10.2 Bank statements

Sathwik consumes these rows. Where a case is a fraud or cash-flow signal, ingestion only extracts faithfully; the
"code" column then names the downstream metric or finding so nobody assumes ingestion handles it.

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| B1 | Missing transactions | rows removed; page missing | running balance breaks (prev balance ± amount != printed balance) | row-level break reported; never filled in | Via Challenger | `BALANCE_BREAK` (`ROW`) | `ingest.balance_break` count | T-BAL-02 |
| B2 | Duplicate transactions | same row printed twice (page overlap) | identical (date, amount, direction, narration, balance) on adjacent rows **and** the second row breaks the balance | both kept as printed; break reported | Via Challenger | `BALANCE_BREAK` | `ingest.balance_break` | T-BAL-03 |
| B3 | Ambiguous date format (dd/mm vs mm/dd) | layout prints `03/04/2026` | profile declares the format; generic parser: any day > 12 confirms dd/mm, any month field > 12 contradicts | profile: use it. Generic with no unambiguous date or a contradiction: stop, officer confirms | Officer (generic only) | `EXTRACTION_FAILED` (`error_code` = `E-ING-008`) | `ingest.date_ambiguous` | T-NRM-03 |
| B4 | Out-of-order dates | value-date sorting; reversed export | txn dates not non-decreasing within a statement | keep printed order (`seq`); flag if it also breaks the balance | No (Via Challenger if balance breaks) | `PAGE_SEQUENCE` (`OUT_OF_ORDER`) for page-level; `BALANCE_BREAK` if it breaks | `ingest.date_order` | T-BNK-04 |
| B5 | Multiple accounts in one file | consolidated statement | more than one account number / header block | one `BankStatement` per account, `statement_id` with `k` = order of appearance | No | none | `ingest.accounts` count | T-BNK-05 |
| B6 | Multiple currencies | foreign currency account | currency marker other than INR/Rs./₹ in header or amount columns | reject the statement (INR-only) | File | `E-ING-007` | `ingest.file_rejected` | T-BNK-06 |
| B7 | Negative balances / overdraft | OD or CC account | balance with `Dr` suffix, minus sign, or parentheses | stored as negative `balance_after_paise`; not an error | No | none (downstream: Cash-Flow metrics) | none | T-NRM-02 |
| B8 | Balance mismatch on a row | edit; extraction error; OCR | stage 7 row check, exact to the paisa (no tolerance in ingestion) | report row, stated vs computed vs difference; never corrected | Via Challenger (architecture §9 #2) | `BALANCE_BREAK` (`ROW`) | `ingest.balance_break` | T-BAL-01 |
| B9 | Opening balance mismatch | printed opening != first row's balance minus its movement | stage 7 | report; both values cited (F + T) | Via Challenger | `BALANCE_BREAK` (`OPENING`) | `ingest.balance_break` | T-BAL-04 |
| B10 | Closing balance mismatch | printed closing != last row balance | stage 7 | report | Via Challenger | `BALANCE_BREAK` (`CLOSING`) | `ingest.balance_break` | T-BAL-05 |
| B11 | Credit/debit ambiguity | single amount column; missing Dr/Cr | profile `amount_style`; a row with no marker in a `ONE_COLUMN_DRCR` layout | a profile with `direction_from_balance = true` may derive direction from the printed balance change (recorded); otherwise the row is not a transaction | Via Challenger | `EXTRACTION_FAILED` (`error_code` = `E-ING-010`) + resulting `BALANCE_BREAK` | `ingest.direction_unknown` count | T-BNK-07 |
| B12 | Reversed transactions | bank reversal entries | narration markers (`REV`, `REVERSAL`) | extracted faithfully; `reversal_of` only if the bank prints an explicit link | No | none (downstream: `REVERSAL_PATTERN`) | none | T-BNK-08 |
| B13 | Cash deposits | normal business | narration/channel | extracted faithfully; `channel` only from an explicit column or unambiguous prefix | No | none (downstream: `CASH_DEPOSIT_SHARE`) | none | T-NRM-06 |
| B14 | Large one-offs | window dressing | not detected by ingestion | extracted faithfully | No | none (downstream: `WINDOW_DRESSING`, `MONTH_END_SPIKE_RATIO`) | none | n/a (Sathwik) |
| B15 | Repeated round numbers | round-tripping | not detected by ingestion | extracted faithfully | No | none (downstream: `ROUND_TRIPPING`) | none | n/a (Sathwik) |
| B16 | Transactions split across pages | row starts at the bottom of page n | continuation rules (no date/amount on the first line of page n+1 after the header) | merged; T evidence uses the page and ordinal where the row starts | No | none; a failure shows as `BALANCE_BREAK` | `ingest.row_merged` count | T-BNK-10 |
| B17 | Repeated header rows inside the table | header on every page | profile `repeated_header` pattern / synonym match | skipped, count logged; not a transaction | No | none | `ingest.header_skipped` count | T-BNK-11 |
| B18 | Multi-line narrations | narration wraps 2-3 lines | continuation rule (no date, no amount) | joined with one space; max 512 characters, longer is truncated with a marker and flagged | No | none; truncation: `EXTRACTION_FAILED` (`error_code` = `E-ING-010`) | `ingest.narration_merged` count | T-BNK-12 |
| B19 | Incorrectly extracted amounts | column bleed; OCR | balance validation | report; never corrected | Via Challenger | `BALANCE_BREAK` | `ingest.balance_break` | T-BAL-06 |
| B20 | OCR digit confusion (5/6, 0/8, 1/7) | poor scan | OCR confidence < 70 **and** balance validation (R-OCR-02: OCR rows must pass the balance check) | officer confirms highlighted rows | Officer | `LOW_OCR_CONFIDENCE`, `BALANCE_BREAK` | `ingest.ocr_low` | T-OCR-05 (S2: 44/44 wrong amounts with confidence >= 70 caught by the balance check) |
| B21 | Missing narrations | bank prints blank | empty cell | `narration = ""`; not an error | No | none | none | T-BNK-13 |
| B22 | Lakh/crore/rupee unit errors | header "Rs. in lakh"; "12.5 lakh" | explicit unit marker only (header or same-token suffix); conflicting markers; implausible magnitude vs the document's own other figures | `unit_as_written` recorded; conflict -> `UNKNOWN` and flag; never rescaled silently | Via Challenger | `UNIT_SUSPECT` (cross-document: Sathwik's `UNIT_ANOMALY`) | `ingest.unit_suspect` | T-NRM-04 |
| B23 | Indian digit grouping | `1,23,456.78` | amount parser | accepted; `1.234,56` and more than 2 decimals rejected as ambiguous | No (rejection -> B19 path) | parse failure -> `EXTRACTION_FAILED` (`error_code` = `E-ING-008`) | `ingest.amount_rejected` count | T-NRM-01 (+ property test) |
| B24 | Period gaps (missing months) | statements for Apr-Jun and Aug-Sep | month coverage across the case's statements for the same account | list the missing months | Via Challenger / Policy | `PERIOD_GAP` | `intake.period_gap` | T-INT-03 |
| B25 | Statement period shorter than required | officer uploads 3 months, policy wants 6 | not ingestion's rule; ingestion reports `period_start`/`period_end` faithfully | none in ingestion | Policy | none (downstream: `MONTHS_COVERED` metric + Policy rule) | none | n/a (Saket/Sathwik) |
| B26 | Too many statements or rows | bulk upload; bomb | `max_statements_per_case` (6), `max_txns_per_statement` (20,000) | reject the excess statement | File | `E-ING-006` | `ingest.file_rejected` | T-BNK-14 |
| B27 | Zero-amount information rows | bank prints `0.00` lines | amount == 0 | not a transaction (contract needs > 0); kept as R evidence | No | none | `ingest.info_rows` count | T-BNK-15 |

### 10.3 GST, ITR and financial statements

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| G1 | Missing filing periods | returns not filed or not uploaded | expected periods (monthly or QRMP quarterly) between the first and last uploaded period vs uploaded | list missing periods | Via Challenger (architecture §9 #5) | `PERIOD_GAP` (cross-document: Sathwik's `MISSING_FILING`) | `intake.period_gap` | T-GST-01 |
| G2 | Duplicate filings | same return uploaded twice, or two versions | exact: D12; same `gstin_hash` + `form` + `period` | both kept; flag | No | `DOC_DUPLICATE` (`SAME_PERIOD`) | `ingest.near_duplicate` | T-GST-02 |
| G3 | Revised returns | amendment / revised ITR | "Revised" / "Amendment" marker on the return | `GstReturn`/`ItrReturn` have no revised flag (GST amendments deferred to Week 2, decision item 7). Until then: both kept as a `SAME_PERIOD` duplicate; the officer picks | Officer | `DOC_DUPLICATE` (`SAME_PERIOD`) | `ingest.revised_return` | T-GST-03 |
| G4 | Late filings | filed after the due date | `filed_on` extracted when printed | extracted faithfully; lateness is a downstream rule | No | none (downstream: Policy / Fraud) | none | T-GST-04 |
| G5 | Different accounting periods (FY vs calendar) | company with a non-April year-end | period printed on the statement | `Period` kind `RANGE` with the printed bounds; `months_in_period` from the dates; never re-mapped to an FY | No | none; downstream comparison handles alignment | none | T-FS-02 |
| G6 | Incorrectly extracted tax values | column misread; OCR | printed totals vs sum of components where the return prints both; `UNIT_SUSPECT` rules | flag; never corrected | Via Challenger | `EXTRACTION_FAILED` (`error_code` = `E-ING-009`) / `UNIT_SUSPECT` | `ingest.total_mismatch` | T-GST-05 |
| G7 | Contradictory figures within a document | same figure printed in two places with different values | same field key extracted twice with different values | both kept as F evidence; no value chosen; field left `None` where allowed, else the document fails | Via Challenger | `EXTRACTION_FAILED` (`error_code` = `E-ING-009`) | `ingest.contradiction` | T-GST-06 |
| G8 | Audit status not stated | unaudited / provisional statements | no auditor's report and no "Audited"/"Unaudited" marker | `audited = None` ("not stated"), never guessed (decision item 7) | No | none (downstream policy decides) | `ingest.field_not_stated` | T-FS-03 |

---

## 11. Test plan per stage

All fixtures are generated in code (reportlab / pypdf) from synthetic values. No committed real documents, and no
hard-coded evidence ids: tests read ids from generated labels or build them with `make_ev_id`.

| Stage | Unit | Golden files | Property tests | Red-team |
|---|---|---|---|---|
| 1 Upload | T-UPL-01..08: session lifecycle, chunk order, hash mismatch, chunk conflict, size during assembly, duplicate, password attempts, `doc_short` collision | n/a | any split of the same bytes reassembles to the same SHA-256 | oversized and malformed chunk streams |
| 2 Validation | **T-VAL-01..16 (DONE, passing)** | tiny generated PDFs | T-VAL-12 (arbitrary bytes never raise), T-VAL-13 (every prefix of a valid PDF) | T-VAL-11 file names; T-VAL-16 library logs |
| Child runner | T-RUN-01 timeout, 02 crash, 03 memory cap, 04 parent re-validates output | n/a | n/a | bomb fixture RT-DOC-15 |
| 3 Classification | T-CLS-01..06: each DocType, slot mismatch, low confidence, LLM timeout, LLM out-of-enum, hidden-text cue ignored | one page per type | score never exceeds 100 | hidden "Statement of Account" |
| 4 Extraction | T-EXT-01..04: words with bbox/font/colour; table strategies; rotated page; broken encoding | 3 rendered layouts (S1) | n/a | n/a |
| 5 OCR | T-OCR-01..05: image-only, mixed, rotated, low confidence, digit confusion caught by balance | rendered + degraded pages (S2) | n/a | n/a |
| 6 Normalisation | T-NRM-01..06: Indian grouping, negative balances, dates, units, zero-width, channel | n/a | amount parser: round-trip of generated paise values through every printed format; rejection of ambiguous strings; never a float | homoglyph narrations |
| 7 Balance | T-BAL-01..06 | layouts with injected digit swaps | for random valid ledgers, validation passes; any single-digit change produces a break (or is reported as undetectable) | n/a |
| 8 Scan | T-SCN per S3 rule; T-TMP-01..02 | S3's 14 adversarial + 2 clean PDFs | clean files: zero high-severity signals | `tests/redteam/documents/` RT-DOC-01..15 |
| 9 Evidence ids | T-EVB-01..04: same bytes -> same ids; ordinal rules; no T/R/F/S row on page 0; no collisions within a document | n/a | ids unique per (document, kind) for generated layouts | n/a |
| 10 Persistence | T-PER-01..03: rows then checkpoint; replay after kill at each step; double ingest is a no-op | n/a | n/a | chaos: kill -9 during write (with Nikhil's chaos harness) |
| Intake agent | T-INT-01..: stub contract test (Task 3); later issue -> finding mapping, missing docs, period gaps, inconclusive status | n/a | n/a | n/a |
| Whole module | T-VAL-14 (no `float` in `ingestion/`), T-VAL-15/16 (no content in logs) extended to every stage | | | |

Coverage target for `ingestion/` is 95 % on the pure modules (validate, normalize, scan rules, evidence builder),
reported as measured. Today `ingestion/validate/` is at 100 % branch coverage (STATUS.md).

---

## 12. Open questions and risks

| # | Question / risk | Impact | Owner | Status |
|---|---|---|---|---|
| R1 | `Finding` evidence rule rejected S-only citations | scan findings could not be recorded | Nikhil | RESOLVED: accepted (item 8), lands in 0.2.3 (F-10) |
| R2 | Store evidence key was `ev_id` alone | same file in two cases lost evidence | Nikhil | RESOLVED: migration 0003, merged |
| R3 | F/S evidence `row=0` collided | ambiguous citations | Nikhil | RESOLVED: 1-based ordinals (item 12a); docstring in 0.2.3 (F-8) |
| R4 | Error-code meanings | API error mapping, catalogue | Hansika -> Nikhil | RESOLVED by section 6b; final once this note merges; catalogue in 0.2.3 (F-12) |
| R5 | How Intake reaches ingestion | Intake agent shape | Nikhil | RESOLVED: `ctx.ingest` (Q9), lands in 0.2.3 (F-14) |
| R6 | Child-process limits not yet proven on the dev image (`RLIMIT_AS` with pdfminer/pypdfium2; `spawn` cost) | R-ING-01 unmet if the limits do not bind | Hansika | RESOLVED Mon 7 Dec 2026: the cap binds and the libraries run under it (STATUS, `child/` row; T-RUN-04..08). A child costs 0.2 to 0.3 s to start without PDF libraries and 2.3 to 2.6 s for `validate_pdf` (pypdf is imported afresh in every child; measured 3 runs each), which is why stages 2 to 9 of one document share one child |
| R7 | pdfplumber may not expose enough for hidden-text detection (covered text, clip paths) | blind spots in S3 | Hansika | RESOLVED for the library question (S1, Thu 3 Dec): pdfplumber does not expose render mode, drawing order or clip; pypdfium2 page objects do, and the scan is built on them. Detection rules and false-positive rates measured by S3 (Thu 3 Dec): 19/19 tricks caught, 0 false positives on 2,406 benign text objects; real-document rates unknown until the J2 gate clears |
| R8 | OCR can produce wrong amounts with confidence >= 70 | wrong numbers pass unless the balance check catches them | Hansika | MITIGATED (Thu 3 Dec, S2): 44 of 2,174 accepted amounts were wrong at 70, and the balance check caught 44/44. Dates need the new date check (58/59). Residual: plausible wrong dates (S2-R1) |
| R9 | `GstReturn`/`ItrReturn` have no revised flag | revised returns need the officer to choose every time | Nikhil | DEFERRED to Week 2 (decision item 7, GST amendments) |
| R9b | `EXTRACTION_FAILED` has no detail param for the reason (ambiguous date format, contradictory values, field failed its pattern) | officer sees a less specific finding | Nikhil | RESOLVED (Thu 3 Dec): required param `error_code`, an `E-ING` catalogue key; free text never stored. Four reasons lacked a code: addendum question A1 |
| R10 | `FinancialStatements.audited` was `bool` | "not stated" could not be represented | Nikhil | RESOLVED: `bool \| None` (item 7), 0.2.3 (F-6) |
| R11 | Week 2 effort (section 13) exceeds one week | some parsers slip to Week 3 | Hansika + Nikhil | OPEN: cut list in section 13 |
| R12 | Unsalted `account_no_hash` | brute-forceable for real data | Nikhil | DEFERRED with a hard gate (J2); synthetic data only until the HMAC exists |
| R13 | `PERIOD_GAP` (Intake) vs `MISSING_FILING` (Sathwik) overlap | two findings for one fact | Hansika + Sathwik | OPEN: proposed split: Intake lists gaps in the uploaded documents; Sathwik raises the cross-document finding |
| R14 | Tesseract orientation detection in the image | rotated scans not detected | Hansika | OPEN: check in S2 (Tesseract 5.3.0 is present) |
| R15 | `BureauReport.report_kind` and `KycPack.subject` have no `None` in the decided type | fail-closed needs a "not stated" value | Nikhil, Rishith | RESOLVED (Thu 3 Dec): `UNKNOWN` added to both; never treated as the applicant's (section 4b) |
| R16 | `E-ING-003` retry owner; how job-time errors map to HTTP | duplicate retries or a wrong envelope | Nikhil, Rishith | RESOLVED (Thu 3 Dec): nobody retries document failures; `E-ING-*` never reach HTTP (section 6b) |
| R17 | Four `EXTRACTION_FAILED` reasons have no `E-ING` code (ambiguous value, conflicting values, invalid field, unreadable text) | the required `error_code` param cannot be filled for B3, B11, B18, B23, D29, D34, G6, G7 | Nikhil | RESOLVED (Thu 3 Dec, A1): `E-ING-008..011` added to the table |
| R18 | `ErrorSpec.http_status` is required (400-599) but `E-ING-*` are never sent over HTTP | a number in the catalogue that means nothing for those codes | Nikhil | RESOLVED (Thu 3 Dec, A2): nominal 422, catalogue completeness only, never raised over HTTP |
| R19 | A second finding code for "document could not be extracted" overlapped `EXTRACTION_FAILED` | two codes for one fact | Nikhil | RESOLVED (Thu 3 Dec, A3): dropped; `EXTRACTION_FAILED` with `error_code` is the single code; 10 new Intake finding codes, not 11 |

---

## 13. Week 2 plan (honest estimate)

| Stage | Effort (days) | Notes |
|---|---|---|
| Child-process runner + limits + tests | 1.0 | first; everything else runs inside it |
| Upload service (sessions, chunks, finalise, password attempts) + router | 1.5 | router is `api/routers/uploads.py` |
| Classification rules + tests | 1.0 | LLM tie-break in the Intake agent: +0.5 |
| Extraction wrapper (library from S1) | 0.5 | |
| Bank parser: 1 layout profile + generic fallback | 2.5 | from S4; second and third layouts +0.5 each |
| Normalisation (amounts, dates, units, party key) | 1.0 | parser prototype from S4 |
| Balance validation | 0.5 | |
| Scanner (hidden text, active content, metadata) | 1.5 | rules from S3/S5 |
| OCR path | 1.5 | from S2; depends on R8 |
| Evidence builder + persistence + replay tests | 1.0 | depends on the 0.2.3 ports |
| GST-3B and GST-1 parsers | 1.5 | |
| ITR, financial statements, KYC, Udyam, bureau, application parsers | 3.0 | field extraction only |
| Intake agent (real) | 1.0 | after v1.0 |
| **Total** | **~18 days** | one person has ~5-6 working days in Week 2 |

This does not fit in Week 2. Proposed order (to agree with Nikhil): child runner -> upload -> validation wiring ->
bank parser (one layout) -> normalisation + balance -> scanner -> evidence/persistence -> Intake agent -> GST-3B.
Moves to Week 3: OCR path beyond the spike, GST-1, ITR, financial statements, KYC/Udyam/bureau/application parsers,
second and third bank layouts.

## Spike consequences

Each verdict adds a line here. S1-S4 have run. S5 (P2) is deferred to Week 2 and runs before the scanner implements
D24/D25; until then the metadata signals stay LOW (reason in STATUS).

- **S1, extraction library (Thu 3 Dec 2026, `spikes/S1-extraction.md`):** pdfplumber for words, fonts, colours and
  table rows (720/720 tokens, 240/240 rows on both layouts). It does not expose render mode, drawing order or clip,
  so the hidden-text scan uses pypdfium2 page objects, which expose all three. pypdf stays for validation and
  decryption only. Parsers call `page.close()` per page (1,249 MiB vs 47 MiB on 300 pages). `pdfminer` and
  `pdfplumber` join `SILENCED_LOGGERS` (pdfminer DEBUG records carried document text). The pre-scan decodes every
  stream with a bounded streaming decoder before any library parses. Caps accepted (CCR-001 Addendum B.1,
  B.2): `max_decompressed_stream_bytes` 128 MiB for every stream, `max_pdf_objects` 200,000. Open: timeout margin (31-73 s
  of 120 s for 300 dense pages), broken-encoding fixture (T-EXT-04).
- **S3, hidden text and injection (Thu 3 Dec 2026, `spikes/S3-hidden-text.md`):** seven vector rules on pypdfium2 page
  objects catch 19/19 hidden-text tricks with 0 false positives on 2,406 benign visible text objects, at 12.6 ms a
  page. Proposed `scan:` thresholds (CCR-001 Addendum C.2): height 250 cpt, char width 141 cpt, contrast x100 117,
  covered 28 %. Three tricks have no `ScanSignalKind` (C.1). Invisible text over an image (OCR layers) is signalled
  at LOW severity, not exempted: an exemption would miss invisible text over an unrelated logo. The phrase matcher is
  a weak signal (10/13 variants; leetspeak, transliteration and punctuation splitting evade it). Rule 10 is dropped
  and the soft hyphen is allowed, giving 0 false positives on 1,583 benign strings (a small sample: only 38 of them were distinct, 52 distinct of 2,123 with generator 0.7.0; see spike S3).
- **S2, OCR (Thu 3 Dec 2026, `spikes/S2-ocr.md`):** Tesseract is exact on clean 200-300 dpi scans (240/240 tokens),
  but confidence alone is not a guard. At 70, 44 of 2,174 accepted amounts were wrong (confidence up to 96); at 90,
  8 still were and every page was flagged. `ocr_min_confidence` 70 and `ocr_dpi` 300 stay, with two mandatory checks
  on OCR rows: the balance check (R-OCR-02) caught 44/44 dangerous amount errors, and a new date check (parseable,
  inside the period, in row order) caught 58/59 dangerous date errors. One plausible wrong date got through (S2-R1).
  Ruled tables need line removal before OCR (3/240 -> 240/240 at 300 dpi). Skew, low contrast and poor scans also
  need deskew and adaptive binarisation first. OCR costs 1.1-7.0 s a page, so it cannot share the 120 s parse child:
  CCR-001 Addendum D.1 proposes `ocr_page_timeout_s`, and D.2 asks what `LOW_OCR_CONFIDENCE` means for pages flagged
  by a check.
- **S4, bank tables (Fri 4 Dec 2026, `spikes/S4-bank-tables.md`):** header-anchored layout profiles gave 0
  substantive and 0 silent row errors on two layouts x six variants. Every expected break was found (8/8 tampered
  amounts, 8/8 deleted rows per layout), and the opening and closing balances, info rows, account, period and B/F /
  C/F lines were all correct. Fixed x anchors failed at a 25 pt shift (84 silent wrong rows on L1), so profiles store
  labels, not coordinates. Narrations are joined with one space; no rule is exact, so `party_key` is
  whitespace-insensitive. The generic fallback never accepted a wrong row (2,751 accepted rows). It needs
  right-edge alignment for short labels, refuses ambiguous dd/mm dates (scenarios A and C), and refuses a
  tampered unprofiled statement as `E-ING-004`. That refusal must say "could not be verified" (S4-R2). 111-122 ms a
  page. No contract question.
