# CCR-006: `CFADS_ANNUAL` (and `DEBT_SERVICE_ANNUAL`) as Cash-Flow metric codes

Requested by: Saket (via board section 7, Structuring item 4, R-SK-02) and Sathwik (answer in `docs/architecture/finance/R-SK-02_metric_handover.md`, section 4). Drafted by Nikhil, Mon 7 Dec 2026. Needed by: Wed 9 Dec 2026 12:00 (Structuring needs the numbers).

**Status: PROPOSED. Not accepted. `contracts/` is not edited by this file.** Saket and Sathwik confirm or correct it on the board (R-NK-04); Nikhil then accepts, changes or rejects it below. Nothing under `src/saakshya/contracts/` changes until the line "Nikhil's decision" says ACCEPTED.

## What I need changed in contracts
Add two codes to `METRIC_CODES` in `src/saakshya/contracts/codes.py`:

| Code | Unit | Period | Writer | Meaning |
|---|---|---|---|---|
| `CFADS_ANNUAL` | PAISE (int, signed) | FY, exactly one per run (A9) | Cash-Flow | cash flow available for debt service: `profit_after_tax + depreciation + finance_cost`, the numerator of `DSCR` |
| `DEBT_SERVICE_ANNUAL` | PAISE (int) | FY, exactly one per run (A9) | Cash-Flow | existing debt service: `finance_cost + current_maturities_ltd`, the denominator of `DSCR` |

Nothing else in `contracts/` changes: no model, no field, no enum, no error code.

## Why (which requirement / failure mode)
- Structuring (W3-NK-01, `DSCR_EMI_CAPACITY`) needs CFADS and existing debt service to size a loan. Decision 47 a4 left `cfads_annual_paise` open.
- The first idea, existing debt service as `EMI_OUTFLOW` x 12, is wrong on the demo case. Measured on scenario A (Sathwik, 7 Dec): `EMI_OUTFLOW` is 0 because the bank statement shows no EMI-like series, while the financial statements show debt service of 60,000,000 paise (finance cost 50,000,000 plus current maturities 10,000,000). `EMI_OUTFLOW` x 12 would count A as debt-free and overstate its borrowing capacity by Rs 6 lakh a year of debt service. That is a lending number that is wrong in the applicant's favour.
- Reading both numbers from the one financial statement `DSCR` already picks keeps `CFADS_ANNUAL / DEBT_SERVICE_ANNUAL` equal to `DSCR` (A: 200,000,000 / 60,000,000 = 3.3333), so the three figures can never disagree.
- Why not compute them in Structuring from the statements: Structuring reads `CaseReader.metrics()` and the proposal; recomputing from raw documents would duplicate Cash-Flow's choice of statement and FY and could pick a different one.

## Proposed type or signature
- Contract: two strings added to the `METRIC_CODES` frozenset. `Metric.code` stays `str`, validated against the registry (`tests/contracts/test_metrics.py::test_metric_rejects_unknown_code`), so no model shape changes.
- Value rules (Sathwik writes them in `kernel/finance`, W2-SW-13, about 0.25 day; corrected by Sathwik on #111, Mon 7 Dec, each change alters a value):
  - Both are exact integer paise (no rounding); `formula_id` per code; both use the one FY statement `DSCR` picks.
  - Statuses, both codes: INCONCLUSIVE `NO_FINANCIALS` when there are no financial statements (value `None`); PARTIAL for a part year; INCONCLUSIVE `MISSING_INPUT` when two statements conflict; OVERFLOW above the paise cap.
  - `DEBT_SERVICE_ANNUAL` = 0 is a true value (a debt-free applicant), not INCONCLUSIVE `ZERO_DENOMINATOR` as for `DSCR`: Structuring needs that 0 for `DSCR_EMI_CAPACITY`.
  - A missing `current_maturities_ltd_paise` makes `DEBT_SERVICE_ANNUAL` INCONCLUSIVE `MISSING_INPUT`, never a guessed 0. It does not affect `CFADS_ANNUAL`, which does not use that field.
  - Evidence per code (not "same as `DSCR`"): `CFADS_ANNUAL` cites the F ids of profit after tax, depreciation and finance cost; `DEBT_SERVICE_ANNUAL` cites the F ids of finance cost and current maturities.
  - The missing current-maturities evidence id is fixed by #99 (R-SW-05), not by W3-NK-03. Once #99 merges, scenario A cites all of its inputs.
- Consumers select by code and period kind (FY), never by code alone (R-SK-02 reading rule). Structuring reads both and treats a missing or INCONCLUSIVE one as "not available", never as 0.

## Who else is affected
- **Contracts (Nikhil):** `codes.py` (two strings), docstring, `CONTRACT_VERSION` 1.0.0 to 1.1.0 (an additive change to a frozen registry), tag `contracts-v1.1` after the PR merges. Re-freeze checklist (`docs/contracts/FREEZE_CHECKLIST.md`): step 3, regenerate snapshots and expect zero diffs (the registry is not part of any JSON schema; I will run it and show the empty `git diff`); step 6, announce the new version and tag; step 7, owners re-sync once. The snapshot job is already blocking, so a surprise diff fails CI.
- **Sathwik:** `kernel/finance` formulas, `agents/cash_flow` writes the two metrics (A9: exactly one FY row each), tests on A, B and C (B has no financials, so both INCONCLUSIVE `NO_FINANCIALS`). About 0.25 day (W2-SW-13, added to capacity when this is accepted: his three-week buffer is already about -0.25).
- **Saket:** Policy and CAM read neither today. Structuring (Nikhil, W3-NK-01) reads both. `CLAIM_DSCR` is unchanged.
- **Rishith:** the scorecard reads `DSCR` only; `SCORECARD_V1_HASH` is unaffected. No policy-bundle hash change.
- **Docs:** `ccr/CCR-003` section 5 table gains two rows (CCR-003 stays as written; this CCR is the record), `cashflow_design.md` and `finance_design.md` metric tables, `R-SK-02_metric_handover.md` section 1.
- **Not affected:** error codes, store schema (metrics table stores any registered code), API, UI.

## What must be re-frozen
1. `src/saakshya/contracts/codes.py` and `CONTRACT_VERSION` (one PR, Nikhil's file).
2. The snapshot directory `tests/contracts/snapshots/`: regenerated; zero diffs expected and required.
3. The tag: new tag `contracts-v1.1` (the `contracts-v1.0` tag stays where it is).
4. Nothing else is frozen by this change.

## Questions for Saket and Sathwik (answer on the board, R-NK-04)
1. Sathwik: do you agree with both codes, signed int PAISE, FY, exactly one per run, same evidence and statuses as `DSCR`? Is 0.25 day right?
2. Saket: does Structuring (Nikhil) need anything else from Cash-Flow that should go in this same CCR (for example the FY's year-end label for the proposal)? Reply before Wed 9 Dec 12:00 or this goes in as written.
3. Both: any objection to the version bump to 1.1.0 instead of staying at 1.0.0 (my view: bump, because the registry is part of the frozen contract).

## Nikhil's decision (accepted / changed / rejected) and date
PROPOSED, Mon 7 Dec 2026. Decision pending Saket's answer.
- Sathwik confirmed on #111 (Mon 7 Dec): agrees with both codes, 0.25 day holds, no objection to 1.1.0; his three value-rule corrections are applied above.
- Saket: not yet answered.
