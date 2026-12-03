# CCR-002: gap list for LLM, policy, structuring, challenger and CAM (against contracts 0.2.2; re-checked on 0.2.3)

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.
Requested by: Saket   Date: Wed 2 Dec 2026 (overdue; was due Tue 20:00)   Needed by: before the v1.0 freeze (Sun 6 Dec 12:00); items 1-4 and 12 by Thu 3 Dec 12:00

Checked against `src/saakshya/contracts/` and `store/` at contracts **0.2.2** (merged into my branch, `make check` green: 1297 passed), `docs/contracts/CHANGELOG.md` (v0.2, v0.2.1, v0.2.2 and the Removed lists), `docs/architecture/agent_harness.md` and `docs/contracts/decisions/CCR-003-004-decisions.md`. Only pydantic and the standard library are used; no `float`, no `Any`, no free-text routing.

Re-checked on 3 Dec against contracts **0.2.3** (merged, `make check` green: 1870 passed): the changelog entry touches ingestion and finding codes only. No LLM, policy, proposal, CAM or objection type changed, so no item above opened or closed.

## A. What already exists and I will use unchanged (not re-proposed)
`LLMCallRecord`, `LLMResult(text, call)`, `Budget`, `AgentContext` (`llm: LLMPort | None`, `policy: PolicyEnginePort`, `formulas: FormulaPort`); `FormulaPort.calc` with `EmiAmortReq`, `MaxPrincipalReq`, `DscrReq`, `DscrEmiCapacityReq`, `SafeDivReq`, `BpsToRatioReq`; `PolicyResult.value_shown`/`threshold_shown`/`input_ev_ids`; `ProposalScenario.label`, `LoanProposal.risk_grade` and `scenarios` (max 3), `compute_proposal_hash`; `CamSentence.section`, `CamVersion.limitations`/`deleted_count`, `compute_cam_hash`; `Objection.raised_by`/`summary (UntrustedText)`/`blocker_class`/CLEARED rules; `AgentWriter.write_policy_results/write_proposal/write_cam_version/write_objection` with the POLICY / STRUCTURING / CAM_WRITER binding; Metric units PAISE, BPS, RATIO, COUNT, MONTHS, BOOL; metric codes `DSCR`, `DSCR_BANK_PROXY`, `DSCR_PROFORMA`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `BANK_TO_GST_RATIO`, `KYC_MATCH`, `UDYAM_VALID`; finding codes `BUREAU_STALE`, `BUREAU_MISSING_THIN_FILE`, `KYC_IDENTITY_MISMATCH`, `RISK_INCONCLUSIVE`, `GST_BANK_MISMATCH`; error catalogue `ErrorSpec`; the store's `policy_results`, `proposals`, `cam_versions` tables, and the planned `llm_cache`/`llm_calls` tables.

## B. Decisions already made that my code respects
- HARD DSCR rule evaluates metric **`DSCR_PROFORMA`**; it can never be satisfied by `DSCR_BANK_PROXY` (exact code lookup). Wording check against architecture section 7 is item 4 below (it exposes an ordering question).
- Policy never restates a detector tolerance: the soft recon rule reads a yes/no fact "a `GST_BANK_MISMATCH` finding with severity >= MEDIUM exists" (decision A2). Tolerance lives only in `recon.tolerance_bp`.
- A HARD rule on an INCONCLUSIVE metric evaluates UNKNOWN and fails (A12a). HARD rule "risk grade available" blocks `RISK_INCONCLUSIVE` (B3).

## C. The gaps (field, constraint, why, test)

### 1. `LLMResult` cannot represent a failed call; `generate_structured` returns a bare dict
- Today: `LLMResult(text: str, call: LLMCallRecord)` with `LLMCallRecord.model_digest` `min_length=1`; `generate_structured(...) -> dict[str, object]`. A server-down or timeout call has no text and no digest, so it cannot be a value, and every agent would need try/except.
- Ask (additive): `LLMStatus` enum OK | FALLBACK | FAILED. `LLMResult` gains `status: LLMStatus` (default OK), `parsed_json: dict[str, JsonValue] | None`, `error_code: str | None`; `text: str | None` (None unless OK or text mode); validator: `status == OK` requires `text` or `parsed_json`; `status != OK` requires `error_code` and allows an empty digest. `LLMCallRecord` gains `prompt_version: int >= 1`, `prompt_hash: str`, `status: LLMStatus`, `cached: bool`, `error_code: str | None`; `model_digest` may be `""` only when `status == FAILED`.
- `LLMPort`: **parameters stay as they are** (the prompt registry fixes tier, schema and max tokens per prompt id). Changes: `generate_structured(prompt_id, variables, schema_name, ev_ids=()) -> LLMResult` (return type, plus `ev_ids` so the LLM layer can tag document-data blocks; agents cannot import the hardening helpers); `LLMResult` never raised for model failures.
- Why: failure modes 8 and 9 (invalid JSON, Ollama down) must degrade without exceptions. Test: a FAILED result validates; an OK result without text or parsed_json is rejected; `FakeLLM` returns FAILED and an agent still builds a valid `AgentOutput`.

