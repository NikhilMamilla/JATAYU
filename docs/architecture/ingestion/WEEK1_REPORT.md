# Week 1 report: Hansika (ingestion, Intake agent)

Status: FINAL Fri 4 Dec 2026 16:30 IST, after the freeze sync on contracts 1.0.0 (section 13). Draft first written Fri 4 Dec 2026 15:25 IST.

Period: Week 1 (Tue 1 to Fri 4 Dec 2026). Contracts on `integration`: 1.0.0 (frozen, tag `contracts-v1.0`, PR #66; the first draft of this report was written against 0.2.6). Every number below comes from a command run
in the pinned dev container on Fri 4 Dec 2026 at `integration` `e7e231a`, unless another date is given. Anything not yet
built is marked PLANNED. All data is synthetic: every fixture and spike document is generated at run time, and no real
document was used.

## 1. Completed

Merged into `integration` by Nikhil (from `git log origin/integration --merges`):

| PR | Merge commit (date) | Branch | What |
|---|---|---|---|
| #14 | `a08e2a2` (2 Dec) | `feat/hansika-ingestion` | CCR-001 gap list against contracts v0.2 |
| #19 | `0a638c0` (3 Dec) | `feat/hansika-ingestion` | Design note draft; file validators, hashing, filename sanitiser; property and truncation tests; pypdf loggers silenced |
| #58 | `e2ff7d2` (4 Dec) | `feat/hansika-ingestion` | Week 1 close: spikes S1 to S4, error codes read from `ERROR_CATALOGUE`, skeleton docstrings, CCR-001 Addenda A to D, design note v1 |
| #61 | `d387c03` (4 Dec) | `feat/hansika-ocr-timeout-limit` | `IngestLimits.ocr_page_timeout_s` and the Addendum D decisions |
| #65 | `e7e231a` (4 Dec) | `feat/hansika-intake-stub` | Honest Intake agent stub |

Documents: design note v1 `docs/architecture/ingestion/ingestion.md`; `STATUS.md`; four spike verdicts in
`docs/architecture/ingestion/spikes/`; CCR-001 with Addenda A to D (`docs/contracts/requests/CCR-001-ingestion.md`);
READMEs for `spikes/hansika/`, `synthetic/renderers/` and `tests/redteam/documents/`.

## 2. Implemented

Code that runs and is tested:

| Module | What it does |
|---|---|
| `ingestion/validate/limits.py` | `IngestLimits`, a frozen dataclass of upload and parse caps, including `max_decompressed_stream_bytes` 134,217,728, `max_pdf_objects` 200,000 and `ocr_page_timeout_s` 30. It rejects zero, negative and non-int values. A test checks every default against `config/app.yaml`. |
| `ingestion/validate/file_checks.py` | `check_pdf_bytes`: empty, not a PDF, truncated, missing EOF, encrypted, too large, too many pages, corrupt page tree. It returns a fixed outcome and code, and never raises. |
| `ingestion/validate/password.py` | `decrypt_in_memory`: right password, wrong password (`E-UPL-003`), garbage input (`E-UPL-004`). The password never appears in results, reprs or logs. |
| `ingestion/validate/hashing.py` | `sha256_hex`, `verify_chunk`, `doc_short` (derived through `contracts.ids`) |
| `ingestion/validate/filename.py` | `sanitize_display_name`, the only producer of `display_name` |
| `ingestion/validate/_quiet_libraries.py` | Silences the parser libraries' loggers, so document fragments never reach the logs |
| Error codes | The validators read every `E-UPL-*` code from `contracts.ERROR_CATALOGUE`; `_temp_codes.py` is deleted |
| `agents/intake/agent.py` | Honest STUB (`IS_STUB = True`). It returns `inconclusive` with `missing` = `AGENT_STUB`, reads nothing from `ctx` and writes nothing. The orchestrator registry resolves Intake to it. |

Placeholders only, no behaviour:
- **Skeleton packages** `upload`, `classify`, `parsers/{bank,gst,itr,financials,kyc,bureau}`, `ocr`, `scan` and `normalize`. Each holds only a docstring that states its purpose, owner, layer, allowed imports and status. Contents PLANNED (Week 2).
- **`ingestion/evidence_builder.py`**: five functions that raise `NotImplementedError` and never return an id. PLANNED (Week 2).
- **Not enforced yet**: no code enforces the limits. The child-process wrapper that enforces them, including `ocr_page_timeout_s`, is PLANNED (Week 2).

## 3. Tests

| | Count |
|---|---|
| Written | 159 ingestion test cases (`tests/ingestion`) and 5 Intake stub tests (`tests/intake`, T-INT-90..94) |
| Executed | 164 |
| Passed | 164 (`make test-module M=ingestion`: "159 passed"; `make test-module M=intake`: "5 passed") |
| Failed | 0 |
| Skipped | 0 |
| In `make check` | All 164 are marked `unit`, so they run in `make check` (`pytest -m unit tests/ingestion tests/intake`: "164 passed") |
| Coverage | **100 % line and branch** on `saakshya.ingestion` and `saakshya.agents.intake`: 205 statements, 36 branches, 0 missed (`pytest --cov=saakshya.ingestion --cov=saakshya.agents.intake --cov-branch tests/ingestion tests/intake`, Fri 4 Dec 2026) |
| Whole repository | `make check`: 2162 passed, 4 xfailed (Fri 4 Dec 2026, `integration` `ce7d74b`, contracts 1.0.0; since the freeze the contract snapshot tests run in `make check`, so nothing is deselected) |

The tests include:
- fixed cases and boundary cases (exactly at the size limit and the page limit);
- Hypothesis properties: arbitrary, PDF-shaped and corrupted bytes never raise in the file check or in decryption, and the size limit is exact;
- every prefix of valid PDFs is checked (T-VAL-13);
- static guards: no `float` anywhere in `ingestion/` (T-VAL-14), no document content in logs (T-VAL-15);
- a guard that pypdf really logs on the fixture and that the silencing catches it (T-VAL-16);
- the Intake stub run against a real in-memory store (T-INT-90..94).

## 4. Spike results

| Spike | Status | One-line result | File |
|---|---|---|---|
| S1 extraction library | DONE (3 Dec) | pdfplumber for words and tables (720/720 tokens, 240/240 rows); pypdfium2 for rasters and the hidden-text scan; pypdf for validation only | [`S1-extraction.md`](spikes/S1-extraction.md) |
| S2 OCR | DONE (3 Dec) | Clean 200-300 dpi scans are exact (240/240 tokens). At confidence 70, 44 of 2,174 accepted amounts were wrong; the balance check caught 44/44 and a new date check 58/59. OCR takes 1.1-7.0 s a page. | [`S2-ocr.md`](spikes/S2-ocr.md) |
| S3 hidden text and injection | DONE (3 Dec; config section 4 Dec) | 19/19 tricks caught, 0 false positives on 2,406 benign text objects, 12.6 ms a page. The proposed `scan:` values and severities were accepted. | [`S3-hidden-text.md`](spikes/S3-hidden-text.md) |
| S4 bank tables | DONE (4 Dec) | Header-anchored layout profiles: 0 substantive and 0 silent row errors on 2 layouts x 6 variants, every expected balance break found. Fixed x anchors rejected (84 silent wrong rows at a 25 pt shift). | [`S4-bank-tables.md`](spikes/S4-bank-tables.md) |
| S5 tamper metadata | DEFERRED to Week 2 (decided 4 Dec) | S5 is P2 and first in the agreed cut order. It adds no config key, and its three signal kinds are already in contracts and graded LOW by design. Week 1 time went to S3's config, S2 and S4. It runs before the Week 2 scanner implements the metadata rules. | `STATUS.md` |

## 5. Contract changes requested and decisions

The CCR is `docs/contracts/requests/CCR-001-ingestion.md`. Nikhil's decisions are in `docs/contracts/decisions/CCR-001-decisions.md`.

- **CCR-001 main body**: accepted with edits on Thu 3 Dec 2026. It landed in contracts 0.2.3:
  - `DocumentProfile`, `UploadSession` and `ScanSignal`;
  - the ingestion ports and `AgentContext.ingest`;
  - the Intake finding codes and audit actions;
  - `ERROR_CATALOGUE` with the 21 `E-UPL`/`E-ING` codes.
- **Addendum A** (3 Dec): A1 added `E-ING-008..011`; A2 gave `E-ING` codes a nominal `http_status` 422 that is never sent over HTTP; A3 dropped the duplicate "unreadable" code. All decided.
- **Addendum B** (spike S1, decided 3 Dec): B.1 `max_decompressed_stream_bytes` 134,217,728 for every decoded stream; B.2 `max_pdf_objects` 200,000.
- **Addendum C** (spike S3, decided Fri 4 Dec 2026):
  - C.1: no contract change; the hiding tricks map to the existing `ScanSignalKind` values, and `detector_id` carries the exact rule.
  - C.2: `ingestion.scan` values 250, 141, 117, 28, 0. Nikhil added them to config in PR #56.
  - C.3: the severity table accepted on the contract `Severity` scale. No scan signal is HIGH or CRITICAL.
  - C.4: rule definitions stay code constants: render modes 3 and 7, the injection phrase list, and U+00AD.
- **Addendum D** (spike S2, decided Fri 4 Dec 2026):
  - D.1: `ocr_page_timeout_s: 30` per page, each page in its own child process. A page that times out is flagged `LOW_OCR_CONFIDENCE`, and the document is not rejected. Config in PR #59, `IngestLimits` in PR #61.
  - D.2: no contract change. Pages flagged by a check count in `pages_low`, so `min_confidence_pct` can be 70 or more.
  - D.3: `ocr_dpi` 300 and `ocr_min_confidence` 70 unchanged.
- No open CCR item remains.

## 6. Edge cases addressed

These are only the cases a test covers today:
- **File checks**:
  - empty bytes; a text file named `.pdf`; a header not at offset 0; malformed magic bytes;
  - a file truncated to 60 %; EOF marker removed or outside the last 1,024 bytes; EOF present over garbage;
  - zero pages; an unreadable page tree;
  - files at the exact size and page limits pass, and one over is rejected before parsing;
  - details are fixed generic strings, never document text.
- **Passwords**:
  - right, wrong and near-miss passwords;
  - an AES-256 password normalised with SASLprep (a full-width digit unlocks the file, as PDF 2.0 says);
  - a non-Latin attempt, garbage input and a decrypt that raises all return a code, not an exception;
  - the password and decrypted bytes never appear in reprs or logs.
- **Robustness**: arbitrary bytes, PDF-shaped bytes and corrupted valid PDFs never raise (Hypothesis); every prefix of valid PDFs is checked (T-VAL-13).
- **Filenames**: truncation to 100 characters keeping the extension; lone surrogates removed; no separators or control characters ever survive.
- **Hashing**: known vectors, lowercase output, and Arabic-Indic digits rejected as hex.
- **Logging**: pypdf logs raw fragments on corrupt input, and a test proves none reach any logger.
- **Spikes** (measured, not yet in production code): OCR wrong amounts with high confidence (S2); 19 hiding tricks (S3); shifted columns, continuation lines, tampered and deleted rows (S4).

## 7. Remaining work and Week 2 estimate

Everything below is PLANNED. The estimate is a proposal from design note section 13, not a result.

| Work | Status | Estimate (days) |
|---|---|---|
| Child-process runner and limits (including `ocr_page_timeout_s`) | PLANNED | 1.0 |
| Upload service (sessions, chunks, finalise, password attempts) and router | PLANNED | 1.5 |
| Classifier | PLANNED | 1.0 (+0.5 LLM tie-break) |
| Extraction wrapper | PLANNED | 0.5 |
| Bank parser (one layout profile and the generic fallback) | PLANNED | 2.5 |
| Normalisation, then balance validation | PLANNED | 1.0, then 0.5 |
| Scanner (hidden text, active content, metadata; S5 first) | PLANNED | 1.5 |
| OCR path | PLANNED | 1.5 |
| Evidence builder, persistence and replay tests | PLANNED | 1.0 |
| GST-3B and GST-1 parsers | PLANNED | 1.5 |
| ITR, financial statements, KYC, Udyam, bureau, application parsers | PLANNED | 3.0 |
| Real Intake agent | PLANNED | 1.0 |
| Spike S5 (tamper metadata) | PLANNED (deferred) | not estimated |

The total is about 18 days, and one person has about 5 to 6 working days in Week 2, so it does not fit. The proposed order is:
1. child runner;
2. upload;
3. validation wiring;
4. bank parser (one layout);
5. normalisation and balance;
6. scanner;
7. evidence and persistence;
8. Intake agent;
9. GST-3B.

The rest moves to Week 3. This order is still to be agreed with Nikhil.

## 8. Risks and blockers

| Risk | Impact | Mitigation | Source |
|---|---|---|---|
| Scan thresholds were measured on a synthetic corpus | Real documents may give false positives or misses | Revisit the five `ingestion.scan` values when real files are allowed (Nikhil's C.2 caveat) | decisions C.2 |
| OCR runs on the CPU at 1.1-7.0 s a page | A long scanned statement takes minutes | Per-page child with `ocr_page_timeout_s` 30; a timed-out page is flagged, not rejected | S2, D.1 |
| OCR can be wrong at confidence 70 or more (up to 96) | Wrong numbers could pass | Balance check (44/44) and date check (58/59) are mandatory for OCR rows. Plausible wrong dates remain (S2-R1). | S2, R8 |
| `min_confidence_pct` can be 70 or more while `pages_low` is above zero | A screen that compares it with the threshold would mislead | No screen may compare it with a threshold (D.2, note to Rishith) | D.2 |
| The real Intake needs `ctx.ingest` (F-14) and the 0.2.3 finding codes | Intake stays a STUB until the Week 2 ingestion ports have an implementation | Both are in contracts since 0.2.3; the implementation behind `ctx.ingest` is Week 2 | STATUS |
| Child-process limits are not yet proven on the dev image (`RLIMIT_AS`, `spawn` cost) | R-ING-01 unmet if the limits do not bind | Week 2 T-RUN tests | design note R6 |
| Week 2 effort (about 18 days) exceeds one week | Some parsers slip to Week 3 | Cut order in section 7 | design note R11 |
| S4 measured two synthetic layouts only | Other banks' layouts are untested | Generic fallback accepted 0 wrong rows; each new layout is a profile with tests | S4 |
| S5 not run | False-positive rate of the metadata signals is unmeasured | They stay LOW until S5 runs | STATUS |
| Unsalted `account_no_hash` | Brute-forceable for real data | Synthetic data only until the HMAC exists (J2 gate, Nikhil) | design note R12 |

## 9. Integration status

Compatible with contracts **1.0.0** (tag `contracts-v1.0` at `36a09a3`; checked Fri 4 Dec 2026 16:30 IST on
`integration` `ce7d74b`). The freeze changed only `CONTRACT_VERSION` (0.2.6 to 1.0.0) and made the contract snapshot
tests part of `make check`; no contract shape changed, and no ingestion or Intake code needed a change. On that commit:
- `make check` is green: "All checks passed!", "444 files already formatted", mypy "Success: no issues found in 167 source files", "Contracts: 5 kept, 0 broken.", and 2162 passed, 4 xfailed.
- `make test-module M=ingestion`: 159 passed. `make test-module M=intake`: 5 passed.
- `pytest -q` (full): 2162 passed, 4 xfailed.

## 10. Git status

- **Merged PRs:** #14, #19, #58, #61 and #65 (section 1).
- **My non-merge commits on `integration`:** 26 (`git log origin/integration --author=hxlatte --no-merges`).
- **Last commits:**
  - `bcccca5` (#61) `feat(ingestion): add ocr_page_timeout_s to IngestLimits and record Addendum D decisions`
  - `82a6f0c` (#65) `feat(intake): honest Intake agent stub`
- **Branches:** `feat/hansika-ingestion`, `feat/hansika-ocr-timeout-limit` and `feat/hansika-intake-stub` are all merged and retired. They are not deleted.
- **This report:** branch `docs/hansika-week1-report` from `integration` `e7e231a`. It changes only this file and one row of `STATUS.md`.

## 11. `make doctor` output (Fri 4 Dec 2026, this session)

```
== Saakshya toolchain doctor ==
in dev container : True
python           : 3.12.16 (x86_64)
uv               : uv 0.11.32 (x86_64-unknown-linux-gnu)
tesseract        : tesseract 5.3.0
git branch       : docs/hansika-week1-report
uv.lock sha256   : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e
  bcrypt 5.0.0 ok; fastapi 0.165.0 ok; httpx 0.29.0 ok; hypothesis 6.170.26 ok; import-linter 2.17 ok;
  langgraph 1.2.24 ok; langgraph-checkpoint-sqlite 3.1.3 ok; mypy 2.4.1 ok; networkx 3.7 ok;
  ollama 0.6.3 ok; pandas 3.1.1 ok; pdfplumber 0.11.11 ok; pillow 13.0.0 ok; pydantic 2.14.4 ok;
  pyjwt 2.15.1 ok; pypdf 7.2.0 ok; pypdfium2 5.15.2 ok; pytesseract 0.3.13 ok; pytest 9.2.0 ok;
  pytest-cov 7.1.0 ok; python-multipart 0.0.34 ok; pyyaml 6.0.4 ok; reportlab 5.1.2 ok;
  ruff 0.17.6 ok; structlog 26.1.0 ok; types-PyYAML 6.0.12.20261122 ok; uvicorn 0.55.0 ok
ALL PINNED PACKAGES MATCH
```

## 12. What I need from others

- **Nikhil:**
  - the contracts v1.0 freeze: DONE (tag `contracts-v1.0`, Fri 4 Dec 2026), synced in section 13;
  - agreement on the Week 2 order in section 7.
- **Rishith:** nothing is owed to me.
- **Owed by me (for Sathwik, from his Week 1 report section 12, PLANNED for the Week 2 parsers):**
  - which optional transaction fields the parsers fill;
  - whether a parser fills `narration_norm`;
  - the `party_key` normalisation.

## 13. Freeze sync result

DONE, Fri 4 Dec 2026 16:30 IST. Branch `docs/hansika-week1-freeze-sync`, cut from `integration` `ce7d74b`, which
contains the `contracts-v1.0` tag (`36a09a3`, `CONTRACT_VERSION = "1.0.0"`) and this report (#67).

| Check | Result |
|---|---|
| `make check` | All checks passed; mypy no issues in 167 source files; import-linter 5 kept, 0 broken; 2162 passed, 4 xfailed |
| `make test-module M=ingestion` | 159 passed |
| `make test-module M=intake` | 5 passed |
| `pytest -q` (full) | 2162 passed, 4 xfailed |

Nothing failed and no code changed: ingestion and the Intake stub are compatible with contracts 1.0.0 as they are. No
CCR-005 addendum is needed.
