# Decisions on CCR-001 (ingestion/intake, Hansika)

Decided: Thu 3 Dec 2026, Nikhil (architecture lead).
Status: **ACCEPTED**. Where this record differs from CCR-001, this record wins — same convention as
`CCR-003-004-decisions.md`.
Lands in: contracts **v0.2.3** (a follow-up commit, listed in section F; this record itself changes no
code under `src/saakshya/contracts/` and does not bump `CONTRACT_VERSION`). v1.0 freeze: Sun 6 Dec 12:00.
Rule used for every decision: keep the stronger option (more rigorous, more traceable, more
demonstrable), unless it costs more than it returns this month — same rule as the CCR-003/004 record.

Legend for "Lands in": **C** = contracts type or validator, **K** = kernel or agent code, **CFG** =
`config/app.yaml`, **DOC** = documentation. No decision here touches `src/saakshya/contracts/` or
`src/saakshya/store/` directly; "C"/"store" below name where the *eventual* edit goes once Nikhil
commits it separately.

**Read in full for this record:** `docs/contracts/requests/CCR-001-ingestion.md` (all 15 items, Q1-Q10);
`docs/contracts/decisions/CCR-003-004-decisions.md` (format and binding earlier decisions);
`docs/contracts/CHANGELOG.md` (v0.1 through v0.2.2); `src/saakshya/contracts/{findings,evidence,ids,
parsed,documents,ports,errors,codes}.py`; `src/saakshya/store/migrations/0001_init.sql` through
`0003_scope_evidence_keys_by_case.sql`; `src/saakshya/store/evidence.py`, `src/saakshya/store/
lifecycle.py`; `docs/architecture/saakshya_architecture.md` sections 5, 7, 8, 9; `docs/architecture/
agent_harness.md`; `docs/ai-context/PROJECT_BRAIN.md` "Security and privacy"; `docs/contracts/
requests/CCR-004-api-scoring.md` section 12 (addendum A); `docs/contracts/requests/CCR-003-finance-
recon.md` section 15.1. **Not found in the repository** (reported, not invented): `docs/architecture/
ingestion/` does not exist — Hansika's "design note draft and STATUS.md" named in the task brief are
not in the tree at any path. Every claim about contracts or store code below cites the file and line
as read on branch `integration` at the top of this task (commit `8f446ea`).

---

## A. Item-by-item decisions

