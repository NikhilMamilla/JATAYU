# Migration 0006 design note (W3 Row 2, R-HK-01, R-HK-10, R-HK-11)

Owner: Hansika. Written Tue 15 Dec 2026 against `integration` at `45de7c4`; approved by Nikhil on Tue 15 Dec with the answers
in section 5. The number is 0006: 0005 is taken (Saket's `llm_cache` and `llm_calls`, #218). Everything below was read from `0001_init.sql`, `0003_scope_evidence_keys_by_case.sql`,
`store/repos/*`, `store/lifecycle.py`, `contracts/ports.py` and `ingestion/upload/ports.py`. Status of every item: PLANNED.

## 1. What the three ports write today and where it would land

One document of a successful bank statement ingest, in this order (the order matters: `evidence.doc_id` has a foreign key to
`documents`, so the document is registered first; the checkpoint is last, so a killed worker re-parses and changes nothing):

| Port call | Rows written | Table | Exists today? |
|---|---|---|---|
| (before ingest) `register_document` | 1 document + 1 `DOCUMENT_REGISTERED` audit event | `documents`, `audit_log` | yes |
| `write_evidence(items)` | one row per `Evidence`: a `P` row per page, a `T` row per transaction | `evidence` (PK case_id, ev_id; `INSERT OR IGNORE`) | yes |
| `write_bank_statement(stmt)` | 1 row, the whole statement as `payload_json` | `bank_statements` (PK case_id, statement_id; `INSERT OR IGNORE`) | yes |
| `write_profile(profile)` | 1 row per (doc_id, run_no) | `document_profiles` | **no, new** |
| `write_scan_signals(signals)` | per signal: 1 `scan_signals` row **and** 1 `evidence` row of kind `S` | `scan_signals`, `evidence` | `scan_signals` **new** |
| `write_parsed(doc)` | 1 row | `parsed_docs` | yes, but see 2.4 |
| `mark_document_done(doc_id, status)` | 1 row per (doc_id, run_no), written last | `document_checkpoints` | **no, new** |

Why a kind-`S` evidence row too: an Intake finding for a scan signal cites the signal's `S` id, and the agent writer refuses a
finding whose `ev_ids` are not in `evidence`. The excerpt is a fixed phrase built from the signal kind and severity, never the
signal's `detail` (untrusted text).

## 2. New and changed tables, column by column

### 2.1 `document_profiles` (new)
`DocumentProfile` fields: doc_id, case_id, run_no, parse_status, error_code, encrypted, pdf_producer, pdf_creator,
pdf_creation_date, pdf_mod_date, revision_count, pages_text, pages_ocr, classifier_confidence_pct, classified_by,
display_name (all checked against `contracts/documents.py`).

```sql
CREATE TABLE document_profiles (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    parse_status TEXT NOT NULL,      -- PARSED | PARTIAL | FAILED | NEEDS_PASSWORD | REJECTED (filter column)
    error_code TEXT,                 -- catalogue code or NULL (filter column)
    payload_json TEXT NOT NULL,      -- the full validated DocumentProfile (the untrusted strings stay in here)
    created_at TEXT NOT NULL,
    PRIMARY KEY (doc_id, run_no)
);
CREATE INDEX idx_document_profiles_case_run ON document_profiles(case_id, run_no);
```
Key matches the port's docstring: `(doc_id, run_no)`.

### 2.2 `scan_signals` (new)
`ScanSignal` fields: ev_id, doc_id, signal_kind, page, bbox_cpt, severity, detector_id, detail, affected_ev_ids.
```sql
CREATE TABLE scan_signals (
    ev_id TEXT NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL,
    signal_kind TEXT NOT NULL,
    severity TEXT NOT NULL,
    payload_json TEXT NOT NULL,      -- the full validated ScanSignal (detail is untrusted)
    created_at TEXT NOT NULL,
    PRIMARY KEY (case_id, ev_id)
);
CREATE INDEX idx_scan_signals_case_run ON scan_signals(case_id, run_no);
```
`ScanSignal` has no `run_no`; the writer is bound to `(case, run)` and supplies it. Key `(case_id, ev_id)` as the port says.

### 2.3 `document_checkpoints` (new)
```sql
CREATE TABLE document_checkpoints (
    doc_id TEXT NOT NULL REFERENCES documents(doc_id),
    run_no INTEGER NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    status TEXT NOT NULL,            -- the profile's parse_status
    done_at TEXT NOT NULL,
    PRIMARY KEY (doc_id, run_no)
);
```
This is also the read the service needs to skip finished documents (R-HK-06 b). It needs no contract change: the service gets
an optional read callable of its own (not a contract port).

### 2.4 `parsed_docs` (changed, additive): a gap I found; decided in section 5, item 1
`parsed_docs.parsed_id` is a random uuid and `insert_*` always inserts, so writing the same parsed document twice adds a row.
The port says "idempotent upsert, key `(case_id, doc_ev_id or doc_id, run_no)`", but `GstReturn`, `ItrReturn`,
`FinancialStatements` and `KycPack` carry **no `case_id`, no `doc_id` and no `doc_ev_id`** (only `UdyamRecord`, `BureauReport`
and `LoanApplication` carry `case_id` and `doc_id`). So the key in the port's docstring cannot be built from the model.
- **Proposed (no contract change):** add `payload_sha256 TEXT` plus a partial unique index
  `(case_id, run_no, doc_type, payload_sha256) WHERE payload_sha256 IS NOT NULL`. Same parse gives the same payload, so a replay
  is a no-op. A re-parse after a parser fix with different values adds a second row rather than replacing the first.
- **Cleaner, needs a CCR (Nikhil):** a `doc_id` on those four models, then the key is `(case_id, run_no, doc_id)` and a changed
  re-parse replaces the row.
- No parser writes these yet (W3-SW-01 and W3-RS-07 build them), so this is STUB until then; the bank statement path does not
  depend on it. I recommend the proposed option now and the CCR when the parsers land.

### 2.5 `bank_statements` and `evidence`: no schema change; first write wins (section 5, item 2)
Both are `INSERT OR IGNORE`: the first write wins. A re-run after a parser fix would silently keep the old row. For replay
(same bytes, same parser) that is exactly right. I propose the adapter keeps it that way and does **not** replace; a changed
re-parse of the same document within a run is then visible as "no change", which the end-to-end test pins. Decided: confirmed.

### 2.6 Upload side (clears R-HK-10 and R-HK-11): two more tables
```sql
CREATE TABLE upload_sessions (
    session_id TEXT PRIMARY KEY,
    case_id TEXT NOT NULL REFERENCES cases(case_id),
    actor_user_id TEXT NOT NULL,
    state TEXT NOT NULL,             -- OPEN | ASSEMBLED | VERIFIED | REJECTED | EXPIRED
    expires_at TEXT NOT NULL,
    doc_id TEXT,                     -- set once registered
    wrong_passwords INTEGER NOT NULL DEFAULT 0,
    payload_json TEXT NOT NULL,      -- the validated UploadSession plus the chunk hashes
    created_at TEXT NOT NULL
);
CREATE TABLE upload_chunks (
    session_id TEXT NOT NULL REFERENCES upload_sessions(session_id),
    chunk_index INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    data BLOB NOT NULL,
    PRIMARY KEY (session_id, chunk_index)
);
```
Chunks as BLOBs keep a chunk and its hash in one transaction and are deleted when the file is assembled. Cost: up to the file
limit sits in the database file until then (the file limit is `max_file_bytes`). The alternative, chunk files next to the
original store, needs a cleanup job; I recommend BLOBs for the proof of concept.

## 3. Where the adapters live (a layering finding)
`ingestion-ports-only` forbids `ingestion` importing `store`, and the layer contract puts `store` below `ingestion`, so `store`
cannot import ingestion types either.
- **In `store/` (only contract types):** `IngestionWriter` (a class over the repos, bound to `(case_id, run_no)`) and
  `OriginalFileStore` (files, no table). Both are contract ports.
- **Not in `store/`:** the upload service's own ports (`SessionStore` uses the `StoredSession` dataclass, which lives in
  `ingestion/upload/ports.py`). `store/` provides plain repository functions over the contract `UploadSession` and primitives;
  a thin wiring module above both layers (proposal: `orchestrator/ingestion_wiring.py`, Nikhil's directory, which the worker also
  needs to build the `IngestionService` for `ctx.ingest`) adapts them. `DocumentDirectory` wraps `register_document`;
  `AuditSink` wraps `audit_chain.append_event`.
