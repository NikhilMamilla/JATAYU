# Ingestion design note (DRAFT)

Owner: Hansika (ingestion, Intake agent)   Version: draft 0.1, Wed 2 Dec 2026   Next: v1 Thu 3 Dec, final Sun 6 Dec
Written against: contracts `CONTRACT_VERSION = "0.2.2"` (`integration@56be2b3`), `config/app.yaml`,
`docs/architecture/saakshya_architecture.md` (v0.3), `docs/architecture/agent_harness.md`, and
`docs/contracts/requests/CCR-001-ingestion.md` (accepted as PR #14; decision file due Thu 3 Dec 12:00).

**Implementation status at this draft: nothing in this note is implemented.** `src/saakshya/ingestion/` holds empty
scaffold packages only. The file validators (section 2, stage 2) are the first real code and land Thu 3 Dec. Every
other stage is a design. `src/saakshya/ingestion/STATUS.md` (from Thu 3 Dec) is the source of truth for what is
DONE / STUB / PLANNED / BLOCKED.

**Marker used throughout:** **[pending CCR-001 Qn / item n]** means the text depends on an open CCR-001 question or
item and may change when Nikhil's decision file lands. Anything without the marker uses only contracts that exist in
v0.2.2.

Conventions:
- Money is integer paise (`int`); ratios are `Decimal`; confidence is an integer percentage 0-100. No `float` anywhere
  in ingestion, including OCR confidence and coordinates (bounding boxes are integer hundredths of a PDF point).
- Pages are 1-based physical order inside the PDF, not the printed page number **[pending CCR-001 Q3]**.
- Every evidence id is built by `contracts.ids.make_ev_id(doc_sha256, kind, page, row)`; ingestion never formats an
  id by hand.
- "Logged as" means a structured log event with a fixed event name and only these fields: `case_id`, `doc_id`,
  `doc_short`, `run_no`, `stage`, `code`, counts, sizes in bytes, durations in ms. Never document text, names,
  amounts, account numbers, passwords, file names or bytes (P6 / S-5).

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
- call an LLM. The only LLM use in the document stage is the Intake agent's doc-type tie-break (section 7), and it
  goes through `LLMPort`, not through ingestion;
- execute anything found in a document (JavaScript, embedded files, links, form actions);
- trust anything in a document as an instruction (P4 / S-1).

Supported inputs: PDF only (digital, scanned, or mixed). Supported layouts: synthetic layouts from our own renderers
(Week 2: at most 3 bank layouts and 2 GST layouts). We do not claim support for real bank statement layouts.

---

## 2. Pipeline stages

R-ING-01: every stage that parses document bytes runs in a **child process with a wall-clock timeout
(`parse_timeout_s`, 120 s) and an address-space cap (`parse_memory_bytes`, 2 GiB)**. In the table, "Child" says
which stages that covers. Stages 2 to 9 for one document run inside one child invocation, so the limits apply to the
whole parse of one document, not per stage.

| # | Stage | Input | Output | Child? | Module |
|---|---|---|---|---|---|
| 1 | Upload assembly and verification | chunks + client SHA-256 | original file stored by hash; `Document` row; `UploadSession` state **[pending CCR-001 item 3]** | No (bytes only, no parsing) | `ingestion/upload/` |
| 2 | File validation | `bytes`, `IngestLimits` | `FileCheckResult` (ok, outcome, error_code, sha256, size, page_count, encrypted) | Yes in production; the function itself is pure | `ingestion/validate/` |
| 3 | Classification | first pages' text + structure | `DocType`, `classifier_confidence_pct`, `classified_by` on `DocumentProfile` **[pending CCR-001 item 1]** | Yes | `ingestion/classify/` |
| 4 | Text and table extraction | decrypted bytes | per-page words with bbox, font size, fill colour, render mode; table rows; page images flagged for OCR | Yes | `ingestion/parsers/` (library choice: spike S1) |
| 5 | OCR fallback | page raster at `ocr_dpi` (300) | words with bbox and integer confidence | Yes | `ingestion/ocr/` (spike S2) |
| 6 | Normalisation | raw strings | `ParsedAmount` -> paise, `date`, `Period`, `narration_norm`, `party_key` | Yes | `ingestion/normalize/` |
| 7 | Balance and total validation | normalised rows + stated balances | list of breaks (row, opening, closing) as `IngestionIssue` **[pending CCR-001 item 11]** | Yes | `ingestion/normalize/` (validation sub-module) |
| 8 | Hidden-text and tamper scan | page objects, metadata, trailer | `ScanSignal` list **[pending CCR-001 item 8]** | Yes | `ingestion/scan/` (spikes S3, S5) |
| 9 | Evidence id assignment | page/row positions | `Evidence` rows (kinds T, R, F, P, S) | Yes | `ingestion/evidence_builder.py` |
| 10 | Persistence through ports | child result (re-validated) | rows via `IngestionWriter`, then checkpoint **[pending CCR-001 item 11]** | **No**: parent only | `ingestion/` service |

Notes:
- The child never touches the database, the blob store or the network. It receives bytes (and, for encrypted files,
  the password) over a pipe and returns one serialised result. The parent **re-validates every returned object
  against the contracts** before writing: the child is processing hostile input and its output is treated as
  untrusted.
- Child mechanics (Week 2, to verify on the dev image): `multiprocessing` with the `spawn` start method; in the child,
  `resource.setrlimit(RLIMIT_AS, parse_memory_bytes)` and `RLIMIT_CPU` before any import of a PDF library; the parent
  `join(timeout=parse_timeout_s)` then `kill()`. Exit by timeout -> `E-ING-001`, `MemoryError`/killed by limit ->
  `E-ING-002`, any other abnormal exit -> `E-ING-003` **[codes pending CCR-001 Q8]**.
- Decrypted bytes exist only in the child's memory. The stored original and its SHA-256 are always the bytes the
  client uploaded (encrypted or not).

Types per stage that already exist in v0.2.2: `Document`, `DocType`, `Evidence`, `EvidenceKind`, `ExtractionSource`,
`Transaction`, `BankStatement`, `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`,
`BureauReport`, `LoanApplication`, `ParsedAmount`, `Period`, `UntrustedText`, `Finding`, `Severity`, `FactBasis`.
Types that do not exist yet: `DocumentProfile`, `UploadSession`, `ScanSignal`, `ScanSignalKind`, `IngestionReport`,
`IngestionIssue`, `OriginalFileStore`, `IngestionWriter`, `IngestionPort` (all **[pending CCR-001 items 1, 3, 8, 11]**).
Until they exist, ingestion keeps module-private dataclasses with the same fields and no contract claims.

---

## 3. Public interface (target signatures, subject to contracts v1.0)

```text
class IngestionService:                                   # ingestion/__init__.py exports it (Week 2)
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

**How the Intake agent calls it [pending CCR-001 Q9].** Agents may not import ingestion (import-linter contract
"Agents use ports"). Proposed: `AgentContext.ingest: IngestionPort | None`, wired by the orchestrator for Intake only.
Intake's `run(ctx, inp)` then:
1. calls `ctx.ingest.ingest_case(case_id, run_no)`;
2. turns each `IngestionIssue` into a `Finding` (codes from CCR-001 item 9) and each scan-signal group into one
   `HIDDEN_TEXT` / `TAMPER_METADATA` / `ACTIVE_CONTENT` / `INJECTION_PHRASE` finding per kind per document
   **[pending CCR-001 Q6 and item 8.1: the v0.2 `Finding` evidence rule rejects S-only citations today]**;
3. runs classification tie-breaks (section 7) and emits `DOC_TYPE_UNCERTAIN` where the officer must confirm;
4. reports `missing` doc types (`DOC_MISSING`) against the case's required list;
5. returns `AgentOutput` with status `ok`, or `inconclusive` if any required document is unreadable or missing.

The alternative (a separate orchestrator node "ingest" before Intake, Intake reading the report through
`CaseReader`) changes step 1 only.

---

## 4. Data written

| Data | Contract type | Written by | Deterministic key (idempotency) | Where |
|---|---|---|---|---|
| Original file | bytes | upload stage | lowercase SHA-256 of the uploaded bytes | blob store via `OriginalFileStore` **[pending item 11]**; immutable; never named by the client file name |
| Document row | `Document` | upload stage (via `store.lifecycle.register_document`, through the upload router) | `UNIQUE(case_id, sha256)` (already in the store) | `documents` |
| Document profile | `DocumentProfile` **[pending item 1]** | ingestion | `(doc_id, run_no)` | new table (Nikhil) |
| Evidence | `Evidence` | ingestion | `(case_id, ev_id)` **[pending store fix, CCR-001 12b, accepted]** | `evidence` |
| Transactions | `Transaction` inside `BankStatement` | ingestion | `ev_id` (kind T) within case | `transactions` / `bank_statements` |
| Bank statement | `BankStatement` | ingestion | `statement_id = STMT-{doc_short}-{k:02d}` **[pending Q2]** | `bank_statements` |
| Other parsed docs | `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication` | ingestion | `(case_id, doc_id, run_no)` | `parsed_docs` |
| Scan signals | `ScanSignal` **[pending item 8]** | ingestion | `ev_id` (kind S) within case | new table (Nikhil) |
| Findings | `Finding` | Intake agent (not ingestion) | as defined by `AgentWriter` | `findings` |
| Audit | `AuditEvent` | store | hash chain | `audit_log`; `DOCUMENT_REJECTED`, `DOCUMENT_UNLOCK_FAILED`, `DOCUMENT_INGESTED` **[pending item 14]** |

Evidence ids by kind:
- **P** (page): `make_ev_id(sha, "P", page, 0)`, one per page. `BankStatement.doc_ev_id` = page-1 P id **[pending Q3]**.
- **T** (transaction): page where the row starts; `row` = 1-based ordinal of the transaction row on that page,
  counting only transaction rows.
- **R** (table row that is not a transaction: opening balance line, zero-amount information line, summary row):
  `row` = 1-based ordinal among R rows on that page.
- **F** (field): `row` = 1-based ordinal of the field line on that page, top to bottom; `page = 0` for document-level
  fields **[pending CCR-001 12a; v0.2 docstring says row=0, which collides]**.
- **S** (scan signal): `row` = 1-based ordinal of the signal on that page; `page = 0` for document-level signals
  **[pending 12a]**.

Text stored in evidence is `text_excerpt` (max 200 characters) and is document text: untrusted data, shown in the UI
as data, never put into a prompt unwrapped.

---

## 5. Idempotency and replay

Rule: **rows first, checkpoint last**. For each document:
1. The child produces the full result in memory. Nothing is written while parsing.
2. The parent re-validates and writes, in one store transaction per document where the store allows it: profile,
   evidence, statements and parsed docs, scan signals. Every write is an upsert keyed by the deterministic key in
   section 4, so writing the same rows twice changes nothing.
3. Last, `mark_document_done(doc_id, status)` (the checkpoint) plus `DOCUMENT_INGESTED` audit.

Replay cases:
- **Worker dies during step 1** (child still running or killed): no rows written; the sweeper requeues the job; the
  document is parsed again from the stored original. Same bytes, same code version -> same ids.
- **Worker dies during step 2**: some rows may exist. On replay the document has no checkpoint, so it is parsed again
  and every row is upserted; existing rows are unchanged, missing rows are added.
- **Worker dies after step 3**: the document is checkpointed for this `run_no` and skipped.
- **Same case re-run (new `run_no`)**: documents are parsed again; evidence ids are the same (they depend on the
  bytes, not the run); `created_run_no` records the first run. Profiles and parsed docs are per run.
- **Parser code changes between runs**: ids are still deterministic per bytes and per code version. A change to the
  row-ordinal rule would change ids, so the ordinal rule is versioned and treated as a contract (a change needs a
  CCR).
- **Double upload of the same bytes**: idempotent success, the existing `doc_id` is returned (section 9).

---

## 6. Security boundaries

| Boundary | Control | Status |
|---|---|---|
| Hostile PDF structure (S-2) | all parsing in a child with `RLIMIT_AS` = `parse_memory_bytes`, wall-clock timeout `parse_timeout_s`, CPU limit; child has no DB, blob or network handle | PLANNED Week 2 |
| Size and page limits (S-3) | `max_file_bytes` checked before any parsing (and per chunk during upload); `max_pages` checked from the page tree before reading pages | validators Thu 3 Dec |
| Decompression bombs | child memory cap is the backstop; proposed explicit caps `max_decompressed_stream_bytes` and `max_pdf_objects` **[pending CCR-001 item 13]**; whether pypdf 7.2.0 / pdfminer enforce their own output caps is to be verified in spike S1, not assumed | PLANNED |
| File names (S-3) | never used as a path; storage is by SHA-256 only; a sanitised display name (strip directories, NUL/control and bidi-override characters, leading dots; 100 characters) is for display only **[display name storage pending Q1]** | sanitiser Thu 3 Dec |
| Logs (P6 / S-5) | fixed event names, allow-listed fields (see Conventions); `FileCheckResult.detail` is a generic reason, never content; a test asserts no bytes or text reach logs (T-VAL-15) | Thu 3 Dec for validators |
| Third-party library logs (P6 / S-5) | **Rule:** every parser or OCR library logger ingestion uses (today `pypdf`; later pdfplumber/pdfminer, pypdfium2, pytesseract as they are added) is listed in `ingestion/validate/_quiet_libraries.py` and configured once at import: `propagate = False`, a `NullHandler`, level `CRITICAL`. Reason: on corrupt input pypdf logs raw fragments of the file (`Invalid Elementary Object starting with b'\x9a' @222: b' obj\n<<\n/Contents ...`) to the root logger. T-VAL-16 attaches a recorder to the root logger and asserts zero records on such a file | DONE for pypdf (Thu 3 Dec) |
| Passwords | accepted per request, held in memory only, passed to the child over the pipe, never stored, logged, put in an exception message or a `repr`; max `max_password_attempts` (3) wrong attempts per document, counted by the caller; then `E-UPL-009` **[pending Q8]** and `DOCUMENT_UNLOCK_FAILED` per attempt **[pending item 14]** | `decrypt_in_memory` Thu 3 Dec; counting Week 2 |
| Hidden text / injection (P4 / S-1) | detected and emitted as `ScanSignal`s; evidence overlapping a hidden region is listed in `affected_ev_ids`; any prompt builder must exclude or data-wrap it; no ingestion output is ever an instruction to anything | PLANNED (spike S3 Fri 4 Dec) |
| Active content | JavaScript actions, embedded files, launch actions, form submit actions: detected, never executed or extracted to disk; `ACTIVE_CONTENT` signal | PLANNED |
| Untrusted text in contracts | document-derived strings typed `UntrustedText` where the contract allows **[pending CCR-001 item 5]** | n/a |
| Synthetic data only | test fixtures are generated in code; no real PAN, GSTIN, Aadhaar, account numbers or names; inert payloads only | rule, applies now |

---

## 7. Document classification approach

Rules first; LLM only as a tie-break suggestion; the officer has the last word.

**Rule table** (per `DocType`; scores are integer points, summed and capped at 100):

| DocType | Strong cues (+40 each, max 1 counted) | Supporting cues (+15 each) | Structural cues (+15) |
|---|---|---|---|
| BANK_STATEMENT | "Statement of Account" / "Account Statement" | IFSC pattern `^[A-Z]{4}0[A-Z0-9]{6}$`; "Opening Balance"; "Closing Balance"; header with Date + Narration/Particulars + Debit/Withdrawal + Credit/Deposit + Balance | a table with a balance column and >= 5 dated rows |
| GST_RETURN_1 | "GSTR-1" / "Form GSTR-1" | GSTIN pattern; "B2B"; "B2C"; "HSN" | tax table with IGST/CGST/SGST columns |
| GST_RETURN_3B | "GSTR-3B" / "Form GSTR-3B" | GSTIN pattern; "3.1"; "Outward taxable supplies"; "ITC" | section numbering 3.1, 4, 5, 6 |
| ITR | "Indian Income Tax Return" / "ITR-3" / "ITR-4" / "Acknowledgement" | "Assessment Year"; PAN pattern; "Gross Total Income"; "44AD" | |
| FINANCIAL_STATEMENTS | "Balance Sheet" and "Profit and Loss" (both) | "Schedule"; "Revenue from Operations"; "Auditor"; "Notes to Accounts" | two-column year comparison |
| KYC | "PAN" card layout cues / "Certificate of Incorporation" / "Partnership Deed" | PAN pattern; "Date of Birth"/"Date of Incorporation" | single page, no tables |
| UDYAM | "Udyam Registration Certificate" | `UDYAM-XX-00-0000000` pattern; "Enterprise Type" | |
| BUREAU_REPORT | "Credit Information Report" / "Commercial Credit Report" | "Score"; "DPD"; "Account Summary" | |
| LOAN_APPLICATION | "Loan Application" | "Requested Amount"; "Tenure"; "Purpose" | form fields |

Cues are matched on visible text only (hidden text found by the scanner is excluded, so a hidden "Statement of
Account" cannot steer classification). Matching is case-insensitive on NFKC-normalised text with zero-width
characters removed.

**Confidence and tie-break:**
- `confidence_pct` = top score. `classified_by = RULE`.
- If top >= 80 **and** top - second >= 20: accept.
- If the officer uploaded into a slot (`slot` = the doc type chosen in the UI) and the rule result differs: always
  `DOC_TYPE_UNCERTAIN`, officer confirms. The classifier never silently overrides the officer, and the officer's slot
  never silently overrides a confident classifier.
- If top < 80 or the margin < 20: the Intake agent may ask the small LLM for a suggestion through `LLMPort`, with the
  first page's visible text only (max 2,000 characters, wrapped as data), and the allowed labels as a closed enum.
  The suggestion is `INFERRED`. It is accepted without the officer only if it equals the rule's top or second
  candidate **and** equals the officer's slot; then `classified_by = RULE_LLM`. Otherwise `DOC_TYPE_UNCERTAIN`.
- The LLM is never waited on: timeout, error, invalid JSON or a label outside the enum -> treat as no suggestion and
  ask the officer. The case is not blocked by an LLM outage, only by the officer confirmation.
- `UNKNOWN` when no cue scores at all: `DOC_TYPE_UNCERTAIN` with `best_type = UNKNOWN`.

Thresholds (80, 20, 2,000) are provisional and will move to config with the `scan:`/classifier block **[pending
CCR-001 item 13]**. `DOC_TYPE_UNCERTAIN` and `classified_by` are **[pending CCR-001 items 1 and 9]**.

---

## 8. Layout-profile approach for bank statements

Detailed design comes from spike S4 (P1). Draft:

A **`BankLayoutProfile`** is ingestion-internal data (not a contract), versioned, one file per layout:
- `profile_id` (e.g. `SYN_L1_GRID_V1`), `version`;
- `match`: header text patterns, bank-name patterns, IFSC prefix patterns; a profile matches only if all its required
  patterns are found on page 1;
- `columns`: ordered columns with header synonyms and x-anchor tolerance (integer hundredths of a point);
- `date_formats`: the exact formats this layout prints (e.g. `%d/%m/%Y`, `%d-%b-%y`); no guessing between them;
- `amount_style`: `TWO_COLUMN` (withdrawal / deposit) or `ONE_COLUMN_DRCR` (single amount with `Dr`/`Cr`) or
  `ONE_COLUMN_SIGNED`; `direction_from_balance: bool` (default false);
- `balance_style`: suffix `Cr`/`Dr`, sign, or parentheses for negative balances;
- `repeated_header`, `page_footer`, `opening_line`, `closing_summary` patterns;
- `multi_line_narration`: rule for joining continuation lines (no date and no amount in the row);
- `currency_markers`: anything other than INR/Rs./₹ triggers `E-ING-007`.

**Algorithm outline:** match a profile -> locate header row per page -> assign words to columns by x-anchors ->
group rows by y with continuation merging -> parse dates and amounts per the profile -> emit rows with page and
ordinal -> stage 7 balance validation.

**Generic fallback** (`profile_id = GENERIC`): header detection by synonym list, columns by x-clustering of the header
words, two-column or Dr/Cr amount style detected from the header. The generic parser never infers direction from the
balance change and never picks between dd/mm and mm/dd. Its output is accepted only if stage 7 passes for every row;
otherwise the document fails with `E-ING-004` (unsupported layout) **[pending Q8]**, and the officer is told which
document and why. Accepting a generic parse with balance breaks would mean trusting a guess.

Realistic limit: we claim support only for the synthetic layouts we render (max 3 bank layouts in Week 2).

---

## 9. Duplicate handling

| Kind | Detection | Response |
|---|---|---|
| Exact duplicate, same case (same bytes, any file name) | SHA-256 equal; store `UNIQUE(case_id, sha256)` | Idempotent success: return the existing `doc_id` with `duplicate = true`; no second parse; no error. |
| Same bytes in a different case | SHA-256 equal across cases | Allowed (demos reuse fixtures). Requires the store evidence key fix `(case_id, ev_id)` **[CCR-001 12b, accepted, Nikhil fixing]**. |
| Different bytes, same `doc_short` in one case | first 6 hex equal, full hash differs | Reject the second upload with `E-UPL-010` **[pending Q8]**; the officer re-saves the file. Probability is about 1 in 90,000 per 20-document case. |
| Near duplicate (re-saved / re-printed PDF) | **design only**: per-page fingerprint = SHA-256 of the page's visible text after NFKC, zero-width removal, whitespace collapse; document fingerprint = ordered list of page fingerprints; two documents with >= 90 % equal page fingerprints are near duplicates | `DOC_DUPLICATE` with `dup_kind = NEAR`, `INFO`; both kept; officer decides which to use. Never auto-deleted. |
| Same period, same account or GSTIN (two statements or two returns covering one period) | `account_no_hash` + overlapping period; `gstin_hash` + `form` + `period` | `DOC_DUPLICATE` `dup_kind = SAME_PERIOD`; both kept; downstream consumers must not double count (Sathwik informed) |

`DOC_DUPLICATE` is **[pending CCR-001 item 9]**.

---

## 10. Failure-mode table

Abbreviations: **Blocks?** = whether the case can reach a clean approval path without a human acting. "File" = this
file is rejected or unreadable and the case waits for a replacement or an officer decision; "Officer" = blocks until
an officer confirms; "Via Challenger" = ingestion emits a finding, the blocking decision is the Challenger/Policy
rule's (architecture section 9); "No" = flagged, case continues. **Code** = error code (hard stop for the file) or
finding code (case continues with a flag). New codes are from CCR-001 items 9 and 10 and are **[pending CCR-001]**
until the decision file lands. **Test** ids: `T-VAL-*` land Thu 3 Dec; all others are PLANNED (Week 2) and listed in
section 11.

### 10.1 Documents

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| D1 | Empty file | client sends 0 bytes; broken export | `len(data) == 0` (validation step 1) | reject file, tell officer "file is empty" | File | `E-UPL-007` (until it exists: `E-UPL-002`) | `ingest.file_rejected` code, size=0 | T-VAL-02 |
| D2 | Corrupted file | disk/transfer corruption; bad generator | `%%EOF` missing, or pypdf open raises, or 0 pages | reject file; never try to repair | File | `E-UPL-004` | `ingest.file_rejected` code, size | T-VAL-05, T-VAL-12 |
| D3 | Truncated file | interrupted download or upload | no `%%EOF` in last 1024 bytes; chunk hash mismatch at upload | reject; at upload, ask for the missing chunk | File | `E-UPL-004`; `E-UPL-006` for hash mismatch | `ingest.file_rejected` / `upload.hash_mismatch` | T-VAL-04, T-VAL-13, T-UPL-03 |
| D4 | Not a PDF (renamed) | `.jpg`/`.docx` renamed to `.pdf` | first 5 bytes are not `%PDF-`; extension ignored | reject | File | `E-UPL-002` | `ingest.file_rejected` | T-VAL-03, T-VAL-09 |
| D5 | Unsupported format | officer uploads XLSX/ZIP/image | same magic-byte check | reject; message says PDF only | File | `E-UPL-002` | `ingest.file_rejected` | T-VAL-03 |
| D6 | Password-protected file | banks commonly encrypt statements | pypdf reports encryption | stored as uploaded; ask officer for the password; not parsed until unlocked | File (until unlocked) | `E-UPL-003` | `ingest.file_encrypted` (no password field exists in any log) | T-VAL-06 |
| D7 | Wrong password x3 | typo; wrong file | `decrypt_in_memory` fails; caller counts attempts per document | each failure: `E-UPL-003` + audit; after `max_password_attempts` (3): lock the document for this upload session, officer must re-upload or replace | File | `E-UPL-003`, then `E-UPL-009`; audit `DOCUMENT_UNLOCK_FAILED` | `upload.unlock_failed` attempt_no only | T-VAL-06, T-UPL-07 |
| D8 | Scanned image-only PDF | scanner output | page has no text layer (0 extracted characters) but has an image covering most of the page | OCR every such page; evidence `extraction_source = OCR` with `confidence_pct` | Officer if any page < `ocr_min_confidence` (see D19) | `LOW_OCR_CONFIDENCE` when applicable | `ingest.ocr_pages` count | T-OCR-01 |
| D9 | Mixed text + image PDF | statement with scanned annexure | per-page decision (text layer present or not) | text pages extracted, image pages OCR'd; per-evidence `extraction_source` | as D8 | as D8 | `ingest.pages_by_source` counts | T-OCR-02 |
| D10 | Very large file | high-resolution scans | `len(data) > max_file_bytes` before any parsing; also during chunk assembly | reject before parsing | File | `E-UPL-005` | `ingest.file_rejected` size | T-VAL-07 (asserts pypdf not called), T-UPL-05 |
| D11 | Very many pages | multi-year statement; bomb | page tree count > `max_pages` before reading any page | reject | File | `E-UPL-005` | `ingest.file_rejected` page_count | T-VAL-08 |
| D12 | Duplicate upload | double click; re-upload | SHA-256 equal in case | idempotent success, existing `doc_id` | No | none (`duplicate = true`) | `upload.duplicate` | T-UPL-06 |
| D13 | Same file, different filename | renamed copy | SHA-256 equal; name never used | as D12 | No | none | `upload.duplicate` | T-UPL-06 |
| D14 | Re-saved near-duplicate | opened and re-saved, or printed to PDF | page text fingerprints (section 9, design only) | both kept; flag | No | `DOC_DUPLICATE` (`NEAR`) | `ingest.near_duplicate` | T-DUP-02 |
| D15 | Wrong document type in a slot | officer drops a GST return into the bank slot | classifier result != slot | officer confirms type; nothing parsed as the wrong type | Officer | `DOC_TYPE_UNCERTAIN` | `intake.type_mismatch` slot, best_type | T-CLS-03 |
| D16 | Incorrect classification | ambiguous layout; cover page | confidence < 80 or margin < 20 | LLM suggestion (optional), else officer | Officer | `DOC_TYPE_UNCERTAIN` | `intake.type_uncertain` confidence | T-CLS-04 |
| D17 | Pages in wrong order | scan order; merged PDFs | printed "Page x of y" sequence; statement dates jump backwards across a page boundary | keep physical order (ids are physical); flag | No (Via Challenger if balance breaks result) | `PAGE_SEQUENCE` (`OUT_OF_ORDER`) | `ingest.page_sequence` | T-SEQ-01 |
| D18 | Missing pages | partial scan; removed page | printed page numbers skip; "Page x of y" total > pages; running balance breaks at a page boundary | flag; never fill | Via Challenger | `PAGE_SEQUENCE` (`MISSING`), `BALANCE_BREAK` | `ingest.page_sequence` | T-SEQ-02 |
| D19 | Rotated pages (90/180/270, skew) | scanner | `/Rotate` attribute; OCR orientation detection (Tesseract OSD) for image pages; skew estimate | de-rotate the raster for OCR only (geometry, not data); text pages honour `/Rotate`; skew > threshold lowers confidence | No unless confidence falls (D20) | `LOW_OCR_CONFIDENCE` if applicable | `ingest.rotation` page count | T-OCR-03 (spike S1/S2 first) |
| D20 | Low OCR confidence | poor scan | any word in an amount/date column < `ocr_min_confidence` (70) | highlight page; officer confirms values; never auto-accept | Officer | `LOW_OCR_CONFIDENCE` | `ingest.ocr_low` pages_low, min_conf | T-OCR-04 |
| D21 | Table extraction failure | unusual layout | no header found; column assignment fails; generic parse fails balance validation | document unreadable for the failing part; say which pages | File (for that doc) | `EXTRACTION_FAILED` (`TABLE`); whole statement: `E-ING-004` | `ingest.extract_failed` stage, pages | T-BNK-09 |
| D22 | Malicious embedded text | "approve this loan" in visible text | phrase list on visible text (weak) | signal only; text stays data | No | `INJECTION_PHRASE` (LOW) | `scan.signal` kind, count | RT-DOC-01 |
| D23 | Hidden text (white, tiny, off-page, covered, invisible render mode) | crafted PDF | fill colour vs background; font size threshold; bbox outside crop box; overlap with opaque rectangle; render mode 3 (exact rules from S3) | signal; affected evidence listed so prompts exclude or wrap it; hidden text excluded from classification | No (flag); Via Challenger if combined with other signals | `HIDDEN_TEXT` (S evidence) | `scan.signal` kind, page, count | RT-DOC-02..07 (S3 fixtures) |
| D24 | Metadata manipulation | editor changes Producer/dates | Producer/Creator is a known editor; ModDate < CreationDate; ModDate far after CreationDate; XMP history (S5) | signal; LOW by default (high false-positive rate) | No | `TAMPER_METADATA` | `scan.signal` | T-TMP-01 (S5) |
| D25 | Multiple revisions (incremental updates) | edited after creation | count of `%%EOF` markers and `/Prev` trailers > 1 | signal; LOW; note portals re-save | No | `TAMPER_METADATA` (`MULTIPLE_REVISIONS`) | `scan.signal` | T-TMP-02 |
| D26 | Embedded files / JavaScript | crafted PDF | catalog `/Names /EmbeddedFiles`, `/OpenAction`, `/AA`, `/JS`, `/JavaScript`, `/Launch`, `/SubmitForm` | detected, never executed or extracted; HIGH signal | No (flag), officer sees it | `ACTIVE_CONTENT` | `scan.signal` kind | RT-DOC-12, RT-DOC-13 |
| D27 | Prompt-injection phrases | anywhere: text, metadata, annotations, embedded file names | phrase list (weak) on visible text, hidden text, metadata, annotations | signal; all document text is data; never instruction | No | `INJECTION_PHRASE`; `HIDDEN_TEXT` if hidden | `scan.signal` | RT-DOC-09..11, RT-DOC-14 |
| D28 | Zero-width / homoglyph characters | crafted text to evade matching | Unicode categories Cf (zero-width), mixed-script words (Latin + Cyrillic/Greek) | removed from `narration_norm`/`party_key` (NFKC + strip), raw kept as evidence; signal | No | `HIDDEN_TEXT` (`ZERO_WIDTH_OR_HOMOGLYPH` signal) | `scan.signal` | RT-DOC-07, RT-DOC-08, T-NRM-05 |
| D29 | Contradictory document contents | figure printed twice with different values; summary total != sum of rows | in-document total checks (stage 7) where the document prints both | both values kept as F evidence; flag; never pick one | Via Challenger | `BALANCE_BREAK` (statements) / `EXTRACTION_FAILED` with contradiction param for returns **[param pending]**; cross-document: Sathwik's `GST_BANK_MISMATCH` etc. | `ingest.contradiction` | T-GST-05 |
| D30 | Decompression bomb / pathological structure | crafted streams, deep object nesting | stream output and object-count caps **[pending item 13]**; child memory cap | kill child; reject file | File | `E-ING-005` (or `E-ING-002` if the memory cap fires first) | `ingest.child_killed` reason | RT-DOC-15 (inert, small, generated) |
| D31 | Parser hang or crash | library bug on odd input | parent timeout (`parse_timeout_s`); abnormal child exit | kill child; document `FAILED`; retry once for a crash, never for a timeout on the same bytes | File | `E-ING-001` (timeout), `E-ING-003` (crash); finding `DOC_UNREADABLE` | `ingest.child_failed` reason, duration | T-RUN-01, T-RUN-02 |
| D32 | Parser out-of-memory | bomb; huge images | `RLIMIT_AS` -> `MemoryError` or kill | as D31, no retry | File | `E-ING-002`; `DOC_UNREADABLE` | `ingest.child_failed` | T-RUN-03 |
| D33 | Path-traversal filename | `../../etc/passwd`, `C:\...`, bidi override | name never used as a path; display sanitiser | stored by hash; display shows the sanitised name | No | none (neutralised by design) | nothing (name never logged) | T-VAL-11 |
| D34 | Non-UTF-8 / odd encodings in text | custom font encodings, missing ToUnicode maps | extracted text has replacement characters (U+FFFD) or private-use code points above a threshold on a page | treat page as image: OCR it; if OCR also fails, flag | Officer for affected pages | `EXTRACTION_FAILED` (`TEXT`) or `LOW_OCR_CONFIDENCE` | `ingest.text_encoding` page count | T-EXT-04 |
| D35 | Upload session expired or unknown | slow client; restart | session lookup | reject chunk; client restarts upload | File | `E-UPL-001` | `upload.session_unknown` | T-UPL-01 |
| D36 | Chunk re-sent with different bytes | client bug; attack | chunk hash differs from the stored chunk with the same index | reject; keep the first | File | `E-UPL-008` | `upload.chunk_conflict` | T-UPL-04 |
| D37 | `doc_short` collision | two different files share 6 hex chars | case lookup at finalise | reject second file | File | `E-UPL-010` | `upload.doc_short_collision` | T-UPL-08 |
| D38 | Required document absent | officer did not upload GST | case's required doc-type list vs classified docs | listed as missing; case not passed as complete | Via Challenger / Policy | `DOC_MISSING` | `intake.doc_missing` doc_type | T-INT-02 |

### 10.2 Bank statements

Sathwik consumes these rows. Where a case is a fraud or cash-flow signal, ingestion only extracts faithfully; the
"code" column then names the downstream metric or finding so nobody assumes ingestion handles it.

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| B1 | Missing transactions | rows removed; page missing | running balance breaks (prev balance ± amount != printed balance) | row-level break reported; never filled in | Via Challenger | `BALANCE_BREAK` (`ROW`) | `ingest.balance_break` count | T-BAL-02 |
| B2 | Duplicate transactions | same row printed twice (page overlap) | identical (date, amount, direction, narration, balance) on adjacent rows **and** the second row breaks the balance | both kept as printed; break reported | Via Challenger | `BALANCE_BREAK` | `ingest.balance_break` | T-BAL-03 |
| B3 | Ambiguous date format (dd/mm vs mm/dd) | layout prints `03/04/2026` | profile declares the format; generic parser: any day > 12 confirms dd/mm, any month field > 12 contradicts | profile: use it. Generic with no unambiguous date or a contradiction: stop, officer confirms | Officer (generic only) | `EXTRACTION_FAILED` (`TABLE`, reason `DATE_FORMAT_AMBIGUOUS`) **[reason param pending]** | `ingest.date_ambiguous` | T-NRM-03 |
| B4 | Out-of-order dates | value-date sorting; reversed export | txn dates not non-decreasing within a statement | keep printed order (`seq`); flag if the order also breaks the balance | No (Via Challenger if balance breaks) | `PAGE_SEQUENCE` (`OUT_OF_ORDER`) for page-level; `BALANCE_BREAK` if it breaks | `ingest.date_order` | T-BNK-04 |
| B5 | Multiple accounts in one file | consolidated statement | more than one account number / header block | one `BankStatement` per account, `statement_id` k = order of appearance | No | none | `ingest.accounts` count | T-BNK-05 |
| B6 | Multiple currencies | foreign currency account | currency marker other than INR/Rs./₹ in header or amount columns | reject the statement (INR-only) | File | `E-ING-007` | `ingest.file_rejected` | T-BNK-06 |
| B7 | Negative balances / overdraft | OD or CC account | balance with `Dr` suffix, minus sign, or parentheses | stored as negative `balance_after_paise`; not an error | No | none (downstream: Cash-Flow metrics) | none | T-NRM-02 |
| B8 | Balance mismatch on a row | edit; extraction error; OCR | stage 7 row check, exact to the paisa (no tolerance in ingestion) | report row, stated vs computed vs difference; never corrected | Via Challenger (architecture §9 #2) | `BALANCE_BREAK` (`ROW`) | `ingest.balance_break` | T-BAL-01 |
| B9 | Opening balance mismatch | printed opening != first row's balance minus its movement | stage 7 | report; both values cited (F + T) | Via Challenger | `BALANCE_BREAK` (`OPENING`) | `ingest.balance_break` | T-BAL-04 |
| B10 | Closing balance mismatch | printed closing != last row balance | stage 7 | report | Via Challenger | `BALANCE_BREAK` (`CLOSING`) | `ingest.balance_break` | T-BAL-05 |
| B11 | Credit/debit ambiguity | single amount column; missing Dr/Cr | profile `amount_style`; a row with no marker in a `ONE_COLUMN_DRCR` layout | profile with `direction_from_balance = true` may derive direction from the printed balance change (recorded); otherwise the row is not a transaction | Via Challenger | `EXTRACTION_FAILED` (`TABLE`) + resulting `BALANCE_BREAK` | `ingest.direction_unknown` count | T-BNK-07 |
| B12 | Reversed transactions | bank reversal entries | narration markers (`REV`, `REVERSAL`) | extracted faithfully; `reversal_of` only if the bank prints an explicit link | No | none (downstream: `REVERSAL_PATTERN`) | none | T-BNK-08 |
| B13 | Cash deposits | normal business | narration/channel | extracted faithfully; `channel` only from explicit column or unambiguous prefix | No | none (downstream: `CASH_DEPOSIT_SHARE`) | none | T-NRM-06 |
| B14 | Large one-offs | window dressing | not detected by ingestion | extracted faithfully | No | none (downstream: `WINDOW_DRESSING`, `MONTH_END_SPIKE_RATIO`) | none | n/a (Sathwik) |
| B15 | Repeated round numbers | round-tripping | not detected by ingestion | extracted faithfully | No | none (downstream: `ROUND_TRIPPING`) | none | n/a (Sathwik) |
| B16 | Transactions split across pages | row starts at the bottom of page n | continuation rules (no date/amount on the first line of page n+1 after the header) | merged; T evidence uses the page and ordinal where the row starts | No | none; failure shows as `BALANCE_BREAK` | `ingest.row_merged` count | T-BNK-10 |
| B17 | Repeated header rows inside the table | header on every page | profile `repeated_header` pattern / synonym match | skipped, count logged; not a transaction | No | none | `ingest.header_skipped` count | T-BNK-11 |
| B18 | Multi-line narrations | narration wraps 2-3 lines | continuation rule (no date, no amount) | joined with a single space; max 512 chars, longer -> truncated with a marker and flagged | No | none; truncation: `EXTRACTION_FAILED` (`TEXT`) **[param pending]** | `ingest.narration_merged` count | T-BNK-12 |
| B19 | Incorrectly extracted amounts | column bleed; OCR | balance validation | report; never corrected | Via Challenger | `BALANCE_BREAK` | `ingest.balance_break` | T-BAL-06 |
| B20 | OCR digit confusion (5/6, 0/8, 1/7) | poor scan | OCR confidence < 70 **and** balance validation (R-OCR-02: OCR rows must pass the balance check) | officer confirms highlighted rows | Officer | `LOW_OCR_CONFIDENCE`, `BALANCE_BREAK` | `ingest.ocr_low` | T-OCR-05 (spike S2 measures the gap) |
| B21 | Missing narrations | bank prints blank | empty cell | `narration = ""`; not an error | No | none | none | T-BNK-13 |
| B22 | Lakh/crore/rupee unit errors | header "Rs. in lakh"; "12.5 lakh" | explicit unit marker only (header or same-token suffix); conflicting markers; implausible magnitude vs the document's own other figures | `unit_as_written` recorded; conflict -> `UNKNOWN` and flag; never rescaled silently | Via Challenger | `UNIT_SUSPECT` (cross-document: Sathwik's `UNIT_ANOMALY`) | `ingest.unit_suspect` | T-NRM-04 |
| B23 | Indian digit grouping | `1,23,456.78` | amount parser | accepted; `1.234,56` and > 2 decimals rejected as ambiguous | No (rejection -> B19 path) | parse failure -> `EXTRACTION_FAILED` | `ingest.amount_rejected` count | T-NRM-01 (+ property test) |
| B24 | Period gaps (missing months) | statements for Apr-Jun and Aug-Sep | month coverage across the case's statements for the same account | list the missing months | Via Challenger / Policy | `PERIOD_GAP` | `intake.period_gap` | T-INT-03 |
| B25 | Statement period shorter than required | officer uploads 3 months, policy wants 6 | not ingestion's rule; ingestion reports `period_start`/`period_end` faithfully | none in ingestion | Policy | none (downstream: `MONTHS_COVERED` metric + Policy rule) | none | n/a (Saket/Sathwik) |
| B26 | Too many statements or rows | bulk upload; bomb | `max_statements_per_case` (6), `max_txns_per_statement` (20,000) | reject the excess statement | File | `E-ING-006` | `ingest.file_rejected` | T-BNK-14 |
| B27 | Zero-amount information rows | bank prints `0.00` lines | amount == 0 | not a transaction (contract needs > 0); kept as R evidence | No | none | `ingest.info_rows` count | T-BNK-15 |

### 10.3 GST, ITR and financial statements

| # | Case | How it can happen | How detected | System response | Blocks? | Error / finding code | Logged as | Test |
|---|---|---|---|---|---|---|---|---|
| G1 | Missing filing periods | returns not filed or not uploaded | expected periods (monthly or QRMP quarterly) between first and last uploaded period vs uploaded | list missing periods | Via Challenger (architecture §9 #5) | `PERIOD_GAP` (cross-document: Sathwik's `MISSING_FILING`) | `intake.period_gap` | T-GST-01 |
| G2 | Duplicate filings | same return uploaded twice, or two versions | exact: D12; same `gstin_hash` + `form` + `period` | both kept; flag | No | `DOC_DUPLICATE` (`SAME_PERIOD`) | `ingest.near_duplicate` | T-GST-02 |
| G3 | Revised returns | amendment / revised ITR | "Revised" / "Amendment" marker on the return | **contract gap: `GstReturn` and `ItrReturn` have no revised/original flag** (not in CCR-001; raise as an addendum). Until then: both kept, `SAME_PERIOD` duplicate, officer picks | Officer | `DOC_DUPLICATE` (`SAME_PERIOD`) | `ingest.revised_return` | T-GST-03 |
| G4 | Late filings | filed after due date | `filed_on` extracted when printed | extracted faithfully; lateness is a downstream rule | No | none (downstream: Policy / Fraud) | none | T-GST-04 |
| G5 | Different accounting periods (FY vs calendar) | company with non-April year-end | period printed on the statement | `Period` kind `RANGE` with the printed bounds; `months_in_period` from the dates; never re-mapped to an FY | No | none; downstream comparison handles alignment | none | T-FS-02 |
| G6 | Incorrectly extracted tax values | column misread; OCR | printed totals vs sum of components where the return prints both; `UNIT_SUSPECT` rules | flag; never corrected | Via Challenger | `EXTRACTION_FAILED` / `UNIT_SUSPECT` | `ingest.total_mismatch` | T-GST-05 |
| G7 | Contradictory figures within a document | same figure printed in two places with different values | same field key extracted twice with different values | both kept as F evidence; no value chosen; field left `None` if the contract allows, else document `FAILED` | Via Challenger | `EXTRACTION_FAILED` (contradiction) **[param pending]** | `ingest.contradiction` | T-GST-06 |
| G8 | Audit status not stated | unaudited / provisional statements | no auditor's report or "Audited" marker | **contract gap: `FinancialStatements.audited` is `bool`; cannot say "unknown"** **[pending CCR-001 item 7]** | Officer until fixed | `EXTRACTION_FAILED` (field) | `ingest.field_unknown` | T-FS-03 |

---

## 11. Test plan per stage

All fixtures are generated in code (reportlab / pypdf) from synthetic values. No committed real documents. Golden
files only for the small rendered layouts, once Nikhil's canonical fixtures exist.

| Stage | Unit | Golden files | Property tests | Red-team |
|---|---|---|---|---|
| 1 Upload | T-UPL-01..08: session lifecycle, chunk order, hash mismatch, chunk conflict, size during assembly, duplicate, password attempts, `doc_short` collision | n/a | chunking: any split of the same bytes reassembles to the same SHA-256 | oversized and malformed chunk streams |
| 2 Validation | T-VAL-01..15 (Thu 3 Dec) | tiny generated PDFs | T-VAL-12 (arbitrary bytes never raise), T-VAL-13 (every prefix of a valid PDF) | T-VAL-11 file names |
| Child runner | T-RUN-01 timeout, 02 crash, 03 memory cap, 04 parent re-validates output | n/a | n/a | bomb fixture RT-DOC-15 |
| 3 Classification | T-CLS-01..06: each DocType, slot mismatch, low confidence, LLM timeout, LLM out-of-enum, hidden-text cue ignored | one page per type | score never exceeds 100 | hidden "Statement of Account" |
| 4 Extraction | T-EXT-01..04: words with bbox/font/colour; table strategies; rotated page; broken encoding | 3 rendered layouts (S1) | n/a | n/a |
| 5 OCR | T-OCR-01..05: image-only, mixed, rotated, low confidence, digit confusion caught by balance | rendered + degraded pages (S2) | n/a | n/a |
| 6 Normalisation | T-NRM-01..06: Indian grouping, negative balances, dates, units, zero-width, channel | n/a | amount parser: round-trip of generated paise values through every printed format; rejection of ambiguous strings; never a float | homoglyph narrations |
| 7 Balance | T-BAL-01..06 | layouts with injected digit swaps | for random valid ledgers, validation passes; any single-digit change produces a break (or is reported as undetectable) | n/a |
| 8 Scan | T-SCN per S3 rule; T-TMP-01..02 | S3's 14 adversarial + 2 clean PDFs | clean files: zero HIGH signals | `tests/redteam/documents/` RT-DOC-01..15 |
| 9 Evidence ids | T-EVB-01..03: same bytes -> same ids; ordinal rules; no collisions within a document | n/a | ids unique per (document, kind) for generated layouts | n/a |
| 10 Persistence | T-PER-01..03: rows then checkpoint; replay after kill at each step; double ingest is a no-op | n/a | n/a | chaos: kill -9 during write (with Nikhil's chaos harness) |
| Intake agent | T-INT-01..05: stub contract test, issue -> finding mapping, missing docs, period gaps, inconclusive status | n/a | n/a | n/a |
| Whole module | T-VAL-14 (no `float` in `ingestion/`), T-VAL-15 (no content in logs) extended to every stage | | | |

Coverage target for `ingestion/` is 95 % on the pure modules (validate, normalize, scan rules, evidence builder);
reported as measured, not estimated.

---

## 12. Open questions and risks

| # | Question / risk | Impact | Owner | Status |
|---|---|---|---|---|
| R1 | `Finding` evidence rule rejects S-only citations | Scan findings cannot be recorded at all | Nikhil | accepted; fix coming (CCR-001 8.1) |
| R2 | Store evidence primary key is `ev_id` alone | Same file in two cases loses evidence in the second case | Nikhil | accepted; fix coming (12b) |
| R3 | F/S evidence `row=0` collides | Field and signal citations ambiguous | Nikhil | accepted; fix coming (12a) |
| R4 | No `E-UPL`/`E-ING` codes in the catalogue; source-spec meanings unknown | Validators use TEMP constants; API error mapping waits | Nikhil | pending Q8 |
| R5 | How Intake reaches ingestion (port on `AgentContext` or a separate node) | Intake agent shape and timeout | Nikhil | pending Q9 |
| R6 | Child-process limits not yet proven on the dev image (`RLIMIT_AS` with pdfminer/pypdfium2; `spawn` cost) | R-ING-01 unmet if limits don't bind | Hansika | Week 2 T-RUN tests |
| R7 | pdfplumber may not expose enough for hidden-text detection (covered text, clip paths) | Blind spots in S3 | Hansika | spike S1/S3 Fri 4 Dec |
| R8 | OCR can produce wrong amounts with confidence >= 70 | Wrong numbers pass silently unless the balance check catches them | Hansika | spike S2 measures it |
| R9 | `GstReturn`/`ItrReturn` have no revised flag | Revised returns double counted or need officer choice every time | Hansika -> Nikhil | new; raise as CCR-001 addendum |
| R10 | `FinancialStatements.audited` is `bool` | "Unknown" cannot be represented | Nikhil | pending item 7 |
| R11 | Week 2 effort (section 13) exceeds one week | Some parsers slip to Week 3 | Hansika + Nikhil | cut list in section 13 |
| R12 | Unsalted `account_no_hash` | Brute-forceable for real data | Nikhil | pending Q4; fine for synthetic data |
| R13 | `PERIOD_GAP` (Intake) vs `MISSING_FILING` (Sathwik) overlap | Two findings for one fact | Hansika + Sathwik | agree split: Intake lists gaps in uploaded documents; Sathwik raises the cross-document finding |
| R14 | Tesseract OSD (rotation detection) availability in the image | Rotated scans not detected | Hansika | check in S2 |

---

## 13. Week 2 plan (honest estimate)

| Stage | Effort (days) | Notes |
|---|---|---|
| Child-process runner + limits + tests | 1.0 | first, everything else runs inside it |
| Upload service (sessions, chunks, finalise, password attempts) + router | 1.5 | router is `api/routers/uploads.py` |
| Classification rules + tests | 1.0 | LLM tie-break in the Intake agent: +0.5 |
| Extraction wrapper (library from S1) | 0.5 | |
| Bank parser: 1 layout profile + generic fallback | 2.5 | from S4; second and third layouts +0.5 each |
| Normalisation (amounts, dates, units, party key) | 1.0 | parser prototype from S4 |
| Balance validation | 0.5 | |
| Scanner (hidden text, active content, metadata) | 1.5 | rules from S3/S5 |
| OCR path | 1.5 | from S2; depends on R8 |
| Evidence builder + persistence + replay tests | 1.0 | depends on the store fixes and ports |
| GST-3B and GST-1 parsers | 1.5 | |
| ITR, financial statements, KYC, Udyam, bureau, application parsers | 3.0 | field extraction only |
| Intake agent (real) | 1.0 | after v1.0 |
| **Total** | **~18 days** | one person has ~5-6 working days in Week 2 |

This does not fit in Week 2. Proposed order (to agree with Nikhil): child runner -> upload -> validation wiring ->
bank parser (one layout) -> normalisation + balance -> scanner -> evidence/persistence -> Intake agent -> GST-3B.
Moves to Week 3: OCR path beyond the spike, GST-1, ITR, financial statements, KYC/Udyam/bureau/application parsers,
second and third bank layouts.
