# CCR-005: pre-freeze decisions

Drafted Thu 3 Dec 2026 (night), Nikhil's session, for Nikhil to decide. **Status: PROPOSED for
every item below** — nothing here is accepted; this file only lays out the question, the
options and a recommendation. Note on convention: existing CCR decision files live under
`docs/contracts/decisions/`; this one is at the path given for this task,
`docs/ccr/CCR-005_pre_freeze_decisions.md`, which is a new location.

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

**Recommendation: (a) — lower `requested_amount_paise` in the generator**, not (b) changing
`expected_outcome`, and not touching the policy threshold. A "clean" scenario (A_clean, and C
which copies its numbers) should be able to reach ELIGIBLE; a generator-problem fix keeps that
intent. I did not pick a specific new paise figure — Sathwik owns the DSCR_PROFORMA formula and
`clean.py`'s other derived numbers (PAT, current maturities); he should pick an amount that
clears 1.25 with headroom, consistent with the file's T-DSCR-01 worked example.

**Cost:** generator + label edit only, no contract or policy change, re-run the synthetic
determinism/balance tests. Low cost, no ripple.

## 2. Rishith's requests 5a, 5b, 5e, 5f, 5g

(5c is DONE; 5d is covered by PR #39 and excluded from this file, per instruction.)

- **5a** — `get_applicant_name`, or add `applicant_name` to `CaseRecord` (a contract change,
  CCR-004 A10): the case list cannot show the applicant today. **Recommendation:** the contract
  field (`CaseRecord.applicant_name`), not a separate store function — a UI list rendering a
  name belongs on the record it already reads, and a second lookup function for one field is
  more surface than the problem needs. **Cost:** an additive contract field, lands with the
  v1.0 freeze (Sun 6 Dec) rather than squeezed in before it; small store read-path change.
- **5b** — `list_cases`/`count_cases` with `status`/`limit`/`offset`: today the adapter pages
  through all cases 500 at a time and filters in Python. **Recommendation:** accept — a real
  `WHERE status = ?` with `LIMIT`/`OFFSET` is strictly less code than the workaround it
  replaces. **Cost:** small, bounded; Week 2, mine.
- **5e** — `list_status_history`: needs the history actually stored (a column on
  `CASE_STATUS_CHANGED` events, or a small table), not just a new read function.
  **Recommendation:** accept, but as a real Week 2 item, not a quick add — it is a schema
  change (migration), unlike 5b/5f which read what already exists. **Cost:** medium: new
  migration, backfill question for cases created before it lands.
- **5f** — `list_audit`/`count_audit` with `action` filtering and a total: today the adapter
  filters the newest 10,000 events in Python. **Recommendation:** accept — same shape as 5b,
  same low cost.
- **5g** — `answer_objection` should check the objection belongs to the case's current run
  inside its own transaction, and put `case_id`/`run_no` on the `OBJECTION_ANSWERED` audit
  event. **Recommendation:** accept both. On Rishith's open question (should answering bump
  `case_version`?): **keep the current behaviour — no bump.** A decision built before the
  answer still matching after it is already relied on (E-DEC-007 forces a reason regardless),
  and bumping would force an extra reload on every answer for no safety gain I can see. **Cost:**
  low; the run-ownership check and the two audit fields are both additive to the existing
  function.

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

**Recommendation:** option 1. The actual values never leave the kernel/adapter boundary today,
and the risk option 2 is protecting against is hypothetical. Owner if accepted: Nikhil
(docstring only); Week 2 if the project later wants independent verification (option 2),
owner then Saket (he owns `kernel/policy`).

## 4. Policy bundle wiring at worker start

Recorded, not re-investigated: this is Nikhil's own Week 2 item (the Policy agent's default
`run` is today an honest stub, `POLICY_BUNDLE_NOT_WIRED`, per Saket's Week 1 report). No
decision needed here beyond confirming it stays on that list.

## 5. Rehydration `ValidationError` after the freeze

**Question:** when a stored record no longer validates against the (post-freeze) contract
schema on read, what error code and retry semantics?

**What exists:** `E-SYS-001` (500, `retryable=True`, "Something went wrong on the server") is
the only generic server-fault code, and it is wrong here — retrying a read of data that will
never parse under the current schema cannot succeed; this is a data-integrity fault, not a
transient one.

**Recommendation:** add **`E-SYS-003`** (500, `retryable=False`, message along the lines of
"Stored data could not be read under the current schema."). Add it in all three places
(`contracts/errors.py`'s `ERROR_CATALOGUE`, `api/errors.py`'s mirror, `api/schemas.py`'s
`ErrorCode` literal) with the existing T-API-29 drift test extended to cover it, exactly like
request 5d's pattern for a new code — not implemented here, since this is a decision file, not
an implementation.

**Cost:** low; one new catalogue entry plus the three-site consistency test. No behaviour
changes until rehydration code that would raise it actually exists.