### 2. No cache and call-log ports (`llm` may not import `store`)
- New Protocols in `ports.py`: `LLMCachePort.get(key: str) -> CachedLLMResponse | None`, `put(key, CachedLLMResponse)`; `LLMCallLogPort.record(call: LLMCallRecord)`; `CachedLLMResponse(text|None, parsed_json|None, model_digest, prompt_hash, tokens_in, tokens_out)`. The orchestrator wires them to the store's `llm_cache` and `llm_calls` tables.
- Why: NFR-4 deterministic replay. Test: in-memory fake round trip; same key returns the same response.

### 3. `PolicyRule` has no typed rule body; `PolicyBundle` lacks pricing and structuring
- Today `PolicyRule(rule_id, version, kind, description, params: dict[str, str|int|bool])`. A rule needs: `fact_code: str` (registry), `operator` (LTE GTE LT GT EQ IN NOT_IN BETWEEN IS_TRUE IS_FALSE), `threshold` (`int | DecimalAsString | str | tuple of those | None`, type fixed by the fact), `stage` (PRE_STRUCTURING | PROPOSAL), `on_unknown` (FAIL | WARN; **validator: kind HARD requires FAIL**), `severity_on_fail: Severity`, `clause_ref` (`^POL-\d+(\.\d+)*$`), `rationale: str`. `params` is dropped (an untyped `str` threshold would hide type errors from pydantic).
- `PolicyBundle` gains `policy_id`, `synthetic: bool`, `pricing: dict[RiskGrade, int]` (grades A to E, rate_bps 100..5000), `structuring: StructuringParams(min_ticket_paise, rounding_unit_paise, max_scenarios <= 3, tenure_options_months: tuple[int,...])`. Structuring reads its limits from the same pinned file, so they must be in the bundle.
- **`policy_hash` meaning (stated decision):** sha256 of the canonical JSON of the VALIDATED bundle (sorted keys, Decimals as normalised strings, no whitespace, the `policy_hash` field excluded), not of the file bytes. Comment/whitespace/order edits do not change it; any semantic edit does. Already implemented and tested (`kernel/policy/hash.py`).
- `PolicyEnginePort.evaluate(bundle, facts: Mapping[str, str | int | bool])` cannot carry a missing fact or a Decimal. Ask: `evaluate(bundle, facts: Mapping[str, int | DecimalAsString | bool | str | None], ev_ids: Mapping[str, tuple[EvidenceId, ...]] = {}, stage: PolicyStage | None = None) -> tuple[PolicyResult, ...]`. `None` means UNKNOWN (also INCONCLUSIVE metrics). Ratios cross as Decimal strings and are parsed per the fact registry; an unparsable string is UNKNOWN_TYPE, never a pass.
- `PolicyResult` stays as is (I dropped my earlier ask for `reason_code`/`clause_ref`/`stage`): UNKNOWN is already an outcome, `value_shown` carries "unknown" or "invalid", and `clause_ref` is read from the pinned bundle by `rule_id`.
- Test: contract snapshot; my 143 policy tests (T-POL-01..86, `tests/policy/`) are the reference semantics; a HARD rule with `on_unknown=WARN` is rejected.

### 4. Ordering: the DSCR rule needs the proposal, but `write_policy_results` is POLICY-only
- Architecture data flow is Policy (step 6) then Structuring (step 7), yet `DSCR_PROFORMA`, `PROPOSED_AMOUNT` and `PROPOSED_TENURE_MONTHS` exist only after Structuring (architecture section 7: Structuring "amount = min(requested, cap, DSCR capacity)"; Policy "min DSCR"). So the HARD DSCR and amount/tenure rules are `stage: PROPOSAL` rules.
- Ask (recommended, keeps the single-writer binding): the graph runs the **Policy agent twice**: pass 1 (PRE_STRUCTURING facts), then Structuring (writes metric `DSCR_PROFORMA` with `agent=STRUCTURING` and the proposal), then pass 2 (PROPOSAL rules, reads the proposal). Structuring also self-checks the PROPOSAL rules through `ctx.policy` to decide `sanctionable`. This needs: `CaseReader.proposals() -> tuple[LoanProposal, ...]` (its own docstring says it was deferred only because `LoanProposal` did not exist; it does now), and graph routing for the second pass (Nikhil).
- Alternative if you reject two passes: allow a STRUCTURING-bound writer to call `write_policy_results` for PROPOSAL-stage rules only.
- Also (store): `policy_results` is `INSERT OR IGNORE` on `(case_id, run_no, rule_id)`. If the Challenger loop sends a case back and Structuring changes the proposal within the same `run_no`, the old PASS/FAIL row stays and the new result is silently dropped. Please confirm: either re-runs always get a new `run_no`, or this table must upsert. Test: write FAIL then PASS for one rule in one run and read it back.