- `api/app.py` then reads `upload_service` from that module (Rishith's file: a request).

## 4. Order of writes and replay
documents (registered at upload) -> evidence -> bank statement -> profile -> scan signals and their `S` evidence -> checkpoint
last. Each port call is one transaction (`db.transaction`), all-or-nothing, as the port docstring says. A worker killed between
the rows and the checkpoint leaves rows without a checkpoint; the next run re-parses and every write is a no-op (same ids, same
values). No audit event is written by ingestion rows, so a replay writes zero audit events (only `register_document` audits, and
it is idempotent on `(case_id, sha256)`).

## 5. Decisions (Nikhil, Tue 15 Dec 2026) and what each pins

1. **`parsed_docs`: the content-hash key now, a CCR for `doc_id` later.** Pinned by tests: the same payload twice in one
   run is one row; the same payload in another run is a second row (a run has its own rows); two different returns of one
   type in one run (two GST returns) are both read.
   **The reader returns every row of the case, run and document type, in insertion order** (Nikhil's ruling, Tue 15 Dec,
   replacing my earlier "latest per type", which would have hidden all but one of several GST returns, financial statements or
   KYC packs). *Known limit, pinned by a test:* a changed re-parse of the same document leaves two rows and both are read.
   That is the first-write-wins rule (item 2) applied to this table: a corrected parse needs a new case, not a replaced row.
   Until the CCR puts a `doc_id` on `GstReturn`, `ItrReturn`, `FinancialStatements` and `KycPack`, the store cannot tell a
   re-parse from a sibling document.
2. **First write wins: `INSERT OR IGNORE`, no replace, no `RECORD_REPLACED`.** Pinned by a test: writing a different
   statement under an existing `(case_id, statement_id)` leaves the first in place. *Limit:* a parser fix does not update an
   existing case's evidence or statements; a corrected parse needs a new run only for the tables keyed by run (profiles,
   scan signals, checkpoints, parsed rows), and a new case for evidence and statements.
   *Changed on 31 December 2026:* evidence that differs from the saved row with the same id (any field except
   `created_run_no`) is no longer ignored. `insert_evidence` raises `ConflictingWriteError` and the call writes nothing.
   *Limit:* after a parser change, a new run of an older case can end in `AGENT_FAILED`; the way out is a new case.
   *Changed on 26 December 2026 (migration 0011, decision 108):* the key of a statement is `(case_id, run_no, statement_id)`.
   Before, a second run could not store a statement that the first run had read, and it asked for papers.
3. **Upload chunks are BLOBs in SQLite.** Pinned by tests (with the upload adapter in the wiring PR): chunks are deleted when
   the file is assembled; nothing is logged; the expiry sweep removes the chunks of an expired session.
4. **Placement.** `store/ingestion_writer.py` (this PR, with migration 0006) and `orchestrator/ingestion_wiring.py` (the
   wiring PR). `import-linter` stays green. The `api/app.py` change is a request to Rishith when 3f starts; 3f may slip to
   Mon 21 Dec.
5. **Seeded scenarios A, B and C stay as test fixtures and DEV ONLY demo data, and skip real ingestion.** Real end-to-end
   tests render PDFs with the existing renderers and run them through upload and `ctx.ingest` on a fresh case. A seeded and an
   uploaded statement for the same account are never in one case. `StatementContextTable` is marked STUB in code and docs.
   (This closes R-HK-12.)

The earlier questions in this note are answered by the list above; their text is kept in the git history.
