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
