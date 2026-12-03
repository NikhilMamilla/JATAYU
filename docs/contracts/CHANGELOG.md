# Contracts changelog

## v0.1 (Wed 2 Dec 2026)

Initial contracts release: all 22 files in `src/saakshya/contracts/` built from
`NIKHIL_WEEK01_MASTER.md` 7.2 — `ids`, `money`, `enums`, `codes`, `errors`, `evidence`,
`documents`, `parsed`, `transactions`, `metrics`, `findings`, `objections`, `messages`,
`policy`, `agent_io`, `ports`, `proposal`, `cam`, `decision`, `audit`, `state`, `__init__`.
`CaseId`/`DocId`/`RunId`/`JobId` and the other entity ids use a shared readable, path-safe
pattern (`^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$`); `EvidenceId` is architecture-mandated and
exact. `CONTRACT_VERSION = "0.1.0"`. No freeze performed. See `DECISIONS_LOG.md` for every
v0.1 design choice made where the master prompt and architecture doc left a gap.

## v0.2 (Wed 2 Dec 2026)

Tracks the decisions and amendments in `docs/contracts/decisions/CCR-003-004-decisions.md`.
`CONTRACT_VERSION = "0.2.0"`. No freeze performed.

**Added files:** `period.py` (`Period`, canonical labels), `risk.py` (`RiskGrade`,
`RiskFactorStatus`, `RiskFactorResult`, `RiskCap`, `RiskAssessment`, `risk_grade_rank`),
`text.py` (`UntrustedText`), `case.py` (`CaseRecord`), `review.py` (`BlockingSummary`,
`ReviewPacket`), `formulas.py` (`EmiAmortReq`, `MaxPrincipalReq`, `DscrReq`,
`DscrEmiCapacityReq`, `SafeDivReq`, `BpsToRatioReq`, `FormulaRequest`, `FormulaResult`).

**Added types/fields:** `AgentOutput.risk_assessment`; `CaseReader.get_risk_assessment` and
`AgentWriter.write_risk_assessment`; `Objection.summary`; `PolicyResult.threshold_shown`;
`ProposalScenario.label` and `LoanProposal.risk_grade`; `CamSentence.section` and
`CamVersion.limitations`; `Metric.inconclusive_reason`/`related_finding_ids`; `BureauReport`/
`UdyamRecord`/`LoanApplication`/`KycPack` gain the PROVISIONAL bureau/KYC/Udyam/application
fields from CCR-004 item 8.

**Changed:** `Transaction`/`BankStatement`/`GstReturn`/`ItrReturn`/`FinancialStatements`/
`KycPack` rebuilt per CCR-003 3.1-3.6 (`Metric.period`/`GstReturn.period`/`ItrReturn.period`/
`FinancialStatements.period` are now `Period`, not a plain `str`); `Metric.unit` drops
`PERCENT_BP`/`DAYS`, adds `BPS`/`MONTHS`/`BOOL`; `Metric.value` is `None` iff `INCONCLUSIVE`;
`Finding`'s evidence rule is now keyed on `basis`, not `agent == FRAUD`; `Finding.ev_ids` capped
at 60; `AgentMessage.ev_ids` capped at 5000; `ErrorCode`/`ErrorMeta` replaced by `ErrorSpec`/
`ERROR_CATALOGUE` (`Mapping[str, ErrorSpec]`); `AuditEvent.action` is now a closed `AuditAction`
enum with typed fields, not free `actor`/`payload_json`; `Decision` split into `DecisionRequest`
(no officer field) and `Decision` (`decided_by`/`decided_by_role`); `FormulaPort.compute(...)`
replaced by `FormulaPort.calc(request) -> FormulaResult`.

**Removed:** `Transaction.txn_id`, `ids.TxnId`, `Finding.txn_ids`, `BankStatement.balance_check_ok`,
`Metric.unit` values `PERCENT_BP`/`DAYS`, `AuditEvent.actor`/`payload_json`,
`Decision.officer_id`/`idem_key`, `FormulaPort.compute`. `AuthenticatedUser` and `UserPublic`
stay out of contracts (decisions C6, E10).

**v0.1 names that no longer exist:** `TxnId`, `ErrorCode`, `ErrorMeta`. Every other v0.1 type
still exists, with the field changes listed above.

## v0.2.1 (Wed 2 Dec 2026)

`CONTRACT_VERSION = "0.2.1"`. No freeze performed. Closes two gaps found while building the
store writer against v0.2 (`docs/architecture/DECISIONS_LOG.md`, 2026-12-02 entry).

