# CCR-003: Finance, reconciliation and fraud contract needs
Requested by: Sathwik   Date: Tue 1 Dec 2026   Needed by: before contracts v0.1 (Wed 2 Dec 18:00) where possible; all items before the v1.0 freeze (Sun 6 Dec)

Scope: types and ports that `kernel/finance`, `kernel/recon`, the Cash-Flow agent and the Fraud agent need.
Rules followed: no `float`, no `Any`, no free-text routing, pydantic and the standard library only.
Status of this document: **FINAL from the requester's side (1 Dec 2026)**; decided by Nikhil, see docs/contracts/decisions/CCR-003-004-decisions.md and CCR-003-004-supplement.md; all accepted items are in contracts 1.0.0 (section 15). Draft and items 16-19 written 1 Dec 2026 (items 16-18 while writing the finance design note, item 19 after spike F3). Item numbers are stable so they can be referred to as `CCR-003/n`.
Section 14 (v0.1 gap list) written 2 Dec 2026 against contracts v0.1. Nikhil's decisions file (`docs/contracts/decisions/`, section A) was not on any branch when this was written (2 Dec 2026, 06:30 UTC); section 15 is updated in a separate commit when it lands.

**Two decisions are needed from Nikhil first: ISSUE-1 (item 1) and ISSUE-2 (item 2).** Everything else is field-level detail.

---

## 1. ISSUE-1: what data makes a cycle visible? (decision needed from Nikhil)

### Problem
The approved spec says the Fraud agent runs a bounded cycle search to catch circular trading (scenario B).
A single bank statement of ONE account only contains edges that touch the account holder: `applicant -> P` (debit) and `P -> applicant` (credit).
A real cycle `A -> B -> C -> A` needs the edges `B -> C` and `C -> A`, which are not in A's statement.
So on one statement, a graph built from that statement is a star around the applicant, and **the only cycles it can ever contain have length 2** (A -> P -> A). A 3, 4 or 5 hop cycle search on that data always returns nothing, which would look like a clean result when it is really "not assessed".

### What one statement can show
| Pattern | Visible on one statement? |
|---|---|
| 2-hop round-trip (money to P, similar money back from P within a window) | yes |
| Net-zero counterparty (large debits and credits with the same party) | yes |
| Suspiciously regular pass-through (credit in, near-equal debit out within days) | yes |
| True 3 to 5 hop cycle | **no**; needs other ledgers |

