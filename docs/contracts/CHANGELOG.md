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

## v0.2.4 (Thu 3 Dec 2026)

`CONTRACT_VERSION = "0.2.4"`. Closes CCR-002 (LLM port, policy, proposal, objection, CAM;
`docs/contracts/decisions/CCR-002-decisions.md`), decisions D1-D4 and D6-D11. Full item-by-item
mapping: `docs/contracts/decisions/0.2.4-checklist.md`.

**Breaking:** `LLMPort.generate_text`/`generate_structured` now take one `LLMRequest` and
return `LLMResult` from both (previously `generate_text(prompt_id, variables, ev_ids) ->
LLMResult(text, call)`, `generate_structured(...) -> dict`); a model failure is a value
(`status=FALLBACK|FAILED`, `error_code`), never an exception (D1). `LLMResult`/`LLMCallRecord`
moved from `agent_io.py` to the new `llm.py` (re-exported from `agent_io` so
`saakshya.contracts.LLMResult`/`LLMCallRecord` stay valid). `PolicyEnginePort.evaluate` gains
`ev_ids`/`stage` parameters and `facts` is now `Mapping[str, FactValue | None]`, not
`Mapping[str, str | int | bool]` (D3). `PolicyRule`/`PolicyBundle` are substantially retyped
(D3) — `params` stays for backwards compatibility only. `ProposalScenario.label` is now a
closed enum (`REQUESTED | RECOMMENDED | CONSERVATIVE`), not free text (D6).
`compute_proposal_hash`/`compute_cam_hash` golden values change because fields were added — no
literal golden value was pinned in either test file (both were relative determinism checks:
`a == b`, `a != b`), so there is nothing to regenerate there; for one representative input,
computed by hand: proposal hash was `f40f8167...` (old field set) is now `aad1aa98...` (new
field set); CAM hash was `bff6b0ee...` is now `0d40716a...` (full values in the PR).

**Added types:** `llm.ModelTier`, `llm.LLMStatus`, `llm.LLMRequest`, `llm.CachedResponse`;
`ports.LLMCachePort`, `ports.LLMCallLogPort`; `policy.PolicyPricing`, `policy.PolicyStructuring`;
`cam.PlaceholderSpec`.

