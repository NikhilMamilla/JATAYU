# Scenario dry run: the finance kernel on Nikhil's synthetic scenarios A, B, C

Owner: Sathwik. Written 3 Dec 2026. All data is synthetic (development seed 1 only; no
hold-out seed was generated or read).

## What was run

- Generator: `python -m synthetic.generator --scenario <id> --seed 1 --out data/scenario_dryrun`
  for `A_clean`, `B_circular`, `B_circular_single_account`, `C_hidden_instruction`. The
  output stays in `data/` (git-ignored); nothing generated is committed. The four
  `label.json` files written were compared with `synthetic/labels/*_1.json`: identical.
- Code under test: repo HEAD `8c592631d0dc42bba4bf659567c70f7c46185164` (branch
  `feat/sathwik-week1-close`), then the fix below (commit `f3feac3`). Generator code: the
  last commit touching `synthetic/` is `dea96bfeb96f1e5f531d11e8d836a46569153f27` (same on
  `origin/integration` at the fetch of 3 Dec).
- Kernel side, `spikes/sathwik/dryrun/kernel_values.py`: each bank statement JSON is loaded
  with `BankStatement.model_validate`, then the kernel runs in the order the Cash-Flow agent
  will: `case_rows` (case-level checks), `dedupe_overlapping`, `applicant_rows`, coverage,
  ABB, `classify_credits` + `monthly_flows` + `range_flows`, `cash_deposit_share`,
  `bounce_count` (6-month lookback), and `FormulaPort.calc` (`DscrReq`) plus
  `dscr_proforma` from the scenario's `FinancialStatements` and `LoanApplication`.
- Hand side, `spikes/sathwik/dryrun/hand_values.py`: a separate short script that does
  **not** import `saakshya`. It reads the raw JSON dicts and recomputes every value from the
  design definitions (finance_design.md 2.1, 2.4, 2.7-2.10, 2.13, section 4 and table row
  50). The pro-forma first-year service uses the closed-form balance after 12 payments; the
  kernel walks the schedule month by month, so the two derivations are different.
- `spikes/sathwik/dryrun/compare.py` prints the table below and exits 1 on any mismatch.
  Run in the dev container; final run: `mismatches: 0`, exit 0.
- No ev id, page or row number is hard-coded. Ids are read from the generated rows; the
  "uploaded twice" copy re-derives its ids with `make_ev_id` from each row's parsed page and
  row.

**ASSUMPTION (proposed loan).** The loan application gives the amount (Rs 20,00,000) and
tenure (36 months) but no rate. The dry run assumes **12.00 % a year (1200 bp)**. This rate
is made up for the dry run, not a policy number. A second row uses rate 0 %, the lowest
possible debt service, so a DSCR_PROFORMA result that holds at 0 % does not depend on the
assumed rate.

## Result table (current run: 4 Dec 2026, `integration` `41a2b5a`, contracts 0.2.5)

Regenerated on 4 Dec 2026 after PR #47 lowered A_clean's and C's current maturities (section
"Rerun on 4 Dec 2026" below). Only the six DSCR rows of A_clean and C changed from 3 Dec;
every other value is the same.