| # | Item | Decision | Reason | Lands in | Affects |
|---|------|----------|---------|----------|---------|
| 1 | `Document` / `DocumentProfile`, display name | **ACCEPTED WITH EDITS.** New additive type `DocumentProfile` (one row per `doc_id, run_no`) exactly as proposed; `Document` (`src/saakshya/contracts/documents.py:16-32`) is untouched. `display_name` — **ACCEPTED** (decided directly by Nikhil, section C): add `display_name: UntrustedText \| None`, produced only by one sanitiser function (max 100 characters; control and bidirectional characters stripped; never a path, never logged, never placed in any LLM prompt, never used for routing or any decision); default when absent is `"{doc_type} #{n}"`. The hash stays the document's identity. | `Document.page_count` is `Field(ge=1)` today (`documents.py:30`), so an encrypted file with no password cannot be represented without a side table — `DocumentProfile` fixes that without touching the existing table or its store uniqueness constraint. | C | Hansika, Fraud (tamper fields), UI |
| 2 | `DocType` | **ACCEPTED, no change.** `POLICY_FILE` correctly excluded (prompt-injection surface, PROJECT_BRAIN "Security and privacy": document instructions are data, never followed). | — | — | — |
| 3 | `UploadSession` / chunk ack | **ACCEPTED as proposed**, as contract types (not `api/schemas.py`): both the upload router (Hansika) and the web UI (Rishith) need the identical shape, matching the architecture's "no shared utils folder; anything shared is a contract" rule (`saakshya_architecture.md:56`). | One schema, no drift between OpenAPI and the parser's own idea of chunk state. | C | Hansika, Rishith |
| 4 | `ParsedAmount` | **ACCEPTED as proposed.** `raw_text`/`sign_marker`, both with safe defaults, additive. | Needed so an officer can see why `UNIT_SUSPECT`/`BALANCE_BREAK` findings read an amount a given way. | C | Hansika |
| 5 | `Transaction` | **ACCEPTED WITH EDITS.** Accept CCR-003's shape as-is (already the case — `src/saakshya/contracts/transactions.py` has no `txn_id`/`validation_status`). For the `UntrustedText` ask: do **not** widen `UntrustedText` (fixed `max_length=2000`, `text.py:17-20`); instead add `json_schema_extra={"x-untrusted": True}` directly on `narration`/`counterparty_raw`'s existing `Field(...)` calls, keeping their current 512/256 caps. The four ingestion-behaviour answers (a)-(d) are accepted as the documented convention for `docs/architecture/ingestion.md` (not yet created — see relayed item N3 below for (a)/narration_norm, which also closes CCR-003 question N3). | `UntrustedText`'s own max_length would silently loosen two validated caps; the marker-only form gets the UI/OpenAPI flag CCR-004 B9 wants with no behaviour change. | C, DOC | Hansika, Saket (prompt builder), Sathwik (narration_norm, closes his N3) |
| 6 | `BankStatement` | **ACCEPTED WITH EDITS.** `field_ev_ids`, `account_no_masked`, `bank_name`, `layout_profile_id` — ACCEPTED as proposed (MUST; `parsed.py:33-50` has none of these today, confirmed by reading the class). `ifsc` — DEFERRED to Week 2 (Hansika's own "later" priority; no consumer yet). `statement_id` determinism (Q2) — ACCEPTED: `STMT-{doc_short}-{k:02d}`, added as a pattern validator so re-parsing is provably idempotent (P5). `doc_ev_id` (Q3) — DECIDED: the document's first-page kind-P evidence, `make_ev_id(sha256, "P", 1, 0)`; page 0 is reserved for whole-document evidence (metadata, revisions, embedded file) and every table/transaction/field/scan-signal row sits on a physical page of 1 or higher. The synthetic generator currently emits kind-T rows at page 0; Nikhil fixes the generator and regenerates the labels (not a contract change). `account_no_hash` HMAC (Q4) — DEFERRED to Week 2 with a hard gate (section C): no real account number may be hashed or stored until the HMAC is built. | `doc_ev_id`/`statement_id` need one fixed rule or two parses of the same file disagree, breaking P5 (idempotent replay). | C | Hansika, Sathwik (reads `field_ev_ids`) |
| 7 | Other parsed documents | **ACCEPTED WITH EDITS.** `FinancialStatements.audited: bool \| None` — ACCEPTED (MUST, fail-closed per P3; confirmed `bool` today at `parsed.py:143`). PAN validator (`^[A-Z]{5}\d{4}[A-Z]$`) on `KycPack`/`UdyamRecord`/`BureauReport`/`LoanApplication` — ACCEPTED (MUST; confirmed none of the four `pan: str \| None` fields carries a pattern today, `parsed.py:172,189,213,231`). `KycPack.gstin` — ACCEPTED (SHOULD; confirmed absent, `parsed.py:164-175`). `KycPack.name` as a `json_schema_extra` untrusted marker — ACCEPTED (same mechanism as item 5, not the `UntrustedText` alias, since `name` has no length cap to preserve). Everything marked "later" by Hansika (GST amendments/invoice rows, ITR `itr_form`/`filed_on`, KYC address) — DEFERRED to Week 2, as she proposed; no consumer needs them now. Q5 (drop `case_id`/`doc_id` from `UdyamRecord`/`BureauReport`/`LoanApplication` for consistency with the CCR-003 models) — **REJECTED**: these three already carry working store write paths keyed by `case_id`/`doc_id` (`store/evidence.py`'s parsed-doc writers use that key per the v0.2 CHANGELOG), the CCR-003 models never had them so there is nothing to converge toward, and removing a field two agents may already assume mid-freeze costs more than the cosmetic inconsistency it fixes. | — | C | Hansika, Rishith (KYC/GSTIN cross-check) |
| 8 | `ScanSignal` + the `Finding` evidence-rule blocker | **ACCEPTED as proposed.** Confirmed as a real blocker: `Finding._evidence_rule_by_basis` (`findings.py:186-212`) requires a `RISK_INDICATOR` finding to cite a kind-T id unless its code is in `_DOCUMENT_COMPARISON_CODES` (`findings.py:27-29`, which holds only the four GST/ITR/FS/UNIT codes) — neither `HIDDEN_TEXT` nor `TAMPER_METADATA` is in that set or in `FINDING_CODE_META` (`findings.py:42-153`) at all, so a contract-valid `HIDDEN_TEXT` finding genuinely cannot be built today, exactly as Hansika describes. The fix: add `required_ev_kinds: frozenset[str] \| None = None` to `FindingCodeMeta` (`findings.py:32-39`); `_evidence_rule_by_basis` checks a code's `required_ev_kinds` first and only falls back to the basis-default T/F rule when it is `None`. `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` all get `required_ev_kinds={"S"}`. This is one generic mechanism, not another hard-coded set alongside `_DOCUMENT_COMPARISON_CODES` — as Hansika asked. `ScanSignal` is a new type (`ev_id` kind S, which `EvidenceKind`/`EvidenceId` already allow — `evidence.py:15`, `ids.py:61-69` — so no change to the id format). Ownership (Q6): CONFIRMED — Intake writes the `HIDDEN_TEXT`/`TAMPER_METADATA`/`ACTIVE_CONTENT`/`INJECTION_PHRASE` findings from scan signals; Fraud consumes and may combine but never re-raises the same code. | Without this fix Intake cannot ship a single scan finding; this is the one item in CCR-001 that blocks Intake's build, not just its traceability. | C | Hansika, Fraud (consumes `ScanSignal`), Saket (`affected_ev_ids` exclusion in prompts) |
| 9 | Intake finding codes | **ACCEPTED WITH EDITS.** All 11 new codes (`DOC_MISSING`, `DOC_UNREADABLE`, `DOC_DUPLICATE`, `DOC_TYPE_UNCERTAIN`, `PAGE_SEQUENCE`, `LOW_OCR_CONFIDENCE`, `EXTRACTION_FAILED`, `UNIT_SUSPECT`, `PERIOD_GAP`, `ACTIVE_CONTENT`, `INJECTION_PHRASE`) — ACCEPTED, registered in `FINDING_CODES` (`codes.py:48-73`) with `FINDING_CODE_META` entries carrying the required params and (where listed) `required_ev_kinds` from item 8's new mechanism. CCR-001 item 9 lists 9 codes; `ACTIVE_CONTENT` and `INJECTION_PHRASE` come from item 8, so 11 are registered. `UNIT_SUSPECT` (Intake, parse-time: a unit marker missing or conflicting on one line) and the existing `UNIT_ANOMALY` (Fraud/Cash-Flow, cross-document: an implausible ratio between two documents' totals) must each state their own meaning and the other's in the `FINDING_CODE_META` description and the docstring, so the two are never confused. Q7 (`no_txn_reason` -> `missing_reason`) — **DEFERRED past v1.0**: `no_txn_reason` is already load-bearing in `Finding._evidence_rule_by_basis` (`findings.py:189-191`) and in CCR-003's accepted `MISSING` findings; renaming it now ripples into Sathwik's and Rishith's already-written validators for a cosmetic generalisation with no new behaviour. Intake keeps putting its code name in `no_txn_reason` exactly as Hansika proposed as the interim. | A rename mid-freeze-week touches more files than it fixes; revisit after v1.0 if the field is reused by a third consumer that finds the name genuinely confusing. | C | Hansika, Sathwik, Rishith |
| 10 | Error codes | **ACCEPTED WITH EDITS, provisional.** All of `E-UPL-001..010` and `E-ING-001..007` added to `ERROR_CATALOGUE` (confirmed empty of both prefixes today — `errors.py:47-74` has only `E-DEC-*`/`E-AUTH-*`/`E-API-*`/`E-SYS-*`). Parsing-error prefix: **`E-ING`** (not `E-PRS`) — `DECISIONS_LOG.md` only *reserves* `E-PRS-*`, it never assigns it, and Hansika's own validators already reference `E-ING-*`. Q8 — **DECIDED by Nikhil** (section C): no source spec exists; Hansika defines the meaning, trigger and message of `E-UPL-001..006` and `E-ING-001..004` in her ingestion design note. The six rows land in `ERROR_CATALOGUE` **as provisional** until that note is merged, and the catalogue must be complete and confirmed before the v1.0 freeze (Sun 6 Dec 12:00). | Fail-closed would mean Intake ships with zero error codes; provisional-and-correctable is the same risk CCR-004 already accepted for its own unconfirmed fields. | C | Hansika, Rishith (error envelope) |
| 11 | Ports for ingestion | **ACCEPTED WITH EDITS.** `OriginalFileStore`, `IngestionWriter`, `IngestionPort`, `IngestionReport`, `IngestionIssue` — ACCEPTED as proposed (MUST; confirmed `contracts/ports.py` has no such protocols today — `ports.py:54-167` lists only `Clock`, `EvidenceResolver`, `CaseReader`, `AgentWriter`, `LLMPort`, `PolicyEnginePort`, `FormulaPort`). Q9 (how Intake reaches ingestion) — **ACCEPTED: `AgentContext.ingest: IngestionPort \| None`**, option one. This is not a new pattern: `AgentContext` (`agent_io.py:148-161`) already carries `llm: LLMPort \| None` for the same reason (section 5.7: "an `LLMPort` (or `None` for non-LLM agents)"), and the import-linter rule that forbids `agents -> ingestion` (section 5.1: agents "Imports contracts, kernel, ports. Never imports store/llm/orchestrator/ingestion implementations") is exactly what a port, not a direct import, is for. A separate orchestrator "ingest" node would need its own timeout and its own place in graph state for no benefit `AgentContext.ingest` doesn't already give under Intake's existing 600 s budget (`config/app.yaml:56`). Q10 — **DECIDED by Nikhil** (section C): the worker heartbeats from its own thread and never depends on the ingestion child process; the child process gets a hard timeout from config, after which it is killed and the job fails with an `E-ING` timeout code; if the worker itself dies, `sweep_abandoned` requeues the job. No progress port is added. Owner: Nikhil (orchestrator, W1-09). | The port mirrors an already-approved pattern instead of inventing a second one. | C | Hansika, Nikhil (orchestrator wiring) |
| 12 | Evidence ID builder | **ACCEPTED, with 12b already done.** (a) Row numbering for F/S — ACCEPTED, **docstring-only** fix to `make_ev_id` (confirmed: `ids.py:86-88` currently says "callers should pass `row=0`" for F/P/S with no enforcement in code, so changing the convention changes no function body, exactly as Hansika scoped it). (b) Store primary key — **ALREADY FIXED on `integration`**: `src/saakshya/store/migrations/0003_scope_evidence_keys_by_case.sql` rebuilds `evidence`, `bank_statements` and `parsed_docs` with `PRIMARY KEY (case_id, ev_id\|statement_id\|parsed_id)` (confirmed by reading the migration). Hansika's item is closed; no further action, no failing test needed. (c) `doc_short` collision / `E-UPL-010` — ACCEPTED, detect-and-reject at upload as proposed (SHOULD). | — | C, store (already shipped) | Hansika, Sathwik (relies on the 0003 fix, already landed) |
| 13 | Limits | **ACCEPTED WITH EDITS.** Confirmed all the stated limits already exist in `config/app.yaml:3-14` with the exact values Hansika lists. `max_decompressed_stream_bytes`, `max_pdf_objects`, and a `scan:` block — ACCEPTED (SHOULD), added as provisional values pending spikes S1/S3 as Hansika herself flags. Loader location — ACCEPTED as proposed: `IngestLimits` is a frozen dataclass inside `ingestion`, constructed from config by the caller (orchestrator or upload router), since `ingestion` (L2) may not import a config loader that belongs to a higher layer (section 5.1). | Matches the existing layering rule exactly; no new exception needed. | CFG | Hansika |
| 14 | Audit actions | **ACCEPTED as proposed** (SHOULD). `DOCUMENT_REJECTED` (with `error_code`), `DOCUMENT_UNLOCK_FAILED` (password never recorded), `DOCUMENT_INGESTED` added to `AuditAction` (confirmed only `DOCUMENT_REGISTERED` exists today, `audit.py:42-61`). | — | C | Hansika |

## B. Answers to Q1-Q10

- **Q1** `display_name: UntrustedText \| None` — **ACCEPTED** (section C).
- **Q2** `statement_id = STMT-{doc_short}-{k:02d}` — **CONFIRMED**, add as a pattern validator (item 6).
- **Q3** `doc_ev_id` is the page-1 kind-P evidence; page 0 is reserved for whole-document evidence;
  every other row sits on a physical page of 1 or higher — **DECIDED** (item 6). The synthetic
  generator's kind-T rows at page 0 are a bug Nikhil fixes, with regenerated labels, not an open check.
- **Q4** `account_no_hash` HMAC before real data — **DEFERRED to Week 2 with a hard gate** (section C).
- **Q5** Drop `case_id`/`doc_id` from `UdyamRecord`/`BureauReport`/`LoanApplication` — **REJECTED**
  (item 7 above).
- **Q6** Intake (not Fraud) writes the scan findings — **CONFIRMED** (item 8 above).
- **Q7** `no_txn_reason` -> `missing_reason` — **DEFERRED** past v1.0 (item 9 above).
- **Q8** Source-spec meanings for `E-UPL-001..006`/`E-ING-001..004`, and the parsing prefix — **prefix
  CONFIRMED as `E-ING`; the meanings are DECIDED by Nikhil** (section C): Hansika writes them into her
  ingestion design note; provisional in the catalogue until then.
- **Q9** `AgentContext.ingest: IngestionPort \| None` — **CONFIRMED** (item 11 above; cites
  `saakshya_architecture.md` sections 5.1 and 5.7).
- **Q10** Whether the worker heartbeat keeps running during an ingestion child process — **DECIDED by
  Nikhil** (section C): the heartbeat runs on its own thread, independent of the child process.

## C. Decisions Nikhil made directly (not drafted here)

- **J1 — `Document` display name (Q1).** **ACCEPTED.** Add `display_name: UntrustedText \| None`,
  produced only by one sanitiser function: max 100 characters, control and bidirectional characters
  stripped, never a path, never logged, never placed in any LLM prompt, never used for routing or any
  decision. The hash stays the document's identity. Default when absent: `"{doc_type} #{n}"`.
- **J2 — `account_no_hash` (Q4).** **DEFERRED to Week 2** for the HMAC, with a hard gate: no real
  account number may be hashed or stored until the HMAC-with-deployment-secret is built. Logged as a
  MUST entry in `docs/architecture/DECISIONS_LOG.md` (same commit as this file). All data stays
  synthetic until the gate clears.
- **J3 — `BureauReport.dpd_12m_count`/`dpd_24m_count` (CCR-004 A2).** **ACCEPTED, RENAME** to
  `dpd30_12m_count` (accounts 30+ days past due in the last 12 months) and `dpd90_24m_count` (90+ days
  in 24 months). No code consumes either field yet, so the rename costs nothing today and avoids a
  future silent mis-scoring. Rishith updates his fact table to the new names; relayed item A2 (section
  E) follows this decision.
- **Q8 — error-code meanings.** **DECIDED.** No source spec exists. Hansika defines the meaning,
  trigger and message of `E-UPL-001..006` and `E-ING-001..004` in her ingestion design note; the codes
  stay provisional in `ERROR_CATALOGUE` until that note merges, and the catalogue must be complete and
  confirmed before the v1.0 freeze (Sun 6 Dec 12:00). Prefix `E-ING` confirmed.
- **Q10 — worker heartbeat during ingestion.** **DECIDED.** The worker heartbeats from its own thread
  and never depends on the ingestion child process. The child process gets a hard timeout (config),
  after which it is killed and the job fails with an `E-ING` timeout code. If the worker itself dies,
  `sweep_abandoned` requeues the job. No progress port is added. Owner: Nikhil (orchestrator, W1-09).

## D. Could not be settled from the documents (listed, not guessed)

- **Q8** — decided in section C.
- **Q10** — decided in section C.
- **Hansika's "design note draft and STATUS.md"** named in the task brief: `docs/architecture/
  ingestion/` still does not exist on `integration`. Nothing here was inferred from a document that is
  not present; every citation above is to a file this record actually opened.

## E. Relayed items (CCR-004 addendum A and CCR-003 15.1)

| Item | From | Proposed decision | Owner (lands in) |
|---|---|---|---|
| A1 `BureauReport.history_months: int \| None` | CCR-004 §12 (Rishith) | **ACCEPTED.** Simpler than `oldest_account_opened: date \| None` plus agent-side month arithmetic: ingestion reads the printed value directly (or leaves it `None`, never guessed), one fewer place to get the "months since" math wrong. | Hansika (`parsed.py`) |
| A2 `dpd_12m_count`/`dpd_24m_count` rename | CCR-004 §12 (Rishith) | **ACCEPTED, RENAME** to `dpd30_12m_count`/`dpd90_24m_count` (decided directly by Nikhil, section C). | Hansika (`parsed.py`), Rishith (fact table) |
| A3 `field_ev_ids` key = field name, validated | CCR-004 §12 (Rishith) | **ACCEPTED.** One validator (`every key in field_ev_ids must be a field of this model`) added to `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication`; low cost, closes a real "agent can't find the evidence" failure mode. | C |
| A4 `KycPack.subject: Literal["APPLICANT","PROMOTER","GUARANTOR","OTHER"]` | CCR-004 §12 (Rishith) | **ACCEPTED.** A closed-set field is simpler to validate and to read than matching against `BankStatement.account_holder_key`, and avoids a silent false CRITICAL identity mismatch when several KYC packs exist in one case. | Hansika (`parsed.py`) |
| A5 `BureauReport.report_kind: Literal["COMMERCIAL","CONSUMER"]` | CCR-004 §12 (Rishith) | **ACCEPTED.** Same reasoning as A4; an MSME case commonly carries both kinds and the scorecard must know which is the applicant's. | Hansika (`parsed.py`) |
| N3 producer of `Transaction.narration_norm` | CCR-003 §15.1 (Sathwik) | **ANSWERED by CCR-001 item 5(a) itself**: Hansika/ingestion fills it with the same normaliser used for `party_key`, minus the channel-prefix stripping. Sathwik's kernel keeps its own normaliser as a defensive fallback regardless (his own stated plan), so nothing in his code needs to change for this answer to land. | Hansika (ingestion), confirmed to Sathwik |

## F. Contract changes this decision causes (for a single contracts v0.2.3 commit, after Nikhil approves)

1. `documents.py`: add `DocumentProfile` (new type; item 1). `Document` itself unchanged.
2. New type(s) for `UploadSession`, `UploadChunkAck` (item 3).
3. `parsed.py` `ParsedAmount`: add `raw_text`, `sign_marker` (item 4).
4. `transactions.py`: add `json_schema_extra={"x-untrusted": True}` to `narration` and
   `counterparty_raw`'s existing `Field(...)`; no length or type change (item 5).
5. `parsed.py` `BankStatement`: add `field_ev_ids`, `account_no_masked`, `bank_name`,
   `layout_profile_id`; add a `statement_id` pattern validator for `STMT-{6 hex}-{2 digits}` (item 6).
6. `parsed.py` `FinancialStatements.audited`: `bool` -> `bool | None` (item 7).
7. `parsed.py` `KycPack`: add `gstin` (GSTIN pattern); add a PAN pattern to `KycPack.pan`,
   `UdyamRecord.pan`, `BureauReport.pan`, `LoanApplication.pan`; mark `KycPack.name` with the
   untrusted-text marker (item 7).
8. `ids.py`: docstring-only change to `make_ev_id` for the F/S row-numbering convention (item 12a).
   No function-body change.
9. New `ScanSignal` model and `ScanSignalKind` enum (item 8.2); `Evidence`/`EvidenceId` need no
   change (`kind="S"` already valid).
10. `findings.py`: add `required_ev_kinds: frozenset[str] | None = None` to `FindingCodeMeta`;
    `_evidence_rule_by_basis` checks it before the basis default; set `required_ev_kinds={"S"}` on
    `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` (item 8).
11. `codes.py`: add `DOC_MISSING`, `DOC_UNREADABLE`, `DOC_DUPLICATE`, `DOC_TYPE_UNCERTAIN`,
    `PAGE_SEQUENCE`, `LOW_OCR_CONFIDENCE`, `EXTRACTION_FAILED`, `UNIT_SUSPECT`, `PERIOD_GAP`,
    `ACTIVE_CONTENT`, `INJECTION_PHRASE` to `FINDING_CODES`; `findings.py` `FINDING_CODE_META` entries
    for each, with `required_ev_kinds` where item 9's table lists one (item 9).
12. `errors.py`: add `E-UPL-001..010` and `E-ING-001..007` to `ERROR_CATALOGUE` (provisional meanings
    per item 10; finalised once Hansika's ingestion design note merges, per Q8/decision in section C).
13. `ports.py`: add `OriginalFileStore`, `IngestionWriter`, `IngestionPort` protocols and
    `IngestionReport`/`IngestionIssue` types (item 11).
14. `agent_io.py`: `AgentContext` gains `ingest: IngestionPort | None` (item 11, Q9).
15. `audit.py`: `AuditAction` gains `DOCUMENT_REJECTED`, `DOCUMENT_UNLOCK_FAILED`,
    `DOCUMENT_INGESTED` (item 14).
16. `config/app.yaml` `ingestion:`: add `max_decompressed_stream_bytes`, `max_pdf_objects`, a `scan:`
    block (provisional values; item 13).
17. `parsed.py` `BureauReport`: add `history_months: int | None` (A1); add `report_kind:
    Literal["COMMERCIAL","CONSUMER"]` (A5); rename `dpd_12m_count`/`dpd_24m_count` to
    `dpd30_12m_count`/`dpd90_24m_count` (J3, decided).
18. `parsed.py` `KycPack`: add `subject: Literal["APPLICANT","PROMOTER","GUARANTOR","OTHER"]` (A4).
19. `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication`: add the "every `field_ev_ids` key is
    a field name of this model" validator (A3).
20. `codes.py`/`findings.py`: `UNIT_SUSPECT` and `UNIT_ANOMALY` each get a `FINDING_CODE_META`
    description and docstring line stating their own meaning and the other's, so the two are never
    confused (item 9).
21. `synthetic/`: fix the generator so kind-T rows no longer land on page 0 (page 0 is reserved for
    whole-document evidence); regenerate labels. Owner: Nikhil. Not a contracts change.
22. `docs/architecture/DECISIONS_LOG.md`: add a MUST entry recording the J2 gate — no real account
    number may be hashed or stored until `account_no_hash` moves to an HMAC with a deployment secret
    (done in this commit; see the new 2026-12-03 entry).

`CONTRACT_VERSION` moves to `"0.2.3"`, a new `## v0.2.3` entry goes in `docs/contracts/CHANGELOG.md`
listing the above, and a JSON-schema snapshot test update rides in the same commit — a later,
separate commit after this one, per the task scope (docs only here, no contract edits).

## Addendum C decisions (Fri 4 Dec 2026)

Source: Hansika's spike S3 (`docs/architecture/ingestion/spikes/S3-hidden-text.md`, PROPOSED config
section) and Addendum C.1/C.2 of `docs/contracts/requests/CCR-001-ingestion.md`, both on her branch
`feat/hansika-ingestion`. Decided by Nikhil. No contract file changes.

