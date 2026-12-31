# kernel/finance design note
Owner: Sathwik. Status: **v1.1, aligned with contracts v0.2.2 and the CCR-003 decisions (2 Dec 2026)**; v1.0 met Checkpoint 1 early on 1 Dec 2026. Implemented: section 1; 2.1-2.5 and 2.4b as pure formulas behind `FormulaPort` (`kernel/finance/registry.py`); the cash-flow calculators of 2.7-2.10 and 2.12-2.13. Week 2 (6 Dec 2026, W2-SW-02): EMI detection (2.11, `emi.py`), the `DSCR` metric from documents and `DSCR_BANK_PROXY` (2.4, 2.6, `dscr.py`), `AVG_MONTHLY_TURNOVER` and `TOTAL_INFLOW_ADJ` (2.12b, 2.8, `cashflow.py`). Still to come: spike ratio (2.14, Week 3) and reconciliation (recon note).
Decisions applied (`docs/contracts/decisions/CCR-003-004-decisions.md`, section A): units `BPS` and `MONTHS` (A5, E8); `AVG_MONTHLY_TURNOVER` and one RANGE `BANK_TO_GST_RATIO` per case (A5); `DSCR_PROFORMA` (A18); one metric per run for the scorecard (CCR-003/004 supplement A6, A9); ISSUE-1 accepted (A1); `recon.tolerance_bp: 1000` (A2); `ingestion.max_statements_per_case: 6`, `ingestion.max_txns_per_statement: 20000` (C1).
Sources: architecture v0.3 (FC-1..FC-4, sections 5.4-5.6, 7), CCR-003, spike F1 (`spike_verdicts.md`).
Every worked example below was computed by hand and becomes a golden test (test id in brackets).

Contents: 1 Numeric conventions; 2 Formula catalogue; 3 Metric catalogue; 4 Missing-data policy; 5 Failure / edge table; 6 Test plan; 7 Open questions.

## 1. Numeric conventions (implemented in `kernel/finance/numeric.py`)

### 1.1 Value types
| Kind | Python type | Range | Serialised as |
|---|---|---|---|
| Money | `int` paise | `abs <= MAX_PAISE = 10**15` (Rs 10 lakh crore) | JSON integer |
| Ratio (DSCR, BANK_TO_GST_RATIO...) | `Decimal`, 4 dp | finite | string, e.g. `"1.2500"` |
| Share / tolerance | `int` basis points | `abs <= 10**12`; 10000 bp = 100 % | JSON integer |
| Count | `int` | `>= 0` | JSON integer |
| Months | `int` | `>= 0` | JSON integer |
| Intermediate amortisation / capacity maths | `fractions.Fraction` | exact | never serialised |
`float` is forbidden in `kernel/` and `contracts/` (AST test `tests/contracts/test_no_float.py`). `bool` is never accepted where an int is expected (`True` is not 1 paise). Since contracts 0.2.3 (N1) every paise, bps and count field of the contracts is a strict int and refuses `bool`, `str` and `float`, so the old gap (`Transaction.amount_paise` and `BankStatement.opening_balance_paise` coercing `True` to 1) is closed; T-FLOW-10 and T-ABB-12 are its regression tests. Callers pass plain `int` only, never a `Decimal`, `float` or numpy integer.

### 1.1b Metric units (contract `MetricUnit`, decisions A5 and E8)
`PAISE`, `BPS`, `RATIO`, `COUNT`, `MONTHS`, `BOOL`. Basis points travel as **`BPS`** (never `PERCENT_BP`, removed in v0.2); a number of months travels as **`MONTHS`** (never `COUNT`). A metric's `value` is `None` **only** when its status is `INCONCLUSIVE`, and then `inconclusive_reason` is one of `ZERO_DENOMINATOR`, `MISSING_INPUT`, `NO_FINANCIALS`, `INSUFFICIENT_PERIOD`, `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE` (the last four since contracts 0.2.3, N2). Every kernel reason maps onto the contract value of the same name through `contract_adapter.METRIC_REASON`, so the agent writes such a metric as INCONCLUSIVE with that reason and never drops it into `AgentOutput.missing`. Periods are the contract `Period` (`MONTH`, `QUARTER`, `FY`, `RANGE`, canonical labels); `kernel/finance/periods.py` builds them.

### 1.2 Rounding rules (one rule per operation, decided by spike F1)
| Operation | Rule | Why |
|---|---|---|
| EMI | exact rational, rounded **UP** to the paise | the borrower's modelled payment is never understated |
| Maximum principal for an EMI capacity | exact rational, rounded **DOWN** | the offered amount never exceeds capacity |
| EMI capacity from DSCR | exact rational, rounded **DOWN** | capacity is never overstated |
| Ratio stored in a Metric | 4 dp, **ROUND_HALF_EVEN** | unbiased over many values; Python Decimal and IEEE 754 default; differs from half-up only on exact ties at the 5th decimal |
| Share in basis points | integer bp, ROUND_HALF_EVEN, exact integer maths (`share_bps`) | same reason; no Decimal needed |
| Average of paise (ABB) | integer paise, **half-up** | an average of money is reported like money (0.5 paise goes up); bias at most half a paise |
| Sums and differences of paise | exact `int` | no rounding |
A ratio is quantised **once**, where it is stored or compared, never in the middle of a calculation. Policy comparisons (e.g. DSCR >= 1.25) use the stored 4 dp value, so the CAM, the Policy agent and the officer all see the same number.

Why exact `Fraction` and not 50-digit `Decimal` for amortisation: spike F1 E2b. On 180,000 loans whose true EMI is a whole number of paise, a 50-digit Decimal returned one paise too many on 33.33 % (the monthly rate `rate_bps / 120000` is a recurring decimal and was rounded before the ceiling). Exact rationals were right on 100 %. Cost: at most about 0.2 ms per EMI.

### 1.3 Decimal context
`finance_context()` creates a **local** context for every operation: 50 significant digits, ROUND_HALF_EVEN, traps on InvalidOperation, DivisionByZero and Overflow. The global decimal context is never read or changed (T-NUM-10 runs with a 5-digit caller context and still gets 50 digits).

### 1.4 Division and failure results
- `safe_div(n, d)` is the only data-facing division. Missing operand -> `MISSING_INPUT`; NaN/infinity -> `NON_FINITE`; `d == 0` -> `ZERO_DENOMINATOR`; exponent overflow -> `OVERFLOW`. Never infinity, 0 or a guess; never raises on data.
- Every failure is an explicit `Inconclusive(reason, detail)`. Reasons: `MISSING_INPUT`, `ZERO_DENOMINATOR`, `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE`. `detail` names the argument, never an amount.
- Programmer errors raise `FinanceInputError`: wrong type, `low > high`, invalid number of places, a basis-point constant out of range, an integer rounding helper called with a negative dividend or non-positive divisor.
- Negative zero is normalised (`0 / -5` gives `"0"`).

### 1.5 Basis points
`bps_to_ratio(1000) = Decimal("0.1000")` exactly; `ratio_to_bps` rounds half-even (`0.12345 -> 1234`). `ratio_to_bps(bps_to_ratio(b)) == b` for all `|b| <= 10**12` (P-NUM-05).

### 1.6 Overflow guards
Paise above `MAX_PAISE`, basis points above `10**12`, or a Decimal whose integer part has more than 31 digits return `OVERFLOW` / `OUT_OF_RANGE` before any conversion, so `Decimal("1E+999999")` is never expanded into a huge integer.

### 1.7 Determinism
Every kernel function sorts its input into a canonical order first: transactions by `(txn_date, statement_id, seq, ev_id)`. Shuffling the input never changes the output (property P-CF-01). No clock, no randomness, no I/O (`test_kernel_guards.py`). Sets are never iterated without sorting.

## 2. Formula catalogue
Notation: amounts in rupees in the examples are converted to paise (x 100) in the tests. "Business credits" are defined in 2.7.

