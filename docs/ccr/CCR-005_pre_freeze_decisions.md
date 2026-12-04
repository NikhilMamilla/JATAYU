# CCR-005: pre-freeze decisions

Drafted Thu 3 Dec 2026 (night), Nikhil's session. **Status: ACCEPTED** (decided Thu 3 Dec 2026,
Nikhil). Note on convention: existing CCR decision files live under
`docs/contracts/decisions/`; this one is at the path given for this task,
`docs/ccr/CCR-005_pre_freeze_decisions.md`, which is a new location.

Items 5a, the `E-SYS-003` and `E-API-009` error codes, and the `policy_hash` docstring land
together in one PR, `feat/contracts-0.2.5` (`CONTRACT_VERSION` 0.2.5). The `A_clean` generator
fix (item 1) lands in a separate PR. Items 5b, 5e, 5f, 5g and the policy-bundle wiring (item 4)
are Week 2 work, recorded here, not built in either PR.

Request 5d (the `start_run` race guard) is not in this file — it is already done, PR #39.

## 1. Sathwik's request #4: `A_clean` fails its own DSCR_PROFORMA HARD rule

**Question:** is this a label problem, a policy problem, or a generator problem?

**What I checked:** `synthetic/scenarios/clean.py` sets `requested_amount_paise=200_000_000`
(Rs 20,00,000) over `tenure_months=36`; the scenario's label range is for plain `DSCR` (1.30-1.40,
which it clears). `config/policy/lending_policy_v1.yaml`'s HARD rule is on `DSCR_PROFORMA`
(`POL-5.1`, threshold `1.25`, marked ASSUMPTION). Sathwik's own numbers (request #4) show
`DSCR_PROFORMA` at 0.9231 with a 0% rate and 0.8706 at an assumed 12% for this amount and
tenure — nowhere near 1.25, or even 1.0, at any realistic rate. This is not a borderline
threshold dispute; the requested amount is simply too large for this applicant's PAT to clear
any plausible proforma threshold.

**Original decision (3 Dec 2026), withdrawn:** lower `requested_amount_paise` in the generator,
targeting `DSCR_PROFORMA` at least 1.40. Withdrawn 4 Dec 2026 — with the scenario's constants
the plain `DSCR` is only 1.3333 even with no new loan at all, so no realistic loan amount can
reach 1.40 by this lever alone.

**Decision (revised 4 Dec 2026):** keep the request at Rs 20,00,000 over 36 months. Change the
scenario's existing obligations instead: lower `CURRENT_MATURITIES_PAISE` (Rs 10,00,000 to
Rs 1,00,000) so plain DSCR is 3.3333 and DSCR_PROFORMA at an assumed 12 percent is 1.4315,
clearing the 1.25 HARD threshold (`POL-5.1`) with headroom.

PAT, depreciation, finance cost, the loan request, the policy and the contracts are not
changed.

