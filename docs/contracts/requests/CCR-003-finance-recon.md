# CCR-003: Finance, reconciliation and fraud contract needs
Requested by: Sathwik   Date: Tue 1 Dec 2026   Needed by: before contracts v0.1 (Wed 2 Dec 18:00) where possible; all items before the v1.0 freeze (Sun 6 Dec)

Scope: types and ports that `kernel/finance`, `kernel/recon`, the Cash-Flow agent and the Fraud agent need.
Rules followed: no `float`, no `Any`, no free-text routing, pydantic and the standard library only.
Status of this document: **FINAL from the requester's side (1 Dec 2026)**; Nikhil's decisions pending (section 15). Draft and items 16-19 written 1 Dec 2026 (items 16-18 while writing the finance design note, item 19 after spike F3). Item numbers are stable so they can be referred to as `CCR-003/n`.
Section 14 (v0.1 gap list) is filled in as soon as contracts v0.1 is published.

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
_BLOCKED: contracts v0.1 was not published on any branch at the last fetch. Written as soon as v0.1 lands._

Already implemented on the kernel side (no contract needed): `EMI_AMORT` v1 and `MAX_PRINCIPAL_FOR_EMI` v1 with a local `FormulaResult` (`kernel/finance/registry.py`); the adapter to the contract `FormulaResult` follows v0.1.

## 15. Nikhil's decision (accepted / changed / rejected) and date
_Pending._
| Item | Decision | Date |
|---|---|---|
| 1 ISSUE-1 multi-statement graph | | |
| 2 ISSUE-2 tolerance single source | | |
| 3-12 | | |
| 16 `Metric.params` and excluded ids | | |
| 17 content-key de-duplication (fields only) | | |
| 18 pro-forma DSCR (with Saket) | | |
| 19 EXACT party match = identical canonical names | | |

## 16. `Metric.params` (added 1 Dec 2026)
- **Need:** the architecture's `Metric` has no `params`. Several metrics must carry typed extras: the excluded credits with their reason codes (`MONTHLY_TURNOVER`: nothing may disappear silently), `gap_months` and `months_covered` (PARTIAL metrics), `balance_source` (`STATED` / `DERIVED`) for ABB, `inward_return_count` for `BOUNCE_COUNT`, `capacity_shortfall_paise`.
- **Proposed:** `Metric.params: Mapping[str, int | str | bool]` (same rule as `Finding.params`: no floats, no nesting) and `Metric.excluded_ev_ids: tuple[EvidenceRef, ...]` with a parallel `excluded_reasons: tuple[str, ...]` (same length, validator checks it), capped like `Finding.ev_ids` with `params.excluded_truncated`.
- **Test:** `tests/contracts/test_metric_validators.py::test_excluded_reasons_parallel_to_ids`.

## 17. De-duplication of overlapping statements needs a content key, not the ev id (added 1 Dec 2026)
- **Problem:** the brief says to de-duplicate overlapping statements "by transaction ev id". The ev id contains the document hash (`ev:{doc_short}:T:...`), so the same real transaction in two statements has **two different ev ids**.
- **Resolution (kernel side, finance design note section 4):** match on `(txn_date, direction, amount_paise, balance_after_paise, narration_norm, instrument_ref)` within the overlapping dates of two statements with the same `account_no_hash`, as multisets.
- **Contract need:** only that these fields exist (item 3.1) and that `narration_norm` is produced by one shared normalisation (Hansika), so two copies of a row normalise identically.

## 18. Pro-forma DSCR for debt-free applicants (added 1 Dec 2026; mainly for Saket)
- A business with no existing debt has debt service 0, so `DSCR` is INCONCLUSIVE (division by zero). A HARD policy rule "DSCR >= 1.25" would then evaluate UNKNOWN and block a debt-free applicant.
- **Proposal:** the policy DSCR rule is evaluated on a pro-forma DSCR that Structuring computes through `FormulaPort` (`DscrReq` with `principal_repayment_paise` and `finance_cost_paise` including the proposed loan's first-year schedule). No contract change beyond item 9 if Saket agrees; otherwise a `DSCR_PROFORMA` metric code.