### 2.1 `EMI_AMORT` v1 (`amortisation.emi_amort`, IMPLEMENTED)
- **Plain English:** the fixed monthly instalment that repays principal P over n months, interest charged monthly on the reducing balance.
- **Maths:** `r = rate_bps / 120000` (exact); `g = (1 + r)^n`; `EMI = P r g / (g - 1)` for r > 0; `EMI = P / n` for r = 0. Rounded UP once.
- **Inputs (int):** `principal_paise` 1..10^15; `rate_bps` 0..6000; `tenure_months` 1..360. Source: Structuring proposal / policy; no document evidence (the caller cites its own inputs, CCR-003 item 9).
- **Failures:** principal 0 or > 10^15, rate > 6000, tenure 0 or > 360 -> `OUT_OF_RANGE`; negative -> `NEGATIVE_INPUT`; missing -> `MISSING_INPUT`; EMI > 10^15 -> `OVERFLOW`.
- **Worked examples (T-AMT-01):**
  - Rs 1,00,000 at 12 % for 12 months: r = 0.01, g = 1.01^12 = 1.126825030132; EMI = 1000 g / (g - 1) = Rs 8,884.8788 = 888,487.88 paise -> **888,488**.
  - 1,000,000 paise at 12 % for 2 months: EMI = P x 0.010201 / 0.0201 = 507,512.4378 -> **507,513**. Schedule: month 1 interest 10,000, balance 502,487; month 2 interest 5,024.87, needs 507,511.87 <= 507,513.
  - 120,000 paise at 1 bp for 1 month: P r = 1 exactly -> **120,001** (50-digit Decimal gave 120,002).
  - 1,000,000 paise at 0 % for 3 months: 333,333.33 -> **333,334**.

### 2.2 `MAX_PRINCIPAL_FOR_EMI` v1 (`amortisation.max_principal_for_emi`, IMPLEMENTED)
- **Plain English:** the largest principal whose EMI fits an EMI capacity.
- **Maths:** `P = E (g - 1) / (r g)` for r > 0; `P = E n` for r = 0. Rounded DOWN once.
- **Inputs:** `emi_capacity_paise` 0..10^15 (0 gives principal 0); rate and tenure as in 2.1.
- **Worked examples (T-AMT-06):** 1,212,000 at 12 % for 1 month -> **1,200,000**; 1,000,000 same terms -> 990,099.0099 -> **990,099**; 507,513 at 12 % for 2 months -> 507,513 x 20100 / 10201 = 1,000,001.1077 -> **1,000,001**.

### 2.3 Inverse guarantees and why they hold
With `a = (g - 1) / (r g)` (annuity factor; `a = n` when r = 0; `0 < a <= n`), the exact EMI is `emi*(P) = P / a` and the exact principal is `pv*(E) = E a`.
- **G1** `emi_amort(max_principal_for_emi(E)) <= E`: `P' = floor(E a) <= E a`, so `emi*(P') <= E`; E is an integer, so its ceiling is `<= E`.
- **G2** `... >= E - 1` (when `P' >= 1`): `P' + 1 > E a`, so `emi*(P') > E - 1/a >= E - 1.05` (`1/a <= 1 + r <= 1.05`), so the ceiling is at least `E - 1`.
- **G3** `P <= max_principal_for_emi(emi_amort(P)) < P + n`: `E = ceil(P / a) >= P / a` gives `E a >= P`; `E < P / a + 1` gives `E a < P + a <= P + n`.
- **G4** `emi_amort(P) x n >= P` because `a <= n`.
- **Correction to the brief:** its check `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P` is reversed; G3 shows the result is at least P. Structuring relies on G1.
- **Evidence:** spike F1 part 2 (27,000-loan grid, no failures, max `P2 - P` 355 paise, unused capacity 0 on every loan); P-AMT-01..05; independent schedule oracle P-AMT-06 / T-AMT-08.