**Added types/fields:** `Objection.raised_by: AgentName` — the objection's producing agent,
distinct from `owner_agent` (who must act on it); now required on every `Objection`.
`AgentWriter` gains `write_policy_results(results: tuple[PolicyResult, ...])`,
`write_proposal(proposal: LoanProposal)`, `write_cam_version(cam_version: CamVersion)` — none of
`PolicyResult`/`LoanProposal`/`CamVersion` had any write path through the protocol before.
Binding rule (enforced by `store.agent_writer.StoreAgentWriter`, not by the types themselves):
`write_policy_results` only from a writer bound to `POLICY`; `write_proposal` only from
`STRUCTURING`; `write_cam_version` only from `CAM_WRITER`; `write_objection` now also rejects an
objection whose `raised_by` is not the writer's bound agent.

**Corrected:** `ids.RunId`'s docstring named "orchestrator" as the producer; it is actually
`store.lifecycle.start_run` (the orchestrator does not exist yet when a run row is created).
Documentation-only; no type or validation change.

**Removed:** nothing.

## v0.2.2 (Wed 2 Dec 2026)

`CONTRACT_VERSION = "0.2.2"`. No freeze performed. Closes the two gaps `store.decisions`
flagged while building `finalize_decision` against v0.2.1 (`docs/architecture/DECISIONS_LOG.md`,
2026-12-02 entry).

**Added types/fields:** `AuditAction.JOB_REQUEUED`, `AuditAction.JOB_ABANDONED` — `jobs.
sweep_abandoned` now writes one of these (`actor_kind=SYSTEM`) per job it requeues or abandons,
in the same transaction as the status change. `ERROR_CATALOGUE` gains `E-DEC-006` (a failing or
unknown HARD policy result blocks APPROVE) and `E-DEC-007` (APPROVE with a cleared OVERRIDABLE
objection requires `reason_text`).

**Changed:** `E-DEC-002` now means an OPEN objection only; the HARD-policy-fail case it used to
share now raises `E-DEC-006` instead. APPROVE's `reason_text`-required refusal, previously
raised by `store.decisions.ReasonTextRequiredError` with no catalogue code and no audit event,
now raises with `E-DEC-007` and is recorded by `DECISION_REFUSED` like every other refusal.

**Removed:** nothing.

## v0.2.3 (Thu 3 Dec 2026)

`CONTRACT_VERSION = "0.2.3"`. Closes CCR-001 (ingestion/Intake, `docs/contracts/decisions/
CCR-001-decisions.md`) and the N1-N4 items of `docs/contracts/decisions/
CCR-003-004-supplement.md`. Full item-by-item mapping:
`docs/contracts/decisions/0.2.3-checklist.md`.

**Added types:** `documents.DocumentProfile` (CCR-001 item 1); `ports.UploadSession`,
`ports.UploadChunkAck` (item 3); `ports.ScanSignal`, `ports.ScanSignalKind` (item 8.2);
`ports.OriginalFileStore`, `ports.IngestionWriter`, `ports.IngestionPort`, `ports.IngestionReport`,
`ports.IngestionIssue` (item 11); `ids.SessionId`.

**Added fields:** `money.ParsedAmount.raw_text`/`sign_marker` (item 4); `transactions.Transaction
.narration`/`counterparty_raw` marked `x-untrusted` (item 5); `parsed.BankStatement.field_ev_ids`/
`account_no_masked`/`bank_name`/`layout_profile_id` plus a `statement_id` pattern validator
(item 6); `parsed.BureauReport.history_months`, `report_kind` (item 17, widened to include
`UNKNOWN` by amendment A-1); `parsed.KycPack.subject` (item 18, amendment A-2: `UNKNOWN`
default, never guessed, never treated as the applicant's), `KycPack.gstin` (item 5);
`agent_io.AgentContext.ingest: IngestionPort | None = None` (item 11, Q9); `CaseReader
.scan_signals()` (item 8.2). 10 new finding codes — `DOC_MISSING`, `DOC_DUPLICATE`,
`DOC_TYPE_UNCERTAIN`, `PAGE_SEQUENCE`, `LOW_OCR_CONFIDENCE`, `EXTRACTION_FAILED`, `UNIT_SUSPECT`,
`PERIOD_GAP`, `ACTIVE_CONTENT`, `INJECTION_PHRASE` — registered with `FINDING_CODE_META`
(items 8, 9; amendment A-6 drops `DOC_UNREADABLE`, covered by `EXTRACTION_FAILED`'s required
`error_code`, which amendment A-3 validates against `ERROR_CATALOGUE`); `FindingCodeMeta
.required_ev_kinds`, also set on `BALANCE_BREAK`/`HIDDEN_TEXT`/`TAMPER_METADATA` (item 8).
`AuditAction.DOCUMENT_REJECTED`/`DOCUMENT_UNLOCK_FAILED`/`DOCUMENT_INGESTED` (item 14),
`USER_CREATED` (request 5c) — none carries or needs a password/hash field.
`metrics.MetricInconclusiveReason` gains `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`,
`OUT_OF_RANGE` (N2; a multi-candidate selection is a scorecard-level `MISSING` fact, not a new
value here). `ERROR_CATALOGUE` gains `E-UPL-001..010` and `E-ING-001..011` (item 10; amendment
A-4 adds `E-ING-008..011`), **provisional** pending Hansika's ingestion design note — every
`E-ING-*` entry's `http_status` is a nominal 422 (amendment A-5: these codes are never raised
over HTTP). `config/app.yaml` gains `ingestion.max_decompressed_stream_bytes`/`max_pdf_objects`,
**provisional** pending spikes S1/S3 (item 13); the `scan:` block itself is deferred until
spike S3 gives real thresholds (item 16, PARTIAL).