| # | Item | Decision | Reason | Lands in | Affects |
|---|---|---|---|---|---|
| C.1 | Mapping of hiding tricks to `ScanSignalKind` | **ACCEPTED, option (a), no contract change.** Clipped text maps to `HIDDEN_TEXT_OFFPAGE`, horizontally squeezed text to `HIDDEN_TEXT_TINY`, any low-contrast text (including the same colour as a coloured box) to `HIDDEN_TEXT_WHITE`, documented as "low contrast against its background". `ScanSignal.detector_id` carries the exact rule (for example `hidden.clip.v1`, `hidden.hscale.v1`, `hidden.contrast.v1`). `ScanSignalKind` is not touched. | Option (b) renames `HIDDEN_TEXT_WHITE`, an enum value that has existed since 0.2.3, two days before the v1.0 freeze, for no information that `detector_id` does not already carry. | DOC | Hansika, Fraud |
| C.2 | `ingestion.scan` thresholds | **ACCEPTED, with `offpage_margin_cpt` added.** `min_text_height_cpt` 250, `min_char_width_cpt` 141, `min_contrast_x100` 117, `covered_min_pct` 28, `offpage_margin_cpt` 0. All integers. **Caveat:** the benign corpus is synthetic, so real-document false-positive rates are unknown until real files are allowed; revisit these values if that changes. | Measured in S3: 19/19 hidden tricks caught, 0 false positives on 2,406 benign text objects. | CFG (`config/app.yaml`) | Hansika |
| C.3 | Severity of each scan signal | **ACCEPTED as written** in the S3 severity table, on the contract's `Severity` scale (INFO, LOW, MEDIUM, HIGH, CRITICAL): visible-page hiding tricks (`HIDDEN_TEXT_WHITE`, `_TINY`, `_OFFPAGE`, `_COVERED`) MEDIUM; invisible render mode over an image LOW (raised to MEDIUM in Week 2 when the layer disagrees with our own OCR), not over an image MEDIUM; `ZERO_WIDTH_OR_HOMOGLYPH` LOW; `INJECTION_PHRASE` LOW; `JAVASCRIPT_ACTION` MEDIUM; `EMBEDDED_FILE` LOW; metadata signals LOW. **No scan signal is HIGH or CRITICAL**: combining signals is Fraud's and the Challenger's job. Three rows (`JAVASCRIPT_ACTION`, `EMBEDDED_FILE`, the metadata signals) are design-based, not measured. | A signal is a risk indicator, not an accusation. | DOC | Hansika, Fraud, Challenger |
| C.4 | Rule definitions kept as code constants, not config | **ACCEPTED:** invisible render modes 3 and 7; the injection phrase list, rules 0-9; the allowed format code point U+00AD (soft hyphen). | These define what a rule is; they are not tuning values. | code (`ingestion`) | Hansika |

