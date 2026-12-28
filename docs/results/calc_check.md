# Independent check of the loan calculations

Run of 27 December 2026 on base `496c24b`. Owner: Sathwik. **WORKING:** every number below comes from a command in this file, run on that commit.

## What was compared

`benchmarks/accuracy/recalc_loan.py` recalculates the loan figures from the written definitions in `docs/architecture/finance/finance_design.md` (sections 1.2, 2.1, 2.2, 2.4, 2.4b, 2.5). It imports nothing from `saakshya`, and a test (`T-RLN-06`) fails if it ever does. A mistake shared by both sides therefore can't make them agree.

Where possible, it works the figures out differently from the kernel:

| Figure | Kernel | Independent check |
|---|---|---|
| EMI (reducing balance, monthly, rounded up) | closed form `P r g / (g - 1)` | the principal divided by the sum of the monthly discount factors |
| Largest principal for an EMI (rounded down) | closed form | the EMI times the same sum |
| Interest and principal of the first year | its own schedule | a schedule written here; a test also checks that the EMI clears the loan and one paisa less does not |
| DSCR, 4 places, ties to even | `Decimal` quantize | integer arithmetic on the exact fraction |
| EMI capacity at the minimum cover | `Fraction` | `Fraction`, written from 2.5 |
| Largest loan that keeps the minimum cover | capacity, then the largest principal for it | the largest principal whose pro-forma DSCR, as stored, is at least 1.25, found by halving |

## Results

`python -m benchmarks.accuracy.calc_check 5000` (seed 20261227):

| Calculation | Inputs compared | Differ |
|---|---|---|
| EMI | 5,000 | 0 |
| Largest principal for an EMI | 5,000 | 0 |
| DSCR from the accounts | 5,000 | 0 |
| Pro-forma DSCR with the new loan | 5,000 | 0 |
| EMI capacity at the minimum cover | 5,000 | 0 |

`tests/benchmarks/test_recalc_loan.py` adds a further 2,000 Hypothesis inputs for each of the five, with 0 differences. It also covers these named edges:
- zero rate, 1 month, 120 months and 360 months
- ₹10,000 and ₹50 lakh
- one paisa at 60%
- debt service zero: no DSCR on either side, never 0 and never infinity
- negative cash flow: a negative DSCR and no capacity
- cover exactly at the limit, and one paisa either side

The design's worked examples (T-AMT, T-DSCR-01..03, T-PRO-01..04, T-CAP-01) all match.

### Largest loan

Out of 500 cases, CFADS was ₹1 lakh to ₹5 crore, existing debt service ₹0 to ₹2 crore, the rates were those of the grades, tenures were 12 to 60 months, and the minimum cover was 1.25:
- 116 had no room to borrow on either side.
- In the other 384, Structuring's route was **never above** the definition, and so it never lends more than the rule allows. `T-RLN-16` holds this over a further 300 cases.
- It was always a little below the definition: **₹2,030 at the median, ₹148 at the least and ₹5,910 at the most.**
- The reason: the stored DSCR is rounded to 4 places, so 1.24995 is stored as 1.2500 and passes the rule. The capacity route divides by exactly 1.25, which is stricter, and then rounds down twice.
- The gap is always smaller than the ₹10,000 rounding step Structuring uses, so after rounding down the two offers differ by at most one step.

## Differences found

**None in any calculation.** The only gap is the largest loan, which is on the safe side by design, as described above. No code was changed on either side.

## What this does not show

- It checks the arithmetic against the written definitions. It does not show that the definitions are the right lending policy.
- The inputs are generated; no real borrower is in them.
- The planner's choice of tenure and scenario (REQUESTED, RECOMMENDED, CONSERVATIVE) is not recalculated here.