### 5. `Objection` cannot say who or when; LLM objections need a hard cap (needs your approval: touches D8/D13)
- Add `origin: ObjectionOrigin` (RULE | LLM), `phase: ObjectionPhase` (PRE_CAM | POST_CAM), `checklist_item_id: str | None`. Validator proposal: `origin == LLM` implies `severity <= MEDIUM`, `blocker_class == OVERRIDABLE`; and the approval invariant never treats an LLM-origin objection as the only reason a case is blocked or as clearing one. Why: a hallucinating model must not block or silently clear a case; only deterministic checks create blockers. Test: an LLM objection with HIGH severity or HARD class fails validation.
- `objection_id` stays deterministic (hash of case, run, code, sorted ev_ids, phase) so replays do not duplicate; `phase` is therefore an id input.

### 6. `LoanProposal`
- `BindingConstraint = REQUESTED | POLICY_CAP | DSCR_CAPACITY` lacks the other reasons: add `MIN_TICKET`, `TENURE_LIMIT`, `NONE_FEASIBLE` (keep `REQUESTED`; I adapt).
- `ProposalScenario.label` is free `str` (max 40): constrain to REQUESTED | RECOMMENDED | CONSERVATIVE.
- Add `sanctionable: bool` (False when a HARD PROPOSAL-stage policy result fails; the proposal is still produced for the officer) and `rationale_claim_ids: tuple[ClaimId, ...]`. A no-feasible outcome has no amount, so decide: `NONE_FEASIBLE` proposal carries `amount_paise = 0`? **Proposal:** `NO_FEASIBLE_STRUCTURE` is a finding plus no `LoanProposal` row, and the CAM says so; `NONE_FEASIBLE` is dropped from the enum. Please decide.
- Test: constraint enum round trip; a scenario with an unknown label is rejected; `proposal_hash` golden test updated.

### 7. CAM types
- `Claim` gains `section: str` and `placeholders: dict[str, PlaceholderSpec]`; `PlaceholderSpec(kind: PAISE|RATIO|COUNT|PERCENT_BP|DATE|TEXT, value_text: str)` (values are formatted by code before they get here). `Claim.params` is already `dict[str, FindingParamValue]`; no change.
- `CamSentence` gains `origin: TEMPLATE | LLM` (the verifier skips markup checks for TEMPLATE) and keeps `template`/`rendered_text`.
- `CamVersion` gains `total_candidate_sentences: int`, `fallback_used: bool`, `insufficient_evidence: bool`; validator `deleted_count <= total_candidate_sentences`. (`sections` is derived from `CamSentence.section`; not added.)
- `claim_id` deterministic = hash of (case_id, run_no, claim_code, sorted params, sorted ev_ids). Test: same inputs same id; reordering params/ev_ids does not change it.

