# CCR-002: LLM port, policy, proposal, objection and CAM types
Requested by: Saket   Date: 2026-12-02   Needed by: before contracts v1.0 freeze (Sun 6 Dec 12:00)

Compared against `origin/integration` contracts **v0.2.1** (read-only; not merged into my branch). Items marked **[v0.1 gap]** are things v0.2.1 lacks. Everything uses `pydantic` and the standard library only: no `float`, no `Any`, no free-text routing.

## 0. v0.1/v0.2.1 gap list (what the current contracts lack for my four areas)
| # | Contract today | Gap | CCR item |
|---|---|---|---|
| G1 | `LLMPort.generate_text(prompt_id, variables: Mapping[str,str], ev_ids) -> LLMResult(text, call)`; `generate_structured(...) -> dict` | No way to return a failure as a value: `LLMResult.call.model_digest` has `min_length=1`, so a FAILED call (no model reached) cannot be built. Structured returns a bare dict with no status. No tier, no max tokens, no schema_name on generate_text. | 1 |
| G2 | no cache or call-log port | `llm` may not import `store`, so it needs two ports. | 2 |
| G3 | `PolicyRule` has only `rule_id, version, kind, description, params` | No fact code, operator, threshold, on_unknown, clause_ref, severity, stage, rationale. | 3 |
| G4 | `PolicyResult` has `value_shown`, `threshold_shown` | No `reason_code`, `clause_ref`, `stage`. (`value_shown` accepted as the observed text, per decision E4.) | 3 |
| G5 | `PolicyBundle(policy_hash, version, rules)` | No `policy_id`, `synthetic`, `pricing`, `structuring`; `policy_hash` meaning undefined. | 3 |
| G6 | `PolicyEnginePort.evaluate(bundle, facts: Mapping[str, str|int|bool])` | Facts cannot be `None` (unknown) or `Decimal`; no evidence ids; no stage. | 3 |
| G7 | `Objection` has no `origin`, `phase`, `checklist_item_id` | Needed to tell rule vs LLM objections and pre vs post CAM. | 5 |
| G8 | `BindingConstraint = REQUESTED | POLICY_CAP | DSCR_CAPACITY` | Missing MIN_TICKET, TENURE_LIMIT, NONE_FEASIBLE. `ProposalScenario.label` is free text. No `sanctionable`, `rationale_claim_ids`. | 6 |
| G9 | `Claim` has no section/placeholders; `CamSentence` has no `origin` | Verifier needs declared placeholders and origin. `CamVersion` lacks `total_candidate_sentences`, `fallback_used`, `insufficient_evidence`. | 7 |
| G10 | `CLAIM_CODES`, `RULE_CODES` empty; `OBJECTION_CODES = {AGENT_FAILED}`; no policy/structuring finding codes | Fail-closed registries reject everything I emit. | 4, 8 |
| G11 | `ERROR_CATALOGUE` has no E-LLM-*, E-POL-* | | 9 |
| G12 | `CaseReader` has no `proposals()`, `policy_results()`, `cam_versions()` | Challenger and CAM Writer must read them. | 12 |

## 1. LLM types (`llm.py`) and `LLMPort`
Replace the v0.2.1 `LLMPort`/`LLMResult` with (working draft, tested, in `src/saakshya/llm/draft_types.py`):
- `ModelTier` = SMALL | LARGE; `LLMStatus` = OK | FALLBACK | FAILED.
- `LLMRequest(prompt_id: str, prompt_version: int>=1, variables: dict[str, str|int], evidence_ids: tuple[EvidenceId,...], tier, schema_name: str|None, max_tokens: int 1..4096 = 800)`.
- `LLMResult(status, text: str|None, parsed_json: dict[str, JsonValue]|None, model_digest: str ("" allowed when no model answered), prompt_hash, cached: bool, tokens_in, tokens_out, duration_ms, error_code: str|None)`.
- `LLMPort.generate_text(req) -> LLMResult` and `generate_structured(req) -> LLMResult`. **A model failure never raises**; it returns FAILED or FALLBACK with an `E-LLM-*` code.
- `LLMCallRecord` (v0.2.1) gains `prompt_version`, `prompt_hash`, `status`, `cached`, `error_code`; `model_digest` may be empty only when status is FAILED.
Why: architecture failure modes 8 and 9 (invalid JSON, Ollama down) must degrade without try/except in every agent. Test: a FAILED result validates; `FakeLLM` returns it; an agent given it still returns a contract-valid output.

