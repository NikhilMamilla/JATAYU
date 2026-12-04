# Policy engine and Policy agent design (Saket)

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.
Status: engine IMPLEMENTED and tested (Week 1). Policy agent PLANNED (stub marker only).
Code: `src/saakshya/kernel/policy/`. Policy file: `config/policy/lending_policy_v1.yaml` (synthetic). Tests: `tests/policy/` (T-POL-01..86).

## 1. Evaluation semantics (the single definition)
- Outcome per rule: PASS, FAIL, UNKNOWN. Reason: PASS, FAIL_THRESHOLD, UNKNOWN_FACT (missing/None), UNKNOWN_TYPE (wrong type: bool for a number, float, NaN/Infinity, int for a ratio, negative count, enum not matching `^[A-Z0-9_]{1,64}$`).
- **HARD + UNKNOWN is blocking, exactly like FAIL.** `blocking(results)` = every HARD result whose outcome is FAIL or UNKNOWN. SOFT + UNKNOWN follows `on_unknown`: FAIL gives outcome FAIL (reason stays UNKNOWN_*), WARN stays UNKNOWN. SOFT never blocks.
- Integers and Decimals compare exactly; LTE/GTE pass at equality; BETWEEN is inclusive; no rounding; no float ever reaches a comparison (floats are UNKNOWN_TYPE).
- Deterministic: results sorted by rule id. Total: `evaluate` never raises on odd facts.
- **Stricter wins:** two rules on one fact in the same direction are both judged; either HARD failure blocks. Contradictory sets (empty allowed region) are rejected at load.
- **Stages.** `PRE_STRUCTURING` rules read case facts. `PROPOSAL` rules (max amount, max tenure, the DSCR rule on `DSCR_PROFORMA`) read the structured proposal, which only exists after Structuring. Recommended flow (CCR-002 item 4, needs Nikhil): the Policy agent runs **twice**: pass 1 on PRE facts, then Structuring (writes the proposal and the metric `DSCR_PROFORMA` through `FormulaPort` with `DscrReq`), then pass 2 on the PROPOSAL rules, reading `CaseReader.proposals()`. Structuring also self-checks the PROPOSAL rules through `ctx.policy` to set `sanctionable`. This keeps `write_policy_results` bound to the POLICY writer. A proposal that fails a HARD PROPOSAL rule is still produced but `sanctionable=False`. A HARD INCONCLUSIVE metric (decision A12) evaluates UNKNOWN and fails.
- Open store question (CCR-002 item 4): `policy_results` is `INSERT OR IGNORE` on (case, run, rule), so re-evaluating a rule inside one run is silently dropped; either new `run_no` per re-run or an upsert.
- `DSCR_BANK_PROXY` can never satisfy a rule written for `DSCR_PROFORMA` (lookup by exact fact code; tested T-POL-77).

## 2. Loading and validation (fail closed)
`load_policy_from_text(text)` (text, never a path). Safe YAML only; rejects tags, anchors, aliases, duplicate keys, floats, dates, unknown keys, NUL, non-UTF-8 (bytes entry), empty, over 256 KB, over 200 rules. Validation: unique ids and patterns; fact in registry; operator valid for the fact type; threshold type matches (paise int, ratio string, enum pattern); BETWEEN ordered; HARD requires `on_unknown: FAIL`; clause_ref and rationale present; per-fact range satisfiability (int facts treat GT/LT as +/-1); pricing grades A to E with 100..5000 bps; structuring params positive, `min_ticket` a multiple of the rounding unit, max 3 scenarios, increasing tenures. Any fault raises `PolicyInvalid` (E-POL-001..008); **the worker must refuse to run**. `policy_hash` is over the validated bundle (comments/whitespace/order do not change it).

## 3. Fact-building table (Policy agent, Week 2)
| fact_code | type | source | stage |
|---|---|---|---|
| PROPOSED_AMOUNT, PROPOSED_TENURE_MONTHS | PAISE, COUNT | `LoanProposal` (Structuring output) | PROPOSAL |
| DSCR_PROFORMA | RATIO | Structuring via `FormulaPort` (`DscrReq`) | PROPOSAL |
| DSCR | RATIO | metric `DSCR` (informational) | PRE |
| BOUNCE_COUNT | COUNT | metric `BOUNCE_COUNT` (confirm 6-month window with Sathwik) | PRE |
| KYC_MATCH, UDYAM_VALID | BOOL | metrics of the same name (Rishith/Credit Risk) | PRE |
| RISK_GRADE_AVAILABLE | BOOL | `get_risk_assessment` is not None and not RISK_INCONCLUSIVE | PRE |
| SECTOR_CODE | ENUM | `UdyamRecord` activity code, upper-cased by the agent (Hansika to confirm field) | PRE |
| BUSINESS_AGE_MONTHS | COUNT | Udyam/ITR date vs `Clock.now()` (agent computes with integer months) | PRE |
| BUREAU_SCORE, BUREAU_AGE_DAYS | COUNT, DAYS | `BureauReport` (age = clock minus report date) | PRE |
| GST_BANK_MISMATCH_MEDIUM_PLUS | BOOL | exists a `GST_BANK_MISMATCH` finding with severity >= MEDIUM; None if reconciliation INCONCLUSIVE | PRE |
| CASH_DEPOSIT_SHARE | RATIO | metric | PRE |
| INFLOW_CONCENTRATION | RATIO | metric requested from Sathwik (CCR-002 item 10) | PRE |
A metric with status INCONCLUSIVE becomes `None`. ev ids for each fact are the metric/parsed-doc evidence ids.

## 4. Agent behaviour (Week 2)
Reads facts from `CaseReader`, calls `evaluate`, writes `PolicyResult`s (`AgentWriter.write_policy_results`), raises findings `POLICY_HARD_FAIL`, `POLICY_SOFT_FAIL`, `POLICY_UNKNOWN_FACT` (each citing input ev ids), returns the exceptions list. **No LLM:** `ctx.llm` must be `None`; a test asserts it is never touched. Invalid policy: worker refuses to start.

## 5. Known limits
All numbers in the YAML are invented assumptions. `BOUNCE_COUNT` window and the sector code list need confirmation. The engine has no "warn but pass" state beyond SOFT UNKNOWN.