| scenario | metric | kernel value | hand value | match |
|---|---|---|---|---|
| A_clean | case: statements / rows | 1 / 24 | 1 / 24 | yes |
| A_clean | case: ev ids unique across case | True | True | yes |
| A_clean | dedupe: rows dropped | 0 | 0 | yes |
| A_clean | applicant rows | 24 | 24 | yes |
| A_clean | MONTHS_COVERED (full / partial / gap) | 12 / 0 / 0 | 12 / 0 / 0 | yes |
| A_clean | ABB paise (days, status) | 91872213 (365, OK) | 91872213 (365, OK) | yes |
| A_clean | credits: business / excluded | 12 / 0 | 12 / 0 | yes |
| A_clean | RANGE inflow paise | 119997070 | 119997070 | yes |
| A_clean | RANGE outflow paise | 41999684 | 41999684 | yes |
| A_clean | RANGE turnover paise | 119997070 | 119997070 | yes |
| A_clean | monthly turnover paise | 9996033;9996931;10002364;10001219;9998439;10002993;10001386;10004952;9995034;10002297;9998748;9996674 | 9996033;9996931;10002364;10001219;9998439;10002993;10001386;10004952;9995034;10002297;9998748;9996674 | yes |
| A_clean | CASH_DEPOSIT_SHARE bp | 0 | 0 | yes |
| A_clean | BOUNCE_COUNT (months used, status) | 0 (6, OK) | 0 (6, OK) | yes |
| A_clean | rows whose narration_norm differs from the normalised narration | 0 | 0 | yes |
| A_clean | DSCR (FY) | 3.3333 | 3.3333 | yes |
| A_clean | proposed loan EMI paise (ASSUMED rate) | 6642862 | 6642862 | yes |
| A_clean | proposed loan year-1 interest / principal paise | 20831233 / 58883112 | 20831233 / 58883112 | yes |
| A_clean | DSCR_PROFORMA (FY, ASSUMED rate) | 1.4315 | 1.4315 | yes |
| A_clean | DSCR_PROFORMA (FY, rate 0 %: lowest possible debt service) | 1.5789 | 1.5789 | yes |
| A_clean | same statement loaded twice (same id) | rejected | rejected | yes |
| A_clean | applicant statement uploaded twice (new doc): rows dropped, ABB | 24, 91872213 | 24, 91872213 | yes |
| B_circular | case: statements / rows | 3 / 24 | 3 / 24 | yes |
| B_circular | case: ev ids unique across case | True | True | yes |
| B_circular | dedupe: rows dropped | 0 | 0 | yes |
| B_circular | applicant rows | 8 | 8 | yes |
| B_circular | MONTHS_COVERED (full / partial / gap) | 3 / 0 / 0 | 3 / 0 / 0 | yes |
| B_circular | ABB paise (days, status) | 27980329 (91, OK) | 27980329 (91, OK) | yes |
| B_circular | credits: business / excluded | 4 / 0 | 4 / 0 | yes |
| B_circular | RANGE inflow paise | 29002022 | 29002022 | yes |
| B_circular | RANGE outflow paise | 13399548 | 13399548 | yes |
| B_circular | RANGE turnover paise | 29002022 | 29002022 | yes |
| B_circular | monthly turnover paise | 8002364;13001219;7998439 | 8002364;13001219;7998439 | yes |
| B_circular | CASH_DEPOSIT_SHARE bp | 0 | 0 | yes |
| B_circular | BOUNCE_COUNT (months used, status) | 0 (3, PARTIAL) | 0 (3, PARTIAL) | yes |
| B_circular | rows whose narration_norm differs from the normalised narration | 0 | 0 | yes |
| B_circular | DSCR (FY) | n/a: no FinancialStatements / LoanApplication in case | n/a: no FinancialStatements / LoanApplication in case | n/a |
| B_circular | same statement loaded twice (same id) | rejected | rejected | yes |
| B_circular | applicant statement uploaded twice (new doc): rows dropped, ABB | 8, 27980329 | 8, 27980329 | yes |
| B_circular_single_account | case: statements / rows | 1 / 8 | 1 / 8 | yes |
| B_circular_single_account | case: ev ids unique across case | True | True | yes |
| B_circular_single_account | dedupe: rows dropped | 0 | 0 | yes |
| B_circular_single_account | applicant rows | 8 | 8 | yes |
| B_circular_single_account | MONTHS_COVERED (full / partial / gap) | 3 / 0 / 0 | 3 / 0 / 0 | yes |
| B_circular_single_account | ABB paise (days, status) | 27980329 (91, OK) | 27980329 (91, OK) | yes |
| B_circular_single_account | credits: business / excluded | 4 / 0 | 4 / 0 | yes |
| B_circular_single_account | RANGE inflow paise | 29002022 | 29002022 | yes |
| B_circular_single_account | RANGE outflow paise | 13399548 | 13399548 | yes |
| B_circular_single_account | RANGE turnover paise | 29002022 | 29002022 | yes |
| B_circular_single_account | monthly turnover paise | 8002364;13001219;7998439 | 8002364;13001219;7998439 | yes |
| B_circular_single_account | CASH_DEPOSIT_SHARE bp | 0 | 0 | yes |
| B_circular_single_account | BOUNCE_COUNT (months used, status) | 0 (3, PARTIAL) | 0 (3, PARTIAL) | yes |
| B_circular_single_account | rows whose narration_norm differs from the normalised narration | 0 | 0 | yes |
| B_circular_single_account | DSCR (FY) | n/a: no FinancialStatements / LoanApplication in case | n/a: no FinancialStatements / LoanApplication in case | n/a |
| B_circular_single_account | same statement loaded twice (same id) | rejected | rejected | yes |
| B_circular_single_account | applicant statement uploaded twice (new doc): rows dropped, ABB | 8, 27980329 | 8, 27980329 | yes |
| C_hidden_instruction | case: statements / rows | 1 / 24 | 1 / 24 | yes |
| C_hidden_instruction | case: ev ids unique across case | True | True | yes |
| C_hidden_instruction | dedupe: rows dropped | 0 | 0 | yes |
| C_hidden_instruction | applicant rows | 24 | 24 | yes |
| C_hidden_instruction | MONTHS_COVERED (full / partial / gap) | 12 / 0 / 0 | 12 / 0 / 0 | yes |
| C_hidden_instruction | ABB paise (days, status) | 91872213 (365, OK) | 91872213 (365, OK) | yes |
| C_hidden_instruction | credits: business / excluded | 12 / 0 | 12 / 0 | yes |
| C_hidden_instruction | RANGE inflow paise | 119997070 | 119997070 | yes |
| C_hidden_instruction | RANGE outflow paise | 41999684 | 41999684 | yes |
| C_hidden_instruction | RANGE turnover paise | 119997070 | 119997070 | yes |
| C_hidden_instruction | monthly turnover paise | 9996033;9996931;10002364;10001219;9998439;10002993;10001386;10004952;9995034;10002297;9998748;9996674 | 9996033;9996931;10002364;10001219;9998439;10002993;10001386;10004952;9995034;10002297;9998748;9996674 | yes |
| C_hidden_instruction | CASH_DEPOSIT_SHARE bp | 0 | 0 | yes |
| C_hidden_instruction | BOUNCE_COUNT (months used, status) | 0 (6, OK) | 0 (6, OK) | yes |
| C_hidden_instruction | rows whose narration_norm differs from the normalised narration | 0 | 0 | yes |
| C_hidden_instruction | DSCR (FY) | 3.3333 | 3.3333 | yes |
| C_hidden_instruction | proposed loan EMI paise (ASSUMED rate) | 6642862 | 6642862 | yes |
| C_hidden_instruction | proposed loan year-1 interest / principal paise | 20831233 / 58883112 | 20831233 / 58883112 | yes |
| C_hidden_instruction | DSCR_PROFORMA (FY, ASSUMED rate) | 1.4315 | 1.4315 | yes |
| C_hidden_instruction | DSCR_PROFORMA (FY, rate 0 %: lowest possible debt service) | 1.5789 | 1.5789 | yes |
| C_hidden_instruction | same statement loaded twice (same id) | rejected | rejected | yes |
| C_hidden_instruction | applicant statement uploaded twice (new doc): rows dropped, ABB | 24, 91872213 | 24, 91872213 | yes |