### 2.4 `DSCR` v1 (from financial statements)
- **Plain English:** how many times the business's cash earnings cover its debt payments in a year.
- **Maths:** `DSCR = CFADS / DS`, where `CFADS = profit_after_tax + depreciation + finance_cost` and `DS = finance_cost + principal_repayment`. Quantised to 4 dp, half-even.
- **Inputs and sources (CCR-003 item 3.5):** `FinancialStatements` for the **latest full financial year** (Apr-Mar): `profit_after_tax_paise` (may be negative), `depreciation_paise`, `finance_cost_paise` (interest on borrowings), `current_maturities_ltd_paise` (scheduled principal repayment for the year, from "current maturities of long-term debt"). Every input's F evidence id goes into `input_ev_ids`.
- **Why this definition:** it is the common bank DSCR (cash profit plus interest, over interest plus principal). Finance cost is added back in the numerator because it is paid out of the same cash it is compared with.
- **Status rules:** no financial statements -> `INCONCLUSIVE` (`NO_FINANCIALS`); `current_maturities_ltd_paise` missing -> `INCONCLUSIVE` (`MISSING_INPUT`), never a guessed 0; `DS = 0` (no debt) -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`; never 0, never infinity; the HARD policy rule reads `DSCR_PROFORMA`, 2.4b); `months_in_period < 12` -> value computed on the part year, status `PARTIAL` (no annualisation: annualising seasonal profits is a guess). Negative CFADS gives a negative DSCR; that is a true and important number, not an error.
- **Worked example (T-DSCR-01):** PAT Rs 12,00,000, depreciation Rs 3,00,000, finance cost Rs 5,00,000, current maturities Rs 10,00,000. CFADS = 20,00,000; DS = 15,00,000; 20/15 = 1.33333 -> **1.3333**.
- **Edge examples:** PAT -Rs 8,00,000, rest as above -> CFADS = 0 -> **0.0000** (T-DSCR-02); PAT -Rs 10,00,000 -> CFADS -2,00,000 -> -0.13333 -> **-0.1333** (T-DSCR-03).
- **Implemented (2 Dec 2026):** `registry.calc(DscrReq)`; T-DSCR-01..03, -07, -08 pass. The metric itself (FS inputs, NO_FINANCIALS, PARTIAL part year: T-DSCR-04..06) is Week 2 agent work.

### 2.4a `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` v1 (CCR-006, contracts 1.1.0; IMPLEMENTED 7 Dec 2026, W2-SW-14, `dscr.cfads_and_debt_service`)
- **Plain English:** the two sides of `DSCR`, written as their own metrics, so a reader (the CAM, the scorecard, a human) can see the cash earnings and the debt payments the ratio was built from.
- **Maths:** `CFADS_ANNUAL = profit_after_tax + depreciation + finance_cost`; `DEBT_SERVICE_ANNUAL = finance_cost + current_maturities_ltd`. Exact paise, no rounding. `CFADS_ANNUAL` is signed (a loss can make it negative); `DEBT_SERVICE_ANNUAL` is never negative.
- **Inputs and period:** the same statement `DSCR` picks (latest full FY, 2.4) and the same FY period; one row each per run (A9), written next to `DSCR` by Cash-Flow.
- **Evidence, per code:** `CFADS_ANNUAL` cites the F ids of PAT, depreciation and finance cost; `DEBT_SERVICE_ANNUAL` the F ids of finance cost and current maturities. `DSCR`'s rule, applied to each code alone: cite the ids that exist; a missing finance-cost id shows on both codes, a missing PAT or depreciation id only on `CFADS_ANNUAL`; a code is INCONCLUSIVE `MISSING_INPUT` (`field_ev_ids`) only when **none** of its own ids exists.
- **Status rules:** no financial statements -> both `INCONCLUSIVE` (`NO_FINANCIALS`) on the fallback FY, as `DSCR`; two statements for one FY -> both `MISSING_INPUT` (`conflicting_financial_statements`); `current_maturities_ltd_paise` missing -> **only** `DEBT_SERVICE_ANNUAL` `INCONCLUSIVE` (`MISSING_INPUT`), `CFADS_ANNUAL` keeps its value; `DEBT_SERVICE_ANNUAL = 0` (no debt) is a true value with status OK, not `ZERO_DENOMINATOR` (that applies to `DSCR` only); `months_in_period < 12` -> both PARTIAL, not annualised; a sum with `|value| > MAX_PAISE` -> `INCONCLUSIVE` (`OVERFLOW`, detail `cfads_annual` / `debt_service_annual`).
- **Worked example (T-CFD-01, the 2.4 inputs):** CFADS = 20,00,000; DS = 15,00,000; 20 / 15 = **1.3333** = `DSCR`. Scenario A and C seed 1 (T-CFA-23): PAT 120,000,000 + depreciation 30,000,000 + finance cost 50,000,000 = **200,000,000** paise; finance cost 50,000,000 + current maturities 10,000,000 = **60,000,000** paise; 200,000,000 / 60,000,000 = **3.3333** = `DSCR`. Scenario B (T-CFA-24): both `NO_FINANCIALS`.
- **Property (P-CFD-01):** for any inputs, `DSCR` equals `CFADS_ANNUAL / DEBT_SERVICE_ANNUAL` rounded half-even to 4 dp, computed exactly by hand; `DEBT_SERVICE_ANNUAL = 0` exactly when `DSCR` is `ZERO_DENOMINATOR`.

### 2.4b `DSCR_PROFORMA` v1 (decisions A18; for the HARD DSCR policy rule)
- **Plain English:** the DSCR the business would have in the first year **with the proposed loan**, so a debt-free applicant is neither blocked by a divide-by-zero nor passed by a guess.
- **Maths:** the proposed loan (`EmiAmortReq`) is amortised exactly month by month at `EMI_AMORT` (interest = balance x `rate_bps / 120000`; the last instalment of a loan shorter than a year pays only what is left). Over its first `min(12, tenure)` months, interest `I` and principal `P1` are summed and each rounded **UP** (debt service is never understated). The pro-forma request is `PAT - I`, depreciation, `finance_cost + I`, `principal_repayment + P1`: CFADS is unchanged (interest is added back) and debt service grows by exactly the loan's first-year payments. Then `DSCR` as in 2.4.
- **How it is called:** Structuring builds the request with `registry.proforma_dscr_request(existing, proposed)` and sends it through `FormulaPort.calc` (result `formula_id = DSCR`), or calls `registry.dscr_proforma(existing, proposed)` (result `formula_id = DSCR_PROFORMA`); both give the same value. Written as metric `DSCR_PROFORMA` (RATIO, FY).
- **Worked examples:** (T-PRO-01) debt-free applicant, CFADS Rs 10,000; loan Rs 12,000 at 0 % over 24 months -> EMI Rs 500, first-year principal Rs 6,000 -> 10,000 / 6,000 = 1.66667 -> **1.6667** (plain `DSCR` is INCONCLUSIVE). (T-PRO-02) CFADS Rs 24,240; loan Rs 12,000 at 12 % for 1 month -> EMI Rs 12,120 = interest Rs 120 + principal Rs 12,000 -> **2.0000**. (T-PRO-03) the inputs of T-DSCR-01 plus that loan -> 20,00,000 / 15,12,120 -> **1.3226**. (T-PRO-04) Rs 1,00,000 at 12 % for 12 months: principal exactly Rs 1,00,000, interest 661,854.56 paise -> **661,855**.
- **Failures:** a proposed loan the kernel cannot amortise (rate above 60 %, tenure above 360 months) -> `INCONCLUSIVE` with the argument named (T-PRO-06).

### 2.5 `DSCR_EMI_CAPACITY` v1 (for Structuring; added in CCR-003 item 9)
- **Plain English:** the largest extra monthly EMI the business can take on while keeping DSCR at or above the policy minimum.
- **Maths:** `annual_capacity = CFADS / min_dscr - existing_DS`; `monthly = floor(annual_capacity / 12)`, floored at 0. Exact rational maths (`min_dscr` converted from its decimal string to a `Fraction` exactly), one rounding DOWN.
- **Inputs:** `cfads_annual_paise` (int, may be negative), `existing_debt_service_annual_paise` (int >= 0), `min_dscr` (decimal string from the **policy file**, never hard-coded; must be > 0 and <= 10).
- **Failures:** `min_dscr` `<= 0` or `> 10` -> `OUT_OF_RANGE`; not finite -> `NON_FINITE` (the contract already rejects NaN; a missing `min_dscr` cannot be sent, the field is required). If `annual_capacity <= 0` the result is **0** (an honest "cannot borrow more", not an error); `FormulaResult` has no params, so the shortfall is computed and shown by the caller.
- **Worked example (T-CAP-01):** CFADS Rs 20,00,000, min DSCR 1.25, existing DS Rs 15,00,000: 20,00,000 / 1.25 = 16,00,000; minus 15,00,000 = 1,00,000 a year = 1,00,00,000 paise; / 12 = 8,33,333.33 paise -> **833,333 paise** (Rs 8,333.33). Structuring then calls `MAX_PRINCIPAL_FOR_EMI(833333, rate, tenure)`; at 12 % for 36 months that is roughly Rs 2.51 lakh (not a golden value; the exact number comes from the implemented function).
- **Edge (T-CAP-02):** existing DS Rs 17,00,000 -> 16,00,000 - 17,00,000 < 0 -> **0** (shortfall Rs 1,00,000, computed by the caller).
- **Implemented (2 Dec 2026):** `registry.calc(DscrEmiCapacityReq)`; T-CAP-01..05 pass.

### 2.6 `DSCR_BANK_PROXY` v1
- **Plain English:** a bank-statement estimate of how many times monthly cash flow covers detected EMIs. **Always a proxy**, written under its own code so it can never satisfy a policy rule written for `DSCR`.
- **Maths:** over the full months covered (2.12): `proxy = (business_credits - (total_debits - emi_debits)) / emi_debits`, i.e. cash left after operating payments, divided by detected EMI payments. Using totals over the same months is identical to the ratio of monthly averages. 4 dp, half-even.
- **Failures:** no EMI detected -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`); fewer than `required_months` -> `PARTIAL`.
- **Useful for:** an informational CAM line ("bank-based cover about 1.8x") and a sanity check against `DSCR`. Not useful for: any policy decision.
- **Worked example (T-PROXY-01):** 6 full months, business credits Rs 60,00,000, total debits Rs 55,00,000 of which detected EMIs Rs 6,00,000. Operating payments = 49,00,000; cash after operations = 11,00,000; 11 / 6 = 1.83333 -> **1.8333**.

### 2.7 Credit classification and turnover (`classify_credits`, rules version 1)
Each credit in an **applicant** account (`holder_role = APPLICANT`) gets exactly one class. Business credits = class `BUSINESS`. Rules run in this order; the first match wins:
| Order | Reason code | Rule (on `narration_norm`, `channel`, keys) |
|---|---|---|
| 1 | `EX_OUT_OF_PERIOD` | `txn_date` outside the statement's stated `period_start..period_end` |
| 2 | `EX_OWN_TRANSFER` | `party_key` equals the account holder, or the counterparty account is another applicant account in the case |
| 3 | `EX_REVERSAL` | `reversal_of` is set, or narration matches the reversal/refund rule (`REV`, `REVERSAL`, `REFUND`) and an earlier debit with the same `instrument_ref` or amount exists in 30 days |
| 4 | `EX_LOAN_DISBURSAL` | narration matches `LOAN DISB`, `DISBURSAL`, `DISBURSEMENT`, `LOAN A/C .* CR` |
| 5 | `EX_INTEREST` | narration matches `INT.PD`, `INT PAID`, `INTEREST CREDIT`, `SB INT`, `CR INT` |
| 6 | `EX_PROMOTER_CAPITAL` | `party_key` is an EXACT match to a KYC promoter/director/partner (CCR-003 item 3.6) |
| 7 | `EX_RETURNED_PAYMENT` | credit that returns the applicant's own failed outgoing payment (bounce credit leg, 2.10) |
| - | `BUSINESS` | everything else |
- Every excluded credit is listed with its reason code in the metric's params (open question Q-N4); nothing disappears silently.
- Regexes use word boundaries on the normalised narration and are compiled once; the full rule lists and their false-friend tests are shared with Fraud and specified in the recon design note (section 8.2). Rules are tested only on synthetic narrations; real bank validation is future work.
- **Worked example (T-CLS-01):** one month with credits: sales Rs 3,00,000; loan disbursal Rs 50,000; refund of an earlier debit Rs 10,000. `TOTAL_INFLOW` = 3,60,000; `MONTHLY_TURNOVER` = **3,00,000**; excluded: 50,000 (`EX_LOAN_DISBURSAL`), 10,000 (`EX_REVERSAL`).

