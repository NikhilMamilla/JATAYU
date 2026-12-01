# kernel/finance design note
Owner: Sathwik. Status: **DRAFT, started Wed 2 Dec 2026**. Sections 1 and 2.1-2.3 are written and match the code. Sections 2.4 onwards and 3-7 are due Thu 3 Dec (Checkpoint 1).
Sources: architecture v0.3 (FC-1..FC-4, sections 5.4-5.6), CCR-003, spike F1 (`spike_verdicts.md`).

## 1. Numeric conventions (implemented in `kernel/finance/numeric.py`)

### 1.1 Value types
| Kind | Python type | Range | Serialised as |
|---|---|---|---|
| Money | `int` paise | `abs <= MAX_PAISE = 10**15` (Rs 10 lakh crore) | JSON integer |
| Ratio (DSCR, BANK_TO_GST_RATIO...) | `Decimal`, 4 dp | unbounded but finite | string, e.g. `"1.2500"` |
| Share / tolerance | `int` basis points | `abs <= 10**12`; 10000 bp = 100 % | JSON integer |
| Count, months | `int` | `>= 0` | JSON integer |
| Intermediate amortisation maths | `fractions.Fraction` | exact | never serialised |
`float` is forbidden in `kernel/` and `contracts/` (AST test `tests/contracts/test_no_float.py`). `bool` is never accepted where an int is expected (`True` is not 1 paise).

### 1.2 Rounding rules (one rule per operation, decided by spike F1)
| Operation | Rule | Why |
|---|---|---|
| EMI | exact rational, rounded **UP** to the paise (ceiling) | the borrower's modelled payment is never understated |
| Maximum principal for an EMI capacity | exact rational, rounded **DOWN** (floor) | the offered amount never exceeds capacity |
| Ratio stored in a Metric | 4 dp, **ROUND_HALF_EVEN** | unbiased over many values; Python Decimal and IEEE 754 default; differs from half-up only on exact ties at the 5th decimal |
| Share in basis points | integer bp, ROUND_HALF_EVEN, exact integer maths (`share_bps`) | same reason; no Decimal needed |
| Average of paise (ABB) | integer paise, **half-up** | an average of money is reported like money: 0.5 paise goes up (human expectation), and the bias is at most half a paise |
| Sums and differences of paise | exact `int` | no rounding |
A ratio is quantised **once**, at the point it is stored or compared, never in the middle of a calculation.

Why exact `Fraction` and not 50-digit `Decimal` for amortisation: spike F1 E2b. On 180,000 loans whose true EMI is a whole number of paise, a 50-digit Decimal returned one paise too many on 33.33 % (the monthly rate `rate_bps / 120000` is a recurring decimal and was rounded before the ceiling). Exact rationals were right on 100 %. Cost: at most about 0.2 ms per EMI.

### 1.3 Decimal context
`finance_context()` creates a **local** context for every operation: 50 significant digits, ROUND_HALF_EVEN, traps on InvalidOperation, DivisionByZero and Overflow. The global decimal context is never read or changed (test T-NUM-10 runs with a 5-digit caller context and still gets 50 digits).

### 1.4 Division and failure results
- `safe_div(n, d)` is the only data-facing division. Missing operand -> `MISSING_INPUT`; NaN/infinity -> `NON_FINITE`; `d == 0` -> `ZERO_DENOMINATOR`; exponent overflow -> `OVERFLOW`. It never returns infinity, 0, or a guess, and never raises on data.
- Every failure is an explicit `Inconclusive(reason, detail)` value. Reasons: `MISSING_INPUT`, `ZERO_DENOMINATOR`, `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE`. `detail` names the argument, never an amount (it may reach logs).
- Programmer errors raise `FinanceInputError`: wrong type, `low > high`, invalid number of places, a basis-point constant out of range, or calling an integer rounding helper with a negative dividend / non-positive divisor (those helpers are building blocks; callers validate data first).
- Negative zero is normalised (`0 / -5` gives `"0"`, never `"-0"`).

### 1.5 Basis points
`bps_to_ratio(1000) = Decimal("0.1000")` exactly; `ratio_to_bps` rounds half-even (`0.12345 -> 1234`). Round trip `ratio_to_bps(bps_to_ratio(b)) == b` holds for all `|b| <= 10**12` (P-NUM-05).

### 1.6 Overflow guards
Paise above `MAX_PAISE`, basis points above `10**12`, or a Decimal whose integer part has more than 31 digits return `OVERFLOW` (or `OUT_OF_RANGE` for bounded inputs) before any conversion, so a hostile `Decimal("1E+999999")` is never expanded into a huge integer.

## 2. Formula catalogue

