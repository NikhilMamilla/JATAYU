# How to add a document parser and a renderer (R-HK-03)

Owner: Hansika. Written Mon 7 Dec 2026, brought up to date Wed 9 Dec 2026 against `integration` at e007086 (the evidence builder, the ingestion service and the real Intake agent are merged in #131; the child runner is #85; the scanner is #152).
Readers: Sathwik (GST-3B and financial statements, W3-SW-01) and Rishith (KYC, Udyam, bureau and loan application, W3-RS-07).
The one worked example is the bank statement parser. Everything named here exists and is tested; what does not exist
yet is marked PLANNED. All data is synthetic. The claim is always "synthetic layouts we render ourselves", never a real
bank's, GSTN's or bureau's format.

## 1. The picture in one minute

A PDF goes through six small pieces. Each piece is one file and one test file.

```
renderer          synthetic/renderers/<type>.py       contract model  -> PDF bytes (test tool, with ground truth)
extract           parsers/bank/extract.py (shared)    PDF bytes       -> words with positions (child only)
normalise         normalize/amounts.py, dates.py      printed text    -> integer paise, a date, or a refusal
parse             parsers/<type>/parse.py             words           -> a parsed result (rows, fields, issues)
report + task     child/results.py, child/tasks.py    parsed result   -> strict JSON report (runs in the child)
convert           ingestion/<type>_evidence.py        report          -> contract model + Evidence (parent)
service           ingestion/service.py                documents       -> ports (rows first, checkpoint last)
```

Two processes. The **child** (`python -m saakshya.ingestion.child.worker`) is limited in time (120 s) and memory (2 GiB),
gets a minimal environment, and is the only place a PDF library is imported. The **parent** never imports one (a test
checks this in a fresh interpreter) and re-validates everything the child returns, because the child parses hostile input.

## 1a. The one parser interface (names, inputs, outputs, errors), as the code is today

Every document type follows the same shape. These are the real names for the bank statement; a new type replaces `bank`
with its own name and keeps the shape.

| Piece | Signature | Returns | Errors |
|---|---|---|---|
| `parsers/bank/extract.py` | `extract_pages(data: bytes, *, max_pages: int) -> tuple[PageWords, ...]` | words with integer positions | only `ExtractionError` (no message) |
| `parsers/bank/parse.py` | `parse_bank_statement(data: bytes, profile: BankLayoutProfile \| None = None, *, max_pages: int = 300) -> BankParseResult` | `BankParseResult(statement: ParsedBankStatement \| None, failure: ParseFailure \| None)`: exactly one is set | never raises (only `MemoryError` passes, the child reports `E-ING-002`); a failure is a catalogue `code` plus a fixed `detail` |
| `child/tasks.py` | `ingest_bank(data: bytes, params: Mapping[str, Any]) -> bytes` (JSON of `BankIngestReport(check, parse)`) | `check` is the file and structure check (`FileCheckReport`); `parse` is `BankParseReport` and is `None` if the file did not pass | the parent turns a timeout, crash or bad answer into `E-ING-001`, `-002` or `-003` |
| `ingestion/bank_evidence.py` | `to_bank_statement(report: StatementReport, identity: StatementIdentity) -> BankConversion` | `BankConversion(statement, evidence, row_ev_ids, page_ev_ids, error_code, detail)` | never raises: a refusal is `E-ING-010` and a fixed string |
| `ingestion/service.py` | `IngestionService(readers=, originals=, writers=, contexts=, limits=, runner=).ingest_case(case_id, run_no) -> IngestionReport` | one `DocumentProfile` per document, issues for Intake, `signals=()` today | a failed document is a profile with a status and a code, never a raise; a failure of the store is raised and nothing is checkpointed |

What the child sends back is only what `child/results.py` allows (`StatementReport`, `RowReport`, `BreakReport`, `IssueReport`:
integers, enums, dates, catalogue codes). What the parent writes through the ports is, in this order: evidence rows,
the contract model (`write_bank_statement`), the document profile, and only then `mark_document_done` (the checkpoint).
Error codes you may use are the ones in `ERROR_CATALOGUE`: `E-ING-004` unsupported layout, `E-ING-006` too many rows,
`E-ING-007` other currency, `E-ING-008` ambiguous value, `E-ING-009` conflicting values, `E-ING-010` value fails its contract
rule, `E-UPL-003` needs a password. A new code needs a contract change (Nikhil).

## 2. What you add for a new type, step by step

1. **Renderer first** (`synthetic/renderers/<type>.py`). Build a PDF from the canonical contract model that
   `synthetic/scenarios` already produces (for example a `GstReturn`). Rules: deterministic (reportlab
   `invariant=1`, built-in fonts, no clock, no random); no `float` in `synthetic/` (whole-point sizes, integer paise); money text through your own formatter, **not** the parser's (a shared formatter hides a shared bug).
   Return a `Rendered`-style object with the PDF **and the ground truth** (what was printed, which row was changed).
   Give it variants: CLEAN, one TAMPERED value, one DELETED value, and where it makes sense HIDDEN_TEXT. Model:
   `synthetic/renderers/bank_statement.py` (`render_bank_statement`, `Variant`, `Rendered`).
2. **Read the words** with `parsers/bank/extract.py::extract_pages(data, max_pages=...)`. You get `PageWords` with
   `Word(text, x0, x1, top)` in **hundredths of a point** (integers: `ingestion/` allows no `float`). It closes each page,
   silences the parser library loggers, and raises only `ExtractionError` (no message). Do not call pdfplumber yourself.
3. **Normalise** with the shared functions, never your own regex for money or dates:
   `normalize.amounts.parse_amount` (integer paise; refuses `1.234,56`, wrong grouping, two sign markers, full-width
   digits, unit words; other currencies are `E-ING-007`) and `normalize.dates.parse_date` with a **declared** format.
   `normalize.balance.check_balances` is the model for an in-document consistency check (see section 4).
4. **Parse** (`parsers/<type>/parse.py`). One pure function, `parse_<type>(data, ...) -> <Type>ParseResult`, that returns a
   result **or** a failure (`code` from `ERROR_CATALOGUE` plus a fixed string) and **never raises** (only `MemoryError` may
   pass through; the child reports it as `E-ING-002`). Anchor on header **labels** read from the page, never on stored x
   coordinates (spike S4: fixed anchors gave 84 silent wrong rows at a 25 pt shift, header anchors gave none). Model:
   `parsers/bank/parse.py` (`_scan` reads lines into records, `_build` builds rows, so a document-wide decision such as the
   date format can be made before any date is parsed).
5. **Report and task.** Add a strict pydantic report in `child/results.py` (copy `StatementReport` and `BankParseReport`:
   `frozen`, `extra="forbid"`, `strict`, every code checked against `ERROR_CATALOGUE`, no free text) and one function in
   `child/tasks.py`: `ingest_<type>(data, params) -> bytes` that runs `validate_pdf` first and your parse only if the file
   passed (copy `ingest_bank`). The parent validates the JSON in JSON mode.
6. **Convert** (`ingestion/<type>_evidence.py`). A pure function from the validated report plus a caller-supplied identity to
   the **contract model** and its `Evidence` rows. It never raises: a refusal is `E-ING-010` and a fixed string. Build every
   id with `ingestion/evidence_builder.py` (see section 3). Model: `ingestion/bank_evidence.py::to_bank_statement`.
7. **Service branch.** `IngestionService._ingest_document` handles `DocType.BANK_STATEMENT`; every other type is written as
   `FAILED` with `E-ING-004` and an issue (honest: no parser yet). Add your type next to it, with the same order of writes.

## 3. Evidence ids (the rule that bit first)

`ev:{doc_short}:{kind}:p###:r###`, built **only** with `ingestion/evidence_builder.py` (which calls `contracts.ids.make_ev_id`).
Kinds: `P` page (row 0), `T` transaction, `R` non-transaction table row, `F` field, `S` scan signal. Pages are 1-based; **page 0
is for whole-document evidence only**; ordinals are **1-based** (the generator's fixtures start at 0: request R-HK-05; build to
the contract). A `T` or `R` ordinal restarts on every page. Put a field's printed value in `field_ev_ids` with the model's
own field names as keys (the contract validator rejects any other key). Every finding you cause must cite ids that exist in
the store, or the writer refuses it.

## 4. Rules every parser follows

- **Read, never repair.** A field is filled only from what the page prints; otherwise it is `None` or the document fails.
  A number that does not add up is reported (a finding), never corrected (design note 4b, B1).
- **Refuse what is ambiguous.** Two readings means a refusal with `E-ING-008`; a printed value that fails its contract rule is
  `E-ING-010`; the same figure twice with different values, or a printed total that differs from the sum of its parts, is
  `E-ING-009`. A refused value drops that value (or row) and records an issue (code, kind, page, line: **never content**).
- **Totals are your balance check.** For GST-3B, financial statements and bureau reports use the same idea as the bank's running
  balance: where the document prints a total and its parts, check them, report a mismatch, keep both numbers as printed.
- **`UNKNOWN` is a value.** Where a field is an enum with `UNKNOWN` (`KycPack.subject`, `BureauReport.report_kind`,
  `GstReturn.filing_status`, `ItrReturn.presumptive_scheme`) set it when the document does not clearly say. Never default.
  `KycPack.subject` comes from the officer's upload slot, never from document text.
- **Identity numbers.** PAN and GSTIN: pattern check only, and never a real number anywhere. `gstin_hash` and `account_no_hash` are
  produced by the caller; do not hash a number inside a parser until the HMAC scheme exists (decision 38, the J2 gate).
- **Document text is data.** Never route, branch or build a finding sentence from document text. Findings carry fixed
  summaries and codes. A name from a document is `UntrustedText`.
- **No logging of content.** No document text, name, amount, file name or password in a log line or an exception message. Any
  new parser library logger goes into `SILENCED_LOGGERS` (`validate/_quiet_libraries.py`).
- **No `float` in `src/saakshya/ingestion/` or `synthetic/`** (two guards fail the build). Geometry is integer centipoints,
  money is integer paise.
- **Be honest in the type's status:** `STATUS.md` row, `PLANNED` for what is not built, "synthetic, same-author" on every number.

## 5. The tests every parser needs (copy the names, they are the review checklist)

| What | Bank example | Proof |
|---|---|---|
| Every row of every clean rendered fixture equals the fixture, in every field | `test_bank_parse.py` T-BNK-01 | A, B and C scenario documents |
| Each tamper and each deletion is detected, one by one | T-BNK-04, T-BNK-05 | loop over every row, not a sample |
| A shifted layout still parses with zero wrong values | `test_bank_profiles.py` T-BNK-50 | `column_shift` in the renderer |
| Ambiguous and hostile values refused with the right code, row dropped, next check breaks | T-BNK-10, T-NRM-02 | |
| Garbage, empty, truncated, a corrupt byte never raises | T-BNK-19, 20, 47 | Hypothesis plus fixed cases |
| Parsing logs nothing, even for corrupt files | T-BNK-17 | `caplog` |
| Result carries no document text except what the contract field holds | T-BNK-18 | |
| The converted contract model equals the canonical fixture | `test_bank_evidence.py` T-EVB-10 | |
| Evidence ids follow the contract and are unique | T-EVB-11 | |
| Works through a **real child process** and a failure comes back as a result | `child/test_parse_bank_task.py` T-RUN-60..65 | |
| The parent imports no PDF library | `child/test_parent_imports.py` T-RUN-20..24 | |
| Service: replay adds no row; killed before the checkpoint recovers; one failed document does not stop the rest | `test_service.py` T-SVC-02..04 | |
| 100 % line and branch on what you add | `pytest --cov=saakshya.ingestion --cov-branch` | |

Helpers to reuse: `tests/ingestion/conftest.py::make_pdf` (a plain reportlab PDF), `hostile_pdfs.py` (bombs, many objects, odd
filters), `fakes.py` (in-memory `IngestionWriter`, `OriginalFileStore`, a runner that runs a task in-process for fast tests),
`child/hostile_tasks.py` (a task that hangs, crashes, eats memory).

## 6. Things that are mine, and a decision Nikhil has to make

- **Shared files you will need to touch:** `child/tasks.py`, `child/results.py`, `service.py`, `evidence_builder.py`. The child
  only imports a task from the module `saakshya.ingestion.child.tasks` (an exact-name allow-list, so a new module such as
  `tasks_gst.py` is refused by design). Proposed split: **you** deliver the renderer, `parse.py`, the report model, the
  conversion and all tests; **I** add the three small wires (task, report import, service branch), 0.25 day, on request.
- **CODEOWNERS (needs Nikhil, request R-HK-08):** `src/saakshya/ingestion/**` is mine. The board gives you the parsers; the new
  folders (`parsers/gst/`, `parsers/financials/`, `parsers/kyc/`, `parsers/udyam/`, `parsers/bureau/`, `parsers/application/`,
  `synthetic/renderers/<type>.py`, `tests/ingestion/parsers/<type>/`) have to be added to your ownership, or your PRs will be
  rejected as touching a path you do not own.
- **Order of work that I recommend:** renderer (with ground truth) -> parse on the clean variant -> tamper/delete -> refusals ->
  never-raises -> report and task -> conversion -> service branch. Do not start with the parser: without the renderer you have no
  ground truth, and without ground truth every number is a guess.

## 7. What exists today, and what does not

What the service does for each document type TODAY (read from `ingestion/service.py::_ingest_document`):

| Document type | What happens | Profile status and code |
|---|---|---|
| `BANK_STATEMENT` | original read by hash, `ingest_bank` in a limited child, conversion, rows written, checkpoint last | `PARSED`, or `PARTIAL` if a value was refused; `FAILED` with the parser's code; `REJECTED` with the file-check code; `NEEDS_PASSWORD` with `E-UPL-003` for an encrypted file; `FAILED` `E-ING-010` if the slot did not say who holds the account |
| every other type (`GST_RETURN_1`, `GST_RETURN_3B`, `ITR`, `FINANCIAL_STATEMENTS`, `KYC`, `UDYAM`, `BUREAU_REPORT`, `LOAN_APPLICATION`, `UNKNOWN`) | not parsed yet: nothing is read | `FAILED` with `E-ING-004` and an `EXTRACTION_FAILED` issue; never an invented result |

Exists and merged: the bank statement path end to end (renderer, extraction, normalisation, balance check, one named profile
and the generic fallback, child runner (#85), conversion, service, the real Intake agent: all in #131), measured on 3 layouts (spike S4
corpus, 2,847 rows, 0 wrong rows) and the scenario documents A, B, C; the hidden-text and tamper scanner (#152), now run through the
service so its signals are stored and reach Intake; the upload service on the real store; the store-backed `IngestionWriter` and
the file `OriginalFileStore`; and the opt-in `ctx.ingest` wiring for the worker. Does **not** exist (PLANNED): any other type's
parser in the service (the KYC, Udyam, bureau and application parsers are libraries, the child tasks and service branches are
not added yet); profile fields from the scan (`revision_count` and the PDF metadata are not filled yet); OCR (W4-HK-01); the
classifier (W3-HK-03); and a live source of holder, role and account type for a bank statement (R-HK-13, decided: the officer's
upload slot, migration 0007). Until the last one lands the live worker fails a bank statement closed, so end-to-end tests supply
holders from `StatementContextTable` (fixtures only, never live).

Known limits, as they are: every document and every number is synthetic and rendered by the same author as the parser, so a
result says "works on our synthetic layouts", never "works on a real bank's"; there is no verdict on text over an image
background (contrast is not measured there); the scanner's signals reach Intake only for bank statement documents today.

## 8. Run it

```
docker compose -f docker/docker-compose.yml run --rm dev make check
docker compose -f docker/docker-compose.yml run --rm dev make test-module M=ingestion
docker compose -f docker/docker-compose.yml run --rm dev pytest -q tests/ingestion --cov=saakshya.ingestion --cov-branch
```

Ask me (Hansika) before you change anything in section 6's shared files other than adding your own function.