### Proposal
1. A case may contain **several bank statements**: the applicant's own accounts plus accounts of declared related parties (promoters, group entities) that the lender asked for. Each `BankStatement` carries `account_holder_key` and `account_no_hash` and a `holder_role` (item 3.2).
2. The transaction graph is built from **all transactions across all statements in the case**. Nodes are canonical party keys (account holders included). An edge aggregates transactions from one party to another inside the window.
3. With only one account in the case, the Fraud agent reports 2-hop round-trips and net-zero patterns only, and emits a `MULTIHOP_NOT_ASSESSABLE` **limitation finding** (basis MISSING) saying "multi-hop circular trading cannot be assessed from one account". This is never presented as a clean bill.
4. **Request to the generator (Nikhil's decision):** scenario B "circular" includes the extra statements, e.g. applicant A plus related entities B and C, with A -> B, B -> C, C -> A transfers of near-equal amounts inside 90 days, each visible in the payer's and/or payee's statement. The labels list the transaction ids on each cycle edge.
5. Same transfer seen from both sides (A's debit to B and B's credit from A) must not become two edges. Proposal: the edge is built from the **payer side** when the payer's statement is in the case, otherwise from the payee side. Linking the two legs is done by the Fraud agent (amount + date window + parties), not by the contract. Contract need: none beyond `account_holder_key` on both legs.

Alternative if Nikhil prefers a smaller change: keep one statement per case and drop multi-hop cycle detection from the claims (detector reports 2-hop round-trips only, plus the limitation finding). I recommend the proposal above because scenario B is a demo scenario and "circular trading" is named in UC1.

Test that proves it: `tests/recon/test_graph_build.py::test_single_statement_graph_has_no_cycles_longer_than_2` and `::test_three_statement_fixture_contains_planted_3_cycle` (mine, once fixtures exist).

## 2. ISSUE-2: one source of truth for the reconciliation tolerance (decision needed from Nikhil and Saket)

- `config/app.yaml` already has `graph.reconcile_tolerance_pct: 10`.
- Saket's policy file is expected to have a SOFT rule about reconciliation with its own tolerance.
- Two numbers would drift (detector says WITHIN at 10 %, policy says FAIL at 8 %, or the reverse).

Proposal:
1. `app.yaml` holds the **detection** tolerance, once, in basis points: `recon.tolerance_bp: 1000` (= 10 %). It replaces `graph.reconcile_tolerance_pct` (basis points let us tune to e.g. 750 = 7.5 % without a float).
2. The policy rule does **not** restate a number. It reads the Fraud agent's output: e.g. soft rule "no `GST_BANK_MISMATCH` finding with severity >= MEDIUM". If Saket needs the number for display, he reads it from the finding's `params.tolerance_bp`.

## 3. Parsed document types

For each field: who fills it (`Intake` = Hansika's parsers/normaliser, `Gen` = Nikhil's generator for canonical fixtures, `Derived` = my kernel computes it, never stored in the contract).

### 3.1 `Transaction`
| Field | Type | Constraint | Filled by | Why |
|---|---|---|---|---|
| `ev_id` | `EvidenceRef` (kind T) | unique per case | Intake | every finding cites transactions by this id (UC1 rule) |
| `statement_id` | `str` | refers to a `BankStatement` | Intake | group by account |
| `account_holder_key` | `str` | non-empty, normalised party key | Intake | graph node for the statement owner (ISSUE-1) |
| `account_no_hash` | `str` | hex SHA-256 of the normalised account number | Intake | distinguish two accounts of the same holder; raw number never stored in logs |
| `seq` | `int` | >= 0, strictly increasing within a statement in printed order | Intake | intra-day order; ABB needs "closing balance after the last transaction of the day"; must not be parsed out of the ev_id string |
| `txn_date` | `date` | | Intake | posting date |
| `value_date` | `date \| None` | | Intake | some banks print both; interest/cheque clearing differ |
| `direction` | `Literal["CR","DR"]` | | Intake | sign is never inferred from a minus sign in maths |
| `amount_paise` | `int` | `> 0` and `<= 10**15` | Intake | always positive; direction gives the sign |
| `balance_after_paise` | `int \| None` | may be **negative** (OD/CC accounts); `abs <= 10**15` | Intake | ABB; `None` if the layout has no balance column |
| `narration` | `str` | as printed, max 512 chars | Intake | rule matching (cash, bounce, EMI...); never logged |
| `narration_norm` | `str` | uppercase, whitespace collapsed, control chars removed | Intake | rules match on this; one normalisation for everyone |
| `counterparty_raw` | `str \| None` | as printed, max 256 chars | Intake | fuzzy matching and display; never logged |
| `party_key` | `str \| None` | Intake's light normalisation | Intake | first layer of party identity; I add a second canonicalisation (item 4) |
| `instrument_ref` | `str \| None` | cheque no. / UTR / RRN, max 64 | Intake | links a bounce to the original cheque; links reversal legs |
| `channel` | `Literal["CASH","CHEQUE","NEFT","RTGS","IMPS","UPI","ECS_NACH","CARD","INTERNAL","OTHER"] \| None` | | Intake if the layout shows it | cash share and EMI detection are more reliable with it; when `None` I fall back to narration rules |
| `reversal_of` | `EvidenceRef \| None` | must refer to a T id in the same statement | Intake only if the bank prints an explicit link; otherwise `None` and I derive it | reversal-pattern detector |

**Derived by me, NOT in the contract:** `is_cash`, `is_bounce`, `is_emi`, turnover class. Reason: these are versioned rule outputs, and putting them in the contract would freeze rule logic into the data model. If Hansika already derives `is_cash`, it can stay as an optional hint, but my rules stay the source of truth and the metric records which was used.

### 3.2 `BankStatement`
| Field | Type | Constraint | Why |
|---|---|---|---|
| `statement_id`, `doc_ev_id` | `str`, `EvidenceRef` | | link to document |
| `account_holder_key` | `str` | | ISSUE-1 |
| `account_no_hash` | `str` | | ISSUE-1; dedupe of overlapping statements of the same account |
| `holder_role` | `Literal["APPLICANT","PROMOTER","RELATED_ENTITY","OTHER"]` | | graph validity rule "cycle touches applicant or declared related party"; related-party detector |
| `account_type` | `Literal["CURRENT","SAVINGS","CC","OD","OTHER"]` | | negative balances legal only on CC/OD |
| `period_start`, `period_end` | `date` | `start <= end`; as **stated on the statement**, not first/last txn date | ABB over the stated period; `MONTHS_COVERED`; a quiet month with no transactions is still covered |
| `opening_balance_paise`, `closing_balance_paise` | `int \| None` | may be negative | ABB carry-forward from day 1; balance check cross-reference |
| `transactions` | `tuple[Transaction, ...]` | | |

### 3.3 `GstReturn` (one object per return per period)
| Field | Type | Why |
|---|---|---|
| `form` | `Literal["GSTR1","GSTR3B"]` | GSTR-1 vs GSTR-3B comparison |
| `gstin_hash` | `str` | a case may have two GSTINs (two states); never compare across GSTINs silently |
| `period` | `Period` (item 7) | monthly or QRMP quarter |
| `filing_frequency` | `Literal["MONTHLY","QUARTERLY"]` | QRMP alignment |
| `filing_status` | `Literal["FILED","NOT_FILED","UNKNOWN"]` | `MISSING_FILING` finding |
| `taxable_outward_paise` | `int >= 0` | main comparison value (taxable value, tax-exclusive) |
| `zero_rated_paise`, `nil_exempt_paise`, `non_gst_paise` | `int >= 0 \| None` | legitimate gap between GST taxable value and bank credits |
| `igst_paise`, `cgst_paise`, `sgst_paise`, `cess_paise` | `int >= 0 \| None` | bank credits are tax-inclusive; needed to compare like with like |
| `filed_on` | `date \| None` | late filing context |
| `field_ev_ids` | `Mapping[str, EvidenceRef]` | per-field kind F evidence (field name -> ev id) so a finding can cite the exact return cell |

### 3.4 `ItrReturn`
`assessment_year: str` (e.g. "2026-27"), `period: Period` (kind FY), `gross_receipts_paise: int >= 0`, `net_profit_paise: int` (can be negative), `presumptive_scheme: Literal["44AD","44ADA","NONE","UNKNOWN"]` (presumptive filers report turnover differently; affects tolerance semantics), `field_ev_ids: Mapping[str, EvidenceRef]`.

### 3.5 `FinancialStatements` (DSCR needs these exact lines)
| Field | Type | Used for |
|---|---|---|
| `period` | `Period` (kind FY) | latest full FY |
| `months_in_period` | `int` 1..12 | part-year accounts give DSCR `PARTIAL` |
| `audited` | `bool` | context for the CAM |
| `revenue_from_operations_paise` | `int >= 0` | `FS_MISMATCH` vs GST annual turnover |
| `profit_after_tax_paise` | `int` (may be negative) | DSCR numerator |
| `depreciation_paise` | `int >= 0` | DSCR numerator (non-cash add-back) |
| `finance_cost_paise` | `int >= 0` | DSCR numerator and denominator (interest on borrowings) |
| `current_maturities_ltd_paise` | `int >= 0 \| None` | DSCR denominator: scheduled principal repayment in the year (from "current maturities of long-term debt"); `None` gives DSCR `INCONCLUSIVE`, never a guessed 0 |
| `total_borrowings_paise` | `int >= 0 \| None` | context, leverage |
| `field_ev_ids` | `Mapping[str, EvidenceRef]` | every DSCR input cited |

### 3.6 `KycPack` (related-party detector)
Needs a list of `RelatedPerson(party_key: str, role: Literal["DIRECTOR","PROMOTER","PARTNER","PROPRIETOR","GROUP_ENTITY","GUARANTOR"], ev_id: EvidenceRef)`. Names themselves stay in the evidence store; I only need keys + evidence ids.

## 4. Counterparty identity types
```
PartyMatch(left_key: str, right_key: str, score_bp: int  # 0..10000
           level: Literal["EXACT","POSSIBLE","DIFFERENT"], method: Literal["KEY_EQUAL","SEQ_RATIO","TOKEN_SET"],
           method_version: int)
```
- Produced by `kernel/recon` (deterministic, standard library only). Needed in contracts only because findings reference it in `params` and the Challenger reads `match_level`.
- **Contract validator (Nikhil):** a `Finding` whose `params["match_level"] == "POSSIBLE"` must have `severity <= MEDIUM`. Test: `tests/contracts/test_finding_validators.py::test_possible_match_caps_severity_at_medium`.
- Graphs merge parties only at EXACT. POSSIBLE links become `POSSIBLE_SAME_PARTY` findings and are never merged silently (failure mode 6 in the architecture).

## 5. Metric codes
Proposed units: `PAISE` (int), `BPS` (int, a share 0..10000 or a tolerance), `RATIO` (Decimal string, unbounded), `COUNT` (int), `MONTHS` (int).
Ratios are quantised to **4 decimal places**, rounding mode `ROUND_HALF_EVEN` (provisional, confirmed by spike F1 and written in the finance design note on 1 Dec 2026).

| Code | Unit | Quantisation | Period | Writer | Notes |
|---|---|---|---|---|---|
| `ABB` | PAISE | integer paise, half-up | RANGE (statement coverage) | Cash-Flow | mean of daily closing balances |
| `TOTAL_INFLOW` | PAISE | exact | MONTH and RANGE | Cash-Flow | all credits |
| `TOTAL_OUTFLOW` | PAISE | exact | MONTH and RANGE | Cash-Flow | all debits |
| `TOTAL_INFLOW_ADJ` | PAISE | exact | RANGE | Cash-Flow | business credits minus credits listed in a `RECHECK_INFLOW_EXCLUDING` message |
| `NET_INFLOW` | PAISE (may be negative) | exact | MONTH and RANGE | Cash-Flow | inflow minus outflow |
| `MONTHLY_TURNOVER` | PAISE | exact | MONTH | Cash-Flow | business credits only (exclusion rules versioned) |
| `CASH_DEPOSIT_SHARE` | BPS | integer bp, half-even | RANGE | Cash-Flow | cash credits / business credits |
| `EMI_OUTFLOW` | PAISE | exact | MONTH (average over RANGE also) | Cash-Flow | detected recurring debits |
| `BOUNCE_COUNT` | COUNT | exact | RANGE (last 6 months) | Cash-Flow | return/bounce events |
| `MONTH_END_SPIKE_RATIO` | BPS | integer bp | MONTH | Cash-Flow | share of a month's credits in its last N days |
| `MONTHS_COVERED` | MONTHS | exact | RANGE | Cash-Flow | full calendar months covered by statements |
| `DSCR` | RATIO | 4 dp | FY | Cash-Flow | from financial statements only |
| `DSCR_BANK_PROXY` | RATIO | 4 dp | RANGE | Cash-Flow | **separate code on purpose**: a proxy can never satisfy a policy rule written for `DSCR` |
| `GST_TURNOVER` | PAISE | exact | MONTH / QUARTER / FY | Fraud | from GSTR-3B (or GSTR-1, stated in params) |
| `BANK_TO_GST_RATIO` | RATIO | 4 dp | aligned window | Fraud | |
| `ITR_TO_GST_RATIO` | RATIO | 4 dp | FY | Fraud | |
| `FS_TO_GST_RATIO` | RATIO | 4 dp | FY | Fraud | |

Request to Nikhil for the `Metric` type:
- `value` is `int | DecimalStr | None`; `None` is allowed **only** when `status == INCONCLUSIVE`, and then `inconclusive_reason: str` (a code from a small enum, e.g. `ZERO_DENOMINATOR`, `MISSING_INPUT`, `NO_FINANCIALS`) is required.
- `status: OK | PARTIAL | INCONCLUSIVE` as in the architecture, plus `related_finding_ids: tuple[str, ...]` so ABB can reference Intake's `BALANCE_BREAK` finding when it was computed from inconsistent stated balances.
- Contract test: a metric with `unit=RATIO` whose value has more than 4 decimal places is rejected; a CALCULATED metric without `input_ev_ids` is rejected (already in the architecture).

## 6. Finding codes and params
Severity order assumed: `INFO < LOW < MEDIUM < HIGH < CRITICAL` (please confirm the enum).
`params` type: `Mapping[str, int | str | bool]` (no floats, no nested objects). Per-code required keys are listed below; Nikhil's validator checks the required keys exist and have the right type. All money in params is paise, all shares/tolerances in bp.

| Code | Basis | Required params (type) | Evidence rule |
|---|---|---|---|
| `CIRCULAR_TRADING` | RISK_INDICATOR | `cycle_len` int, `cycle_party_keys` str (`>`-joined in cycle order), `cycle_total_paise` int, `amount_spread_bp` int, `elapsed_days` int, `match_level` str | every T id on every cycle edge (within cap) |
| `ROUND_TRIPPING` | RISK_INDICATOR | `party_key` str, `pair_count` int, `total_paise` int, `share_of_turnover_bp` int, `window_days` int, `match_level` str | both legs of every pair |
| `GST_BANK_MISMATCH` | RISK_INDICATOR | `period_label` str, `gst_paise` int, `bank_paise` int, `ratio_bp` int, `tolerance_bp` int, `direction` str (`BANK_BELOW_GST` / `BANK_ABOVE_GST`), `adjusted` bool (after re-check) | GST field (F) ids + largest contributing credits (T) |
| `GST_1_3B_MISMATCH` | RISK_INDICATOR | `period_label`, `gstr1_paise`, `gstr3b_paise`, `ratio_bp`, `tolerance_bp` | F ids of both returns (no T ids: allowed, see item 8) |
| `ITR_MISMATCH` | RISK_INDICATOR | `fy_label`, `itr_paise`, `gst_paise`, `ratio_bp`, `tolerance_bp`, `direction` | F ids |
| `FS_MISMATCH` | RISK_INDICATOR | `fy_label`, `fs_paise`, `gst_paise`, `ratio_bp`, `tolerance_bp`, `direction` | F ids |
| `WINDOW_DRESSING` | RISK_INDICATOR | `period_label`, `spike_share_bp`, `spike_credit_paise`, `reversed_out_paise`, `last_days` int | spike credits + matching debits |
| `RELATED_PARTY` | RISK_INDICATOR | `party_key`, `role` str, `inflow_share_bp`, `outflow_share_bp`, `match_level` | the related-party transactions + KYC ev id |
| `REVERSAL_PATTERN` | RISK_INDICATOR | `reversal_count` int, `reversed_paise` int, `share_of_credits_bp` int, `near_period_end_count` int | both legs |
| `UNIT_ANOMALY` | CONTRADICTION | `pair` str, `ratio_bp`, `suspected_factor` int (100, 1000, 100000, 10000000) | F ids; mismatch finding for that pair is suppressed |
| `MISSING_FILING` | MISSING | `form` str, `period_label` str | none required: `no_txn_reason="MISSING_DOCUMENT"` |
| `CYCLE_SEARCH_TRUNCATED` | MISSING | `ops_used` int, `cycles_found` int, `budget_kind` str (`OPS`/`CYCLES`/`WALL_TIME`), `reproducible` bool | none required: `no_txn_reason="SEARCH_BUDGET"` |
| `MULTIHOP_NOT_ASSESSABLE` | MISSING | `accounts_in_case` int | none required: `no_txn_reason="SINGLE_ACCOUNT"` |
| `POSSIBLE_SAME_PARTY` | INFERRED | `left_key`, `right_key`, `score_bp` int, `method` str | T ids of transactions carrying each name (a few, deterministic) |

## 7. Period model
```
Period(kind: Literal["MONTH","QUARTER","FY","RANGE"], start: date, end: date, label: str)
```
- Validators: `start <= end` (inclusive both ends); `MONTH` starts on day 1 and ends on the month's last day; `QUARTER` is an Indian FY quarter (Apr-Jun, Jul-Sep, Oct-Dec, Jan-Mar); `FY` is 1 Apr to 31 Mar; `label` is canonical (`2026-04`, `FY2026-27-Q1`, `FY2026-27`, `2026-06-15..2026-11-30`).
- I added `RANGE` (not in the original brief) because statement coverage (e.g. 15 Jun to 30 Nov) is none of MONTH/QUARTER/FY, and `ABB`, `BOUNCE_COUNT`, `MONTHS_COVERED` are over that range.
- Proposal: `Metric.period` **is** this type; `GstReturn.period`, `ItrReturn.period`, `FinancialStatements.period` too.
- Helpers (`fy_of(date)`, `months_between`, `align`) live in `kernel/finance/periods.py` (mine, spike F5) so `contracts/` stays types-only.

## 8. Evidence list size on findings
A mismatch can involve hundreds of transactions.
- `Finding.ev_ids` max **60**.
- Deterministic selection when there are more: required document evidence (F/R ids) first, then transactions by amount descending, ties by `ev_id` ascending.
- `params` then also carries `total_txn_count` int, `total_amount_paise` int, `ev_ids_truncated` bool.
- Rule (UC1: fraud flags traceable to transaction IDs): a finding with basis `RISK_INDICATOR` must cite **at least one kind-T id**, except the codes that compare documents only (`GST_1_3B_MISMATCH`, `ITR_MISMATCH`, `FS_MISMATCH`, `UNIT_ANOMALY`), which must cite at least one kind-F id. Basis `MISSING` findings need `no_txn_reason` instead.
- Nikhil decides the cap. Test: `tests/contracts/test_finding_validators.py::test_ev_ids_cap`, `::test_risk_indicator_requires_txn_evidence`.

## 9. `FormulaPort` (Saket's Structuring agent calls this)
Problem: the draft `Metric` requires non-empty `input_ev_ids` for CALCULATED metrics, but `EMI_AMORT(principal, rate, tenure)` takes proposal numbers, not document evidence.

Proposal: two layers.
- (a) `FormulaPort.calc(request: FormulaRequest) -> FormulaResult` for pure numeric helpers. No evidence requirement; **the caller** cites the evidence of its own inputs in its own records.
- (b) Evidence-bound `Metric`s are created only by the Cash-Flow agent through its writer.

I propose **typed request models** (a discriminated union on `formula_id`) instead of `Mapping[str, int | str]`, so a wrong key or a rupee value in a paise field is caught by mypy/pydantic, not at run time:
```
EmiAmortReq(formula_id="EMI_AMORT", principal_paise: int, rate_bps: int, tenure_months: int)
MaxPrincipalReq(formula_id="MAX_PRINCIPAL_FOR_EMI", emi_capacity_paise: int, rate_bps: int, tenure_months: int)
DscrReq(formula_id="DSCR", profit_after_tax_paise: int, depreciation_paise: int, finance_cost_paise: int,
        principal_repayment_paise: int)
DscrEmiCapacityReq(formula_id="DSCR_EMI_CAPACITY", cfads_annual_paise: int, existing_debt_service_annual_paise: int,
                   min_dscr: DecimalStr)
SafeDivReq(formula_id="SAFE_DIV", numerator: int | DecimalStr, denominator: int | DecimalStr, places: int)
BpsToRatioReq(formula_id="BPS_TO_RATIO", bps: int)
FormulaRequest = Annotated[Union[...], Field(discriminator="formula_id")]

FormulaResult(formula_id: str, formula_version: int, status: Literal["OK","INCONCLUSIVE"],
              value_text: str | None, unit: Literal["PAISE","RATIO","BPS"], reason: str | None)
```
- `DSCR_EMI_CAPACITY` is **added** beyond the original list: Structuring computes `amount = min(requested, policy cap, DSCR capacity)` (architecture section 7), and the capacity formula should live in the single formula module (FC-3), not be re-derived in Structuring. `min_dscr` comes from the policy file as an argument; never hard-coded in the kernel.
- `status=INCONCLUSIVE` always has `value_text=None` and a `reason`; never 0, never infinity.
- Alignment: Saket's CCR-002 item 10 asks for the same three formulas (`EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI`, `DSCR`). CCR-002 was not visible on any branch on 1 Dec, so alignment is to be confirmed with Saket; ids above are the proposal for both.
- I implement the port in `kernel/finance/registry.py`; the orchestrator wires it into the Structuring context.

## 10. Messages: the Fraud -> Cash-Flow re-check
When GST vs bank is OUTSIDE tolerance, Fraud emits one message:
```
AgentMessage(kind=REQUEST_RECHECK, frm=fraud, to=cash_flow, code="RECHECK_INFLOW_EXCLUDING",
             ev_ids=<the credit transactions Fraud flagged as round-trip / circular / reversal>, severity=..., text=<human only>)
```
Two questions for Nikhil:
1. The architecture's `AgentMessage` has a `claim_code` field, while section 5.8 says routing reads `code`. Please confirm which field carries `RECHECK_INFLOW_EXCLUDING` (my preference: a field named `code`).
2. **The 60-id cap must NOT apply to this message.** The exclusion list is an input to a calculation; if it were truncated, `TOTAL_INFLOW_ADJ` would be silently wrong. Proposal: `AgentMessage.ev_ids` max 5000 (bounded by the statement size limits), all kind T. The display cap of 60 applies only to `Finding.ev_ids`.

No other contract change if `AgentMessage` already carries `ev_ids`. The termination argument for the loop (`graph.max_reroutes_to_fraud: 2` already exists) is in my Cash-Flow design note.

## 11. Config values requested in `config/app.yaml` (Nikhil adds)
Existing keys are **reused, not duplicated**: `graph.cycle_max_len` (5), `graph.cycle_max_len_deep` (6), `graph.cycle_window_days` (90), `graph.cycle_search_timeout_s` (60, used only as the wall-time guard), `graph.max_reroutes_to_fraud` (2).
Changed: `graph.reconcile_tolerance_pct: 10` is replaced by `recon.tolerance_bp: 1000` (ISSUE-2).
New (all starting values, tuned on development fixtures seeds 1-20 only):
```
recon:
  tolerance_bp: 1000                    # 10 %, replaces graph.reconcile_tolerance_pct
  unit_anomaly_band_bp: 500             # ratio within 5 % of 100 / 1,000 / 1e5 / 1e7 -> UNIT_ANOMALY
  round_trip_window_days: 30
  round_trip_amount_tolerance_bp: 1000
  round_trip_min_pairs: 2
  round_trip_min_share_bp: 500          # or total above 5 % of turnover
  window_dress_last_days: 3
  window_dress_inflow_share_bp: 4000
  party_exact_score_bp: 9500
  party_possible_score_bp: 8500
  cycle_max_ops: 2000000                # deterministic edge-expansion budget; value from spike F2 (run 1 Dec 2026)
  cycle_max_cycles: 10000               # value set by spike F2
  max_graph_nodes: 5000                 # value set by spike F2
  max_graph_edges: 50000                # value set by spike F2
  finding_ev_ids_cap: 60                # if Nikhil keeps the cap in config rather than in contracts
cashflow:
  required_months: 12                   # fewer -> PARTIAL; please confirm 6 or 12 with Saket's policy
  bounce_lookback_months: 6
  emi_min_occurrences: 3
  emi_day_tolerance_days: 3
  emi_amount_tolerance_bp: 200
```
Dropped from the original brief: `recon.cash_share_ceiling_bp`. Cash-Flow writes `CASH_DEPOSIT_SHARE` as a metric, and "how much cash is too much" is a lending-policy limit, so it belongs in Saket's policy file, not in detection config.

**Item 19 (added 1 Dec 2026 after spike F3):** drop `recon.party_exact_score_bp`. EXACT now means "identical canonical names", not "score >= 9500": in F3 a different-party pair scored 9629 (`ARUNA` vs `KARUNA TEXTILES`), so a score alone is not safe for merging graph nodes. `recon.party_possible_score_bp: 8500` stays. `PartyMatch.method` gains the value `CANONICAL_EQUAL`. Firm-type words (TRADERS, ENTERPRISES) are kept in canonical names (dropping them merged 3 different-firm pairs in F3).

## 12. Interface needs from others
- **Hansika:** (a) exactly what `party_key` normalisation she applies (I apply a second canonicalisation on top and must not undo hers); (b) whether her parsers fill `channel`, `instrument_ref`, `reversal_of`, `value_date`, `seq`; (c) if she derives any EMI/bounce/cash flags, the rule list (so we do not have two conflicting rule sets); (d) GST/ITR/financial field names and how she labels periods (QRMP quarters especially).
- **Saket:** (a) confirm the fact codes Policy reads: `DSCR`, `BOUNCE_COUNT`, `ABB`, `CASH_DEPOSIT_SHARE`, `BANK_TO_GST_RATIO` (and that `DSCR_BANK_PROXY` must never satisfy a `DSCR` rule); (b) confirm the `FormulaPort` request shapes in item 9; (c) the intended consequence: a HARD DSCR rule with `DSCR` INCONCLUSIVE evaluates UNKNOWN and therefore blocks. I believe this is correct and want it written in both our notes.
- **Nikhil:** (a) ISSUE-1 and ISSUE-2 decisions; (b) the narration vocabulary the generator emits (I will test my rules on independent, more varied strings, but need to know what the fixtures contain); (c) whether scenario B will include related-party statements.

## 13. Who else is affected
- Nikhil: contract types above, `app.yaml`, generator scenario B (extra statements), contract validators.
- Hansika: new `Transaction` / `BankStatement` fields her parsers fill (`account_holder_key`, `account_no_hash`, `seq`, `holder_role`, `period_start/end`, `narration_norm`, `channel`, `instrument_ref`).
- Saket: `FormulaPort` request/result shapes; reconciliation tolerance single source (ISSUE-2); fact codes.
- Rishith: none directly (Credit Risk may read the same metric codes).

## 14. v0.1 gap list
**Superseded (2 Dec 2026):** the decisions in section 15 and contracts v0.2 to v0.2.2 close these gaps; the kernel and both agent stubs now use the v0.2.2 types directly. Kept as the record of what v0.1 lacked.

Written 2 Dec 2026 against contracts **v0.1** as merged into `integration` (PR #7, `2bcf6c5`; branch synced to `6a3f6d0`). Files read in full: `transactions, parsed, metrics, findings, messages, codes, enums, ids, money, agent_io, ports`. `DECISIONS_LOG.md` entries 6 and 14 record that v0.1 implements the master spec and deliberately does **not** pre-apply CCR-003, so nothing below is "rejected": these are the differences to decide for v1.0.
Legend: **MISSING** (not in v0.1), **PARTIAL** (exists, a field or rule is missing), **DIFFERENT** (another shape; I adapt unless noted), **OK** (covered). "Blocks" names the Week 2 work that cannot be done honestly without the change.

### 14.1 Gaps per CCR-003 item
| CCR-003 item | v0.1 today | Status | Impact on finance / recon / fraud | Ask for v1.0 |
|---|---|---|---|---|
| ISSUE-1 several statements per case, `holder_role`, `account_holder_key` | `BankStatement` has `account_identifier` only; no role, no holder key; `Transaction` links to its statement through `doc_id` only | **MISSING** | every statement must be treated as the applicant's; related-party accounts cannot be separated; multi-hop cycles cannot be built. **Blocks** the CIRCULAR_TRADING graph beyond 2 hops | decide ISSUE-1; if yes, add `holder_role` + `account_holder_key` to `BankStatement` |
| ISSUE-2 single tolerance | `config/app.yaml` still has `graph.reconcile_tolerance_pct: 10` | **OPEN** | I read the existing key until decided | decide ISSUE-2 |
| 3.1 `Transaction` amount/sign | `debit_paise` / `credit_paise`, exactly one non-zero (validator) | **DIFFERENT** | none: the adapter derives direction and amount | none |
| 3.1 `balance_after_paise` | `balance_paise: Paise` (**ge=0**) and **required** | **PARTIAL** | an overdraft / cash-credit account (negative balance) cannot be represented, and a layout without a balance column cannot be parsed at all; ABB would be wrong for OD accounts. **Blocks** honest ABB on OD/CC accounts | `balance_signed_paise: int \| None` (money.py's own `*_signed_paise` convention) |
| 3.1 `seq` (printed order within a day) | absent | **DIFFERENT** | the adapter takes the order from the evidence id's page and row via the contract's own `parse_ev_id`; deterministic | confirm that `(page, row)` of a kind-T ev id is the printed order |
| 3.1 `account_no_hash` | `BankStatement.account_identifier` (raw string) | **DIFFERENT** | de-duplication needs an account key: the kernel hashes `account_identifier` itself; the raw number travelling in a contract is a PII question (architecture S-5) | prefer `account_no_hash` in the contract |
| 3.1 `instrument_ref` | absent | **MISSING** | bounce events group by (date, amount) only; reversal matching by amount only (less precise, more ambiguous events) | add `instrument_ref: str \| None` |
| 3.1 `channel` | `ChannelKind`: UPI, NEFT, RTGS, IMPS, CHEQUE, CASH, OTHER | **PARTIAL** | no `ECS_NACH`: EMI and mandate-return detection rely on narration rules only (already implemented, rules v1) | add `ECS_NACH` (CARD / INTERNAL optional) |
| 3.1 `counterparty_raw` | absent; `party_key: str` required | **PARTIAL** | party matching v2 (spike F3) runs on `party_key` only; UPI-handle and spelling variants may already be flattened or lost | add `counterparty_raw: str \| None` (never logged) |
| 3.1 `narration_norm`, `value_date` | absent | **OK** | the kernel normalises narrations itself (`narration.normalise_narration`); value date not needed | none |
| 3.1 `txn_id` | `txn_id: TxnId` present (not in CCR-003) | **OK** | findings can fill `Finding.txn_ids` | none |
| 3.2 `BankStatement` period, opening balance | `period_start`, `period_end`, `opening_balance_paise`, `closing_balance_paise` (**ge=0**), `balance_check_ok` | **PARTIAL** | period and opening balance are exactly what ABB and coverage need; the non-negative rule repeats the overdraft problem | signed opening / closing balances |
| 3.3 `GstReturn` | `return_type`, `period_start/end`, `taxable_value_paise`, `tax_paise`, `gstin` | **PARTIAL** | GST-vs-bank can use taxable + tax as invoice value; no zero-rated / exempt / non-GST values (gap may be overstated); no `filing_status` (missing filings inferred from absent periods); no field ev ids (mismatch findings cite bank T ids only) | add `filing_status`, exempt/zero-rated/non-GST values, `field_ev_ids` |
| 3.4 `ItrReturn` | identity + `ev_ids` only | **MISSING** | no gross receipts, so **ITR_MISMATCH is blocked** | add `gross_receipts_paise`, `period` (FY), `presumptive_scheme` (CCR-001 with Hansika) |
| 3.5 `FinancialStatements` | `revenue_paise`, `ebitda_paise`, `debt_paise` | **PARTIAL** | FS_MISMATCH (revenue vs GST) is possible; **DSCR is blocked**: no profit after tax, depreciation, finance cost or principal repayment, and `debt_paise` is a stock, not a yearly repayment | add the 4 DSCR lines + `months_in_period` (CCR-003/3.5) |
| 3.6 `KycPack` related persons | identity + `ev_ids` only | **MISSING** | **RELATED_PARTY and the promoter-capital exclusion (EX_PROMOTER_CAPITAL) are blocked** | add related persons as party keys with roles (CCR-001) |
| 4 `PartyMatch` + POSSIBLE cap validator | absent | **MISSING** | kept as a kernel type; the MEDIUM cap is enforced in my own code and tests | add the validator on `Finding` (or confirm agent-side enforcement is enough) |
| 5 metric codes | `METRIC_CODES` = ABB, TOTAL_INFLOW, TOTAL_OUTFLOW, CASH_DEPOSIT_SHARE, EMI_OUTFLOW, BOUNCE_COUNT, DSCR, MONTHLY_TURNOVER, GST_TURNOVER, BANK_TO_GST_RATIO | **PARTIAL** | the writer will reject NET_INFLOW, TOTAL_INFLOW_ADJ, MONTHS_COVERED, MONTH_END_SPIKE_RATIO, DSCR_BANK_PROXY, ITR_TO_GST_RATIO, FS_TO_GST_RATIO (fail closed) | register the 7 codes |
| 5 units | `PAISE, RATIO, COUNT, PERCENT_BP, DAYS` | **DIFFERENT** | BPS maps to `PERCENT_BP`; MONTHS_COVERED travels as `COUNT` | none, unless a `MONTHS` unit is wanted (CCR-004 asks the same) |
| 5 `Metric.value` for INCONCLUSIVE | `value: DecimalAsString` **required**; no `inconclusive_reason` | **PARTIAL** | an INCONCLUSIVE metric would have to carry a made-up value, which breaks the fail-closed rule; until fixed, the agents report such cases in `AgentOutput.missing` and do not write the metric | `value: ... \| None` (None only when INCONCLUSIVE) + `inconclusive_reason` (CCR-004 asks the same) |
| 5 `Metric.period` | plain `str` label | **DIFFERENT** | compatible: `kernel/finance/periods.py` labels are exactly `2026-04`, `FY2026-27`, `FY2026-27-Q1`, `2026-06-15..2026-11-30` | none for v1.0 (item 7 can wait) |
| 6 finding codes | `FINDING_CODES` has CIRCULAR_TRADING, GST_BANK_MISMATCH, WINDOW_DRESSING, ROUND_TRIPPING, RELATED_PARTY, REVERSAL_PATTERN, UNIT_ANOMALY, MISSING_FILING (+ Intake's three) | **PARTIAL** | GST_1_3B_MISMATCH, ITR_MISMATCH, FS_MISMATCH, CYCLE_SEARCH_TRUNCATED, MULTIHOP_NOT_ASSESSABLE, POSSIBLE_SAME_PARTY would be rejected; the two limitation findings are needed so a truncated or impossible search is never shown as a clean result | register the 6 codes |
| 6 `Finding.params` | `dict[str, str \| int]` | **DIFFERENT** | booleans (`ev_ids_truncated`, `adjusted`, `reproducible`) travel as 0/1 ints | none |
| 8 evidence rule | Fraud findings need a kind-T id, or basis MISSING + `params["no_txn_reason"]` | **OK** | matches CCR-003/8 for the transaction rule; the document-only codes (GST_1_3B / ITR / FS mismatch) can cite supporting bank T ids | none |
| 8 evidence cap (60) | none | **DIFFERENT** | the cap and its deterministic selection stay in my code | optional |
| 9 `FormulaPort` | `compute(formula_id, inputs: Mapping[str, int \| str]) -> Metric` | **DIFFERENT** | conflicts with `Metric`'s own rule: a CALCULATED metric needs non-empty `input_ev_ids`, but `EMI_AMORT(principal, rate, tenure)` has no document evidence. **Blocks** a correct `FormulaPort` implementation for Structuring | return a `FormulaResult` (CCR-003/9), or allow `compute` to receive the caller's ev ids |
| 10 re-check message | `AgentMessage` has `code` (routing reads it) and uncapped `ev_ids`; `MessageKind.REQUEST_RECHECK` exists | **OK** | answers both questions in item 10 | none |
| 16 `Metric.params` / excluded ids | absent | **MISSING** | excluded credits and their reason codes cannot be attached to MONTHLY_TURNOVER; PARTIAL metrics cannot say which months are missing | add `params` + `excluded_ev_ids` / `excluded_reasons` |
| 17 de-duplication content key | fields present except `instrument_ref` and signed balance | **PARTIAL** | the content key uses date, direction, amount, balance, normalised narration; works for statements of one account once the account key exists | see 3.1 / 3.2 rows |
| 18 pro-forma DSCR | depends on item 9 and on the DSCR lines in 3.5 | **MISSING** | blocked with DSCR | decide with Saket |
| 19 EXACT party match | kernel-only rule | **OK** | no contract change beyond item 4 | none |
| `AgentInput` / `AgentOutput` / `AgentContext` | present (`AgentOutput.missing: tuple[str, ...]`, `errors: AgentError`) | **OK** | the Cash-Flow and Fraud stubs can now be written against `AgentOutput`; the agent harness (`orchestrator/harness.py`) is not published yet | publish the harness |

### 14.2 What I change on my side at v1.0, whatever Nikhil decides
1. A thin adapter in `kernel/finance` maps contract `Transaction` / `BankStatement` to the kernel types (direction from debit/credit, order from `parse_ev_id`, account key hashed from `account_identifier`); `_temp_types.py` is deleted once the contract carries the fields the calculators need (signed balance, account key, instrument reference).
2. Metrics are written with the contract units (`PERCENT_BP` for basis points, `COUNT` for months) and `period` labels from `periods.py`.
3. Until `Metric.value` may be empty, an INCONCLUSIVE result is reported in `AgentOutput.missing`, never written with a made-up value.
4. Honest Cash-Flow and Fraud stubs against `AgentOutput` (`IS_STUB = True`, no fabricated metrics or findings).
5. `FormulaPort` stays unimplemented until item 9 is decided; Structuring can call `kernel/finance/registry.calc` meanwhile only through a decision by Nikhil (it is a layering question).

### 14.3 Top asks for v1.0, in priority order
1. `ItrReturn`, `FinancialStatements` (DSCR lines) and `KycPack` related persons (with Hansika, CCR-001): without them ITR_MISMATCH, DSCR and RELATED_PARTY cannot be built.
2. Signed, optional transaction balance and signed statement balances (overdraft accounts).
3. `Metric.value` optional for INCONCLUSIVE + `inconclusive_reason`; `Metric.params` + excluded ids (item 16).
4. The 7 metric codes and 6 finding codes.
5. ISSUE-1 decision and, if accepted, `holder_role` / `account_holder_key`; `account_no_hash` instead of the raw identifier.
6. `FormulaPort` return type (item 9); `instrument_ref`; `ECS_NACH` channel; `counterparty_raw`.

## 15. Nikhil's decision (accepted / changed / rejected) and date
Decided **Wed 2 Dec 2026**, recorded in `docs/contracts/decisions/CCR-003-004-decisions.md` (status ACCEPTED; "where this record differs from a CCR, this record wins"). The Decision and Lands-in columns below are copied from its section A unchanged; landed in contracts v0.2 to v0.2.2 (`docs/contracts/CHANGELOG.md`).

| # | Item | Decision (copied) | Lands in |
|---|---|---|---|
| 1 | ISSUE-1: multi-statement cases | **ACCEPTED as proposed.** A case holds several `BankStatement`s (applicant plus declared related parties, max 6 per case). The graph is built from all of them. With one account the Fraud agent finds 2-hop round-trips only and always emits `MULTIHOP_NOT_ASSESSABLE` (basis MISSING), never a clean bill. Edge de-duplication: payer side first, payee side otherwise (Fraud agent links the two legs). Scenario B generates applicant A plus related B and C with a planted A>B>C>A cycle inside 90 days; labels list the transaction ev ids on each cycle edge. | C, K, GEN |
| 2 | ISSUE-2: one tolerance source | **ACCEPTED.** `recon.tolerance_bp: 1000` in `app.yaml` replaces `graph.reconcile_tolerance_pct`. Policy never restates a number: the soft rule is "no `GST_BANK_MISMATCH` finding with severity >= MEDIUM". Saket reads display values from `params.tolerance_bp`. | CFG, K |
| 3.1 | `Transaction` | **ACCEPTED as in CCR-003 with four edits.** (a) No `txn_id` and no `TxnId`: a transaction is identified by its kind-T `ev_id` (unique per case) plus `seq`. (b) `Finding.txn_ids` is removed; transaction references are the kind-T ids in `ev_ids`. (c) `case_id` and `doc_id` stay off the row (they live on `BankStatement`/`Evidence`). (d) Validators at statement level: `seq` strictly increasing, `ev_id` unique, `account_no_hash` the same on every row of one statement. | C |
| 3.2 | `BankStatement` | **ACCEPTED.** `balance_check_ok` is **dropped**: the single source of a balance break is Intake's `BALANCE_BREAK` finding. `period_start`/`period_end` are as stated on the document. Negative balances are legal only on `CC`/`OD` account types (validator). | C |
| 3.3-3.6 | `GstReturn`, `ItrReturn`, `FinancialStatements`, `KycPack`/`RelatedPerson` | **ACCEPTED as in CCR-003.** `current_maturities_ltd_paise = None` gives DSCR INCONCLUSIVE, never a guessed 0. Every optional field Hansika cannot parse stays `None` (nothing is invented). | C |
| 4 | `PartyMatch` and the POSSIBLE cap | **ACCEPTED.** A `Finding` whose `params["match_level"] == "POSSIBLE"` has severity <= MEDIUM (validator). Graphs merge parties only at EXACT. | C, K |
| 5 | `Metric` | **ACCEPTED with edits.** `value: int \| DecimalStr \| None`; `None` only when INCONCLUSIVE, then `inconclusive_reason` (enum: `ZERO_DENOMINATOR`, `MISSING_INPUT`, `NO_FINANCIALS`, `INSUFFICIENT_PERIOD`). `related_finding_ids` added. Units: `PAISE`, `BPS`, `RATIO`, `COUNT`, `MONTHS`, `BOOL` (BOOL from CCR-004). The v0.1 names `PERCENT_BP` and `DAYS` are replaced by `BPS` and removed. Ratios: 4 decimal places, ROUND_HALF_EVEN, validated. Full metric code table from CCR-003 section 5 adopted, plus **`AVG_MONTHLY_TURNOVER`** (RANGE, PAISE, sum of `MONTHLY_TURNOVER` over covered months divided by `MONTHS_COVERED`, half-up; answers Rishith's question) and **`DSCR_PROFORMA`** (see item 18). One `BANK_TO_GST_RATIO` of period kind RANGE per case over all aligned months (the scorecard reads that one); per-month or per-quarter ones carry their own period. | C, K |
| 6 | `Finding` codes and `params` | **ACCEPTED.** `params: Mapping[str, int \| str \| bool]`, per-code required keys in the registry, checked by a validator. Severity order `INFO < LOW < MEDIUM < HIGH < CRITICAL` confirmed. Evidence rule (shared with CCR-004 item 11): RISK_INDICATOR cites >= 1 kind-T id, except the document-comparison codes (`GST_1_3B_MISMATCH`, `ITR_MISMATCH`, `FS_MISMATCH`, `UNIT_ANOMALY`) which cite >= 1 kind-F id; CONTRADICTION or INFERRED cite >= 1 kind-T or kind-F id; MISSING carries `no_txn_reason` and may have no ev ids. | C |
| 7 | `Period` | **ACCEPTED** (`MONTH`, `QUARTER`, `FY`, `RANGE`; validators and canonical labels in contracts; helpers stay in `kernel/finance/periods.py`). `Metric.period`, `GstReturn.period`, `ItrReturn.period`, `FinancialStatements.period` use it. | C |
| 8 | Evidence caps | **ACCEPTED with a change.** `Finding.ev_ids` max 60, deterministic selection, with `total_txn_count`, `total_amount_paise`, `ev_ids_truncated` in params. `Metric.excluded_ev_ids` max **500** (not 60) with `excluded_reasons` parallel, plus `params.excluded_truncated` and the excluded count and amount. `AgentMessage.ev_ids` max 5000, all kind T, for `RECHECK_INFLOW_EXCLUDING`. | C |
| 9 | `FormulaPort` | **ACCEPTED as proposed.** `FormulaPort.calc(request) -> FormulaResult` with the typed discriminated union (`EmiAmortReq`, `MaxPrincipalReq`, `DscrReq`, `DscrEmiCapacityReq`, `SafeDivReq`, `BpsToRatioReq`). This **replaces** the v0.1 `compute(formula_id, inputs) -> Metric`. `INCONCLUSIVE` always has `value_text=None` and a `reason`. Saket aligns his CCR-002 item 10 to these shapes and may request additions by CCR. | C, K |
| 10 | Re-check message | **ACCEPTED.** `AgentMessage.code` carries `RECHECK_INFLOW_EXCLUDING` (routing reads `code`); `claim_code` is only for CAM claim linkage. Cap per item 8. | C |
| 11 | `app.yaml` keys | **ACCEPTED.** All keys in CCR-003 section 11, minus `recon.party_exact_score_bp` (item 19). `cashflow.required_months: 12` (fewer gives PARTIAL). Spike F2 values for `cycle_max_*` and `max_graph_*` are used as Sathwik measured them. Nikhil adds them. | CFG |
| 12 | Interface needs | **ANSWERED.** (a) A HARD rule on a metric that is INCONCLUSIVE evaluates UNKNOWN and therefore fails: written in both notes. (b) `DSCR_BANK_PROXY` can never satisfy a rule written for `DSCR` (policy fact lookup is by exact code). (c) Scenario B includes related-party statements (item 1). | DOC |
| 16 | `Metric.params` and excluded ids | **ACCEPTED** (cap per item 8). | C |
| 17 | De-duplication by content key | **ACCEPTED** (fields exist; Hansika's `narration_norm` comes from one shared normaliser). | C, K |
| 18 | Debt-free applicants | **DECIDED.** `DSCR` stays INCONCLUSIVE when debt service is 0 (never 0, never infinity). The HARD DSCR policy rule evaluates **`DSCR_PROFORMA`**: the DSCR including the proposed loan's first-year service, computed by Structuring through `FormulaPort` (`DscrReq`). So a debt-free applicant is neither blocked by a divide-by-zero nor passed by a guess. Saket confirms the rule wording against architecture section 7. | C, K |
| 19 | EXACT party match | **ACCEPTED.** EXACT means identical canonical names; `PartyMatch.method` gains `CANONICAL_EQUAL`; firm-type words are kept. | C, K |

Also applying to CCR-003 (copied from the same record):
- Section C, 1. **Limits (config, not contracts):** `ingestion.max_statements_per_case: 6`, `ingestion.max_txns_per_statement: 20000`.
- Section C, 2. **Determinism guard (Sathwik's request):** an AST test over `kernel/` that forbids `random`, `time`, `datetime.now`, `uuid`, `os.environ`, file and network I/O. Nikhil owns it.
- Section C, 3. **Scenario B generator** (Sathwik's request): Nikhil builds it, with the three statements and the labelled cycle, in Week 2.
- Section E (amendments), 8. **`MONTHS` unit is confirmed (A5)**; months never travel as `COUNT`.

### 15.1 Open needs found while adapting to v0.2.2 (2 Dec 2026; new requests, not decided)
| # | Need | Why | Ask |
|---|---|---|---|
| N1 | Strict integers for paise fields | `Transaction.amount_paise` and `BankStatement.opening_balance_paise` accept `True` and store it as 1 (lax pydantic int); the kernel cannot see this after validation (noted in tests T-FLOW-10 and T-ABB-12) | `StrictInt` (or a validator rejecting `bool`) on every `*_paise` field |
| N2 | `Metric.inconclusive_reason` for invalid inputs | the kernel reasons `NEGATIVE_INPUT`, `OVERFLOW`, `NON_FINITE`, `OUT_OF_RANGE` have no contract value; until then such metrics are reported in `AgentOutput.missing`, not written (`contract_adapter.METRIC_REASON`) | add `INVALID_INPUT` (or the four values) to `MetricInconclusiveReason` |
| N3 | Who fills `Transaction.narration_norm` | it defaults to `""` and no parser fills it; the kernel therefore normalises the raw `narration` itself (`rows.narration_text`). Item 17 says one shared normaliser (Hansika) | confirm the producer, or drop the field; the kernel keeps its own normaliser either way |
| N4 | Cross-row checks inside `BankStatement` | the statement validator does not check that each row's `statement_id` and `account_holder_key` equal the statement's; the kernel checks it (`contract_adapter.case_rows`, T-ADP-04/05) | optional: add both to `_transactions_consistent` |

## 16. `Metric.params` (added 1 Dec 2026)
- **Need:** the architecture's `Metric` has no `params`. Several metrics must carry typed extras: the excluded credits with their reason codes (`MONTHLY_TURNOVER`: nothing may disappear silently), `gap_months` and `months_covered` (PARTIAL metrics), `balance_source` (`STATED` / `DERIVED`) for ABB, `received_return_count` and `ambiguous_count` for `BOUNCE_COUNT` (renamed from `inward_return_count`, finance design 2.10), `capacity_shortfall_paise`.
- **Proposed:** `Metric.params: Mapping[str, int | str | bool]` (same rule as `Finding.params`: no floats, no nesting) and `Metric.excluded_ev_ids: tuple[EvidenceRef, ...]` with a parallel `excluded_reasons: tuple[str, ...]` (same length, validator checks it), capped like `Finding.ev_ids` with `params.excluded_truncated`.
- **Test:** `tests/contracts/test_metric_validators.py::test_excluded_reasons_parallel_to_ids`.

## 17. De-duplication of overlapping statements needs a content key, not the ev id (added 1 Dec 2026)
- **Problem:** the brief says to de-duplicate overlapping statements "by transaction ev id". The ev id contains the document hash (`ev:{doc_short}:T:...`), so the same real transaction in two statements has **two different ev ids**.
- **Resolution (kernel side, finance design note section 4):** match on `(txn_date, direction, amount_paise, balance_after_paise, narration_norm, instrument_ref)` within the overlapping dates of two statements with the same `account_no_hash`, as multisets.
- **Contract need:** only that these fields exist (item 3.1) and that `narration_norm` is produced by one shared normalisation (Hansika), so two copies of a row normalise identically.

## 18. Pro-forma DSCR for debt-free applicants (added 1 Dec 2026; mainly for Saket)
- A business with no existing debt has debt service 0, so `DSCR` is INCONCLUSIVE (division by zero). A HARD policy rule "DSCR >= 1.25" would then evaluate UNKNOWN and block a debt-free applicant.
- **Proposal:** the policy DSCR rule is evaluated on a pro-forma DSCR that Structuring computes through `FormulaPort` (`DscrReq` with `principal_repayment_paise` and `finance_cost_paise` including the proposed loan's first-year schedule). No contract change beyond item 9 if Saket agrees; otherwise a `DSCR_PROFORMA` metric code.