### 8. Registries (`codes.py`) and finding evidence rules
- `CLAIM_CODES`: CLAIM_REQUESTED_AMOUNT, CLAIM_ABB, CLAIM_INFLOW_TREND, CLAIM_CASH_SHARE, CLAIM_BOUNCES, CLAIM_DSCR, CLAIM_GST_BANK_RECON, CLAIM_FRAUD_FLAG, CLAIM_NO_FRAUD_SIGNALS, CLAIM_RISK_GRADE, CLAIM_POLICY_PASS_SUMMARY, CLAIM_POLICY_FAIL, CLAIM_PROPOSAL, CLAIM_BINDING_CONSTRAINT, CLAIM_OBJECTION_OPEN, CLAIM_OBJECTION_ANSWERED, CLAIM_MISSING_EVIDENCE.
- `RULE_CODES`: POL-AMT-001, POL-TEN-001, POL-DSCR-001, POL-BNC-001, POL-KYC-001, POL-UDY-001, POL-SEC-001, POL-RSK-001, POL-VIN-001, POL-BUR-001, POL-BUR-002, POL-REC-001, POL-CSH-001, POL-CON-001 (from `config/policy/lending_policy_v1.yaml`).
- `FINDING_CODES` add `POLICY_HARD_FAIL`, `POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT`, `NO_FEASIBLE_STRUCTURE`. Evidence-rule question: none of the bases fits "a deterministic rule failed". **Proposal:** basis `CALCULATED` (already unconstrained in `Finding._evidence_rule_by_basis`), `params = {rule_id: str, clause_ref: str}` registered in `FINDING_CODE_META`, `ev_ids` = the rule's input evidence; `POLICY_UNKNOWN_FACT` and `NO_FEASIBLE_STRUCTURE` use basis `MISSING` and need new `no_txn_reason` values `FACT_UNAVAILABLE` and `NO_FEASIBLE_STRUCTURE`.
- `OBJECTION_CODES`: the Challenger checklist ids in `docs/architecture/challenger/challenger_design.md` section 2 (CHK_POLICY_HARD, CHK_CRITICAL_FINDING, CHK_AGENT_INCONCLUSIVE, CHK_GST_MISSING, CHK_FALLBACK_USED, CHK_MISSING_MONTHS, CHK_STALE_BUREAU, CHK_NEAR_LIMIT, CHK_CONTRADICTION, CHK_BINDING_NOT_REQUESTED, CHK_CAM_INSUFFICIENT_EVIDENCE, CHK_CAM_COVERAGE) plus the existing `AGENT_FAILED`. Objections with these codes cite ev_ids; the structural exemption stays `AGENT_FAILED` only.
- Prompt ids (not a contract registry): `challenger_critique`, `cam_reword`, `doc_type_guess`.

### 9. Error codes (add to `ERROR_CATALOGUE`, `ErrorSpec(code, http_status, retryable, message_key)`)
E-LLM-001 unreachable (retryable), 002 timeout (retryable), 003 model missing, 004 schema invalid after the single re-ask, 005 over budget, 006 empty output, 007 input too long. E-POL-001 invalid file, 002 duplicate id, 003 unknown fact, 004 unsatisfiable range, 005 type/operator mismatch, 006 HARD rule with `on_unknown` not FAIL, 007 size/count limit, 008 bad section. All E-POL are non-retryable (the worker refuses to start). Suggested http_status: 503 for E-LLM-001/002/003, 500 otherwise; they reach the API only via agent status, so this is low stakes.

### 10. Interface needs from other owners (Nikhil relays)
- Sathwik: `FormulaPort` ids I call are `EmiAmortReq`, `MaxPrincipalReq`, `DscrEmiCapacityReq`, `DscrReq`, `BpsToRatioReq`. Asks: confirm Structuring may compute `DSCR_PROFORMA` via `DscrReq` and write it as a metric with `agent=STRUCTURING`; confirm `BOUNCE_COUNT` is over the last 6 months (else I add a period fact); add metric `INFLOW_CONCENTRATION` (RATIO, top counterparty share of inflows) for the soft concentration rule or tell me to cut that rule.
- Rishith: risk grade read from `get_risk_assessment`; `RISK_GRADE_AVAILABLE` = an assessment exists and is not `RISK_INCONCLUSIVE`.
- Hansika (CCR-001): which parsed fields give `SECTOR_CODE` (Udyam activity code), `BUSINESS_AGE_MONTHS` (`date_of_commencement` is on `LoanApplication`; confirm that is the source), `BUREAU_SCORE`, `BUREAU_AGE_DAYS` (report date vs `Clock.now()`), `KYC_MATCH`, `UDYAM_VALID` (already metrics).

### 11. Config values (`config/app.yaml`, Nikhil adds; all starting values, to be tuned)
`cam.max_deleted_ratio_pct: 20`, `cam.max_sentence_chars: 600`, `challenger.near_limit_pct: 10`, `challenger.stale_bureau_days: 90` (synthetic; must equal policy rule POL-BUR-002 or be read from the pinned policy), `llm.models.small/large` name and digest after the Week-3 benchmark on Sathwik's GPU laptop.

### 12. `CaseReader` additions
`proposals()` (item 4), `policy_results()` and `cam_versions()` (current run). Needed by Policy pass 2, CAM Writer (policy and proposal claims) and the post-CAM Challenger check.

## D. Who is affected
Nikhil (items 1-9, 12; store `llm_cache`/`llm_calls`, `policy_results` upsert), Sathwik (10), Rishith (5 for the review UI, 10), Hansika (10).

## E. Nikhil's decision (accepted / changed / rejected) and date
_pending_