## 2. Ports for `llm` (it may not import `store`)
`LLMCachePort.get(key) -> CachedResponse|None`, `put(key, CachedResponse)`; `LLMCallLogPort.record(LLMCallRecord)`. Orchestrator wires both to the store. Cache key = sha256(model_digest, prompt, schema, options) (`llm/keys.py`).

## 3. Policy types
- `PolicyRule`: `rule_id` (pattern `^[A-Z][A-Z0-9_-]{2,39}$`), `version`, `kind`, `description`, `fact_code`, `operator` (LTE GTE LT GT EQ IN NOT_IN BETWEEN IS_TRUE IS_FALSE), `threshold` (`int | DecimalAsString | str | tuple[...] | None`), `stage` (PRE_STRUCTURING | PROPOSAL), `on_unknown` (FAIL | WARN; **validator: HARD requires FAIL**), `severity_on_fail`, `clause_ref` (`^POL-\d+(\.\d+)*$`), `rationale`. `params` is dropped.
- `PolicyResult`: keep `value_shown`, `threshold_shown`, `input_ev_ids`; add `reason_code` (PASS | FAIL_THRESHOLD | UNKNOWN_FACT | UNKNOWN_TYPE), `clause_ref`, `stage`.
- `PolicyBundle`: add `policy_id`, `synthetic: bool`, `pricing: dict[grade, rate_bps]`, `structuring` (`min_ticket_paise, rounding_unit_paise, max_scenarios<=3, tenure_options_months`).
- **Decision stated: `policy_hash` = sha256 of the canonical JSON of the VALIDATED bundle** (sorted keys, Decimals as normalised strings, no whitespace, `policy_hash` field excluded), not of file bytes. Comment, whitespace, key-order and rule-order edits do not change it; any semantic edit does. Implemented and tested (`kernel/policy/hash.py`, T-POL-60..64).
- `PolicyFacts` and `PolicyEnginePort.evaluate(bundle, facts: Mapping[str, FactValue|None], ev_ids: Mapping[str, tuple[EvidenceId,...]], stage: PolicyStage|None) -> tuple[PolicyResult,...]`. Ratios cross the port as `Decimal`; `None` means UNKNOWN (also used for INCONCLUSIVE metrics, decision A12a).
- Per decisions A2/A18: policy never restates a tolerance (soft recon rule reads fact `GST_BANK_MISMATCH_MEDIUM_PLUS`), and the HARD DSCR rule reads `DSCR_PROFORMA` at stage PROPOSAL. Already built that way.
Test: contract snapshot plus my T-POL suite as the reference for semantics.

## 4. Finding codes I raise
`POLICY_HARD_FAIL`, `POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT`, `NO_FEASIBLE_STRUCTURE`. Each cites the input ev_ids (MISSING basis may have none, with `no_txn_reason`).

## 5. Objection extras (needs Nikhil's approval: touches D8/D13)
Add `origin` (RULE | LLM), `phase` (PRE_CAM | POST_CAM), `checklist_item_id: str|None`. **Proposal:** a validator that `origin == LLM` implies severity <= MEDIUM, `blocker_class == OVERRIDABLE`, and basis INFERRED; and the approval invariant never treats an LLM-origin objection as the only blocker. Why: a hallucinating model must not block or silently clear a case; only deterministic checks create blockers. Test: LLM objection with HIGH severity or HARD class fails validation.

## 6. Proposal types
`BindingConstraint` adds MIN_TICKET, TENURE_LIMIT, NONE_FEASIBLE (renaming REQUESTED to REQUESTED_AMOUNT is optional; I will adapt). `ProposalScenario.label` becomes an enum REQUESTED | RECOMMENDED | CONSERVATIVE. `LoanProposal` adds `sanctionable: bool` (False when a HARD policy result blocks), `rounding_unit_paise`, `rationale_claim_ids: tuple[ClaimId,...]`. `rate_bps` comes from the policy pricing table by risk grade. Scenarios max 3 (already).

## 7. CAM types
`Claim` adds `section: str` and `placeholders: dict[str, PlaceholderSpec]`, `PlaceholderSpec(kind: PAISE|RATIO|COUNT|PERCENT_BP|DATE|TEXT, value_text: str)`. `CamSentence` adds `origin: TEMPLATE|LLM`. `CamVersion` adds `total_candidate_sentences`, `fallback_used: bool`, `insufficient_evidence: bool`. `claim_id` is deterministic: hash of (case_id, run_no, claim_code, sorted params, sorted ev_ids). Test: same inputs give same id.