**Added fields:** `PolicyRule.fact_code`/`operator`/`threshold`/`stage`/`on_unknown`/
`severity_on_fail`/`clause_ref`/`rationale` (`params` kept for compatibility); `PolicyResult
.reason_code`/`clause_ref`/`stage`; `PolicyBundle.policy_id`/`synthetic`/`pricing`/
`structuring`; `Objection.basis`/`origin`/`phase`/`checklist_item_id` (D5 — `basis` was not in
CCR-002 item 5's own field list but is required by the validator it does ask for: "basis
INFERRED" for an LLM-origin objection presupposes the field exists; defaults to `OBSERVED`);
`LoanProposal.sanctionable`/`rounding_unit_paise`/`rationale_claim_ids`; `BindingConstraint`
gains `MIN_TICKET`/`TENURE_LIMIT`/`NONE_FEASIBLE` (`REQUESTED` NOT renamed); `Claim.section`/
`placeholders` (`claim_code` now validated against `CLAIM_CODES`); `CamSentence.origin`;
`CamVersion.total_candidate_sentences` (defaults to 0 — own judgement call, not specified by
CCR-002 item 7, to avoid breaking every existing minimal `CamVersion` fixture)/`fallback_used`/
`insufficient_evidence`; `UdyamRecord.nic_code` (D10, source field for policy fact
`SECTOR_CODE`, relayed to Hansika). New finding codes `POLICY_HARD_FAIL`/`POLICY_SOFT_FAIL`/
`POLICY_UNKNOWN_FACT`/`NO_FEASIBLE_STRUCTURE` (D4, same pattern as `KYC_IDENTITY_MISMATCH`/
`UDYAM_INVALID`/`RISK_INCONCLUSIVE`: no `required_ev_kinds` override). `ids.make_claim_id`.
`METRIC_CODES` gains `INFLOW_CONCENTRATION` (D10, UNKNOWN until Sathwik implements it).
`CLAIM_CODES` gets its first starter list (17 codes); `RULE_CODES` gets the 14 shipped v1
policy ids (not enforced on `PolicyRule.rule_id`); `OBJECTION_CODES` gains the Challenger's 11
deterministic checklist ids (D8) — used, as before, only for the `ev_ids`-exemption decision,
not as a blanket `Objection.code` validator. `ERROR_CATALOGUE` gains `E-LLM-001..007`,
`E-POL-001..008` (D9) — every `E-POL-*` is non-retryable; `E-LLM-001`/`002` are retryable,
`E-LLM-003..007` are not; none is ever raised over HTTP (nominal statuses, catalogue
completeness only). `config/app.yaml` gains `cam.max_deleted_ratio_pct`, `cam
.max_sentence_chars`, `challenger.near_limit_pct` (D11, provisional starting values);
`challenger.stale_bureau_days` deliberately NOT added — the policy file's `POL-BUR-002` is the
single source for that limit.

**Changed:** `CaseReader.policy_results()`/`proposals()`/`cam_versions()` are now implemented
(D12) — the "deferred"/"not implemented" notes from earlier versions no longer apply.
`review.objection_blocks_approval(objection)` is the one definition of "blocks approval": `True`
only for an `OPEN` objection with `origin == "RULE"`. `ReviewPacket.blocking
.blocking_objection_ids` now excludes LLM-origin objections (previously every `OPEN` objection
counted).

**Provisional:** `ERROR_CATALOGUE`'s `E-LLM-*`/`E-POL-*` entries and `api/errors.py`'s mirrored
`API_ERRORS` wording (placeholder text, Rishith's to review); `config/app.yaml`'s three new
`cam`/`challenger` values (starting values, to be tuned).

**Config amendment B.1/B.2 (from CCR-001 Addendum B, decided 3 Dec 2026, unrelated to CCR-002
itself but landed the same day):** `ingestion.max_decompressed_stream_bytes` raised from
104857600 (100 MB) to 134217728 (128 MiB) — Hansika's spike S1 measured a legitimate A4 600 dpi
RGB page image at 104,410,404 bytes, only 0.4% under the old cap; `max_pdf_objects` stays at
200000 (a 1 GiB decompression bomb already crashes `pypdfium2` under the existing 2 GiB child
memory limit regardless of this cap). Both remain `# provisional`.

**Removed:** nothing.

## v1.0.0 (Fri 4 Dec 2026: the freeze)

`CONTRACT_VERSION = "1.0.0"`. The first frozen version. **No shape change from 0.2.6**: only the
version value changes, and no snapshot file under `tests/contracts/snapshots/` changes. From
this version a contract shape change needs a CCR approved by Nikhil and a new snapshot in the
same PR (architecture.md 142). The contract snapshot tests are now blocking: the
`continue-on-error` is removed from the CI step and `and not contract_snapshot` is removed from
`make test-unit`. Note: 0.2.5 and 0.2.6 have no entries in this file; their changes are in
PR #45 (0.2.5: CCR-005 request 5a, `E-SYS-003`, `E-API-009`, `policy_hash` docstring) and PR #50
(0.2.6: `AuditAction.RECORD_REPLACED`, objection code `CHK_CAM_INSUFFICIENT_EVIDENCE`,
`CaseReader` docstring) and in `DECISIONS_LOG.md` entries 40 to 43.

## v1.2.0 (Tue 15 Dec 2026: R-SK-05)

`CONTRACT_VERSION = "1.2.0"`. One additive change, approved by Nikhil: `ERROR_CATALOGUE` gains
`E-LLM-008` (`llm.prompt_invalid`, HTTP 500, not retryable): a prompt template or its variables are
not valid. Any detail text that goes with it comes from a fixed word set, never prompt text or case
data. Like the other `E-LLM-*` codes it is not raised over HTTP; `api/errors.py` mirrors it
(T-API-29), and the OpenAPI snapshot, `web/src/api/schema.d.ts` and `web/src/errors.ts` list it. No
model shape changes, so no snapshot under `tests/contracts/snapshots/` changes. `llm/error_codes.py`
does not name it yet (Saket's file).

## v1.3.0 (Tue 15 Dec 2026: R-HK-14)

`CONTRACT_VERSION = "1.3.0"`. One additive change, approved by Nikhil: `ERROR_CATALOGUE` gains
`E-ING-012` (`ingest.account_conflict`, HTTP 422, not retryable): a document's account identity
(holder key or account type) conflicts with the one already recorded for the same account hash.
Any detail text that goes with it comes from a fixed word set and never carries account digits or a
holder name. `api/errors.py` mirrors it (T-API-29), and the OpenAPI snapshot,
`web/src/api/schema.d.ts` and `web/src/errors.ts` list it. No model shape changes, so no snapshot
under `tests/contracts/snapshots/` changes. Nothing raises it yet: the ingestion code that refuses
the second document is a separate change.

## v1.4.0 (Mon 21 Dec 2026: CCR-008)

`CONTRACT_VERSION = "1.4.0"`. One additive change, approved by Nikhil (CCR-008, merged in #288):
`OBJECTION_CODES` gains `CHK_SCAN_SIGNAL`, an OVERRIDABLE objection the Challenger raises for a scanner
finding at MEDIUM or above (`HIDDEN_TEXT`, `TAMPER_METADATA`, `ACTIVE_CONTENT`, `INJECTION_PHRASE`) and, by the
addendum, for a scan that failed or did not finish. No new finding code, severity, enum value, field or error
code; no HARD rule or policy rule changes; the approval gate keeps E-DEC-002 and E-DEC-007. No model shape
changes, so no snapshot under `tests/contracts/snapshots/` changes. Nothing raises it yet: the checklist rule
is Saket's (`agents/challenger/checklist.py`), and until it merges the code is only registered.

## v1.5.0 (Thu 24 Dec 2026: CCR-010)

`CONTRACT_VERSION = "1.5.0"`. One additive change (CCR-010): `GstReturn.legal_name`,
`FinancialStatements.entity_name` and `BankStatement.holder_name`, each `UntrustedText | None = None`: the name
the paper prints. No enum, code, error or default changes; stored records stay valid. The three model snapshots
under `tests/contracts/snapshots/` are updated.

## v1.6.0 (Sat 26 Dec 2026: CCR-011)

`CONTRACT_VERSION = "1.6.0"`. One additive change (CCR-011): `AuditAction` gains `CUSTOMER_MESSAGE_SENT`: a mail
server took a message to the customer. `subject_ref` is the message id; the event holds no text and no address. No
field, code, error or default changes; stored events and their hashes stay valid. The snapshot
`tests/contracts/snapshots/AuditEvent.json` is updated.

## v1.7.0 (Sun 27 Dec 2026: CCR-012)

`CONTRACT_VERSION = "1.7.0"`. One additive change (CCR-012): `ERROR_CATALOGUE` gains `E-DEC-008`
(`decision.creator_cannot_approve`, 403, not retryable): the person who opened a case cannot approve it. No field,
enum, default or existing code changes; stored records and audit hashes stay valid. No model snapshot changes, because
no model changes.
