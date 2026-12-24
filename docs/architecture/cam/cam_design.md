# CAM Writer design and verifier (Saket)

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.
Status: verifier core IMPLEMENTED and tested (`agents/cam_writer/verifier.py`, `lexicon.py`; T-CAM-01..55, 100% line+branch coverage). Claim builder, planner and agent: PLANNED (stub marker).

## 1. Flow
claim builder (pure code) -> `Claim` list -> section planner -> per section: LLM reword with placeholders OR template -> **verifier** -> keep or delete -> assemble `CamVersion` with `cam_hash` -> insufficient-evidence handling. LLM down: every section from templates (`fallback_used=True`).

## 2. Sections
Applicant and request; Documents reviewed (counts, missing); Cash-flow; Integrity and fraud findings (with transaction ids); Credit risk; Policy compliance (every rule pass/fail/unknown); Proposed structure and scenarios; Challenger objections and officer answers; Insufficient-evidence items; Limitations (synthetic data, decision support only).

## 3. Claim catalogue (starter; extend by CCR)
A claim is built only if all its evidence resolves; otherwise `CLAIM_MISSING_EVIDENCE` (basis MISSING) is emitted. Template text has no numerals; all figures are `{{PLACEHOLDERS}}` filled by code with Nikhil's formatters.
| claim_code | params / placeholders | evidence | from | template (plain English) |
|---|---|---|---|---|
| CLAIM_REQUESTED_AMOUNT | AMOUNT (PAISE), TENURE (COUNT) | application fields | Intake | The business asked for {{AMOUNT}} over {{TENURE}} months. |
| CLAIM_ABB | ABB (PAISE) | metric ABB ev ids | Cash-Flow | The average bank balance is {{ABB}}. |
| CLAIM_INFLOW_TREND | AVG_TURNOVER (PAISE) | metric ev ids | Cash-Flow | On average, {{AVG_TURNOVER}} comes in each month. |
| CLAIM_CASH_SHARE | CASH_SHARE (RATIO) | metric ev ids | Cash-Flow | The share of deposits made in cash is {{CASH_SHARE}}. |
| CLAIM_BOUNCES | BOUNCES (COUNT) | txn ev ids | Cash-Flow | Returned cheques and mandates in the review period: {{BOUNCES}}. |
| CLAIM_DSCR | DSCR (RATIO) | metric ev ids | Cash-Flow | Before this loan, the cash covers the debt {{DSCR}} times. |
| CLAIM_GST_BANK_RECON | RATIO (RATIO) | metric ev ids | Fraud | Money received in the bank is {{RATIO}} times the sales in the GST return. |
| CLAIM_FRAUD_FLAG (one per finding) | CODE (TEXT), TXN_COUNT (COUNT) | the finding's txn ev ids | Fraud | The fraud checks found {{CODE}}. It rests on {{TXN_COUNT}} rows, which can be opened here. |
| CLAIM_NO_FRAUD_SIGNALS | none | check-ran evidence; **only when the checks ran** | Fraud | No fraud signals were raised by the checks that ran. |
| CLAIM_RISK_GRADE | GRADE (TEXT) | risk assessment ev ids | Credit Risk | The risk grade is {{GRADE}}. |
| CLAIM_POLICY_PASS_SUMMARY | PASS_COUNT (COUNT), TOTAL (COUNT) | rule input ev ids | Policy | {{PASS_COUNT}} of {{TOTAL}} policy rules passed. |
| CLAIM_POLICY_FAIL (one per failed rule) | RULE (TEXT), OBSERVED (TEXT), LIMIT (TEXT) | rule input ev ids | Policy | The rule "{{RULE}}" did not pass: found {{OBSERVED}}, needed {{LIMIT}}. |
| CLAIM_PROPOSAL | AMOUNT, TENURE, EMI | proposal evidence | Structuring | **We recommend** that the officer consider {{AMOUNT}} over {{TENURE}} months with an installment of {{EMI}}. (only allow-listed decision-word claim). While a HARD objection is open: {{AMOUNT}} over {{TENURE}} months with an installment of {{EMI}} would fit the cash, but a hard rule did not pass, so this loan is blocked. It is not a recommendation. |
| CLAIM_BINDING_CONSTRAINT | CONSTRAINT (TEXT) | proposal evidence | Structuring | What limits the loan: {{CONSTRAINT}}. |
| CLAIM_OBJECTION_OPEN | CODE (TEXT) | objection ev ids | Challenger | Still open for the officer: {{CODE}}. |
| CLAIM_OBJECTION_ANSWERED | CODE (TEXT) | objection ev ids | Challenger | Answered in writing by the officer: {{CODE}}. |
| CLAIM_MISSING_EVIDENCE | WHAT (TEXT) | none (basis MISSING) | any | Not available: {{WHAT}}. |