### 2.8 `TOTAL_INFLOW`, `TOTAL_OUTFLOW`, `NET_INFLOW`, `MONTHLY_TURNOVER`, `TOTAL_INFLOW_ADJ` v1
- `TOTAL_INFLOW` = sum of all credits (no exclusions) per month and over the range; `TOTAL_OUTFLOW` = sum of all debits; `NET_INFLOW` = inflow - outflow (may be negative); `MONTHLY_TURNOVER` = business credits per month. Exact paise. Month = calendar month of `txn_date` (not `value_date`).
- `TOTAL_INFLOW_ADJ` = business credits over the range minus the credits named in Fraud's `RECHECK_INFLOW_EXCLUDING` message (a set; duplicates ignored). If an id in the message is unknown in this case or is not a credit -> `INCONCLUSIVE` (`RECHECK_BAD_EVIDENCE`) and an AgentError, never a silent skip.
- **Worked example (T-FLOW-01):** continuing 2.7 with debits Rs 2,50,000: `TOTAL_INFLOW` 3,60,000, `TOTAL_OUTFLOW` 2,50,000, `NET_INFLOW` **1,10,000**.
- **Worked example (T-RC-01):** business credits Rs 3,00,000 of which Fraud flags two round-trip credits of Rs 40,000 and Rs 25,000 -> `TOTAL_INFLOW_ADJ` = **2,35,000**.
- Partition property (P-CF-02): the monthly values sum exactly to the range value.

### 2.9 `CASH_DEPOSIT_SHARE` v1
- **Maths:** `share_bps(cash business credits, business credits)`. A credit is cash if `channel == CASH` or its narration matches the cash rule (`CASH DEP`, `BY CASH`, `CDM`, `CASH DEPOSIT`, `CSH DEP`).
- **Failures:** business credits = 0 -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`).
- **Worked example (T-CASH-01):** business credits Rs 50,00,000, of which cash Rs 12,50,000 -> 0.25 -> **2500 bp**.
- False friends (T-CASH-03): `CASHEW TRADERS`, `CASHFREE PAYMENTS` are not cash.

### 2.10 `BOUNCE_COUNT` v1
(Updated 1 Dec 2026 to match the implementation, `kernel/finance/bounces.py`.)
- **Definition:** number of the **applicant's own** payments (cheques it issued, ECS/NACH/SI mandates) returned unpaid in the last `bounce_lookback_months` (6) **full** months covered. Returns of cheques the applicant **received and deposited** are counted separately in `params.received_return_count`: they say something about the applicant's customers.
- **Bank wording trap:** in Indian narrations "I/W RTN" (inward clearing return) is the holder's OWN cheque bouncing, and "O/W RTN" (outward clearing return) is a DEPOSITED cheque bouncing. The code therefore uses the names OWN_PAYMENT and RECEIVED_CHEQUE, never "inward/outward". (The earlier draft's `inward_return_count` would have meant the opposite to a banker and is renamed.)
- **Return legs:** a narration is a return if it has a strong word (`BOUNCED`, `DISHONOURED`, `INSUFFICIENT FUNDS/BALANCE`, `FUNDS INSUFFICIENT`, `EXCEEDS ARRANGEMENT`), or a charges phrase (`RETURN CHGS`, `RTN CHG`, `BOUNCE CHARGES`), or a return word (`RTN`, `RET`, `RETURN`, `RETURNED`) **together with** an instrument word (`CHQ`, `CHEQUE`, `NACH`, `ECS`, `ACH`, `CLG`, `MANDATE`, `SI`, `I/W`, `O/W`, `INSUFF`, `FUNDS`, `DRAWER`).
- **Events:** legs of one instrument form one event: grouped by (statement, `instrument_ref`), else by (statement, date, amount); a charges leg without a reference, or with a reference that no return leg has (many banks number every row), joins an event of the same statement and day, or is its own event (a bank only charges for a real return).
- **Kind:** RECEIVED_CHEQUE if any leg says `O/W ... RET`, `OUTWARD ... RTN` or `DEP RET`; else OWN_PAYMENT. An event with no explicit wording either way counts as OWN_PAYMENT (conservative) and is also counted in `params.ambiguous_count` so the CAM can say how many were inferred.
- **Window and status:** the last 6 full months; fewer full months or a gap/partial month inside the window -> PARTIAL; no full month -> INCONCLUSIVE.
- **Worked example (T-BNC-01):** statement Jan-Jun 2026. 10 Jan: `NACH RTN INSUFF BAL` plus `RETURN CHGS 590` same day -> 1 event (OWN, explicit). 3 Mar: `CHQ RET 000123 INSUFFICIENT FUNDS` -> 1 event (OWN, ambiguous: no I/W wording). 7 Apr: `O/W CHQ RET 4471 FUNDS INSUFFICIENT` -> RECEIVED. Decoys `TAX RETURN FILING FEES`, `RETURN GIFTS PVT LTD` -> no event. **BOUNCE_COUNT = 2**, `received_return_count = 1`, `ambiguous_count = 1`.

### 2.11 `EMI_OUTFLOW` v1 (IMPLEMENTED 6 Dec 2026, `kernel/finance/emi.py`)
- **Definition:** a series of recurring debits that look like loan instalments: (a) the same narration family (normalised narration with digits and reference numbers removed) or the same canonical counterparty; (b) at least `emi_min_occurrences` (3) occurrences in distinct, consecutive calendar months; (c) each amount within `emi_amount_tolerance_bp` (200 = 2 %) of the series median; (d) day of month within `emi_day_tolerance_days` (3) of the series median day, with day 29-31 clamped to the month's last day; and (e) at least one occurrence matching the EMI rule (`EMI`, `LOAN`, `NACH`, `ECS`, `ACH DR`, `SI `) or `channel == ECS_NACH`. Condition (e) keeps regular supplier and rent payments out.
- `EMI_OUTFLOW` per month = sum of detected series debits in that month; the range value is the monthly average (half-up paise). Matched transaction ids are the metric's inputs.
- **Worked example (T-EMI-01):** `NACH DR HDFC LOAN 7781` Rs 25,000 on 5 Jan, 4 Feb, 5 Mar, 8 Apr. Median day 5; 8 Apr is +3 (allowed). Amounts equal. **EMI_OUTFLOW = Rs 25,000 a month.**
- Benign look-alikes (must NOT be EMI): `NEFT TO SHREE TRADERS` Rs 40,000 monthly (no EMI keyword, T-EMI-03); a payment to a person named `EMILY` (word boundary, T-EMI-04).
- **Choices made when implementing (6 Dec 2026):** medians are exact (mean of the two middle values for an even count); one pass (amount filter on the group median, then day filter on the median day of the rows that passed); at most one instalment per month and series (the row nearest the median day, ties in canonical order); a group may hold several series (every maximal run of at least 3 consecutive months); the SIP/insurance veto applies to every occurrence, also when the marker is the `ECS_NACH` channel (T-EMI-05); the narration family also drops the reference label words `REF`, `REFNO`, `UTR`, `TXN`, `NO` (T-EMI-01 found that `REF 99120` split a series). The range value is the average over the months the agent passes (the full months covered); a month without an instalment counts as 0.

### 2.12 `MONTHS_COVERED` v1
- **Definition:** the number of calendar months that lie **entirely** inside the union of the stated periods of the applicant's statements (all applicant accounts together).
- **Worked example (T-MC-01):** one statement 15 Jun 2026 to 30 Nov 2026 -> Jul, Aug, Sep, Oct, Nov = **5** (June is partial). With `required_months = 12` every range metric from these statements has status `PARTIAL`.
- **Unit:** `MONTHS` (never `COUNT`, decisions E8).

### 2.12b `AVG_MONTHLY_TURNOVER` v1 (decisions A5; read by the Credit-Risk scorecard)
- **Definition:** RANGE metric, PAISE: the sum of `MONTHLY_TURNOVER` over the covered months divided by `MONTHS_COVERED`, rounded **half-up** to the paise (an average of money, as ABB).
- **Worked example (T-AVGT-01, Week 2):** turnover Rs 10,00,000, Rs 12,00,000 and Rs 11,00,000 over 3 covered months -> 33,00,000 / 3 = **Rs 11,00,000**. Half-up: 100 + 101 + 101 paise over 3 months = 100.67 -> **101** paise.
- **Failures:** `MONTHS_COVERED = 0` -> `INCONCLUSIVE` (`INSUFFICIENT_PERIOD`); fewer than `cashflow.required_months` -> `PARTIAL`.

### 2.13 `ABB` v1 (average bank balance)
- **Definition:** the mean of **daily closing balances** over the covered days. The closing balance of a day is `balance_after_paise` of that day's last transaction (highest `seq`); a day without transactions carries the previous closing balance forward; days before the first transaction use `opening_balance_paise` (or, if absent, the first transaction's balance minus its signed amount). Result rounded half-up to the paise.
- **Why not the average of month-end balances:** month-end averages are exactly what window dressing targets (money parked for the last day of each month). Daily averages give a one-day spike a weight of 1/30.
- **Worked example (T-ABB-01):** 1-5 Jun, opening Rs 10,000. 2 Jun: credit 5,000 (balance 15,000) then debit 2,000 (13,000). 4 Jun: debit 8,000 (5,000). Daily closings 10,000; 13,000; 13,000; 5,000; 5,000. Sum 46,000 / 5 = **Rs 9,200** (920,000 paise).
- **Window-dressing example (T-ABB-02):** 30-day month at Rs 10,000 for 29 days and Rs 5,00,000 on day 30. Month-end method: Rs 5,00,000. Daily method: (29 x 10,000 + 5,00,000) / 30 = 7,90,000 / 30 = Rs 26,333.33 -> 2,633,333.33 paise -> **2,633,333 paise**.
- **Half-up example (T-ABB-03):** daily balances 1 and 2 paise over 2 days -> 1.5 -> **2 paise**; 1, 1, 2 over 3 days -> 1.33 -> **1 paise**.
- **Edge rules:** overdraft balances are negative and included as they are; no balance column but an opening balance -> running balance derived from signed amounts (`params.balance_source = DERIVED`); no balance column and no opening balance -> `INCONCLUSIVE`; stated balances inconsistent -> ABB from the stated balances, status OK, `related_finding_ids` = Intake's `BALANCE_BREAK` finding; days not covered by any statement are excluded (never carried across a gap) and the status is `PARTIAL`. With several applicant accounts, the kernel computes ABB per account and combined (sum of the accounts' daily closings over days covered by all of them); the agent writes only the combined value as the run's one RANGE `ABB` metric (A9), never a second RANGE `ABB` per account.

### 2.14 `MONTH_END_SPIKE_RATIO` v1 (IMPLEMENTED 7 Dec 2026, W2-SW-10, `cashflow.month_end_spikes`)
- **Definition:** per month, `share_bps(credits in the last window_dress_last_days (3) calendar days, credits in the month)`. Written as a MONTH metric; the Fraud agent decides whether it is window dressing (recon note 8.3).
- **Which credits:** all of the month's credits, the same set as that month's `TOTAL_INFLOW` (not only business credits): an own-account transfer or a loan landing on the last day is exactly what window dressing uses. Debits never count.
- **N:** `recon.window_dress_last_days` in `app.yaml` (3), the one value the Fraud agent's window-dressing check also reads; the Cash-Flow agent's `month_end_last_days` is pinned to it by T-CFA-10. Allowed 1..28. February 2028 (leap year): the last 3 days are 27-29 Feb.
- **Failures:** month with zero credits -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`); last N days not all covered by a statement -> `INCONCLUSIVE` (`INSUFFICIENT_PERIOD`), never a share of a part-seen tail. A month whose last N days are covered but whose start is not (a statement starting on 15 Jun) gets its value with status `PARTIAL`.
- **Evidence:** the credits in the last N days (numerator), then the month's other credits (denominator), then the statements' document evidence ids. A 0 bp month still cites its credits and the statement.
- **Worked example (T-SPK-01):** June credits Rs 10,00,000, of which 28-30 June Rs 4,50,000 -> **4500 bp**. On the agent (T-CFA-14): scenario A's June credit moved to 29 Jun -> **10000 bp**, the other 11 months 0.
- **Measured (seed 1, real graph):** A and C 12 months, B and B-single 3 months, all 0 bp OK (the generator puts every credit on the 5th).