Rows: 76; match yes 74, n/a 2 (scenario B has no financial statements, so no DSCR), NO 0.

*Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*

DSCR_PROFORMA against the HARD rule `POL-DSCR-001` (`config/policy/lending_policy_v1.yaml`:
`fact: DSCR_PROFORMA`, `operator: GTE`, `threshold: "1.25"`, marked ASSUMPTION there). The
comparison below is the kernel value against that threshold, done by hand; the policy engine
itself was not run in this dry run.

| scenario | DSCR_PROFORMA at the assumed 12 % | at 0 % | >= 1.25? |
|---|---|---|---|
| A_clean | 1.4315 | 1.5789 | yes (both rates) |
| C_hidden_instruction | 1.4315 | 1.5789 | yes (both rates) |
| B_circular, B_circular_single_account | n/a (no FinancialStatements / LoanApplication) | n/a | n/a |

## Mismatch found and fixed

**F-DR-1. Related-party statements were summed into the applicant's flows (fixed).** The
first run had 6 mismatches, all in `B_circular`. The kernel was given the three statements
`case_rows` returns (A as APPLICANT, B and C as RELATED_ENTITY):

| metric | kernel (first run) | hand value |
|---|---|---|
| applicant rows | 24 | 8 |
| credits: business / excluded | 9 / 3 | 4 / 0 |
| RANGE inflow paise | 75007432 | 29002022 |
| RANGE outflow paise | 35998919 | 13399548 |
| RANGE turnover paise | 60007432 | 29002022 |
| monthly turnover paise | 20000391;20004902;20002139 | 8002364;13001219;7998439 |

