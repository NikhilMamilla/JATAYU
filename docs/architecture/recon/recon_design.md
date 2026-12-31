# kernel/recon and Fraud agent design note
Owner: Sathwik. Status: **FINAL v1.1 (2 Dec 2026)**: v1.0 of 1 Dec aligned with contracts v0.2.2 and the CCR-003 decisions (`docs/contracts/decisions/CCR-003-004-decisions.md`, section A). Code for the detectors is Week 2. **As built (6 Dec 2026, W2-SW-04):** the GST vs bank core of 8.1 is `kernel/recon/gst_bank.py` (see "GST vs bank: as built" at the end of 8.1); the Fraud agent, still `IS_STUB = True`, writes only the RANGE ratio. Numeric thresholds marked "starting value" are tuned in Week 2 on development seeds only; the rules themselves are final.
Decisions applied: ISSUE-1 accepted (A1: up to 6 statements per case, `MULTIHOP_NOT_ASSESSABLE` with one account); ISSUE-2 accepted (A2: `recon.tolerance_bp: 1000` is the single tolerance); one RANGE `BANK_TO_GST_RATIO` per run over the whole applicant statement window (A5, A6); units `BPS` and `MONTHS` (A5, E8); `ingestion.max_statements_per_case: 6` and `ingestion.max_txns_per_statement: 20000` (C1).
Sources: architecture v0.3 (sections 7, 9 items 4-7), CCR-003 (ISSUE-1, ISSUE-2, items 4, 6, 8, 10, 11), finance design note, spikes F2 and F5.
Parameters in `backticks` are `app.yaml` keys (CCR-003 item 11, accepted in decisions A11 and now present in `config/app.yaml`); their values are starting values, tuned only on development seeds 1-20, never on hold-out seeds.

## 8.1 Cross-document reconciliation