### 2.1 `EMI_AMORT` v1 (`amortisation.emi_amort`)
- **Plain English:** the fixed monthly instalment that repays a loan of principal P over n months at an annual rate, interest charged monthly on the reducing balance.
- **Maths:** `r = rate_bps / 120000` (= rate_bps / 10000 / 12, exact); `g = (1 + r)^n`; `EMI = P r g / (g - 1)` for r > 0; `EMI = P / n` for r = 0. Rounded UP to the paise once, at the end.
- **Inputs (all int):** `principal_paise` 1..10^15; `rate_bps` 0..6000 (60 % a year is the modelling ceiling); `tenure_months` 1..360. Source: Structuring proposal / policy (no document evidence; the caller cites its own inputs, CCR-003 item 9).
- **Output:** int paise, unit PAISE.
- **Failures:** principal 0 / above 10^15 / rate above 6000 / tenure 0 or above 360 -> `OUT_OF_RANGE`; negative -> `NEGATIVE_INPUT`; missing -> `MISSING_INPUT`; EMI above 10^15 -> `OVERFLOW`.
- **Worked examples (golden tests T-AMT-01):**
  - Rs 1,00,000 at 12 % for 12 months: r = 0.01, g = 1.01^12 = 1.126825030132; EMI = 1000 x g / (g - 1) = Rs 8,884.8788... = 888,487.88 paise -> **888,488 paise**.
  - 1,000,000 paise at 12 % for 2 months: g = 1.0201; EMI = P x 0.010201 / 0.0201 = 507,512.4378 -> **507,513**. Schedule check: month 1 interest 10,000, balance 502,487; month 2 interest 5,024.87, needs 507,511.87 <= 507,513.
  - 120,000 paise at 1 bp for 1 month: P r = 1 exactly -> **120,001** (50-digit Decimal gave 120,002).
  - 1,000,000 paise at 0 % for 3 months: 333,333.33 -> **333,334**.

### 2.2 `MAX_PRINCIPAL_FOR_EMI` v1 (`amortisation.max_principal_for_emi`)
- **Plain English:** the largest principal whose EMI fits an EMI capacity, for Structuring's `amount = min(requested, policy cap, DSCR capacity)`.
- **Maths:** `P = E (g - 1) / (r g)` for r > 0 (= E (1 - (1+r)^-n) / r); `P = E n` for r = 0. Rounded DOWN once.
- **Inputs:** `emi_capacity_paise` 0..10^15 (0 is valid and gives principal 0); `rate_bps`, `tenure_months` as in 2.1.
- **Failures:** as in 2.1; principal above 10^15 -> `OVERFLOW`.
- **Worked examples (T-AMT-06):** capacity 1,212,000 at 12 % for 1 month -> 1,212,000 / 1.01 = **1,200,000**; capacity 1,000,000 same terms -> 990,099.0099 -> **990,099**; capacity 507,513 at 12 % for 2 months -> 507,513 x 20100 / 10201 = 1,000,001.1077 -> **1,000,001**.

### 2.3 Inverse guarantees and why they hold
Write `emi*(P)` for the exact (unrounded) EMI and `pv*(E)` for the exact principal an EMI E repays. They are exact inverses, both increasing and linear in their argument: `emi*(P) = P / a` and `pv*(E) = E a`, where `a = (g - 1) / (r g)` (the annuity factor, `a = n` when r = 0, and `0 < a <= n`).
- **G1** `emi_amort(max_principal_for_emi(E)) <= E`. Let `P' = floor(pv*(E)) <= pv*(E)`, so `emi*(P') <= E`. E is an integer, so `ceil(emi*(P')) <= E`.
- **G2** `... >= E - 1` (when `P' >= 1`). `P' + 1 > pv*(E)`, so `emi*(P') > E - 1/a`. Since `1/a <= 1 + r <= 1.05`, `emi*(P') > E - 1.05` and its ceiling is at least `E - 1`.
- **G3** `P <= max_principal_for_emi(emi_amort(P)) < P + n`. `E = ceil(emi*(P)) >= emi*(P)`, so `pv*(E) >= P` and `floor(pv*(E)) >= P` (P is an integer). Also `E < emi*(P) + 1`, so `pv*(E) < P + a <= P + n`.
- **G4** `emi_amort(P) x n >= P`, because interest is never negative (`a <= n`).
- **Correction to the brief:** the brief's check `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P` is the wrong direction; G3 shows the result is **at least** P. Structuring relies on G1.
- **Evidence:** spike F1 part 2 (27,000-loan grid, no failures, max `P2 - P` = 355 paise, unused capacity 0 on all loans); hypothesis tests P-AMT-01..05; independent month-by-month schedule oracle P-AMT-06 / T-AMT-08 (the EMI clears the loan, one paise less does not).

### 2.4 Still to write (Thu 3 Dec)
`DSCR`, `DSCR_EMI_CAPACITY`, `DSCR_BANK_PROXY`, `ABB`, `TOTAL_INFLOW` / `TOTAL_OUTFLOW` / `NET_INFLOW` / `MONTHLY_TURNOVER` (with the turnover exclusion list), `CASH_DEPOSIT_SHARE`, `EMI_OUTFLOW`, `BOUNCE_COUNT`, `MONTH_END_SPIKE_RATIO`, reconciliation ratios. The proposed definitions are in CCR-003 items 5 and 3.5 and in STATUS.md (assumptions).

## 3. Metric catalogue table
Due Thu 3 Dec (CCR-003 item 5 is the starting point).

## 4. Missing-data policy
Due Thu 3 Dec.

## 5. Failure / edge table (40+ rows)
Due Thu 3 Dec.

## 6. Test plan
Implemented so far: T-NUM-01..31, P-NUM-01..06 (`test_numeric.py`, `test_registry.py`), T-AMT-01..08, P-AMT-01..06 (`test_amortisation.py`), T-REG-01..07, T-GUARD-01..03. Full plan due Thu 3 Dec.

## 7. Open questions
Due Thu 3 Dec: ISSUE-1 and ISSUE-2 (Nikhil), DSCR proxy and the INCONCLUSIVE-under-hard-rule consequence (Saket).