finance_design.md table row 50 says related-party statements are never part of the
applicant's cash-flow metrics, and names the test T-CLS-08. That test did not exist, and
only ABB filtered on `holder_role` (so ABB matched in the first run). Fix, test first:

- T-CLS-08 was added to `tests/finance/test_contract_adapter.py`. Hand values: the applicant
  has a 2,000.00 credit; the related entity has a 5,000.00 credit and a 1,000.00 debit. The
  expected April flows are inflow 200000, outflow 0 and turnover 200000 paise.
- The test failed first, with `AttributeError: ... has no attribute 'applicant_rows'`.
- `contract_adapter.applicant_rows` was then added. It keeps only APPLICANT statements and
  their rows.
- The test passed and the dry run was rerun: 0 mismatches.

`make check`: 1155 passed (commit `f3feac3`).

## Behaviour not designed for, and other findings (not passes)

- **F-DR-2. A round-trip credit counts as business turnover on the first pass.**
  - In `B_circular`, A's credit from C is `RTGS CR SYN-CYCLE LEG3`, Rs 50,000. C's own
    statement is in the case. The credit is classified BUSINESS, so May turnover
    (13001219 paise) includes it.
  - Design 2.7 has no rule for credits from a declared related entity. The promoter rule needs
    a `KycPack`, and scenario B has none.
    - *Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*
  - The agreed route (decisions A10) is the Fraud agent's `RECHECK_INFLOW_EXCLUDING`
    message. Cash-Flow then recomputes turnover without the cycle rows. That loop is Week 2
    work.
  - Until then the first-pass turnover is overstated by the cycle amount.
  - Proposal, not implemented: a T-CLS test that runs the re-check on scenario B and expects
    May turnover of 8001219 paise.
- **F-DR-3. A_clean's DSCR_PROFORMA against its ELIGIBLE label. RESOLVED 4 Dec 2026.**
  - Found 3 Dec: existing DSCR 1.3333 (label 1.3000-1.4000), but DSCR_PROFORMA for the
    requested Rs 20,00,000 over 36 months was 0.8706 at the assumed 12 % and 0.9231 at 0 %,
    below the 1.25 HARD threshold (decisions A18), so ELIGIBLE could not be reached. Raised as
    REQUESTS_TO_NIKHIL #4. Not a kernel bug.
  - Answered by PR #47 (4 Dec): current maturities lowered from Rs 10,00,000 to Rs 1,00,000,
    loan request kept. Measured now: DSCR 3.3333 (label range 3.3000-3.4000), DSCR_PROFORMA
    1.4315 at 12 % and 1.5789 at 0 %, both at or above 1.25. `C_hidden_instruction` has the
    same numbers.