**Changed:** `BureauReport.dpd_12m_count`/`dpd_24m_count` renamed to `dpd30_12m_count`/
`dpd90_24m_count` (J3); every consumer (`synthetic/generator/documents.py`,
`synthetic/scenarios/*.py`, `spikes/rishith/r4_synthetic_rerun.py`) updated to match.
`FinancialStatements.audited`: `bool` -> `bool | None` (fail-closed per P3). `KycPack`,
`UdyamRecord`, `BureauReport`, `LoanApplication.pan` gain a PAN pattern validator (item 20).
**Strict ints (N1):** every paise/bps/count field now rejects `bool` (previously silently
coerced to `0`/`1`) — `money.Paise`'s `Field(...)` gains `strict=True` (fixes every field using
the alias in one edit); every field that predates the alias or is signed gets its own
`Field(strict=True, ...)` — full list in the supplement's N1 row and
`tests/contracts/test_strict_ints.py`. A shared `field_ev_ids`-key validator ("every key must be
a field name of this model") now applies to `BankStatement`, `BureauReport`, `KycPack`,
`UdyamRecord`, `LoanApplication` (item 19). `BankStatement._transactions_consistent` also checks
every row's `statement_id`/`account_holder_key` against the statement's own (N4) — this now
catches a mismatch one layer earlier than the kernel's own defensive check in
`kernel.finance.contract_adapter.case_rows`, which stays as a second layer, not a replacement.

**Provisional:** `ERROR_CATALOGUE`'s `E-UPL-*`/`E-ING-*` entries and `api/errors.py`'s mirrored
`API_ERRORS` wording, pending Hansika's ingestion design note and Rishith's review of the
user-facing text. `config/app.yaml`'s two new ingestion limits, pending spikes S1/S3. The
`scan:` block (hidden-text detector thresholds) is not in this release at all — deferred until
spike S3 measures real numbers (item 16).

**Follow-up (post-freeze, not fixed here):** a `StoreCaseReader` rehydration `ValidationError`
from the new N4 cross-row check should map to a non-retryable data-integrity error code, not
`STUB_INTERNAL retryable=True` (Nikhil's decision, 2026-12-03).

**Corrected (review round, 3 Dec 2026 — amendments A-7, A-8, A-9):** `ids.make_ev_id`'s
docstring now actually states the decided row convention (1-based T/F/S rows, page 0 reserved
for whole-document evidence, kind P keeps `row=0`) — the first v0.2.3 pass had marked this done
without changing the docstring; the function body is unchanged either way (byte-identical).
`E-ING-001`/`E-ING-003` are now `retryable=False` in both `contracts/errors.py` and its
`api/errors.py` mirror (decision Q2: parsing is deterministic, never retried). `BureauReport
.report_kind` is now `Literal["COMMERCIAL","CONSUMER","UNKNOWN"] = "UNKNOWN"`, not
`| None = None` — one "not stated" value, not two.
`FINDING_CODE_META["EXTRACTION_FAILED"]` no longer requires `no_txn_reason` as its own param
(no consumer reads its value beyond the universal MISSING-basis presence check every MISSING
finding already gets) — it was effectively an uncontrolled free-text field, which amendment A-3
already ruled out for this code.

**Removed:** nothing.