## 8. Registries (`codes.py`)
- `CLAIM_CODES`: CLAIM_REQUESTED_AMOUNT, CLAIM_ABB, CLAIM_INFLOW_TREND, CLAIM_CASH_SHARE, CLAIM_BOUNCES, CLAIM_DSCR, CLAIM_GST_BANK_RECON, CLAIM_FRAUD_FLAG, CLAIM_NO_FRAUD_SIGNALS, CLAIM_RISK_GRADE, CLAIM_POLICY_PASS_SUMMARY, CLAIM_POLICY_FAIL, CLAIM_PROPOSAL, CLAIM_BINDING_CONSTRAINT, CLAIM_OBJECTION_OPEN, CLAIM_OBJECTION_ANSWERED, CLAIM_MISSING_EVIDENCE.
- `RULE_CODES`: the 14 ids in `config/policy/lending_policy_v1.yaml` (POL-AMT-001, POL-TEN-001, POL-DSCR-001, POL-BNC-001, POL-KYC-001, POL-UDY-001, POL-SEC-001, POL-RSK-001, POL-VIN-001, POL-BUR-001, POL-BUR-002, POL-REC-001, POL-CSH-001, POL-CON-001).
- `OBJECTION_CODES` (Challenger): see `docs/architecture/challenger/challenger_design.md` section 2 (checklist item ids double as codes).
- Prompt ids: `challenger_critique`, `cam_reword`, `doc_type_guess`.
- Policy facts that are not metrics (`SECTOR_CODE`, `BUSINESS_AGE_MONTHS`, `BUREAU_SCORE`, `BUREAU_AGE_DAYS`, `INFLOW_CONCENTRATION`, `RISK_GRADE_AVAILABLE`) are built by the Policy agent from parsed docs; only `INFLOW_CONCENTRATION` is a request for Sathwik's metrics (see item 10).

## 9. Error codes (ErrorSpec: http_status, retryable)
E-LLM-001 unreachable (retryable), 002 timeout (retryable), 003 model missing, 004 schema invalid after one re-ask, 005 over budget, 006 empty output, 007 input too long. E-POL-001 invalid file, 002 duplicate id, 003 unknown fact, 004 unsatisfiable range, 005 type/operator mismatch, 006 HARD rule with on_unknown not FAIL, 007 size/count limit, 008 bad section. All E-POL are non-retryable. Already defined in code (`kernel/policy/errors.py`, `llm/draft_types.py`).

## 10. Interface needs from other owners (Nikhil relays)
- **Sathwik / FormulaPort (v0.2.1 shapes accepted):** I use `EmiAmortReq`, `MaxPrincipalReq`, `DscrEmiCapacityReq`, `DscrReq`. Ask: confirm that `DSCR_PROFORMA` is computed by Structuring through `DscrReq`; metric `INFLOW_CONCENTRATION` (RATIO, top counterparty share of inflows); confirm `BOUNCE_COUNT` is over the last 6 months (else I add a period fact).
- **Rishith / scorecard:** risk grade A to E readable from `get_risk_assessment`; `RISK_GRADE_AVAILABLE` = grade exists.
- **Hansika / parsers:** which fields give `SECTOR_CODE` (Udyam NIC activity), `BUSINESS_AGE_MONTHS` (Udyam/ITR incorporation date), `BUREAU_SCORE`, `BUREAU_AGE_DAYS` (report date vs `Clock.now()`), `KYC_MATCH`, `UDYAM_VALID`.

## 11. Config values (`config/app.yaml`, Nikhil adds)
`cam.max_deleted_ratio_pct: 20`, `challenger.near_limit_pct: 10`, `challenger.stale_bureau_days: 90` (synthetic assumption, must equal policy POL-BUR-002 or be read from it), `cam.max_sentence_chars: 600`, and later `llm.models.{small,large}` with digests (Week 3). All starting values, to be tuned.

## 12. CaseReader additions
`policy_results()`, `proposals()`, `cam_versions()` (current run). Needed by CAM Writer (policy and proposal claims) and the post-CAM Challenger check.

## Who else is affected
Nikhil (all types, store write paths), Sathwik (FormulaPort, metrics), Rishith (CAM/objection display), Hansika (parsed fields).

## Nikhil's decision (accepted / changed / rejected) and date
_pending_