## 4. Placeholders
Syntax `{{NAME}}`, `NAME` matches `^[A-Z][A-Z0-9_]{0,39}$`. Values are formatted by code (`format_inr`, ratio, date helpers); the LLM never formats. `render()` is single-pass, refuses values containing braces, and is idempotent.

## 5. LLM reword contract
Input: one section's claims (ids, templates, placeholder names; no numeric values). Output `list[{claim_ids, text_with_placeholders}]`. The model must keep every required placeholder exactly once and add no numerals, number words, currency, percentages, dates or ids. Anything else is deleted by the verifier.

## 6. Versioning
New `CamVersion` per run; officer comments never edit sentences; `deleted_count` and `total_candidate_sentences` stored; `cam_hash` via `compute_cam_hash`.

## 7. Insufficient evidence
If `deleted_count / total_candidate_sentences > cam.max_deleted_ratio_pct` (start 20 percent), add the "Insufficient evidence" section; the post-CAM Challenger raises a HIGH OVERRIDABLE objection.

## 8. Verifier (implemented): checks V1 to V8
| id | check | reason codes |
|---|---|---|
| V1 | at least one claim id, all exist | V1_NO_CLAIM, V1_UNKNOWN_CLAIM |
| V2 | sentence ev ids subset of the claims' union; non-empty unless all claims are MISSING-basis | V2_EV_NOT_SUBSET, V2_EV_EMPTY |
| V3 | each cited id resolves in THIS case; a resolver exception fails closed | V3_UNRESOLVED_EV, V3_RESOLVER_ERROR |
| V4 | placeholders used are declared; each declared one exactly once | V4_UNDECLARED / MISSING / DUPLICATE_PLACEHOLDER |
| V5 | no numerals (any script, fractions, Roman numeral characters), number words, currency, percent, month/weekday/quarter words outside placeholders | V5_NUMERAL, _NUMBER_WORD, _CURRENCY, _PERCENT, _DATE_WORD |
| V6 | no stray or malformed braces | V6_STRAY_BRACES |
| V7 | non-empty, <= 600 chars, ASCII letters/digits and a short punctuation set only, no decision words | V7_EMPTY, _TOO_LONG, _DISALLOWED_CHARS, _DECISION_WORD |
| V8 | no markup, links, entities in LLM-origin text | V8_MARKUP |
Any failure deletes the sentence; all failing codes are reported. **Decision-word allow-list:** only claim code `CLAIM_PROPOSAL` may contain approve/sanction/disburse stems, and then the sentence must also contain "recommend". Documented cost: the words "one", "first", "second" and month names (except "may") are banned in prose, so templates must avoid them. A bypass found while testing (Roman numeral character normalising to letters) was fixed by checking raw characters before normalisation; regression tests T-CAM-10.

**Rewrites (decided by Nikhil, 4 Dec 2026).** A CAM rewrite in the same run is a new `version_no`: the writer reads `CaseReader.cam_versions()` and uses `max existing + 1`; the highest `version_no` is current. The store raises on the same `version_no` with a different `cam_hash` and does nothing for the same hash.
