# CCR-006: `CFADS_ANNUAL` (and `DEBT_SERVICE_ANNUAL`) as Cash-Flow metric codes

Requested by: Saket (via board section 7, Structuring item 4, R-SK-02) and Sathwik (answer in `docs/architecture/finance/R-SK-02_metric_handover.md`, section 4). Drafted by Nikhil, Mon 7 Dec 2026. Needed by: Wed 9 Dec 2026 12:00 (Structuring needs the numbers).

**Status: ACCEPTED (Nikhil, Wed 9 Dec 2026).** Saket and Sathwik confirmed the final text on this PR (Mon 7 Dec); the decision is recorded at the end of this file. This file does not edit `contracts/`: the change is made by PR #145 (contracts 1.1.0, merged 66f35fc; this record merged after it as f3a2fb7, the two touch different files).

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
  - *Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*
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
**ACCEPTED, Wed 9 Dec 2026, as written, with no change to the proposal.** Contracts 1.1.0, tag `contracts-v1.1`.
- Sathwik confirmed the final text (f553371) on #111, Mon 7 Dec 14:01 UTC: agrees with both codes; his three value-rule corrections are applied; 0.25 day (W2-SW-13) holds; no objection to 1.1.0.
- Saket confirmed the final text (f553371) on #111, Mon 7 Dec 14:14 UTC: agrees with both codes; Policy, Challenger and CAM read neither code, so nothing changes for him; nothing else for question 2; no objection to 1.1.0.
- Decided before the Wed 9 Dec 12:00 deadline, so Structuring can read the codes in time for W3-NK-01.
- Order of merges: planned as this record (#111), then the contract change (#145: two strings in `codes.py`, `CONTRACT_VERSION` 1.1.0, snapshots zero diff), then Sathwik's writer (#147, W2-SW-14). Actual: #145 66f35fc, #111 f3a2fb7; #147 follows. Tag `contracts-v1.1` is created by Nikhil after #145 merges.
- Re-freeze steps 3, 6 and 7 of `docs/contracts/FREEZE_CHECKLIST.md` follow #145: zero snapshot diff shown, announcement of the new version and tag, owners re-sync once.
