# Challenger design (Saket). Status: DESIGN only (stub marker exists)

> **SYNTHETIC.** Every policy number quoted in this document (limits, thresholds, rates, tenures, ratios, day counts) is an invented value from `config/policy/lending_policy_v1.yaml`. It is not any real lender's policy. Policy limits are enforced in code; the LLM never overrides a HARD rule.

## 1. Definition of CRITICAL (Approved by Nikhil, 3 Dec 2026)
An objection is CRITICAL if any of: (a) any HARD policy failure or UNKNOWN; (b) a CRITICAL-severity Fraud finding with transaction evidence; (c) an agent with status `failed`, or `inconclusive` on a mandatory metric (DSCR, reconciliation); (d) KYC identity mismatch (already HARD by decision B3); (e) confirmed tamper or hidden-instruction signal that affects a cited number. Everything else is at most HIGH.

**Condition set by Nikhil: the definition is a floor, not a ceiling.** Anything that makes `objection_blocks_approval` (`contracts/review.py`) true stays blocking regardless of the severity word on the objection. LLM-origin objections stay capped at MEDIUM and advisory (contracts 0.2.4, CCR-002 D5): they never block approval and never need an answer. Only deterministic (RULE-origin) objections block.

## 2. Layer 1: deterministic checklist (always runs; stable ids; ids double as objection codes)
| id | trigger | severity | blocker | route to | must cite | test |
|---|---|---|---|---|---|---|
| CHK_POLICY_HARD | any HARD result FAIL/UNKNOWN | CRITICAL | HARD | policy/structuring | rule input ev ids | T-CHL-01 |
| CHK_CRITICAL_FINDING | open finding severity CRITICAL | CRITICAL | HARD if tamper/KYC, else OVERRIDABLE | fraud | finding ev ids | T-CHL-02 |
| CHK_AGENT_FAILED | agent status failed | CRITICAL | HARD (code AGENT_FAILED, no ev ids) | that agent | none | T-CHL-03 |
| CHK_AGENT_INCONCLUSIVE | inconclusive on DSCR or recon | CRITICAL | HARD | that agent | metric ev ids | T-CHL-04 |
| CHK_GST_MISSING | MISSING_FILING / reconciliation inconclusive | CRITICAL | OVERRIDABLE (arch. section 9 item 5) | fraud/intake | missing-evidence ids | T-CHL-05 |
| CHK_FALLBACK_USED | any agent status fallback | LOW (visible) | OVERRIDABLE | n/a | llm call ids | T-CHL-06 |
| CHK_MISSING_MONTHS | metric PARTIAL | MEDIUM | OVERRIDABLE | cash_flow | metric ev ids | T-CHL-07 |
| CHK_STALE_BUREAU | BUREAU_AGE_DAYS > `challenger.stale_bureau_days` | MEDIUM | OVERRIDABLE | intake | bureau ev ids | T-CHL-08 |
| CHK_NEAR_LIMIT | HARD rule observed within `challenger.near_limit_pct` of threshold (integer maths on paise/bp, not floats) | MEDIUM | OVERRIDABLE | policy | rule ev ids | T-CHL-09 |
| CHK_CONTRADICTION | finding with basis CONTRADICTION | HIGH | OVERRIDABLE; HARD when a `BALANCE_BREAK` names a changed row of the applicant's bank statement | fraud | finding ev ids | T-CHL-10 |
| CHK_BINDING_NOT_REQUESTED | proposal binding constraint is not the requested amount | INFO | OVERRIDABLE | n/a | proposal id evidence | T-CHL-11 |
| CHK_SCAN_SIGNAL (CCR-008) | an OPEN Intake finding with code HIDDEN_TEXT, TAMPER_METADATA, ACTIVE_CONTENT or INJECTION_PHRASE at MEDIUM or HIGH; or an OPEN Intake EXTRACTION_FAILED finding whose `stage` is `SCAN` (a failed or incomplete scan). LOW and INFO raise nothing; CRITICAL stays CHK_CRITICAL_FINDING. Fixed text, no document text | the finding's (MEDIUM or HIGH) | OVERRIDABLE | intake | the finding's own evidence ids (none for a scan failure) | T-CHL-90 to 112 |