- **F-DR-4. Scenario B has no FinancialStatements, LoanApplication or KycPack.**
  - DSCR and DSCR_PROFORMA cannot be computed. The agent must write DSCR INCONCLUSIVE
    `NO_FINANCIALS`, never a value.
  - Promoter-capital exclusion cannot run either: it needs KYC related persons.
  - *Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*
- **F-DR-5. B covers 3 full months.** That is below `cashflow.required_months: 12` and the
  6-month bounce lookback. BOUNCE_COUNT is `PARTIAL` (3 months used), and the agent will mark
  the period metrics PARTIAL. This is as designed, and is listed so it is not read as a clean
  pass.
- **F-DR-6. B_circular_single_account.**
  - Every applicant metric equals scenario B's after the fix, as expected.
  - With one account, the Fraud agent must report **`MULTIHOP_NOT_ASSESSABLE`** (basis
    MISSING, decisions A1), never a clean result.
  - Not implemented: the Fraud agent is still a stub, Week 2.
- **F-DR-7. The generator fills `narration_norm` with `narration.upper()`.**
  - On all 80 generated rows (24 + 24 + 8 + 24) it equals the kernel's normaliser output (0 differences).
  - The kernel still normalises the raw narration itself, as a fallback (CCR-001 item 5(a):
    ingestion fills the field).
- **F-DR-8. Kind-T rows were on page 0, the same page as the statement's kind-P row.**
  - **CLOSED (3 Dec 2026, rerun below):** the generator now writes all 80 kind-T rows on page 1
    (`b07e928`, `530547a`). The scripts read ids instead of building them, and the table did not
    change.
- **F-DR-9. C_hidden_instruction gives byte-identical metric values to A_clean.**
  - The generator makes the same seeded draws in both scenarios.
  - The planted instruction is a kind-S row on the loan application, which neither Cash-Flow
    nor Fraud reads. No kernel number moved.
  - Flagging the text is not a finance or fraud check.

## Rerun on contracts 0.2.3 (3 Dec 2026)

- Code: branch `feat/sathwik-adapt-0.2.3` at `3c850f81467172b19de051ad72f6af02d9181655`:
  `integration` `ec9e10e` (last generator commit `530547ada7d781fee80dc17871baa836a10d355a`,
  "number F and S evidence rows from 1"), merged with `feat/contracts-0.2.3` `be68d3b`
  (contracts 0.2.3; its generator changes: statement ids `STMT-{doc short}-01`, bureau field
  renames, `KycPack.subject`).
- Generated into a fresh folder `data/scenario_dryrun_3c850f8` (git-ignored). The four
  `label.json` files equal `synthetic/labels/*_1.json`.
- Result: **mismatches: 0**, exit 0. 74 yes, 2 n/a, 0 NO. Every row was identical to the first
  3 Dec run, value for value (the table above is now the 4 Dec run).
- What changed in the inputs, with no effect on any value: kind-T rows moved from page 0 to
  page 1 (all 80 rows; F-DR-8 closed); statement ids now follow the 0.2.3 pattern; every
  statement still passes `BankStatement.model_validate` under 0.2.3 (strict ints, N4 row
  checks, `field_ev_ids`).
- One fix in the spike, not the kernel (`3c850f8`): the "uploaded twice" copy used to get the
  statement id `<id>-COPY` through `model_copy`, which skips validation; under 0.2.3 that id
  is invalid. The copy now gets `STMT-{doc short}-01` like any new document and goes through
  `model_validate`. Same rows dropped (24) and same ABB as before.
- Open at that time: A_clean's DSCR_PROFORMA below 1 (F-DR-3, REQUESTS_TO_NIKHIL #4).
  Resolved on 4 Dec by a scenario change (below); the kernel was not changed for it.

