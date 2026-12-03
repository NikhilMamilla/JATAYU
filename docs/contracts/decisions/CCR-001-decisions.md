# Decisions on CCR-001 (ingestion/intake, Hansika)

Drafted: Thu 3 Dec 2026, for Nikhil (architecture lead) to confirm.
Status: **PROPOSED**. Every decision below is a draft recommendation; none is in force until Nikhil
changes this header to **ACCEPTED** (with per-item edits if he disagrees). Where this record differs
from CCR-001, this record wins once accepted — same convention as `CCR-003-004-decisions.md`.
Lands in: contracts **v0.2.3** (a follow-up commit after Nikhil approves; this draft changes no code
under `src/saakshya/contracts/` and does not bump `CONTRACT_VERSION`). v1.0 freeze: Sun 6 Dec 12:00.
Rule used for every decision: keep the stronger option (more rigorous, more traceable, more
demonstrable), unless it costs more than it returns this month — same rule as the CCR-003/004 record.

Legend for "Lands in": **C** = contracts type or validator, **K** = kernel or agent code, **CFG** =
`config/app.yaml`, **DOC** = documentation. No decision here touches `src/saakshya/contracts/` or
`src/saakshya/store/` directly; "C"/"store" below name where the *eventual* edit goes once Nikhil
commits it separately.