### Period alignment
Documents come at different grains: bank statements (any date range), GST returns (monthly, or quarterly under QRMP), ITR and financial statements (Indian FY, 1 Apr to 31 Mar). The rule is **compare only like with like over a window that both sides fully cover; never pro-rate**.
`align(left, right) -> tuple[ComparisonWindow, ...]`:
1. Map each side to the periods it fully covers (bank: full calendar months from `coverage_of`; GST: each filed return's MONTH or QUARTER; ITR/FS: FY).
2. Bank vs GST monthly: one window per month that is a full bank month and has a filed monthly GSTR-3B; plus one RANGE window over all such months together.
3. Bank vs GST quarterly (QRMP): one window per FY quarter whose three months are all full bank months.
4. ITR / FS vs GST: one FY window, only if GST covers all 12 months (or all 4 quarters) of that FY.
5. Anything else -> no window; the pair is INCONCLUSIVE for that period with reason `NO_ALIGNED_WINDOW` (e.g. 6 months of bank vs a 12-month GST sum is never compared).
Pro-rating (e.g. 6/12 of an annual figure) is not done in v1: seasonal businesses make it a guess.

Period edge cases (spike F5, implemented in `kernel/finance/periods.py`, tests `test_periods.py`):
| Case | Rule | Test |
|---|---|---|
| Leap day 29 Feb 2028 | real calendar; FY2027-28 has 366 days | T-PER-01, T-PER-05 |
| 2100 is not a leap year, 2000 is | Gregorian rule | T-PER-01 |
| 31 Mar vs 1 Apr | different FYs (`FY2025-26` vs `FY2026-27`) | T-PER-04 |
| FY Q4 = Jan-Mar of the next calendar year | `FY2026-27-Q4` = 1 Jan-31 Mar 2027 (QRMP trap) | T-PER-06 |
| Statement starts mid-month (15 Jun) | June is partial: not a comparison month | T-PER-09 |
| Two statements touch (30 Jun / 1 Jul) | merged, no gap | T-PER-10 |
| Missing month between statements | gap month: no window, listed | T-PER-11 |
| EMI day 31 in a 30-day month | clamped to the last day | T-PER-02 |
| Last 3 days of February 2028 | 27-29 Feb | T-PER-12 |

### Comparison matrix
| Pair | Left | Right | Legitimate gaps (why left != right without fraud) |
|---|---|---|---|
| `GST_1_3B` | GSTR-1 taxable outward value | GSTR-3B taxable outward value | amendments filed in a later period; timing of credit notes |
| `GST_BANK` | GST invoice value (taxable + zero-rated + nil/exempt + non-GST + all tax) | bank business credits (`MONTHLY_TURNOVER`) | credit sales collected later, advances, cash sales not banked, receipts into an undisclosed account, GST-inclusive vs exclusive |
| `ITR_GST` | ITR gross receipts | GST annual taxable value | exempt turnover, presumptive scheme (44AD) reporting, non-GST income |
| `FS_GST` | revenue from operations | GST annual taxable value | accrual vs invoice timing, other operating income, exempt supplies |

### Tolerance and direction
- `diff_bp = abs(left - right) / max(left, right)` in basis points (half-even). The denominator is the larger value so the measure is symmetric and never exceeds 10000 bp; `left / right` would treat "half" (5000 bp) and "double" (10000 bp) differently.
- `WITHIN` if `diff_bp <= recon.tolerance_bp` (1000); `OUTSIDE` otherwise; `INCONCLUSIVE` if either side is missing, zero on both sides, or unaligned. `recon.tolerance_bp` is the **only** tolerance (ISSUE-2 accepted, decisions A2): it replaces `graph.reconcile_tolerance_pct`, and the policy rule never restates the number; it reads "no `GST_BANK_MISMATCH` with severity >= MEDIUM" and shows `params.tolerance_bp`. Every mismatch finding therefore carries `params.tolerance_bp` and `params.diff_bp` (unit BPS).
- Direction for `GST_BANK`: `BANK_BELOW_GST` (declared turnover not seen in the bank: possibly inflated invoices, or receipts in an undisclosed account) or `BANK_ABOVE_GST` (credits not declared: unreported sales or pass-through money). Same finding code `GST_BANK_MISMATCH`, different `params.direction`.
- Severity (`GST_BANK_MISMATCH`, `ITR_MISMATCH`, `FS_MISMATCH`, `GST_1_3B_MISMATCH`): `OUTSIDE` up to 2 x tolerance -> MEDIUM; beyond 2 x tolerance -> HIGH. `BANK_ABOVE_GST` combined with a round-tripping or circular-trading finding on the same credits -> one level higher (cap CRITICAL).
- Worked example (T-REC-01): bank Rs 1.08 cr vs GST invoice value Rs 1.18 cr -> 847 bp, WITHIN. (T-REC-02): bank Rs 0.95 cr vs Rs 1.18 cr -> 23/118 = 1949 bp -> OUTSIDE, MEDIUM (<= 2000), `BANK_BELOW_GST`. (T-REC-03): exactly 1000 bp -> WITHIN; one paise more -> OUTSIDE (boundary test with amounts built to the paise).

### Unit anomaly
If `max/min` is within `recon.unit_anomaly_band_bp` (500 = 5 %) of 100, 1,000, 1,00,000 or 1,00,00,000 (paise vs rupees, thousands, lakh, crore), the gap is almost certainly a unit mistake, not fraud. Emit `UNIT_ANOMALY` (basis CONTRADICTION, `params.suspected_factor`) and **suppress** the mismatch finding for that pair. Worked example (T-REC-04): GST Rs 1,20,00,000 vs ITR "120" (written in lakh, parsed as rupees) -> ratio 1,00,000 -> UNIT_ANOMALY, no ITR_MISMATCH. A ratio of 10 is deliberately not in the list: a 10x gap is a plausible fraud and must be reported.

### Missing filings
Each GST period inside the bank coverage without a filed return -> `MISSING_FILING` (basis MISSING, `no_txn_reason="MISSING_DOCUMENT"`, `params.form`, `params.period_label`). Reconciliation for that period is INCONCLUSIVE and says so; bank-only detectors still run.

### Output
Kernel type `ReconResult(pair, period: Period, left_paise, right_paise, diff_bp, status, direction, ev_ids)` (`Period` is the contract type); one finding per OUTSIDE result (after unit-anomaly suppression).
Ratio metrics (decisions A5, A6): exactly **one `BANK_TO_GST_RATIO` with period kind RANGE per run**, written by the Fraud agent (`agent == FRAUD`), whose `Period` is the whole applicant statement window; this is the value the Credit-Risk scorecard reads. The value is taken over the aligned months inside that window; status `PARTIAL` when any month of the window has no aligned GST period. A second RANGE candidate in one run is refused by the scorecard (never first-wins). Per-month or per-quarter ratios may be written as well, each with its own `Period`; the scorecard ignores them. Guarded by T-A69-01 (`tests/cash_flow/test_a6_a9_one_metric_per_run.py`). A ratio whose GST side is 0 is `INCONCLUSIVE` with `inconclusive_reason = ZERO_DENOMINATOR` and `value = None` (never 0); with no aligned window it is `INCONCLUSIVE` with `INSUFFICIENT_PERIOD`. Shares and differences travel in unit `BPS` (never `PERCENT_BP`); a number of months in unit `MONTHS` (never `COUNT`).

**Invariant "the ratio marks a finished Fraud run" (added 6 Dec 2026 at Nikhil's request; Rishith's decision screen reads "the RANGE `BANK_TO_GST_RATIO` exists, in any status" as "Fraud finished").**
1. Every Fraud run that completes writes exactly one RANGE `BANK_TO_GST_RATIO` over the applicant statement window, in whatever status the data gives: OK; PARTIAL; INCONCLUSIVE with `INSUFFICIENT_PERIOD` when there is no GST return or no aligned month (scenario B today); INCONCLUSIVE with `ZERO_DENOMINATOR` when the GST side is 0. It is also written when `UNIT_ANOMALY` suppresses the mismatch finding, when the cycle search is truncated, and when `MULTIHOP_NOT_ASSESSABLE` is raised.
2. It is written **last** in the run's batch. All of the run's findings and metrics are built in memory first, and the ratio is written only after every other record has been written. So its presence means the rest of the run is stored too: a write that fails partway leaves no ratio.
3. A re-check round writes the same metric id (deterministic id), so the ratio is present from the first completed round on. It does not say whether a later round is still pending; the graph's own state says that.
4. It is **not** written when the run fails (input violation, contract violation, store error): status FAILED, case to `AGENT_FAILED`, never to the human gate. It is also not written when the case has no applicant bank statement, because a RANGE metric needs the window as its period and no period is invented. The run is then `inconclusive` with `missing = BANK_STATEMENT`. **Not verified:** whether such a case can reach the decision screen (Intake's `NEEDS_DOCS` should stop it first); until that is checked, the decision screen should not read "no ratio" alone as "Fraud still running".
5. Tests (W2-SW-04 for the stub-era writer, W2-SW-07 for the real agent): every scenario (A, B, B-single, C) plus no GST, GST side 0, unit anomaly and a re-check round each give exactly one RANGE ratio; a writer that fails after N records leaves no ratio; a failed run leaves no ratio.

### GST vs bank: as built (6 Dec 2026, W2-SW-04)
`kernel/recon/gst_bank.py`; tests `tests/recon/test_gst_bank.py` (T-REC-01..08, T-ALN-01..10, P-REC-01..02, 100 % line and branch). Where the code is more precise than the text above:
- **Which returns.** Only GSTR-3B (GSTR-1 is the `GST_1_3B` pair, later). Only FILED returns are compared. NOT_FILED gives `MISSING_FILING`, UNKNOWN gives `FILING_STATUS_UNKNOWN`, and nothing is guessed.
- **Alignment.** A return is compared when its period is whole calendar months and every one of those months is a full bank month. This covers monthly and quarterly returns, and also a return filed as one FY summary (scenario A's single GSTR-3B), which is compared against the twelve bank months it spans. A return that only partly overlaps the full bank months gives `NO_ALIGNED_WINDOW`. It is never pro-rated.
- **Duplicates.** Identical copies of a return count once. Two different returns covering the same month both give `DUPLICATE_PERIOD`, and neither is compared (never first-wins).
- **Who reports what (board 7.1 (1)).**
  - A full bank month without a return inside the span of the uploaded returns is `PERIOD_GAP`. It is Intake's to report, not ours.
  - Such a month outside that span is `MISSING_FILING` (Fraud's finding), grouped by FY quarter when every uploaded return is quarterly.
  - No GSTR-3B at all gives one `MISSING_FILING` over the full bank months.
- **Invoice value.** It is the sum of the eight parts in `INVOICE_PARTS`. Parts that are absent are listed, never assumed, and each part's field evidence id is cited.
- **The RANGE ratio.**
  - Value: bank business credits over the invoice value across all aligned months, quantised to 4 dp.
  - Status: PARTIAL if any month of the applicant window is not aligned, including a partial first or last month.
  - Seed 1 values: A and C 1.0169 (bank 119,997,070, GST 118,000,000, 166 bp, WITHIN); B-single INCONCLUSIVE `INSUFFICIENT_PERIOD`. B was too until generator 0.4.0 (W2-SW-13): with its quarterly return for FY2025-26-Q1 (invoice value 23,600,000) it is OK 1.2289, bank 29,002,022, 1863 bp, OUTSIDE: `GST_BANK_MISMATCH` HIGH (one level up for the cycle's credit in the window), and the re-check loop fires on B as generated (T-FRA-51). Without the cycle's credit: 24,002,022, 167 bp, within.
- **Not yet written as findings.** The kernel returns windows, gaps and missing filings. The Fraud stub writes only the ratio; `GST_BANK_MISMATCH` and `MISSING_FILING` findings come with the real agent (W2-SW-07).

## 8.2 Narration pattern rules (shared by Cash-Flow and Fraud)
Implemented in `kernel/finance/narration.py` (rules v1, 1 Dec 2026): normalisation, CASH_DEPOSIT, REVERSAL, LOAN_DISBURSAL, INTEREST_CREDIT, each with positive, negative and false-friend tests (`test_narration.py`: CASHEW TRADERS, CASHFREE, CDMA, REVENUE, REVATHI, INTERESTING, PRINT PD; Cyrillic and full-width look-alikes; NUL, newline and zero-width tricks; 100,000-character input).
Added by spike F4 (1 Dec 2026; see `spike_verdicts.md` F4), with the same test discipline (at least 60 positive and 60 negative strings in total):
| Rule | Examples (positive) | False friends (negative) |
|---|---|---|
| BOUNCE / RETURN (**DONE 1 Dec 2026**) | `CHQ RET 000123 INSUFF FUNDS`, `NACH RTN`, `ECS RETURN`, `ACH DR RETURN`, `RETURN CHGS`, `I/W CHQ RTN`, `O/W RTN`, `CHEQUE BOUNCED`, `DISHONOURED` | `RETURN GIFTS PVT LTD`, `TAX RETURN FILING`, `RETURNABLE DEPOSIT`, `RETAIL SALES`, `RTGS`, `BOUNCY CASTLE`, `RET SHOP` |
| EMI / LOAN REPAYMENT | `NACH DR HDFC LOAN`, `EMI 5/36`, `ECS LOAN A/C`, `SI LOAN` | `EMILY STORES`, `PREMIUM`, `CHEMICALS` |
| SALARY | `SALARY NOV`, `SAL CR`, `PAYROLL` | `SALARYPRO SOFTWARE` |
| GST PAYMENT | `GST PMT CPIN`, `GSTN CHALLAN` | `AGASTYA TRADERS` |
Rules apply to the normalised narration only; no fuzzy scores; versioned (`RULES_VERSION`). Tested on synthetic text only; real bank validation is future work. The generator's narration vocabulary is requested from Nikhil (CCR-003 item 12) so the tests can also cover it, but the tests are written independently.

## 8.3 Detectors
Common rules: every finding cites transaction evidence (kind T) except basis-MISSING findings; `Finding.ev_ids` capped at 60 with the deterministic selection of CCR-003 item 8; a finding that rests on a POSSIBLE party match has `params.match_level="POSSIBLE"` and severity at most MEDIUM.

### 1 Round-tripping (`ROUND_TRIPPING`)
- **Definition:** a pair = a debit to party P and a credit from P (either order) within `recon.round_trip_window_days` (30), amounts within `recon.round_trip_amount_tolerance_bp` (1000) of the larger. Pairs are matched greedily in date order, each transaction used once (deterministic).
- **Report** when pairs >= `recon.round_trip_min_pairs` (2) or the paired credit total >= `recon.round_trip_min_share_bp` (500) of turnover.
- **Severity:** MEDIUM; HIGH if pairs >= 5 or share >= 1500 bp; POSSIBLE-match cap MEDIUM.
- **Evidence:** both legs of every pair (cap 60, largest first).
- **False-positive controls:** a refund and its original debit (already `EX_REVERSAL`) are not round-trips; a supplier paid monthly with no money coming back produces no pair; loan disbursal / repayment to a lender (EMI rule) is excluded.
- **Tests:** T-REC-10 two pairs found; T-REC-11 single pair below share -> nothing; T-REC-12 amounts 1001 bp apart -> no pair, 1000 bp -> pair; T-REC-13 31 days apart -> no pair; T-REC-14 benign refund + reversal -> nothing; T-REC-15 POSSIBLE party -> capped MEDIUM.

### 2 Circular trading (`CIRCULAR_TRADING`): section 8.4

### 3 Window dressing (`WINDOW_DRESSING`)
- **Definition:** in a month, credits in the last `recon.window_dress_last_days` (3) days >= `recon.window_dress_inflow_share_bp` (4000) of the month's credits (Cash-Flow's `MONTH_END_SPIKE_RATIO`), AND at least half of that spike amount is paid out to the same parties in the first 5 days of the next month.
- **Severity:** MEDIUM; HIGH if it happens in 3 or more months.
- **Evidence:** the spike credits and the matching outflows.
- **False-positive controls:** a month-end salary or rent spike in DEBITS is irrelevant (only credits count); a genuine month-end sales spike without a matching outflow is not reported (benign fixture noise); ABB uses daily balances so the metric itself is not inflated.
- **Tests:** T-REC-20 spike + outflow -> finding; T-REC-21 spike without outflow -> nothing; T-REC-22 share exactly 4000 bp -> reported, 3999 -> not; T-REC-23 benign month-end salary spike -> nothing.
- **As built (7 Dec 2026, W2-SW-08, `kernel/recon/window_dressing.py`):**
  - The spike is Cash-Flow's own `cashflow.month_end_spikes`, so the two agents read one number. The 4000 bp test and the "at least half" test are exact integer comparisons (`tail x 10000 >= 4000 x month`, `2 x payout >= tail`), never on the rounded bp: 3999.5 bp shows as 4000 but is not reported.
  - "The same parties" are EXACT party nodes (`resolve_parties`). A POSSIBLE name match never completes the pattern; a spike credit naming no party stays in the spike but cannot be matched, so it only makes a finding harder to reach.
  - The payout window is the first 5 days of the next month (`PAYOUT_DAYS`, a kernel constant: not in `app.yaml`).
  - Not assessable, never a finding or a guess: a month whose last 3 days are not covered by a statement, or whose next 5 days are not. The result lists those months; the agent writes nothing for them.
  - HIGH: every reported month of the run when 3 or more months are reported.
  - Evidence: the spike credits of the paid-back parties, the payouts, then the other spike credits (cap 60). Params also carry `payout_days`, `month_credit_paise`, `party_count` and `match_level` (`EXACT`).
  - Tests: `tests/recon/test_window_dressing.py` T-REC-20..23, T-WD-01..04 (coverage, three months HIGH, evidence order, input checks), P-WD-01 (the rule by hand, order free); agent T-FRA-40, T-FRA-43.

### 4 Related party (`RELATED_PARTY`)
- **Definition:** transactions with parties that match KYC directors, promoters, partners, guarantors or group entities (EXACT, then POSSIBLE).
- **Severity:** INFO if inflow and outflow shares < 2500 bp; LOW/MEDIUM above; one level higher when the same party is in a round-trip or cycle finding. A related-party link alone is never HIGH.
- **Tests:** T-REC-30..33.
- **As built (7 Dec 2026, W2-SW-08, `kernel/recon/related_party.py`):**
  - Sources: (a) EXACT: a `KycPack.related_persons` entry's `party_key` on a party node (its role); (b) a `PROMOTER` or `GUARANTOR` pack's `name` against the node's counterparty names with `parties.match_level`, EXACT or POSSIBLE (role = the pack's subject). `RelatedPerson` has no name in the contract, so (b) is the only name source. The applicant's own pack and `OTHER` / `UNKNOWN` packs are never matched by name. Statement holders with `holder_role = RELATED_ENTITY` are **not** used: the definition is the KYC packs (scenario B's related entities have no KYC pack, so B raises no `RELATED_PARTY`).
  - A node matching several sources keeps its best level and lists the roles at that level, sorted and comma-joined.
  - Shares: the node's credits over all the applicant's credits, its debits over all debits (half-even bp; 0 without a denominator).
  - Severity split (8.3 said "LOW/MEDIUM above"): from the larger share, INFO below 2500 bp, LOW from 2500, MEDIUM from 5000 (exact comparisons); +1 when the party is in a round-trip or cycle detection of the run (its node key or one of its party keys); POSSIBLE capped at MEDIUM. Alone, never HIGH.
  - Evidence: the node's rows, largest first (cap 60).
  - Tests: `tests/recon/test_related_party.py` T-REC-30..33, T-RP-01..03 (sources, no denominator, evidence cap), P-RP-01; agent T-FRA-41.

### 5 Reversal pattern (`REVERSAL_PATTERN`)
- **Definition:** credits later reversed (`reversal_of` or a REVERSAL narration on a debit matching the credit) with reversed share >= 500 bp of credits and >= 3 reversals, and at least half of them within 3 days of a month or quarter end (turnover inflation at reporting dates).
- **Severity:** MEDIUM; HIGH if share >= 1500 bp.
- **Evidence:** both legs.
- **False-positive controls:** a single refund and its reversal (benign fixture noise) is below the count threshold.
- **Tests:** T-REC-40..43.
- **As built (7 Dec 2026, W2-SW-08, `kernel/recon/reversals.py`):**
  - Matching: first every debit whose `reversal_of` names an earlier credit; then each remaining debit with a REVERSAL narration (`narration.REVERSAL`) takes the nearest earlier unused credit of exactly the same amount at most 30 days before it (`REVERSAL_MATCH_DAYS`, the window `cashflow` uses for refunds). Each row in at most one reversal.
  - "Within 3 days of a month or quarter end": the reversed credit is dated in the last 3 days of its month (a quarter end is a month end; 27-29 Feb in a leap year).
  - Reported when count >= 3, reversed >= 500 bp of all credits and near-end count x 2 >= count, all exact; HIGH from 1500 bp. One finding per run.
  - The reversed credits of a reported pattern join the re-check set (8.6), and `REVERSAL_PATTERN` joins the codes whose cited credits count as "already asked about".
  - Overlap with round-tripping, resolved Tue 8 Dec 2026 (R-SW-11(b), agreed by Nikhil; D-R1): every credit and debit these rules link never takes part in a round-trip pair, whether the pattern is reported or not. A reversal to the same named party therefore raises `REVERSAL_PATTERN` only; severities unchanged. Tests T-RT-11..13, T-FRA-52..54.
  - Tests: `tests/recon/test_reversals.py` T-REC-40..43, T-RV-01..03 (matching rules, near-end half, evidence cap), P-RV-01; agent T-FRA-42.

### 6 Integrity summary
Read Intake's findings (`HIDDEN_TEXT`, `TAMPER_METADATA`, `BALANCE_BREAK`) and reference them (ids) in the Fraud output so the Challenger and the CAM can cite them. **No re-detection.** Test T-REC-50: Intake findings are passed through by id, unchanged.

### 7 Limitation findings
- `MULTIHOP_NOT_ASSESSABLE` (basis MISSING) when the case has only one account. ISSUE-1 is accepted (decisions A1): a case holds the applicant's statements plus those of declared related parties, **at most 6** (`ingestion.max_statements_per_case`). With one account the Fraud agent finds 2-hop round-trips only and **always** emits this finding: never a clean bill.
- `CYCLE_SEARCH_TRUNCATED` (basis MISSING) when a cycle budget is hit; the Challenger treats it as a blocking uncertainty.

### Benign look-alikes that must NOT be flagged (explicit false-positive tests)
| Noise pattern (in Nikhil's fixtures) | Detector at risk | Test |
|---|---|---|
| Regular monthly supplier payment, same amount | EMI detection, round-trip | T-EMI-03, T-REC-16 |
| Month-end salary spike | window dressing | T-REC-23 |
| Refund and its reversal | round-trip, reversal pattern | T-REC-14, T-REC-43 |

## 8.4 Bounded cycle search (deterministic, budgeted)
Decision from spike F2: **own bounded DFS** (networkx only as a test oracle).

### Graph
- Nodes: canonical party keys (8.5), including the account holders. Only EXACT matches are merged.
- Edges: directed payer -> payee, aggregating every transaction between the two inside the case range: `total_paise`, `count`, `first_date`, `last_date`, transaction ev ids (sorted by date, then ev id).
- One real transfer seen in two statements (A's debit to B and B's credit from A) becomes **one** edge observation: the payer-side row is used when the payer's statement is in the case, otherwise the payee-side row (CCR-003 ISSUE-1 item 5). Legs are linked by amount (exact), date (within 3 days) and parties.
- With one account in the case the graph is a star; the cycle search is skipped and `MULTIHOP_NOT_ASSESSABLE` is emitted (2-hop round-trips are handled by detector 1).
- Input bound: at most 6 statements of at most `ingestion.max_txns_per_statement` (20000) rows each, so at most 120,000 transactions per case reach the graph builder; scenario B (Nikhil's generator, Week 2) plants an A>B>C>A cycle inside 90 days across three statements, with the cycle-edge transaction ev ids as labels.
- Size guard before searching: more than `recon.max_graph_nodes` (5000) nodes or `recon.max_graph_edges` (50000) edges -> INCONCLUSIVE and `CYCLE_SEARCH_TRUNCATED` with `budget_kind="GRAPH_SIZE"`; no search, no hang.

### Search
- Candidate cycles of length 2 to `graph.cycle_max_len` (5); 6 on the deep check (`graph.cycle_max_len_deep`).
- Algorithm (F2): for each start node in sorted order, depth-first over sorted neighbours that sort after the start and are not on the path; report when an edge returns to the start. Each cycle is found once, rooted at its smallest node; the order is independent of insertion order.
- Week-2 optimisation: search only inside strongly connected components of size >= 2 (computed deterministically, Tarjan with sorted adjacency).
- **Budgets:** `recon.cycle_max_ops` (2,000,000 edge examinations) and `recon.cycle_max_cycles` (10,000). When hit, the cycles found so far are returned with `truncated=True` and a `CYCLE_SEARCH_TRUNCATED` finding (`budget_kind` OPS or CYCLES, `reproducible=true`). The budgets are counted in operations, not seconds, so a replay on any machine gives the same result. Implementation note (W2-SW-06, 7 Dec 2026): validation (V1 to V5) has a budget of its own of the same size, one operation per transfer examined, so many transfers on one edge cannot run unbounded after the search and the cycles a truncated search found are still validated; `ops_used` reports both. Starting hops are tried in date order over every rotation of the cycle, and a kept trip uses its transfers once (`repeats` counts disjoint trips).
- **Wall-time guard:** an optional `should_stop()` callable, supplied by the agent from its Clock and `graph.cycle_search_timeout_s` (60), polled every 1024 operations. A time-stopped result is marked `budget_kind="WALL_TIME"`, `reproducible=false`.

### Validity: when is a cycle suspicious rather than ordinary business?
A candidate cycle `P1 -> P2 -> ... -> Pk -> P1` is validated by choosing one transaction per hop, in date order (for each hop, the earliest transaction on or after the previous hop's date; deterministic):
- **V1 amounts:** `(max hop amount - min hop amount) / max hop amount <= recon.round_trip_amount_tolerance_bp` (1000).
- **V2 time:** last hop date - first hop date <= `graph.cycle_window_days` (90).
- **V3 order:** each hop's date >= the previous hop's date (money must be able to flow round).
- **V4 relevance:** at least one node is the applicant or a declared related party (`holder_role`).
- **V5 net flow:** follows from V1 (what leaves the applicant comes back within 10 %); `params.amount_spread_bp` records it.
A candidate that fails any rule is dropped (ordinary trade networks contain cycles too).

### The trip shown first
A circle can have several trips, and in busy trade the earliest one is often a chance match. `_show_closest` picks the trip the officer reads first: whole payments before payments in pieces, then the closest amounts, then the shortest time; dates and evidence ids decide a tie.
- It runs after a circle is found and uses only payments that are already in one of its trips. The circles, their severity, the trips, `cycle_total_paise` and the credits Cash-Flow is asked to leave out stay the same.
- It changes `elapsed_days`, `amount_spread_bp` and the order of the evidence. Above 60 rows, other rows of the same circle can take the last places of the evidence list; ids made from that list (objections, memo sentences) then differ too.
- It has its own limit of 500,000 steps for a case (`SHOWN_MAX_OPS`). At the limit the earliest trip stays. That is not a truncated search, because every circle was found.
- Measured in `docs/results/circle_first_trip.md`. Tests: `tests/recon/test_cycles_first_trip.py`, `tests/fraud/test_fraud_first_trip.py`.

### Other payments that also fit
The payments shown are one set that goes round the circle. Often they are not the only one, and then the officer should ask for the bills. `_other_sets` counts the others.
- A set is one payment, or one run of pieces, per hop. It fits if it is one of the circle's own trips, or goes round in date order within 90 days with amounts at most 3 % apart (`CLOSE_TOLERANCE_BP`). A shrinking circle is held to its own rule (`_shrinking`).
- Two optional params of `CIRCULAR_TRADING`. The contract does not list them, so an older finding without them stays valid.

| What happened | `other_sets_fit` | `other_sets_count` |
|---|---|---|
| All counted, none other fits | `false` | `0` |
| All counted, others fit | `true` | how many |
| Cut short after another set was found | `true` | absent |
| Cut short before another set was found | absent | absent: nothing may be said, not even "only one" |

- It has its own limit of 500,000 steps for a case (`OTHERS_MAX_OPS`), counted in steps, so a replay agrees. It changes nothing else: not the circle, the payments shown, the severity, the finding id or any amount.
- The screen reads `FindingView.money_circle.other_sets_fit` and says "Other payments also fit this pattern. Ask for the bills." only when it is `true`.
- How often it is true: `docs/results/circle_other_payments.md`. Tests: `tests/recon/test_cycles_other_sets.py`, `tests/fraud/test_fraud_other_sets.py`.

### Severity and evidence
- **Decision Q2** (`docs/architecture/scoring/W2-RS-08_scorecard_decisions.md`, R-RS-02; confirmed by Nikhil 7 Dec 2026): a cycle over **EXACT** party keys is **CRITICAL** whatever its size or repeats, so the grade caps at E and scenario B ends BLOCKED. A cycle that needs a POSSIBLE party match is capped at **MEDIUM** (decision A4). The amount bands (HIGH from 1000 bp of turnover, CRITICAL from 2500 bp or 3 repeats) apply only to POSSIBLE matches, which the cap keeps at MEDIUM, and to other fraud signals; they never lower an EXACT cycle. (v1.1 said MEDIUM by default with these bands for every cycle; that gave scenario B HIGH, 1724 bp of the applicant's credits.)
- `CIRCULAR_TRADING` cites the trip shown first, then the earliest trip, then the other transactions on the cycle's edges, up to the cap of 60; `params.cycle_party_keys` lists the nodes in cycle order.
- Tests: T-CYC-01 planted 3-cycle across three statements found; T-CYC-02 single statement -> no search + `MULTIHOP_NOT_ASSESSABLE`; T-CYC-03 amounts 11 % apart -> dropped; T-CYC-04 91 days -> dropped; T-CYC-05 out-of-order dates -> dropped; T-CYC-06 budget hit -> truncated finding, identical on replay; T-CYC-07 oversized graph refused; P-CYC-01 any insertion order -> same cycle list; P-CYC-02 matches networkx / brute force (same set) on random small graphs.

## 8.5 Counterparty matching
- Two layers: Intake's `party_key` (light normalisation) and `canonical_party_name()` (pure): uppercase; strip punctuation; drop honorifics (MR, MRS, MS, SHRI, SMT, DR, M/S); drop legal suffixes **for matching only** (PVT, PRIVATE, LTD, LIMITED, LLP, ENTERPRISES, TRADERS, CO, COMPANY, AND SONS); expand a short abbreviation list (INDS -> INDUSTRIES, INTL -> INTERNATIONAL, CORPN -> CORPORATION); strip UPI handle domains (`@okhdfcbank`) and long digit runs (references); collapse spaces; sort tokens.
- Similarity, standard library only: `max(difflib.SequenceMatcher ratio, token Jaccard)` on canonical names, in basis points (integer arithmetic on the matcher's counts, no float). **Levels after spike F3 (1 Dec 2026):** EXACT = identical canonical names; POSSIBLE = score >= `recon.party_possible_score_bp` (8500); else DIFFERENT. F3 changed two things from this draft: firm-type words (TRADERS, ENTERPRISES, TRADING) are **kept** (dropping them merged 3 different-firm pairs), SRI/SHRI/SREE/SHREE become one token and singular == plural; and "score >= 9500" is no longer EXACT (ARUNA vs KARUNA scored 9629). See `spike_verdicts.md` F3 and CCR-003 item 19.
- Graphs merge **only EXACT**. POSSIBLE links become `POSSIBLE_SAME_PARTY` findings (LOW) and may form separate "possible" cycles, capped at MEDIUM. Never merged silently.
- Deterministic: same inputs, same scores, on every machine (difflib is pure Python; candidate pairs are compared in sorted order).

### Party matching and round-tripping: as built (6 Dec 2026, W2-SW-05)
Code: `kernel/recon/parties.py` and `kernel/recon/round_trip.py`. Tests: `tests/recon/test_parties.py` (T-PTY-01..08, P-PTY-01) and `tests/recon/test_round_trip.py` (T-REC-10..16, T-RT-01..10, P-RT-01). 100 % line and branch coverage.

Where the code is more precise than 8.3 and 8.5:
- **Matching.** Canonicalisation is F3 v2, with one addition from F3 verdict item 5: the score also compares the de-spaced names in written order, so `ravikumar@okhdfcbank` now meets `RAVI KUMAR` as POSSIBLE.
  - Measured on the F3 corpus (synthetic, same-author): 31 of 56 same-party pairs are EXACT, and 52 of 56 are POSSIBLE or better (F3 had 51).
  - No different-party pair is EXACT. 17 of 53 different-party pairs are POSSIBLE (F3 had 16); these are report-only and LOW.
- **Untrusted text.** Names go through NFKC, so full-width letters match. A character outside A-Z and 0-9 (a Cyrillic look-alike, for example) stays inside its token, so it can never produce an EXACT merge. An empty canonical name never matches.
- **Party nodes.** Two rows are the same party when they share Intake's `party_key` or have identical canonical names (union of both layers).
  - A node's key is its smallest `party_key`, or `NAME:` + its canonical name.
  - A row that names no counterparty belongs to no node and never pairs.
  - POSSIBLE links are searched pairwise only up to 500 nodes. Above that, the result says `possible_searched = False`; it is never silent.
- **Which rows can pair.**
  - Credits: only business turnover or promoter capital. A refund (`EX_REVERSAL`), loan disbursal, interest, own transfer, returned payment or out-of-period credit never pairs.
  - Debits: never an EMI narration, and never a transfer to the applicant's own account. A monthly supplier with nothing coming back makes no pair.
  - Reversals (R-SW-11(b), Tue 8 Dec 2026): a credit and the debit that reverses it, as linked by `reversals.find_reversal_pattern` (section 5), never pair. A REVERSAL narration that matches no credit (a different amount, or more than 30 days back) or a `reversal_of` that names a later credit is not a link, so those rows still pair (T-RT-13).
- **Order.** EXACT parties are paired first, then each POSSIBLE link, strongest first, over the rows still unused. A POSSIBLE pair must join the two sides of the link. Its key is `left|right`, it carries `match_level = POSSIBLE` and its severity is capped at MEDIUM.
- **Boundaries.** All are exact integer comparisons: 1000 bp amount tolerance, 30 days, 500 bp share, and HIGH at 5 pairs or 1500 bp. With zero turnover there is no share, and a party is reported by pair count only.
- **Evidence and re-check.** Both legs of every pair are cited, largest pair first, capped at 60. The re-check set holds every paired credit of the reported parties and is never capped. The kernel only computes it; the Fraud agent writes `ROUND_TRIPPING` and `POSSIBLE_SAME_PARTY` and sends `REQUEST_RECHECK` in W2-SW-07. A test builds the contract `Finding` from the kernel output, which proves the kind-T evidence rule and the POSSIBLE cap hold.
- **Scenarios.** The generator plants no round-trip. Scenario B's applicant pays B and is paid by C, which is a 3-party cycle (8.4, W2-SW-06), so A, B, B-single and C give no pair (T-RT-06).

## 8.6 Fraud and Cash-Flow agent flow
- Order (D11): `intake -> cash_flow -> fraud`. Cash-Flow writes metrics; Fraud reads transactions, parsed returns, Intake's findings and Cash-Flow's metrics.
- **Re-check loop.** When `GST_BANK` is OUTSIDE with direction `BANK_ABOVE_GST` and Fraud has flagged credits (round-trip, circular, reversal), it emits one `AgentMessage(kind=REQUEST_RECHECK, to=cash_flow, code="RECHECK_INFLOW_EXCLUDING", ev_ids=<those credits>)`. The orchestrator routes back to Cash-Flow; Cash-Flow writes `TOTAL_INFLOW_ADJ` = business credits minus exactly those ids (finance design 2.8); Fraud reruns reconciliation using the adjusted inflow. If the mismatch persists, the finding stands and cites the adjusted numbers (`params.adjusted=true`).
- **Termination argument.** (1) The orchestrator caps re-routes at `graph.max_reroutes_to_fraud` (2). (2) Independently of the cap, Fraud only emits a new request if its exclusion set is a **strict superset** of the set already applied (read from the current `TOTAL_INFLOW_ADJ` metric). Exclusion sets are subsets of the case's finite set of credits and strictly grow, so the loop cannot run more than (number of credits) times even without the cap; with the cap, at most 2 times. Test T-LOOP-01 runs the agents with a fake orchestrator for 10 rounds and asserts at most 2 re-check messages, and that a repeated identical request is never emitted.
- Both agents are idempotent (deterministic ids; a replay writes nothing new), report `status` honestly (`ok`, `inconclusive`, `failed`), and never raise through `run`: exceptions become `AgentError`s.
- LLM: none needed. The optional plain-language explanation of a finding is **skipped in Week 2** (default answer to question 4 of the brief); if added later, numbers come only from placeholders and no finding depends on it.

### W2-SW-07 implementation notes (7 Dec 2026)
The real Fraud agent is `agents/fraud/agent.py` (`IS_STUB = False`). Choices it makes that this note did not fix before:
- **Write order:** messages, then the `SUPERSEDED` versions of withdrawn findings, then findings, and last the RANGE `BANK_TO_GST_RATIO`. A write failing half-way leaves no ratio, and the retry writes the same ids.
- **Severities not given above:**
  - `MISSING_FILING`: MEDIUM.
  - `UNIT_ANOMALY`: LOW (a data slip, and the mismatch is suppressed).
  - `POSSIBLE_SAME_PARTY`: LOW.
  - `MULTIHOP_NOT_ASSESSABLE` and `CYCLE_SEARCH_TRUNCATED`: MEDIUM, basis MISSING. Both also go into the output's `missing`, so the run is INCONCLUSIVE, never a clean bill.
- **`GST_BANK_MISMATCH` params:**
  - `params.ratio_bp` is the measured gap `diff_bp`, the number compared with `params.tolerance_bp`, and is also given as `params.diff_bp`. Unlike bank / GST, it is defined when the GST side is 0.
  - `params.adjusted` is `true` only when the read-back (below) adjusted a mismatch that stands; then also `flagged_credits_paise`, `adjusted_bank_paise` and `adjusted_diff_bp` (the last left out when both sides are 0 after the adjustment).
- **Read-back of `TOTAL_INFLOW_ADJ` (7 Dec 2026, W2-SW-07 rest; Nikhil's conditions):**
  - Fraud uses the metric only when it answers this run's re-check: Cash-Flow wrote it in this run, RANGE, with a value; every id it cites (other than the statement doc ids) is a business credit; its value is the business total minus the business credits it does not cite (the left-out set); and the left-out set is exactly this run's flagged business credits. One such metric, or none is used. Otherwise Fraud behaves as before.
  - Only an OUTSIDE window with `BANK_ABOVE_GST` is adjusted: adjusted bank = the window's bank side minus the left-out credits inside the window.
  - Withdrawn (not raised, so the store keeps the SUPERSEDED version, one `RECORD_REPLACED`) only when the metric is **OK**, the adjusted comparison is WITHIN and the adjusted bank side is **not below GST**. Otherwise the finding stands with the raw severity, the raw `bank_paise` and `ratio_bp`, and the adjusted params above. A PARTIAL metric never withdraws.
  - `BANK_TO_GST_RATIO` stays on the raw credits (decision (2)); `ROUND_TRIPPING` and the other findings are untouched.
  - Measured: Nikhil's planted A case (`test_graph_real_fraud.py`): 119,997,070 against GST 98,000,000 (1833 bp, HIGH); adjusted 100,004,106: 200 bp, WITHIN, metric OK, so withdrawn. B with the quarterly return of `test_graph_real_recheck_b.py`: the metric is PARTIAL (24,002,022), so the mismatch stands, CRITICAL, with `adjusted_bank_paise` 24,002,022 and `adjusted_diff_bp` 2459. Each case: exactly one `RECORD_REPLACED`.
  - Policy note (for Saket): on the planted A case `GST_BANK_MISMATCH_MEDIUM_PLUS` turns false after the re-check, while `ROUND_TRIPPING` HIGH stays OPEN.
  - Tests: T-FRA-45..50 (`tests/fraud/test_fraud_readback.py`); `test_graph_real_fraud.py` and T-CFA-22 now assert exactly one `RECORD_REPLACED`, the SUPERSEDED `GST_BANK_MISMATCH` (Nikhil allowed the change, 7 Dec).
- **Re-check "already applied" set:** the business credits a usable `TOTAL_INFLOW_ADJ` of this run left out, plus the applicant credits cited by Fraud's own OPEN `ROUND_TRIPPING`, `CIRCULAR_TRADING` and `REVERSAL_PATTERN` findings of the run.
  - The message is written before those findings, so a replay or an unchanged later round asks nothing, and a strictly larger set asks again (T-LOOP-01, T-FRA-29, T-FRA-49b with a metric that answered the smaller set).
  - The orchestrator's cap of 2 re-routes still applies.
- **Integrity summary:** one `AgentMessage` to the Challenger (`kind = FINDING`, `code = INTEGRITY_SUMMARY`). Its text lists Intake's OPEN `HIDDEN_TEXT`, `TAMPER_METADATA` and `BALANCE_BREAK` finding ids, and its `ev_ids` are theirs. `AgentMessage.code` is not a registered code, so this is no contract change; the Challenger owner should confirm the code.
- **Known account holders:** every account holder with its own statement in the case is a known, different party, and two of them are never a POSSIBLE link (`resolve_parties(known_distinct=...)`). Scenario B's related entities `...-B` and `...-C` are alike by name but each has a statement. In B-single, only A's statement is present, so B and C are just names and the LOW link stands.
- **Scenario B end to end:** Fraud writes `CIRCULAR_TRADING` CRITICAL with the label's transaction ids (T-FRA-20). "The case ends BLOCKED" (T-FRA-21, strict xfail) needs two things outside Fraud:
  - an OPEN objection from that finding (the Challenger is a stub);
  - Credit-Risk registered with its scorecard in the graph. Run by hand on B, it grades INCONCLUSIVE with no cap listed, because B's KYC-based knockout is missing.
    - *Note (15 Dec 2026): from generator 0.6.0 scenario B carries A's non-bank documents; this text describes 0.5.0.*

## 8.7 Changes from the draft (1 Dec 2026)
- Returned payments: the bounce rules are implemented (`narration.is_return`, `kernel/finance/bounces.py`) with the OWN_PAYMENT / RECEIVED_CHEQUE naming, because bank wording "I/W RTN" means the holder's own cheque and "O/W RTN" a deposited cheque (finance design 2.10). The table in 8.2 is updated accordingly: BOUNCE/RETURN is done; EMI, SALARY and GST PAYMENT remain for F4.
- Duplicate rows from overlapping statements are removed before any detector runs (`kernel/finance/dedupe.py`), so a transfer printed twice can never look like a round-trip pair.

## 8.8 Complete detector test list (code Week 2)
| Detector | Ids | Covers |
|---|---|---|
| Alignment and reconciliation | T-REC-01..05 | within, outside (MEDIUM / HIGH), exact-tolerance boundary +-1 paise, unit anomaly suppression, missing filing, no aligned window (6 vs 12 months) |
| Round-tripping | T-REC-10..16, T-RT-11..13, T-FRA-52..54 | two pairs, below share, amount tolerance boundary, window boundary, benign refund, POSSIBLE cap, regular supplier noise; reversal-linked credit skipped, genuine round trip beside a reversal unchanged, unlinked look-alike still pairs (R-SW-11(b)) |
| Window dressing | T-REC-20..23, T-WD-01..04, P-WD-01, T-FRA-40, T-FRA-43 | spike + outflow, spike without outflow, share boundary, month-end salary noise; coverage, HIGH at 3 months, evidence, config (DONE 7 Dec, W2-SW-08) |
| Related party | T-REC-30..33, T-RP-01..03, P-RP-01, T-FRA-41 | EXACT link INFO, share above 2500 bp, escalation with round-trip, POSSIBLE only; KYC sources, evidence (DONE 7 Dec, W2-SW-08) |
| Reversal pattern | T-REC-40..43, T-RV-01..03, P-RV-01, T-FRA-42 | pattern found, below count, share boundary, single refund noise; matching, near-end half, re-check set (DONE 7 Dec, W2-SW-08) |
| Integrity pass-through | T-REC-50 | Intake findings referenced by id, never re-detected |
| Cycle search | T-CYC-01..07, P-CYC-01..02 | planted cycle, single statement, V1-V3 rejects, budget truncation + replay, oversized graph, insertion order, oracle |
| Party matching | T-PTY-01..06 | suffix/honorific/UPI handle variants EXACT, typo POSSIBLE, different firms DIFFERENT, determinism, no silent merge |
| Re-check loop | T-LOOP-01 | at most 2 re-checks, no identical repeat |

## 8.9 Values still provisional (tuned in Week 2 on development seeds 1-20 only)
Severity thresholds (8.3, 8.4); party-matching thresholds 9500 / 8500 bp until spike F3; cycle budgets until real fixture graphs are measured; narration rule lists until spike F4.