## 3. Post-CAM checklist (D13, checklist only, no LLM)
CAM coverage (every claim code needed for the recommendation present and cited); `deleted_count / total_candidate_sentences > cam.max_deleted_ratio_pct` gives `CHK_CAM_INSUFFICIENT_EVIDENCE` (HIGH, OVERRIDABLE); tripwire: any CAM number differing from the metric it cites (impossible by construction); open objections missing from the CAM.

## 4. Layer 2: LLM critique (optional, large model)
Inputs: claims and evidence ids only, never raw documents. Output schema `ChallengerCritique` = an object `{"items": [{code, severity, ev_ids[], text}, ...]}` (the contract's `LLMResult.parsed_json` must be a dict, so the list is wrapped). Post-processing: drop any objection whose ev_ids are not all in the supplied set (or empty); run the verifier-style text checks on the objection text (no numerals or number words, no decision words such as approve or sanction, no markup) and replace a failing text with a template summary built from the code (S5 smoke test, 2026-12-03: a 4B model wrote a number into an objection text that had a valid evidence id, and copied hostile narration into objection texts); force `origin=LLM`, severity <= MEDIUM, `OVERRIDABLE`, basis INFERRED (CCR-002 item 5); de-duplicate against checklist objections (same code and ev set); keep at most 5. LLM down: checklist only.

**Built (W3-SK-01, `agents/challenger/critique.py`).** Decisions made while building it:
- The model is shown one line per claim (code, severity, basis, agent, evidence ids). Finding summaries, shown values and params are left out, so document text can never reach the prompt.
- Structured output only (the 2026-12-15 live smoke showed text mode returns reasoning and is cut off). Prompt file: `llm/prompts/challenger_critique.v1.md`, tier LARGE.
- Item rules: the code must be exactly `LLM_ADVISORY` (an allowlist of one; every other code, registered or not, is refused, hardening item 21); severity must be one of CRITICAL, HIGH, MEDIUM, LOW, INFO (anything else drops the item) and is capped at MEDIUM; evidence ids must all be ids shown to the model; at most 20 items are read and 5 kept.
- Text rules: ASCII letters and plain punctuation only (so no digit of any script), no number, currency, percent or link word, no word starting approv, sanction, disburs, reject or declin, 300 characters at most. A failing text becomes the fixed sentence "A model-assisted review flagged a point for an officer to check."
- The text checks are a copy of the CAM verifier's lists, because agents may not import each other; a test fails if the CAM lexicon gains a word the copy lacks.
- The objection id includes the severity the model gave, so a different rating in round 2 is a new objection and never a material-field conflict in the store. LLM objections are not retired by `stale_objections` (it only touches RULE origin).
- Layer 2 is OFF by default: it runs only when the caller passes `make_run(..., critique=True)` and `ctx.llm` is set. Setting `ctx.llm` alone never turns it on. The graph passes `llm=None` today and the wiring PR must set the switch explicitly.
- A model item carries only `LLM_ADVISORY`, so a model objection can never share a code with, or shadow, any registered objection code. `LLM_ADVISORY` is not in `OBJECTION_CODES`; the contract needs no change because `Objection.code` is not validated against that set except for the no-evidence exemption, and every model item cites evidence. If Nikhil wants it registered, that is a one-line contract change request. Everything model-related, claims building included, is inside one guard. If the model is unusable, `missing` carries `LLM_CRITIQUE_UNAVAILABLE` and the checklist is untouched. A store refusal of a model objection is treated the same way.

## 5. Loop control
Max 2 rounds (`graph.max_challenger_rounds`). Unresolved objections stay OPEN, are printed in the CAM, and block approval per Nikhil's invariant (OPEN HARD always; OVERRIDABLE until answered).

## 6. Objection ids
Deterministic: hash of (case_id, run_no, code, sorted ev_ids, phase). Replays do not duplicate. The material fields (severity, blocker class, origin, status, phase) are also derived only from the checklist row and its inputs, never from time or an LLM, because the store raises when a re-raised objection differs in a material field and never overwrites a CLEARED objection with OPEN (Nikhil, 4 Dec; `REQUESTS_TO_NIKHIL.md` item 20). The same objection in round 2 must give the same id and the same material fields.

## 7. Tests planned
One per checklist row (trigger and non-trigger); near-limit boundary in integer maths; LLM objection with unknown ev id dropped; severity capped; dedupe; max 5; LLM down; post-CAM ratio boundary; ids stable across replays; hostile critique text.