## Addendum D decisions (Fri 4 Dec 2026)

Source: Hansika's spike S2 and Addendum D.1/D.2 of `docs/contracts/requests/CCR-001-ingestion.md`
(PR #58). Decided by Nikhil. No contract file changes.

| # | Item | Decision | Reason | Lands in | Affects |
|---|---|---|---|---|---|
| D.1 | OCR time limit | **ACCEPTED, option (a).** OCR runs in its own child process, one page at a time, each page with a new key `ingestion.ocr_page_timeout_s: 30` (measured worst case 7.0 s a page, a 4x margin). `parse_timeout_s` (120) stays and keeps covering the non-OCR stages. A page that times out is flagged `LOW_OCR_CONFIDENCE` (the officer confirms it) and the document is **not** rejected. Total OCR time stays bounded by `max_pages` x `ocr_page_timeout_s`. Options (b) (raise `parse_timeout_s` to about 35 minutes, which would no longer work as a hang detector) and (c) (a `max_ocr_pages` cap that refuses legitimate scanned statements) are **rejected**. Contract impact: none. | One bounded time per page keeps a hung OCR detectable without refusing a long scanned statement. | CFG (`config/app.yaml`, one new integer key, Nikhil); `IngestLimits` mirror and a `test_limits.py` check (Hansika) | Hansika |
| D.2 | Meaning of `min_confidence_pct` | **ACCEPTED, option (a), no contract change.** A page flagged because the date check or the balance check failed (not because of low confidence) is counted in `pages_low`, and `min_confidence_pct` stays the true minimum over the flagged pages. It can therefore be 70 or more; consumers must not assume it is below `ocr_min_confidence`. A balance break on an OCR row still also raises `BALANCE_BREAK`. Option (b), a new required param `low_reason`, is **rejected**: a new finding param in the freeze week, for text the UI can build another way. `FINDING_CODE_META["LOW_OCR_CONFIDENCE"]` is not touched. **Rishith:** the UI must not show "below threshold" next to `min_confidence_pct`. | Avoids a contract change in the freeze week. | DOC | Hansika, Rishith |
| D.3 | `ocr_dpi` and `ocr_min_confidence` | **UNCHANGED:** `ocr_dpi` 300 and `ocr_min_confidence` 70. S2 supports both, provided OCR rows also pass the balance check and a date check. | Measured in S2. | CFG (no change) | Hansika |