**Re-checked:** label ranges for DSCR (A and C updated from 1.3000-1.4000 to 3.3000-3.4000),
ITR-to-bank reconciliation (unchanged inputs), scenario C (imports A's constants), Sathwik's
dry run (0 mismatches), synthetic, finance, cash_flow and benchmark tests.

**Done in a separate PR** (`A_clean` generator fix), not in this one.

**Follow-ups:** Sathwik regenerates `scenario_dryrun.md` and updates his request #4 text;
Rishith reruns the scorecard and updates the `spike_verdicts.md` line about A and C DSCR.

**Cost:** generator + label edit only, no contract or policy change, re-run the synthetic
determinism/balance tests. Low cost, no ripple.

## 2. Rishith's requests 5a, 5b, 5e, 5f, 5g

(5c is DONE; 5d is covered by PR #39 and excluded from this file, per instruction.)

- **5a — ACCEPTED, pre-freeze.** Contract field `CaseRecord.applicant_name`, filled from a
  sanitised name, not the raw one — the same control/bidi-override stripping principle
  CCR-001 J1 established for document display names, applied to the officer-entered applicant
  name (store cannot import `ingestion.validate.filename` directly — layering — so this is its
  own small sanitiser following the same approach). Lands in `feat/contracts-0.2.5`.
- **5b — ACCEPTED, Week 2, mine.** `list_cases`/`count_cases` with `status`/`limit`/`offset`: a
  real `WHERE status = ?` with `LIMIT`/`OFFSET` replaces the adapter's Python-side paging.
- **5e — ACCEPTED, Week 2, mine.** `list_status_history`: needs the history actually stored (a
  migration), not just a new read function — a real schema change, unlike 5b/5f.
- **5f — ACCEPTED, Week 2, mine.** `list_audit`/`count_audit` with `action` filtering and a
  total, same shape as 5b.
- **5g — ACCEPTED, Week 2, mine.** `answer_objection` checks the objection belongs to the
  case's current run inside its own transaction, and puts `case_id`/`run_no` on the
  `OBJECTION_ANSWERED` audit event. Answering an objection does **not** bump `case_version` —
  confirmed: a decision built before the answer still matching after it is already relied on
  (E-DEC-007 forces a reason regardless), and bumping would force an extra reload on every
  answer for no safety gain.

## 3. `policy_hash` definition

**Question:** `kernel.policy.hash.policy_hash` hashes the canonical JSON of Saket's *internal*
`kernel.policy.schema.PolicyBundle` (verified by reading `hash.py` directly) and the adapter
carries that value through unchanged into the contract `PolicyBundle`
(`kernel/policy/contract_adapter.py::to_contract_bundle`, locked in by `test_t_pol_103`).
`contracts/policy.py`'s own docstring, read literally, says the hash is "of the canonical JSON
of the VALIDATED `PolicyBundle`" without saying *which* bundle shape — which a reader of that
file alone would reasonably take to mean the contract-shaped one it documents.

**Options:**
1. **Keep hashing the internal bundle, carry it through unchanged** (current code). Clarify
   `contracts/policy.py`'s docstring to say explicitly "the internal, pre-adapter bundle the
   policy loader validates — not a hash of this contract type's own canonical JSON". Cost:
   near zero — a docstring edit, no code or test change, already covered by `test_t_pol_103`.
   Downside: a consumer who naively re-hashes the contract-shaped `PolicyBundle` to verify
   `policy_hash` would get a mismatch; nothing in the codebase does that today, so this is a
   latent trap for later code, not a live bug.
2. **Hash the canonical contract-shaped bundle instead.** Correctness upside: any consumer
   holding only the contract type could independently verify the hash. Cost: real — the
   contract `PolicyBundle` requires `policy_hash` as a field, so building it would need a
   placeholder-then-rehash-then-rebuild step (the same trick `hash.py` already uses for the
   internal bundle, just one layer further out); new code, new or changed tests, four days
   before the freeze.

**Decision: option 1.** Docstring only, in `contracts/policy.py`; no code or test change.
Lands in `feat/contracts-0.2.5`. Week 2 revisit (option 2) if the project later wants
independent verification without the kernel/adapter boundary — owner then Saket.

## 4. Policy bundle wiring at worker start

**Decision: Week 2, mine.** Recorded, not re-investigated this block — the Policy agent's
default `run` stays an honest stub, `POLICY_BUNDLE_NOT_WIRED`, until then.

## 5. Rehydration `ValidationError` after the freeze

**Question:** when a stored record no longer validates against the (post-freeze) contract
schema on read, what error code and retry semantics?

**What exists:** `E-SYS-001` (500, `retryable=True`, "Something went wrong on the server") is
the only generic server-fault code, and it is wrong here — retrying a read of data that will
never parse under the current schema cannot succeed; this is a data-integrity fault, not a
transient one.

**Decision: add `E-SYS-003`** (500, `retryable=False`, `message_key="sys.rehydration_invalid"`,
"Stored data could not be read under the current schema."). In all three places
(`contracts/errors.py`'s `ERROR_CATALOGUE`, `api/errors.py`'s mirror, `api/schemas.py`'s
`ErrorCode` literal); the existing T-API-28/29 drift tests cover it automatically once all
three agree. No raise site yet — catalogue completeness only, same pattern as `E-ING-*`/
`E-LLM-*`/`E-POL-*`.

**Also accepted: Rishith's request #8.** `E-API-009`, HTTP 409, `retryable=False`,
`message_key="api.username_taken"`, same three places. No raise site yet either (the admin
user-creation path is not built). Both land in `feat/contracts-0.2.5`.