### 2.15 Reconciliation ratios (`BANK_TO_GST_RATIO`, `ITR_TO_GST_RATIO`, `FS_TO_GST_RATIO`)
Written by the Fraud agent; the full rules (period alignment, legitimate gaps, direction, unit anomaly) are in the recon design note (`recon_design.md`, written 1 Dec 2026). The finance side fixes the arithmetic:
- `X_TO_GST_RATIO = X / GST`, 4 dp half-even; `GST = 0` -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`).
- **One RANGE `BANK_TO_GST_RATIO` per run** (decisions A5, A6): its `Period` is the whole applicant statement window, and it is the value the scorecard reads. The value is taken over the aligned months inside that window; status `PARTIAL` when any month of the window has no aligned GST period; no aligned month at all -> `INCONCLUSIVE` with `INSUFFICIENT_PERIOD`, still this one metric. A second RANGE candidate in one run is a data error the scorecard refuses (never first-wins). Per-month or per-quarter ratios may also be written, each with its own `Period`; the scorecard ignores them. Guarded by T-A69-01.
- Tolerance: `recon.tolerance_bp` (1000) in `app.yaml`, the single source (ISSUE-2 accepted, decisions A2); `graph.reconcile_tolerance_pct` is gone.
- Mismatch size: `abs(left - right) / max(left, right)` in bp, half-even.
- Bank credits are tax-inclusive, so the GST side used against the bank is the invoice value: taxable + zero-rated + nil/exempt + non-GST outward + IGST + CGST + SGST + cess (whatever the return provides; missing parts are listed in params).
- **Worked example (T-RCN-01):** bank business credits Rs 1.08 crore; GST taxable Rs 1.00 crore + tax Rs 18 lakh = Rs 1.18 crore. Ratio 108 / 118 = 0.915254 -> **0.9153**. Mismatch = 10 lakh / 1.18 crore = 847.46 bp -> **847 bp**, within the 1000 bp tolerance.

### 2.16 `INFLOW_CONCENTRATION` v1 (IMPLEMENTED 7 Dec 2026, W2-SW-10, `cashflow.inflow_concentration`)
The definition handed to Saket in `R-SK-02_metric_handover.md` section 3, unchanged:
- **Definition:** `max over counterparties (business credits from that counterparty) / business credits` over the applicant statement window. Business credits are the `CASH_DEPOSIT_SHARE` base (2.7: not excluded by rules 1-7).
- **Counterparty:** a node of `kernel.recon.parties.resolve_parties` (EXACT only: the same Intake `party_key` or an identical canonical name). POSSIBLE matches never merge, so the value is a lower bound when one buyer appears under spellings that only POSSIBLE-match; the agent skips the POSSIBLE search here (it cannot change the value). Cash credits and credits that name no counterparty count in the denominator and are never attributed, even when a cash row's narration names something.
- **Rounding:** RATIO, 4 dp, rounded **up** (exact integer ceiling, no float): 2,000,001 / 4,000,000 -> **0.5001**, so `POL-CON-001` (at most 0.50) FAILs where half-even would show 0.5000 and PASS. The only RATIO rounded up.
- **Status:** business credits 0 -> `INCONCLUSIVE` (`ZERO_DENOMINATOR`); no business credit attributable -> `INCONCLUSIVE` (`MISSING_INPUT`), never 0; otherwise the window's range status (`coverage_status`). Ties: the smaller node key.
- **Evidence:** the top counterparty's credits (numerator), then the other business credits (denominator), then the statements' document evidence ids.
- **Worked example (T-CON-01):** business credits Rs 50,00,000: SHAKTI TEXTILES PVT LTD and M/S SHAKTI TEXTILES (one EXACT node) Rs 20,00,000, MEHTA STEEL WORKS Rs 15,00,000, cash Rs 5,00,000, unnamed Rs 10,00,000 (a loan disbursal of Rs 7,00,000 is not business) -> **0.4000**.
- **POL-CON-001 through the real policy engine (T-CFA-17, scenario A's real statement with payer names set by hand):** Shakti Apr-Aug, Mehta Sep-Dec: 4,99,94,986 / 11,99,97,070 = 0.416635 -> **0.4167 PASS**; Shakti Apr-Oct: 6,99,99,365 / 11,99,97,070 = 0.583342 -> **0.5834 FAIL**; A with no payer named -> INCONCLUSIVE, rule UNKNOWN (WARN). Since generator 0.7.0, A as generated names its buyers: PASS through the real graph (T-ICF-10).
- **Measured (seed 1, real graph):** A and C OK **0.3334** (C names its buyers on A's schedule) (generator 0.7.0 names the buyers; both are lower bounds, the true top share in the label is 0.4167 because some name variants of the top buyer do not merge); B and B-single PARTIAL **0.2760** (hand: the top buyer sent Rs 80,023.64 of Rs 2,90,020.22 = 8,002,364 / 29,002,022 paise, rounded up). Before 0.7.0: A and C INCONCLUSIVE `MISSING_INPUT`, B and B-single PARTIAL 0.1725 (the cycle's own credit).
- **How to read and quote it (hardening item 25; decision 68):**
  - The value is a **lower bound** on the top buyer's true share. Quote it as "at least 0.3334", never as "0.3334" alone.
  - The cause is splitting: a typo, initials, a truncated name or a city tail can make one buyer into two nodes, so the top share is understated. `POL-CON-001` (at most 0.50) can then PASS on a case whose true share would FAIL.
  - Rounding up only protects against rounding. It does not undo a split.
- **Measured: shipped, merged and true** (seeds 1 to 20, real Cash-Flow `plan`, decision 68, hardening item 26; `docs/architecture/benchmarks/accuracy_report_w2_sw_11.md` section 8):
  - A and C: shipped 0.3333 to 0.3334 against a true share of 0.4167 to 0.4168, so shipped is below the true share on all 20 seeds.
  - Merging POSSIBLE links gives 0.4167 to 0.4168 there. But one of its three links on every seed joins two different buyers (the planted look-alike pair), and it leaves the top share alone only because both of those buyers are small.
  - B and B-single: all three readings are equal (0.2759 to 0.2761 PARTIAL).
  - The shipped reading stays the default. The merged reading is reported, never used.

## 3. Metric catalogue
| Code | Unit | Quantisation | Period | Writer | Formula id v | Inputs (evidence) |
|---|---|---|---|---|---|---|
| `TOTAL_INFLOW` | PAISE | exact | MONTH, RANGE | Cash-Flow | `TOTAL_INFLOW` v1 | all credit T ids |
| `TOTAL_OUTFLOW` | PAISE | exact | MONTH, RANGE | Cash-Flow | `TOTAL_OUTFLOW` v1 | all debit T ids |
| `NET_INFLOW` | PAISE (signed) | exact | MONTH, RANGE | Cash-Flow | `NET_INFLOW` v1 | credit + debit T ids |
| `MONTHLY_TURNOVER` | PAISE | exact | MONTH | Cash-Flow | `MONTHLY_TURNOVER` v1 | business credit T ids |
| `TOTAL_INFLOW_ADJ` | PAISE | exact | RANGE | Cash-Flow | `TOTAL_INFLOW_ADJ` v1 | business credit T ids that stay (a message id is not an evidence id, so it is not cited) |
| `CASH_DEPOSIT_SHARE` | BPS | int, half-even | RANGE, one per run (A9) | Cash-Flow | `CASH_DEPOSIT_SHARE` v1 | cash credit T ids |
| `BOUNCE_COUNT` | COUNT | exact | RANGE (6 m), one per run (A9) | Cash-Flow | `BOUNCE_COUNT` v1 | return-event T ids |
| `EMI_OUTFLOW` | PAISE | half-up (average) | MONTH, RANGE | Cash-Flow | `EMI_OUTFLOW` v1 | series T ids |
| `MONTH_END_SPIKE_RATIO` | BPS | int, half-even | MONTH | Cash-Flow | `MONTH_END_SPIKE_RATIO` v1 | last-N-day credit T ids, then the month's other credit T ids, + statement doc ev ids |
| `INFLOW_CONCENTRATION` | RATIO | 4 dp, rounded **up** | RANGE, one per run | Cash-Flow | `INFLOW_CONCENTRATION` v1 | top party's credit T ids, then other business credit T ids, + statement doc ev ids |
| `MONTHS_COVERED` | MONTHS | exact | RANGE, one per run (A9) | Cash-Flow | `MONTHS_COVERED` v1 | statement doc ev ids |
| `AVG_MONTHLY_TURNOVER` | PAISE | half-up | RANGE | Cash-Flow | `AVG_MONTHLY_TURNOVER` v1 | business credit T ids |
| `ABB` | PAISE (signed) | half-up | RANGE, one per run: combined over the applicant accounts (A9) | Cash-Flow | `ABB` v1 | T ids (balances) + statement doc ev ids |
| `DSCR` | RATIO | 4 dp half-even | FY, one per run (A9) | Cash-Flow | `DSCR` v1 | FS field F ids |
| `CFADS_ANNUAL` | PAISE (signed) | exact | FY, one per run (A9), `DSCR`'s FY | Cash-Flow | `CFADS_ANNUAL` v1 (2.4a) | PAT, depreciation, finance-cost F ids |
| `DEBT_SERVICE_ANNUAL` | PAISE | exact | FY, one per run (A9), `DSCR`'s FY | Cash-Flow | `DEBT_SERVICE_ANNUAL` v1 (2.4a) | finance-cost, current-maturities F ids |
| `DSCR_BANK_PROXY` | RATIO | 4 dp half-even | RANGE | Cash-Flow | `DSCR_BANK_PROXY` v1 | credit + debit + EMI T ids |
| `DSCR_PROFORMA` | RATIO | 4 dp half-even | FY | Structuring (via `FormulaPort`) | `DSCR_PROFORMA` v1 (`DSCR` v1 on the pro-forma request) | FS field F ids + proposal |
| `GST_TURNOVER` | PAISE | exact | MONTH / QUARTER / FY | Fraud | `GST_TURNOVER` v1 | GST field F ids |
| `BANK_TO_GST_RATIO` | RATIO | 4 dp half-even | RANGE, one per run, period = whole applicant statement window (A6); optional MONTH / QUARTER, ignored by the scorecard | Fraud | `RATIO` v1 | T ids + F ids |
| `ITR_TO_GST_RATIO` | RATIO | 4 dp half-even | FY | Fraud | `RATIO` v1 | F ids |
| `FS_TO_GST_RATIO` | RATIO | 4 dp half-even | FY | Fraud | `RATIO` v1 | F ids |
Not metrics (pure helpers via `FormulaPort`, no evidence of their own): `EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI`, `DSCR_EMI_CAPACITY`, `SAFE_DIV`, `BPS_TO_RATIO`. Implemented in `kernel/finance/registry.py` (`calc(request) -> FormulaResult`, `KernelFormulaPort`); a request that passes the contract validators never raises, and every out-of-range value is `INCONCLUSIVE` with `value_text=None` and a reason.

## 4. Missing-data policy
- **Coverage.** `MONTHS_COVERED < cashflow.required_months` -> every RANGE metric from bank data is `PARTIAL` and carries `MONTHS_COVERED`. MONTH metrics for fully covered months are `OK`; for partially covered months they are `PARTIAL` with the covered day range in params.
- **Gap months.** A month inside the overall range but not covered by any statement is listed in `params.gap_months`; ABB never carries a balance across a gap; status `PARTIAL`.
- **Overlapping statements of the same account.** The same real transaction can appear in two statements with **different** ev ids (ev ids include the document hash), so de-duplication by ev id alone does not work (correction to the brief). Rule: within the overlapping dates of two statements with the same `account_no_hash`, transactions are matched on the content key `(txn_date, direction, amount_paise, balance_after_paise, narration text, instrument_ref)` (narration text = the kernel's `normalise_narration` of the raw narration; the contract `narration_norm` is not filled by any parser yet) as multisets: each key counts `max(count in A, count in B)` times, never the sum. The same holds for three or more statements: a row matched in one statement stays available for the next, so the count is the largest single-statement count (T-DEDUP-05). The kept copy is the one from the statement whose `doc_ev_id` sorts first. Two genuinely identical payments on one day in one statement are both kept (T-DEDUP-02).
- **Rejected upstream (contract validators, decisions A3.1/A3.2):** `amount_paise <= 0` or above 10**15, unknown direction, `seq` not strictly increasing or an ev id repeated within a statement, `account_no_hash` differing from the statement's, a negative balance on a non-CC/OD account, `period_start > period_end`. Checked by the kernel across rows and statements (`contract_adapter.case_rows`, fail closed): a row's `statement_id` or `account_holder_key` differing from its statement's, a non-T ev id, a statement id or ev id repeated in the case.
- **Size limits (config, decisions C1):** at most `ingestion.max_statements_per_case` (6) statements per case and `ingestion.max_txns_per_statement` (20000) rows per statement, enforced at ingestion.
- **Period boundaries.** Dates are inclusive; months are calendar months of `txn_date`; financial years run 1 Apr to 31 Mar; a transaction outside its statement's stated period is excluded with `EX_OUT_OF_PERIOD` and listed.
- **Related-party statements** (`holder_role` not `APPLICANT`) are never part of the applicant's cash-flow metrics; they feed only the Fraud graph. ISSUE-1 is **accepted** (decisions A1): a case holds the applicant's and declared related parties' statements, up to 6.
- **No bank statements at all.** Bank metrics are not written; the agent returns `inconclusive` with a MISSING item. No zero-valued metrics are invented.
- **No financial statements.** `DSCR` is `INCONCLUSIVE` (`NO_FINANCIALS`); `DSCR_BANK_PROXY` is still computed and labelled. Under a HARD DSCR policy rule this evaluates to UNKNOWN and blocks, which is intended (Q-S2).

## 5. Failure / edge table
Status column: metric status (OK / PARTIAL / INCONCLUSIVE) or result.
| # | Cause | Detection | Result | Test |
|---|---|---|---|---|
| 1 | No bank statement in case | empty statement list | no bank metrics; agent `inconclusive`, MISSING item | T-FLOW-05 |
| 2 | Statement with zero transactions | empty txn tuple, period present | flows 0 (OK), ABB = opening balance | T-FLOW-06 |
| 3 | Single transaction | len 1 | computed normally | T-FLOW-07 |
| 4 | Same txn in two overlapping statements | content-key multiset | counted once | T-DEDUP-01 |
| 5 | Two identical txns, same day, same statement | different `seq` | both counted | T-DEDUP-02 |
| 6 | Month with no transactions inside coverage | no rows in month | month flows 0 (OK); ABB carries forward | T-FLOW-08 |
| 7 | Gap month between statements | coverage union has a hole | PARTIAL, `gap_months` listed, no carry-forward | T-MC-03 |
| 8 | Statement starts mid-month | stated `period_start` not day 1 | month not counted in MONTHS_COVERED; month metrics PARTIAL | T-MC-01 |
| 9 | Leap day (29 Feb 2028) | calendar arithmetic | counted as a day in ABB | T-ABB-05 |
| 10 | Amount of exactly 1 paise | - | exact | T-FLOW-09 |
| 11 | Amount > MAX_PAISE | paise guard | OVERFLOW -> INCONCLUSIVE | T-NUM-22 |
| 12 | Amount <= 0 or bad direction | contract validator | rejected upstream; kernel raises FinanceInputError | T-FLOW-10 |
| 13 | Overdraft (negative balances) | sign | included as negative | T-ABB-04 |
| 14 | No balance column, opening present | `balance_after_paise` None | running balance derived; `balance_source=DERIVED` | T-ABB-06 |
| 15 | No balance column, no opening | both None | ABB INCONCLUSIVE | T-ABB-07 |
| 16 | Stated balances inconsistent | Intake BALANCE_BREAK finding | ABB from stated balances; finding referenced | T-ABB-08 |
| 17 | Transaction outside stated period | date check | excluded `EX_OUT_OF_PERIOD`, listed | T-CLS-07 |
| 18 | Input order shuffled | canonical sort | identical output | P-CF-01 |
| 19 | Same-day order | `seq` | last `seq` gives the closing balance | T-ABB-09 |
| 20 | Business credits = 0 | zero denominator | CASH_DEPOSIT_SHARE INCONCLUSIVE | T-CASH-02 |
| 21 | All business credits are cash | - | 10000 bp | T-CASH-04 |
| 22 | Company name contains CASH | word-boundary rule | not cash | T-CASH-03 |
| 23 | Regular supplier payment, no EMI keyword | rule (e) | not EMI | T-EMI-03 |
| 24 | Counterparty named EMILY | word boundary | not EMI | T-EMI-04 |
| 25 | EMI due on 31st, short months | day clamp | still one series | T-EMI-05 |
| 26 | EMI amount changes beyond 2 % (rate reset) | tolerance | two series | T-EMI-06 |
| 27 | Only 2 EMI occurrences | min occurrences | not detected | T-EMI-07 |
| 28 | Bounce with charges leg same day | instrument grouping | one event | T-BNC-01 |
| 29 | Return of a cheque the applicant deposited (O/W RTN) | wording rule | not in BOUNCE_COUNT; `received_return_count` | T-BNC-01 |
| 30 | Narration contains RETURN in a name | word-boundary rule | not a bounce | T-BNC-03 |
| 31 | Hostile narration (very long, NUL, newline, unicode lookalike letters) | normalisation + word boundaries | no crash, no false match | T-CLS-09 |
| 32 | Fewer months than required | MONTHS_COVERED | range metrics PARTIAL | T-MC-02 |
| 33 | No financial statements | none in case | DSCR INCONCLUSIVE `NO_FINANCIALS` | T-DSCR-04 |
| 34 | Part-year financials | `months_in_period < 12` | DSCR PARTIAL, not annualised | T-DSCR-05 |
| 35 | Current maturities missing | None | DSCR INCONCLUSIVE, never 0 | T-DSCR-06 |
| 36 | No debt (DS = 0) | zero denominator | DSCR INCONCLUSIVE; policy reads DSCR_PROFORMA (A18) | T-DSCR-07, T-PRO-01 |
| 37 | Negative CFADS | sign | negative DSCR, OK status; `CFADS_ANNUAL` negative, OK | T-DSCR-03, T-CFD-02 |
| 37b | Current maturities missing, for the two sides | None | only `DEBT_SERVICE_ANNUAL` INCONCLUSIVE `MISSING_INPUT`; `CFADS_ANNUAL` keeps its value | T-CFD-03 |
| 37c | No debt, for the two sides | DS = 0 | `DEBT_SERVICE_ANNUAL` = 0, OK (a true value); only `DSCR` is `ZERO_DENOMINATOR` | T-CFD-02 |
| 37d | `CFADS_ANNUAL` or `DEBT_SERVICE_ANNUAL` above the paise cap | `ensure_*_paise` | INCONCLUSIVE `OVERFLOW` | T-CFD-05 |
| 38 | `min_dscr` missing, <= 0 or > 10 | range check | capacity INCONCLUSIVE | T-CAP-03 |
| 39 | Capacity negative | sign | 0 with `capacity_shortfall_paise` | T-CAP-02 |
| 40 | No EMI detected | zero denominator | DSCR_BANK_PROXY INCONCLUSIVE | T-PROXY-02 |
| 41 | Month with zero credits | zero denominator | spike ratio INCONCLUSIVE for that month | T-SPK-02 |
| 42 | Month's last 3 days not covered | coverage | spike ratio INCONCLUSIVE (`INSUFFICIENT_PERIOD`) for that month; only the month's start not covered: value kept, PARTIAL | T-SPK-03 |
| 42b | No business credit names a counterparty | missing input | `INFLOW_CONCENTRATION` INCONCLUSIVE `MISSING_INPUT`, never 0 | T-CON-03 |
| 43 | Loan rate > 60 % | range | EMI INCONCLUSIVE OUT_OF_RANGE | T-AMT-04 |
| 44 | Tenure 0 or > 360 | range | EMI INCONCLUSIVE OUT_OF_RANGE | T-AMT-04 |
| 45 | Huge or non-finite Decimal | guards | OVERFLOW / NON_FINITE | T-NUM-07, T-NUM-19 |
| 46 | Caller changed the global decimal context | local context | no effect | T-NUM-10 |
| 47 | Re-check message names unknown or debit ids | lookup | TOTAL_INFLOW_ADJ INCONCLUSIVE + AgentError | T-RC-02 |
| 48 | Re-check message empty or with duplicates | set semantics | ADJ = business credits / duplicates ignored | T-RC-03 |
| 49 | Several applicant accounts | `account_no_hash` | ABB per account + combined in the kernel; the agent writes the combined one only (A9) | T-ABB-10 |
| 50 | Related-party statements in case | `holder_role` | excluded from applicant metrics | T-CLS-08 |
| 51 | Value date and txn date in different months | rule | `txn_date` decides the month | T-FLOW-11 |
| 52 | Promoter pays in capital | KYC EXACT match | `EX_PROMOTER_CAPITAL`, not turnover | T-CLS-06 |
| 53 | Credit with only a POSSIBLE match to a promoter | match level | stays BUSINESS; Fraud reports POSSIBLE_SAME_PARTY | T-CLS-10 |

## 6. Test plan
Implemented and passing (as of 2 Dec 2026, contracts v0.2.2): T-NUM-01..31, P-NUM-01..06, T-AMT-01..08, P-AMT-01..06, T-REG-01..10, T-DSCR-01..03, -07, -08, T-PRO-01..06, T-CAP-01..05, T-ADP-01..10, T-GUARD-01..03, T-PER-01..14, P-PER-01..02, T-NAR-01..05, P-NAR-01, T-CLS-01..10, T-FLOW-05..13, T-CASH-01..04, P-CF-01..04, T-BNC-01..06, P-BNC-01, T-ABB-01..12, T-DEDUP-01..04; 100 % line and branch coverage on all 11 `kernel/finance` modules.
Planned (golden values are the worked examples above; every module also gets the property tests):
| Prefix | Function | When |
|---|---|---|
| T-CLS-01..10 | `classify_credits` | Fri 4 / Sat 5 Dec |
| T-FLOW-01..11 | `monthly_flows` (inflow, outflow, net, turnover) | Fri 4 Dec |
| T-RC-01..03 | `total_inflow_adjusted` | Sat 5 Dec |
| T-CASH-01..04 | `cash_deposit_share` | Fri 4 Dec |
| T-BNC-01..05 | `bounce_events` / count | Sat 5 Dec |
| T-ABB-01..10 | `average_daily_balance` | Sat 5 Dec |
| T-MC-01..03 | `months_covered` | Fri 4 Dec (with spike F5 periods) |
| T-DEDUP-01..03 | overlap de-duplication | Sat 5 Dec |
| T-EMI-01..07 | EMI detection | Week 2 |
| T-SPK-01..05, P-SPK-01, T-CFA-16 | `MONTH_END_SPIKE_RATIO` (2.14) | DONE 7 Dec (W2-SW-10) |
| T-CON-01..03, P-CON-01, T-CFA-17 | `INFLOW_CONCENTRATION` (2.16), POL-CON-001 PASS/FAIL/UNKNOWN through the real policy engine | DONE 7 Dec (W2-SW-10) |
| T-CFD-01..06, P-CFD-01, T-CFA-23..25 | `CFADS_ANNUAL`, `DEBT_SERVICE_ANNUAL` (2.4a): kernel, then A, B and C through the real agent and store | DONE 7 Dec (W2-SW-14) |
| T-DSCR-04..06, T-PROXY-01..02, T-AVGT-01 | DSCR metric from FS, bank proxy, average turnover | Week 2 (the pure DSCR, pro-forma and capacity formulas are done) |
| T-RCN-01.. | reconciliation arithmetic | Week 2 (with recon) |
| P-CF-01 | shuffled input gives identical output | every calculator |
| P-CF-02 | monthly values sum to the range value | flows |
| P-CF-03 | running a calculator twice gives the same result (idempotence) | every calculator |
| P-CF-04 | de-duplication is order-independent and deterministic; per content key the kept count is between the largest single-statement count and the total. (It is deliberately NOT idempotent on its own output: the max rule would treat the kept copies as duplicates. It is always applied to raw statements. Found by the property test, 1 Dec 2026.) | dedup |

## 7. Open questions
| Id | For | Question | My proposal |
|---|---|---|---|
| Q-N1 | Nikhil | ISSUE-1: several bank statements per case (applicant + related parties) so multi-hop cycles are visible? | **DECIDED (A1, 2 Dec): accepted**, max 6 statements per case; one account -> `MULTIHOP_NOT_ASSESSABLE` |
| Q-N2 | Nikhil, Saket | ISSUE-2: single source for the reconciliation tolerance | **DECIDED (A2): accepted**, `recon.tolerance_bp: 1000` |
| Q-N3 | Nikhil | `required_months`: 6 or 12? | **DECIDED (A11): 12**, `cashflow.required_months` |
| Q-N4 | Nikhil | Where does a metric list its excluded credits with reason codes? `Metric` has no `params` in the architecture | **DECIDED (A16): accepted** (cap 500 excluded ids, A8) |
| Q-S1 | Saket | Confirm `DSCR_BANK_PROXY` must never satisfy a `DSCR` rule | yes: separate code |
| Q-S2 | Saket | A HARD DSCR rule with `DSCR` INCONCLUSIVE becomes UNKNOWN and blocks | intended; write it in both notes |
| Q-S3 | Saket | A debt-free business has DS = 0, so `DSCR` is INCONCLUSIVE and a HARD rule would block it. Should the policy rule be evaluated on a **pro-forma** DSCR including the proposed EMI? | **DECIDED (A18): `DSCR_PROFORMA`** (section 2.4b), implemented 2 Dec |
| Q-H1 | Hansika | Does Intake fill `seq`, `channel`, `instrument_ref`, `reversal_of`? | `seq` required; others optional |