**Read in full for this draft:** `docs/contracts/requests/CCR-001-ingestion.md` (all 15 items, Q1-Q10);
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
| 1 | `Document` / `DocumentProfile`, display name | **ACCEPTED WITH EDITS.** New additive type `DocumentProfile` (one row per `doc_id, run_no`) exactly as proposed; `Document` (`src/saakshya/contracts/documents.py:16-32`) is untouched. `display_name` — see judgment item J1 below; this item is otherwise accepted independent of that call. | `Document.page_count` is `Field(ge=1)` today (`documents.py:30`), so an encrypted file with no password cannot be represented without a side table — `DocumentProfile` fixes that without touching the existing table or its store uniqueness constraint. | C | Hansika, Fraud (tamper fields), UI |
| 2 | `DocType` | **ACCEPTED, no change.** `POLICY_FILE` correctly excluded (prompt-injection surface, PROJECT_BRAIN "Security and privacy": document instructions are data, never followed). | — | — | — |
| 3 | `UploadSession` / chunk ack | **ACCEPTED as proposed**, as contract types (not `api/schemas.py`): both the upload router (Hansika) and the web UI (Rishith) need the identical shape, matching the architecture's "no shared utils folder; anything shared is a contract" rule (`saakshya_architecture.md:56`). | One schema, no drift between OpenAPI and the parser's own idea of chunk state. | C | Hansika, Rishith |
| 4 | `ParsedAmount` | **ACCEPTED as proposed.** `raw_text`/`sign_marker`, both with safe defaults, additive. | Needed so an officer can see why `UNIT_SUSPECT`/`BALANCE_BREAK` findings read an amount a given way. | C | Hansika |
| 5 | `Transaction` | **ACCEPTED WITH EDITS.** Accept CCR-003's shape as-is (already the case — `src/saakshya/contracts/transactions.py` has no `txn_id`/`validation_status`). For the `UntrustedText` ask: do **not** widen `UntrustedText` (fixed `max_length=2000`, `text.py:17-20`); instead add `json_schema_extra={"x-untrusted": True}` directly on `narration`/`counterparty_raw`'s existing `Field(...)` calls, keeping their current 512/256 caps. The four ingestion-behaviour answers (a)-(d) are accepted as the documented convention for `docs/architecture/ingestion.md` (not yet created — see relayed item N3 below for (a)/narration_norm, which also closes CCR-003 question N3). | `UntrustedText`'s own max_length would silently loosen two validated caps; the marker-only form gets the UI/OpenAPI flag CCR-004 B9 wants with no behaviour change. | C, DOC | Hansika, Saket (prompt builder), Sathwik (narration_norm, closes his N3) |
| 6 | `BankStatement` | **ACCEPTED WITH EDITS.** `field_ev_ids`, `account_no_masked`, `bank_name`, `layout_profile_id` — ACCEPTED as proposed (MUST; `parsed.py:33-50` has none of these today, confirmed by reading the class). `ifsc` — DEFERRED to Week 2 (Hansika's own "later" priority; no consumer yet). `statement_id` determinism (Q2) — ACCEPTED: `STMT-{doc_short}-{k:02d}`, added as a pattern validator so re-parsing is provably idempotent (P5). `doc_ev_id` (Q3) — CONFIRMED: the document's first-page kind-P evidence, `make_ev_id(sha256, "P", 1, 0)`; and pages are 1-based physical order as Hansika proposed (not the printed page number) — this must be checked once against the synthetic generator's labels (Hansika/Nikhil, before Week 2, not a blocker to the freeze). `account_no_hash` HMAC (Q4) — see judgment item J2 below. | `doc_ev_id`/`statement_id` need one fixed rule or two parses of the same file disagree, breaking P5 (idempotent replay). | C | Hansika, Sathwik (reads `field_ev_ids`) |
| 7 | Other parsed documents | **ACCEPTED WITH EDITS.** `FinancialStatements.audited: bool \| None` — ACCEPTED (MUST, fail-closed per P3; confirmed `bool` today at `parsed.py:143`). PAN validator (`^[A-Z]{5}\d{4}[A-Z]$`) on `KycPack`/`UdyamRecord`/`BureauReport`/`LoanApplication` — ACCEPTED (MUST; confirmed none of the four `pan: str \| None` fields carries a pattern today, `parsed.py:172,189,213,231`). `KycPack.gstin` — ACCEPTED (SHOULD; confirmed absent, `parsed.py:164-175`). `KycPack.name` as a `json_schema_extra` untrusted marker — ACCEPTED (same mechanism as item 5, not the `UntrustedText` alias, since `name` has no length cap to preserve). Everything marked "later" by Hansika (GST amendments/invoice rows, ITR `itr_form`/`filed_on`, KYC address) — DEFERRED to Week 2, as she proposed; no consumer needs them now. Q5 (drop `case_id`/`doc_id` from `UdyamRecord`/`BureauReport`/`LoanApplication` for consistency with the CCR-003 models) — **REJECTED**: these three already carry working store write paths keyed by `case_id`/`doc_id` (`store/evidence.py`'s parsed-doc writers use that key per the v0.2 CHANGELOG), the CCR-003 models never had them so there is nothing to converge toward, and removing a field two agents may already assume mid-freeze costs more than the cosmetic inconsistency it fixes. | — | C | Hansika, Rishith (KYC/GSTIN cross-check) |
| 8 | `ScanSignal` + the `Finding` evidence-rule blocker | **ACCEPTED as proposed.** Confirmed as a real blocker: `Finding._evidence_rule_by_basis` (`findings.py:186-212`) requires a `RISK_INDICATOR` finding to cite a kind-T id unless its code is in `_DOCUMENT_COMPARISON_CODES` (`findings.py:27-29`, which holds only the four GST/ITR/FS/UNIT codes) — neither `HIDDEN_TEXT` nor `TAMPER_METADATA` is in that set or in `FINDING_CODE_META` (`findings.py:42-153`) at all, so a contract-valid `HIDDEN_TEXT` finding genuinely cannot be built today, exactly as Hansika describes. The fix: add `required_ev_kinds: frozenset[str] \| None = None` to `FindingCodeMeta` (`findings.py:32-39`); `_evidence_rule_by_basis` checks a code's `required_ev_kinds` first and only falls back to the basis-default T/F rule when it is `None`. `HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` all get `required_ev_kinds={"S"}`. This is one generic mechanism, not another hard-coded set alongside `_DOCUMENT_COMPARISON_CODES` — as Hansika asked. `ScanSignal` is a new type (`ev_id` kind S, which `EvidenceKind`/`EvidenceId` already allow — `evidence.py:15`, `ids.py:61-69` — so no change to the id format). Ownership (Q6): CONFIRMED — Intake writes the `HIDDEN_TEXT`/`TAMPER_METADATA`/`ACTIVE_CONTENT`/`INJECTION_PHRASE` findings from scan signals; Fraud consumes and may combine but never re-raises the same code. | Without this fix Intake cannot ship a single scan finding; this is the one item in CCR-001 that blocks Intake's build, not just its traceability. | C | Hansika, Fraud (consumes `ScanSignal`), Saket (`affected_ev_ids` exclusion in prompts) |
| 9 | Intake finding codes | **ACCEPTED WITH EDITS.** All 11 new codes (`DOC_MISSING`, `DOC_UNREADABLE`, `DOC_DUPLICATE`, `DOC_TYPE_UNCERTAIN`, `PAGE_SEQUENCE`, `LOW_OCR_CONFIDENCE`, `EXTRACTION_FAILED`, `UNIT_SUSPECT`, `PERIOD_GAP`, `ACTIVE_CONTENT`, `INJECTION_PHRASE`) — ACCEPTED, registered in `FINDING_CODES` (`codes.py:48-73`) with `FINDING_CODE_META` entries carrying the required params and (where listed) `required_ev_kinds` from item 8's new mechanism. Q7 (`no_txn_reason` -> `missing_reason`) — **DEFERRED past v1.0**: `no_txn_reason` is already load-bearing in `Finding._evidence_rule_by_basis` (`findings.py:189-191`) and in CCR-003's accepted `MISSING` findings; renaming it now ripples into Sathwik's and Rishith's already-written validators for a cosmetic generalisation with no new behaviour. Intake keeps putting its code name in `no_txn_reason` exactly as Hansika proposed as the interim. | A rename mid-freeze-week touches more files than it fixes; revisit after v1.0 if the field is reused by a third consumer that finds the name genuinely confusing. | C | Hansika, Sathwik, Rishith |
| 10 | Error codes | **ACCEPTED WITH EDITS, provisional.** All of `E-UPL-001..010` and `E-ING-001..007` added to `ERROR_CATALOGUE` (confirmed empty of both prefixes today — `errors.py:47-74` has only `E-DEC-*`/`E-AUTH-*`/`E-API-*`/`E-SYS-*`). Parsing-error prefix: **`E-ING`** (not `E-PRS`) — `DECISIONS_LOG.md` only *reserves* `E-PRS-*`, it never assigns it, and Hansika's own validators already reference `E-ING-*`. Q8 (confirm every meaning against "the source spec"): **cannot be settled from the repository** — no document matching "the source spec" (the Week-1 brief Hansika refers to) is in this tree; see the "needs Nikhil" list below. The six rows marked "meaning to confirm" in CCR-001 section 10 (`E-UPL-001`, `E-UPL-006`, `E-ING-001..004`) land in `ERROR_CATALOGUE` with Hansika's stated meanings **as provisional**, same convention CCR-004 item 8/amendment 9 used for the bureau/KYC fields: Nikhil corrects them before the v1.0 freeze if the real source spec says otherwise. | Fail-closed would mean Intake ships with zero error codes; provisional-and-correctable is the same risk CCR-004 already accepted for its own unconfirmed fields. | C | Hansika, Rishith (error envelope) |
| 11 | Ports for ingestion | **ACCEPTED WITH EDITS.** `OriginalFileStore`, `IngestionWriter`, `IngestionPort`, `IngestionReport`, `IngestionIssue` — ACCEPTED as proposed (MUST; confirmed `contracts/ports.py` has no such protocols today — `ports.py:54-167` lists only `Clock`, `EvidenceResolver`, `CaseReader`, `AgentWriter`, `LLMPort`, `PolicyEnginePort`, `FormulaPort`). Q9 (how Intake reaches ingestion) — **ACCEPTED: `AgentContext.ingest: IngestionPort \| None`**, option one. This is not a new pattern: `AgentContext` (`agent_io.py:148-161`) already carries `llm: LLMPort \| None` for the same reason (section 5.7: "an `LLMPort` (or `None` for non-LLM agents)"), and the import-linter rule that forbids `agents -> ingestion` (section 5.1: agents "Imports contracts, kernel, ports. Never imports store/llm/orchestrator/ingestion implementations") is exactly what a port, not a direct import, is for. A separate orchestrator "ingest" node would need its own timeout and its own place in graph state for no benefit `AgentContext.ingest` doesn't already give under Intake's existing 600 s budget (`config/app.yaml:56`). Q10 (heartbeat during the parse child process) — **cannot be settled from the repository**: neither `docs/architecture/agent_harness.md` nor `saakshya_architecture.md` section 5.3 describes the worker/heartbeat's behaviour while a child process runs (the worker does not exist in code yet). See the "needs Nikhil" list. | The port mirrors an already-approved pattern instead of inventing a second one. | C | Hansika, Nikhil (orchestrator wiring) |
| 12 | Evidence ID builder | **ACCEPTED, with 12b already done.** (a) Row numbering for F/S — ACCEPTED, **docstring-only** fix to `make_ev_id` (confirmed: `ids.py:86-88` currently says "callers should pass `row=0`" for F/P/S with no enforcement in code, so changing the convention changes no function body, exactly as Hansika scoped it). (b) Store primary key — **ALREADY FIXED on `integration`**: `src/saakshya/store/migrations/0003_scope_evidence_keys_by_case.sql` rebuilds `evidence`, `bank_statements` and `parsed_docs` with `PRIMARY KEY (case_id, ev_id\|statement_id\|parsed_id)` (confirmed by reading the migration). Hansika's item is closed; no further action, no failing test needed. (c) `doc_short` collision / `E-UPL-010` — ACCEPTED, detect-and-reject at upload as proposed (SHOULD). | — | C, store (already shipped) | Hansika, Sathwik (relies on the 0003 fix, already landed) |
| 13 | Limits | **ACCEPTED WITH EDITS.** Confirmed all the stated limits already exist in `config/app.yaml:3-14` with the exact values Hansika lists. `max_decompressed_stream_bytes`, `max_pdf_objects`, and a `scan:` block — ACCEPTED (SHOULD), added as provisional values pending spikes S1/S3 as Hansika herself flags. Loader location — ACCEPTED as proposed: `IngestLimits` is a frozen dataclass inside `ingestion`, constructed from config by the caller (orchestrator or upload router), since `ingestion` (L2) may not import a config loader that belongs to a higher layer (section 5.1). | Matches the existing layering rule exactly; no new exception needed. | CFG | Hansika |
| 14 | Audit actions | **ACCEPTED as proposed** (SHOULD). `DOCUMENT_REJECTED` (with `error_code`), `DOCUMENT_UNLOCK_FAILED` (password never recorded), `DOCUMENT_INGESTED` added to `AuditAction` (confirmed only `DOCUMENT_REGISTERED` exists today, `audit.py:42-61`). | — | C | Hansika |

## B. Answers to Q1-Q10

- **Q1** (display name vs. "hash only"): see judgment item **J1** below — not settled here.
- **Q2** `statement_id = STMT-{doc_short}-{k:02d}` — **CONFIRMED**, add as a pattern validator (item 6).
- **Q3** `doc_ev_id` is the page-1 kind-P evidence; pages are 1-based physical order — **CONFIRMED**
  (item 6). Hansika/Nikhil still need to check this against the synthetic generator's own page
  labelling before Week 2; that check is not a contract decision and is not a blocker to the freeze.
- **Q4** `account_no_hash` HMAC before real data: see judgment item **J2** below — not settled here.
- **Q5** Drop `case_id`/`doc_id` from `UdyamRecord`/`BureauReport`/`LoanApplication` — **REJECTED**
  (item 7 above).
- **Q6** Intake (not Fraud) writes the scan findings — **CONFIRMED** (item 8 above).
- **Q7** `no_txn_reason` -> `missing_reason` — **DEFERRED** past v1.0 (item 9 above).
- **Q8** Source-spec meanings for `E-UPL-001..006`/`E-ING-001..004`, and the parsing prefix —
  **prefix CONFIRMED as `E-ING`; the source-spec meanings cannot be settled from the repository.**
  Architecture section 8 names contracts as Nikhil-owned and CCRs as the mechanism for a gap, but no
  section of `saakshya_architecture.md`, `NIKHIL_WEEK01_MASTER.md`, or any file under `docs/` states
  the original meanings of `E-UPL-001..006`/`E-ING-001..004`. Landing provisionally per item 10; on
  the "needs Nikhil" list below as the one item that needs a source document, not a judgment call.
- **Q9** `AgentContext.ingest: IngestionPort \| None` — **CONFIRMED** (item 11 above; cites
  `saakshya_architecture.md` sections 5.1 and 5.7).
- **Q10** Whether the worker heartbeat keeps running during an ingestion child process — **cannot be
  settled from the repository**: no code or document describes it (the worker does not exist yet). On
  the "needs Nikhil" list below.

## C. Judgment calls for Nikhil (not decided here)

These four need Nikhil's own call, not mine — each is a real trade-off the documents don't resolve on
their own, not a missing fact.

- **J1 — Q1, `Document` display name.** Keep "hash only" (today's rule, `documents.py:32` only has
  `original_name_hash_only`), or add the proposed `display_name: UntrustedText \| None` (sanitised,
  100-char cap, never a path, never logged, produced only by one sanitiser function)? **My
  recommendation: accept the field.** The privacy property that matters — the original filename
  string never reaches a path, a log, or an LLM prompt — holds either way, because the proposal
  routes it through `sanitize_display_name` and marks it as document text. Officers uploading several
  bank statements with only `"{doc_type} #{n}"` to tell them apart is a real, daily UX cost for a
  privacy gain that the hash-only rule does not actually buy (the hash is already the only thing ever
  logged or pathed). Cost of the alternative (keep hash-only): officers mis-pick statements in the UI,
  which is itself a safety risk (CCR-001 item 6's balance/period findings are keyed to the wrong file).
- **J2 — Q4, `account_no_hash`.** Unsalted `SHA-256` (today, `parsed.py:43`) brute-forces a 9-18 digit
  account number offline in minutes; an HMAC with a deployment secret fixes that but needs secret
  provisioning (where the key lives, who rotates it) that does not exist yet in this repo. **My
  recommendation: defer the HMAC to Week 2** (synthetic data only until then, per Hansika's own
  framing) **but record it now as a hard MUST before any real account number is ever hashed** — add a
  line to `docs/architecture/DECISIONS_LOG.md` so it cannot be silently skipped when real onboarding
  starts. Cost of doing it now: a secret-management decision (env var vs. KMS vs. config) that belongs
  with the rest of Week 2's "real data" readiness work, not with this CCR.
- **J3 — CCR-004 A2, `BureauReport.dpd_12m_count`/`dpd_24m_count`.** Rename to `dpd30_12m_count`/
  `dpd90_24m_count`, or keep the names and add a docstring stating the 30+/90+ day meaning? **My
  recommendation: rename.** No agent code reads these fields yet (Credit-Risk is not built), so the
  cost today is one field-name edit in one file (`parsed.py`) plus Hansika's own parser, versus a
  docstring that a future reader (or a future CCR's author) can still miss, which is the exact failure
  CCR-004 A2 says costs 25 of 100 scorecard points if it goes unnoticed. Cost of the alternative
  (docstring only): zero file changes now, but the self-documenting property is gone the moment
  someone reads the field name without the docstring open next to it.
- **J4 — CCR-001 item 1 / CCR-004 A4, is `display_name` or `KycPack.subject` worth a second look
  together?** Not a fourth independent call — flagging only because both J1 and A4 (accepted above)
  touch "how an officer or agent tells two similar-looking parsed records apart"; if Nikhil accepts
  both as drafted there is no conflict, this is just a note that they were decided separately and
  should be read together once, not a fifth decision point.

## D. Could not be settled from the documents (listed, not guessed)

- **Q8** and the six "meaning to confirm" error-code rows in item 10: the original source spec that
  assigned `E-UPL-001..006`/`E-ING-001..004` is not in this repository under any name tried
  (`docs/`, `DECISIONS_LOG.md`, the master prompt). Landed as provisional per item 10; needs the real
  document or Nikhil's own ruling to become final.
- **Q10**: the worker's heartbeat behaviour during an ingestion child process is not described in
  `docs/architecture/agent_harness.md` or `saakshya_architecture.md` (the worker is not yet built in
  code). No progress port is added per Hansika's proposal, but this is provisional until the worker
  exists and someone can actually test it.
- **Hansika's "design note draft and STATUS.md"** named in the task brief: `docs/architecture/
  ingestion/` does not exist in this repository. Nothing here was inferred from a document that is not
  present; every citation above is to a file this draft actually opened.

## E. Relayed items (CCR-004 addendum A and CCR-003 15.1)

| Item | From | Proposed decision | Owner (lands in) |
|---|---|---|---|
| A1 `BureauReport.history_months: int \| None` | CCR-004 §12 (Rishith) | **ACCEPTED.** Simpler than `oldest_account_opened: date \| None` plus agent-side month arithmetic: ingestion reads the printed value directly (or leaves it `None`, never guessed), one fewer place to get the "months since" math wrong. | Hansika (`parsed.py`) |
| A2 `dpd_12m_count`/`dpd_24m_count` rename | CCR-004 §12 (Rishith) | See judgment item **J3** above. | Hansika (`parsed.py`), pending J3 |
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
    per item 10; Q8 still open against the source spec).
13. `ports.py`: add `OriginalFileStore`, `IngestionWriter`, `IngestionPort` protocols and
    `IngestionReport`/`IngestionIssue` types (item 11).
14. `agent_io.py`: `AgentContext` gains `ingest: IngestionPort | None` (item 11, Q9).
15. `audit.py`: `AuditAction` gains `DOCUMENT_REJECTED`, `DOCUMENT_UNLOCK_FAILED`,
    `DOCUMENT_INGESTED` (item 14).
16. `config/app.yaml` `ingestion:`: add `max_decompressed_stream_bytes`, `max_pdf_objects`, a `scan:`
    block (provisional values; item 13).
17. `parsed.py` `BureauReport`: add `history_months: int | None` (A1); add `report_kind:
    Literal["COMMERCIAL","CONSUMER"]` (A5); rename `dpd_12m_count`/`dpd_24m_count` pending J3.
18. `parsed.py` `KycPack`: add `subject: Literal["APPLICANT","PROMOTER","GUARANTOR","OTHER"]` (A4).
19. `BureauReport`, `KycPack`, `UdyamRecord`, `LoanApplication`: add the "every `field_ev_ids` key is
    a field name of this model" validator (A3).

`CONTRACT_VERSION` moves to `"0.2.3"`, a new `## v0.2.3` entry goes in `docs/contracts/CHANGELOG.md`
listing the above, and a JSON-schema snapshot test update rides in the same commit — Nikhil's commit,
not this one.