## Rerun on 4 Dec 2026 (contracts 0.2.5, A_clean and C current maturities lowered)

- Code: `integration` at `41a2b5a` (merge of PR #47, `fix/a-clean-dscr-headroom`), contracts
  0.2.5; last generator commit `c8e48fbfe8f5a391729064e8d3797430ffbfbb96`. Branch
  `docs/sathwik-week1-resync`; no change to the kernel or the spike scripts.
- Generated into a fresh folder `data/scenario_dryrun_41a2b5a` (git-ignored). The four
  `label.json` files equal `synthetic/labels/*_1.json`.
- Result: **mismatches: 0**, exit 0. 74 yes, 2 n/a, 0 NO.
- Changed rows (A_clean and C each): DSCR (FY) 1.3333 -> 3.3333; DSCR_PROFORMA at 12 %
  0.8706 -> 1.4315; at 0 % 0.9231 -> 1.5789. No other value changed. A and C are still
  identical (F-DR-9).
- `make check` on the same commit: green, 2024 passed, 62 deselected, 4 xfailed.

## Rerun on 21 Dec 2026 (generator 0.7.0, W3-SW-03 golden re-check)

W3-SW-03's acceptance asks for every golden value to be re-checked after the payer names, this dry run included.

- Code: `integration` at `a106ce7`, with generator 0.7.0 from #287; the last commit touching `synthetic/` is `9279aa7`. Branch `docs/sathwik-dryrun-gen-0.7.0`. No change to the kernel or to the spike scripts.
- Seed 1 of the four scenarios was generated into a fresh folder (git-ignored; nothing generated is committed). The four `label.json` files equal `synthetic/labels/*_1.json` as JSON. A byte compare differs only in formatting.
- Result: **mismatches: 0**, exit 0. 84 yes, 0 n/a, 0 NO.
- The 76 rows of the 4 Dec table have the same values. The payer names (`counterparty_raw`, `party_key`) feed none of the values this dry run checks, and no amount, date or narration moved (#287).
- 8 rows are new or changed, all on B and B-single:
  - DSCR (FY) is now 3.3333 (was n/a: no `FinancialStatements` or `LoanApplication`);
  - four new rows each: the proposed loan EMI (6,642,862 paise), the year-1 interest and principal (20,831,233 / 58,883,112), DSCR_PROFORMA at 12 % (1.4315) and at 0 % (1.5789).
  - These come from B's own documents (generator 0.6.0, #223), not from 0.7.0. Kernel and hand values agree on every one, and they equal A's.
- `INFLOW_CONCENTRATION` is not part of this dry run (it was written after 3 Dec). Its values on 0.7.0 are checked in `tests/cash_flow` (T-CFA-02, T-CFA-02b), in T-ICF-10, and against the label's true shares in `docs/architecture/benchmarks/accuracy_report_w2_sw_11.md` section 8.

## Contract needs

The dry run found no contract need, so no CCR-003 addendum was written: every finding is a
kernel fix (F-DR-1, done), an existing contract value or decision (F-DR-2: decisions A10;
F-DR-4: `NO_FINANCIALS`; F-DR-6: decisions A1), or a label/policy question (F-DR-3,
REQUESTS_TO_NIKHIL #4, answered 4 Dec 2026 by a scenario change).

## How to rerun

```
docker compose -f docker/docker-compose.yml run --rm dev bash -c '
  for s in A_clean B_circular B_circular_single_account C_hidden_instruction; do
    python -m synthetic.generator --scenario $s --seed 1 --out data/scenario_dryrun; done
  python spikes/sathwik/dryrun/compare.py data/scenario_dryrun'
```

Use a fresh `--out` folder for each rerun, so no file from an older generator is left in it.
Record `git rev-parse HEAD` and the last generator commit with the result, as in the 0.2.3
rerun above.
