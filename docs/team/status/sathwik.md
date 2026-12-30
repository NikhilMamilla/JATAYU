# Sathwik: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

Earlier blocks stay in `docs/team/BOARD.md` section 9.

## Plan for W2-SW-07: the real Fraud agent (due Fri 11 Dec; may spill to Mon 14 Dec, and I tell Nikhil by Wed 9 Dec 18:00 if so)

**Base branch.** The agent needs three pieces, which today are on three different branches:
- reconciliation (`kernel/recon/gst_bank.py`, #98);
- round-tripping (`kernel/recon/round_trip.py` and `parties.py`, W2-SW-05, stacked on #98);
- cycle search (`kernel/recon/cycles.py`, `feat/sathwik-cycle-search`).

So `feat/sathwik-fraud-agent` starts from latest `origin/integration` and merges the W2-SW-05 and cycle-search branches. The PR says it is stacked on them, and I re-merge `origin/integration` as each one lands.

1. **Agent shell** (`IS_STUB = False`, no LLM).
   - Reads the statements, GST returns, Intake's findings and Cash-Flow's metrics through the ports.
   - Builds every record in memory first. On a contract violation it writes none, and the run fails as `AGENT_FAILED`, never as a silent pass.
   - Keeps the ratio invariant from #98: exactly one RANGE `BANK_TO_GST_RATIO` per completed run, in any status, written last.
2. **Reconciliation and round-trip findings.**
   - `GST_BANK_MISMATCH`, `MISSING_FILING` and `UNIT_ANOMALY` (which suppresses the mismatch).
   - `ROUND_TRIPPING`: MEDIUM, or HIGH at 5 pairs or 1500 bp; POSSIBLE at most MEDIUM.
   - Every finding cites kind-T ev ids. A re-run writes the same finding id.
3. **Cycle findings (decision Q2).**
   - An EXACT cycle gives `CIRCULAR_TRADING` **CRITICAL** whatever its size; a POSSIBLE one gives at most MEDIUM.
   - `CYCLE_SEARCH_TRUNCATED` is written whenever a budget is hit, and is never read as clean.
   - `MULTIHOP_NOT_ASSESSABLE` is written with one account holder.
4. **Re-check loop and SUPERSEDED.**
   - `REQUEST_RECHECK` only when the exclusion set strictly grows, with at most 2 re-routes.
   - A withdrawn finding is written as its `SUPERSEDED` version (W2-NK-02 is merged, #80).
   - A second identical run produces zero audit events.
5. **Integrity summary.** Cite Intake's `HIDDEN_TEXT`, `TAMPER_METADATA` and `BALANCE_BREAK` by id, unchanged; no re-detection.
6. **Acceptance through the real graph and store.**
   - Scenario B, with the exact cycle, gives `CIRCULAR_TRADING` CRITICAL with transaction ev ids on every edge, and the case ends **BLOCKED**.
   - B-single gives `MULTIHOP_NOT_ASSESSABLE`, never clean.
   - The ratio invariant holds on A, B, B-single and C; with no GST; with GST side 0; with a unit anomaly; and on a re-check round.
   - The re-check loop terminates.

Estimate [ESTIMATE]: 1.0 day (parts 1 to 3 about 0.5, parts 4 to 6 about 0.5).

After W2-SW-07: the W2-SW-12 closing check (Fri 11 Dec): the dry run, labels and identifier tests on the merged `integration`.

### Sathwik, Mon 7 Dec 2026 11:21 IST
Done:
- #99 (W2-SW-12, R-SW-08): open; Tier 1 Nikhil; @Rishith1705 to review the four credit_risk edits.
- W2-SW-06 on `feat/sathwik-cycle-search`: PR to be opened after the push.
- Decision Q2 applied: `cycle_severity` gives CRITICAL for an EXACT cycle and MEDIUM for a POSSIBLE one. The amount bands are gone from the cycle path, and the design note 8.4 is corrected.

Evidence: `make check` on `feat/sathwik-cycle-search` (see the PR); `tests/recon/test_cycles.py` 39 passed; `kernel/recon/cycles.py` 100 % line and branch. Scenario B's planted cycle now gives CRITICAL.

In progress: none.

Blocked: nothing is on GitHub until Sathwik pushes from his own terminal (this session has no credentials).

Next:
- W2-SW-07, per the plan above.
- The W2-SW-12 closing check, Fri 11 Dec.

Requests: R-SW-03, R-SW-04 and R-SW-07 (open).

Risks:
- W2-SW-07 stacks on three unmerged branches (#98, W2-SW-05, W2-SW-06). A review change low in the stack means re-merging.
- The BLOCKED acceptance test also needs Rishith's grade cap and the policy path in the graph. If either is missing, I say so; I do not weaken the assertion.

Not verified: scenario B ending BLOCKED through the graph (that is W2-SW-07, part 6).

### Sathwik, Mon 7 Dec 2026 12:03 IST (W2-SW-07)
Done: W2-SW-07, all six plan parts, on `feat/sathwik-fraud-agent`. The branch is stacked on #103, with `origin/integration` ea385f6 (#98, #100) merged in. Committed, not pushed yet.
- The Fraud agent is real (`IS_STUB = False`, no LLM). It writes reconciliation, round-trip and cycle findings, the re-check request, superseded findings and the integrity summary, with the ratio last.
- Decision Q2 is in: an EXACT cycle is CRITICAL.
- Party matching no longer links two known account holders as POSSIBLE.

Evidence: `make check`: "All checks passed!", "483 files already formatted", "Success: no issues found in 177 source files", "Contracts: 5 kept, 0 broken.", "2421 passed, 1 xfailed". The xfail is T-FRA-21, strict. `agents/fraud/agent.py` and `kernel/recon/*` are 100 % line and branch. Tests:
- T-FRA-20: scenario B through the real graph gives `CIRCULAR_TRADING` CRITICAL, citing the label's six transaction ids in hop order.
- T-FRA-22: B-single gives `MULTIHOP_NOT_ASSESSABLE`, never clean.
- T-LOOP-01: 10 fake re-check rounds send exactly 1 request, with the ratio last.
- T-FRA-29: a strictly larger flagged set asks again.
- T-FRA-30, -31: a withdrawn finding is SUPERSEDED with the same id, through the real store (1 `RECORD_REPLACED`).
- T-FRA-35: a failing agent ends the run `AGENT_FAILED`.
- T-FRA-07: replaying A, B, B-single and C writes no new audit event.

In progress: none.

Blocked: "scenario B ends BLOCKED" (T-FRA-21, strict xfail) needs pieces outside Fraud:
- an OPEN objection from a CRITICAL fraud finding (the Challenger is a stub; Saket);
- Credit-Risk registered with its scorecard in the graph (Rishith, D-8);
- on B, Credit-Risk run by hand grades INCONCLUSIVE with `caps_applied` empty: B's missing KYC knockout comes first, so the cycle's E cap is not shown. That is a question for Rishith.

Next: the W2-SW-12 closing check (Fri 11 Dec); then, before final review, merge integration into #99 and #103 once.

Requests: R-SW-03, R-SW-04 and R-SW-07 (open). Two new questions:
- For Saket: confirm the `INTEGRITY_SUMMARY` message code to the Challenger.
- For Nikhil: the severities I chose for the limitation findings (MEDIUM) and for `UNIT_ANOMALY` (LOW), recorded in `recon_design.md` (W2-SW-07 notes).

Risks:
- The re-check "already applied" set is read from Fraud's own findings until R-SW-04.
- `GST_BANK_MISMATCH` `params.adjusted` stays false until Cash-Flow writes `TOTAL_INFLOW_ADJ`.

Not verified: real Intake integrity findings (Intake is a stub; tested with injected findings); the re-check loop through the real graph (it has no re-check edge yet).

### Sathwik, Mon 7 Dec 2026 12:17 IST (Monday: acknowledgement and estimate, re-issued because the plan changed)
Acknowledgement: Sathwik, Cash-Flow and Fraud (`kernel/finance`, `kernel/recon`, `agents/cash_flow`, `agents/fraud`). Monday's row (ack and calculators, W2-SW-02) is done. The plan from Sun 6 Dec ran ahead: W2-SW-03 to W2-SW-06 merged early, and W2-SW-07 (timetable: tail Mon 14 Dec 18:00) is already in review.
Done:
- W2-SW-01, W2-SW-02 and W2-SW-03: #94, merged.
- W2-SW-04: #98, merged.
- W2-SW-05: #100, merged.
- W2-SW-06: #103, merged.
- W2-SW-07: #104, open.
- W2-SW-12, 4 of 5 items: #99, open.

Evidence: re-checked today on `integration` 897476e and on #104 (df241d6):
- `make doctor`: "ALL PINNED PACKAGES MATCH".
- Dry run (`spikes/sathwik/dryrun/compare.py` on regenerated seed-1 A, B, B-single and C): 76 rows, "mismatches: 0", exit 0.
- `tests/finance` and `tests/cash_flow`: 443 passed; `kernel/finance` TOTAL 100 % line and branch.
- SW-02 tests (`test_emi.py`, `test_cashflow_week2.py`, `test_dscr_metrics.py`) and both no-float guards: 46 passed.
- `make check` on #104: "2421 passed, 1 xfailed". The xfail is T-FRA-21, strict.

Plan (P0, in order) and estimate [ESTIMATE]:
1. Review fixes on #104: 0.25 to 0.5 days.
2. Merge `integration` into #99 once, just before final review: 0.1 days.
3. W2-SW-12 closing check on the merged `integration` (Fri 11 Dec): 0.25 days.

Total: about 0.6 to 0.85 days against about 4.5 available. No cut is needed.

Spare capacity: I propose pulling W2-SW-10 (`INFLOW_CONCENTRATION`, `MONTH_END_SPIKE_RATIO`, 0.5 days) back from Week 3, because Saket's POL-CON-001 stays UNKNOWN until it exists. Then W2-SW-08 or W2-SW-11. I will not start either until Nikhil confirms (a scope change is his call).

Ready-by for others:
- Rishith, circular-trading severity (Wed 9 Dec 12:00): already answered by decision Q2 (CRITICAL for an EXACT cycle; #103).
- Saket, final metric names and the `INFLOW_CONCENTRATION` definition (Wed 9 Dec 12:00): on track.
- Nikhil, real Fraud agent with `REQUEST_RECHECK` for the loop (Mon 14 Dec 18:00): in review now (#104).

In progress: none.
Blocked: W2-SW-07's "scenario B ends BLOCKED" (T-FRA-21, strict xfail). It needs the Challenger's objection on a CRITICAL fraud finding (Saket) and Credit-Risk registered with its scorecard in the graph (Rishith, D-8). The fallback in use: CRITICAL proven through the real graph (T-FRA-20).
Next: answer the #104 review; R-SK-02 metric names to Saket by Wed 9 Dec 12:00.
Requests:
- Open with Nikhil: R-SW-03 (in effect settled by #98: the four markers are off), R-SW-04, R-SW-07 and R-SW-08.
- Open with Hansika: R-SW-02.
- New: Nikhil to confirm the spare-capacity proposal above.

Risks:
1. G2b "scenario B BLOCKED" depends on two other owners (above).
2. The re-check loop is proven only with a fake store: there is no graph edge yet (R-SW-04, W2-NK-05).
3. The integrity summary is tested on injected Intake findings only (Intake is a stub; R-SW-02).

Not verified: CI on #104 and #99; a reviewer's reading of #104.

### Sathwik, Mon 7 Dec 2026 12:35 IST (Wednesday's ready-by items, done early)
Done:
- R-SK-02 answered (due Wed 9 Dec 12:00): `docs/architecture/finance/R-SK-02_metric_handover.md`, on branch `docs/sathwik-r-sk-02-handover` (PR to open after the push). It covers the final metric names (measured on A, B, B-single and C through the real graph), `INFLOW_CONCENTRATION` v1, and the CFADS answer for Structuring item 4.
- R-RS-02 marked answered (decision Q2, #103).
- Wednesday's own row, W2-SW-04, merged in #98.

Evidence: `make check` on that branch: "All checks passed!", "483 files already formatted", "Success: no issues found in 177 source files", "Contracts: 5 kept, 0 broken.", "2403 passed". On A, Policy's `build_pre_structuring_facts` has no `CASH_DEPOSIT_SHARE`, though Cash-Flow wrote it OK (0 bps).

In progress: none.
Blocked: none.
Next: the #104 review; the W2-SW-12 closing check (Fri 11 Dec).

Requests: for Saket (in the note):
- `case_facts.py` must read `CASH_DEPOSIT_SHARE` as BPS (`POL-CSH-001` is UNKNOWN on A today);
- three `cam_design.md` names or units;
- the `CLAIM_NO_FRAUD_SIGNALS` rule.

For Nikhil: the `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` CCR, and the `POL-BNC-001` and CCR-002 "whole window" wording.

Risks: Structuring would overstate A's capacity by 60,000,000 paise a year of debt service if it used `EMI_OUTFLOW` x 12.
Not verified: `INFLOW_CONCENTRATION` values on the scenarios (definition only; the code is W2-SW-10).

### Sathwik, Mon 7 Dec 2026 12:45 IST (self-check of Monday to Wednesday; corrections)
Corrections to my earlier blocks today and to my message to Nikhil:
- **W2-SW-12 (#99) has all 5 items, not 4 of 5.** Commit 47236f0 implements Nikhil's R-SW-08 answer (never-valid GSTIN check character, state 36, company PAN, generator 0.2.0). #99's own board row still says "4 of 5"; corrected on #99's branch.
- **R-SW-07 and R-SW-08 are answered, not open** (board section 7). Still open with Nikhil: R-SW-04, plus R-SW-05, which closes when #99 merges. R-SW-03 is settled in practice by #98.
- **W2-SW-02 was not DONE.** Its acceptance test asks for property tests for each calculator; `AVG_MONTHLY_TURNOVER` and the FY `DSCR` had golden tests only. P-AVGT-01 and P-DSCR-01 are added on `test/sathwik-sw02-property-tests`, and the row is back to IN_REVIEW.
- **W2-SW-07 is merged (#104) but not DONE.** Two acceptance items are still open: "Scenario B is BLOCKED" (T-FRA-21) and the re-check loop through the real graph. The row now says PARTIAL.

Evidence:
- `make check` on `test/sathwik-sw02-property-tests`: "All checks passed!", "483 files already formatted", "Success: no issues found in 177 source files", "Contracts: 5 kept, 0 broken.", "2423 passed, 1 xfailed".
- `make doctor`: "ALL PINNED PACKAGES MATCH", uv.lock sha256 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e (same as Sun 6 Dec).
- Checked and fine:
  - acceptance tests of W2-SW-03, 05 and 06 exist and pass;
  - no AI attribution in any commit;
  - no forbidden file;
  - hold-out seeds untouched.

In progress: none.
Blocked: W2-SW-07's two open items (above).
Next: the W2-SW-12 closing check (Fri 11 Dec).

Requests: R-SW-04 (Nikhil), R-SW-02 (Hansika).
Risks: none new.
Not verified: CI on the three new or updated branches.

### Sathwik, Mon 7 Dec 2026 13:01 IST (Thursday row re-checked: W2-SW-05)
Done: Thursday's row, round-tripping and party matching (W2-SW-05), merged in #100. It was re-checked today on `integration` 3aaddc8 with the real Fraud agent (#104). No code change was needed. Thursday has no ready-by item of mine.

Evidence:
- `tests/recon` and `tests/fraud`: 125 passed, 1 xfailed (T-FRA-21, strict). `kernel/recon/parties.py`, `kernel/recon/round_trip.py` and `agents/fraud/agent.py` are each 100 % line and branch; TOTAL 100 %.
- W2-SW-05 acceptance, test by test:
  - the planted round-trip found, citing both legs: T-REC-10;
  - refund and reversal not flagged: T-REC-14;
  - regular supplier and month-end salary not flagged: T-REC-16;
  - POSSIBLE capped at MEDIUM: T-REC-15;
  - HIGH at 5 pairs or 1500 bp: T-RT-01;
  - input order never matters: P-RT-01;
  - finding and `REQUEST_RECHECK` with the credit ev ids through the agent: T-FRA-24 and T-LOOP-01.
- Scenario labels against the real graph (seed 1, all four scenarios): 0 mismatches for Fraud.
  - B: `CIRCULAR_TRADING` CRITICAL (label: at least HIGH) with all six labelled ev ids.
  - A and C: no `CIRCULAR_TRADING` or `GST_BANK_MISMATCH` (expected absent).
  - A and C: `DSCR` 3.3333, inside the label range 3.3000 to 3.4000.
  - No scenario plants a round-trip, so the unit fixtures carry that acceptance item.

In progress: none.
Blocked: none for this row.
Next: the W2-SW-12 closing check (Fri 11 Dec).
Requests: none new.
Risks: C's label expects `HIDDEN_TEXT` (Intake's finding). It is absent while Intake is a stub (Hansika, real Intake due Tue 15 Dec); not a Fraud gap.
Not verified: round-tripping on real parsed bank statements (no real Intake yet).

### Sathwik, Mon 7 Dec 2026 13:27 IST (review of #107; CCR-006)
Done:
- **#107 reviewed (W2-NK-05, Nikhil's re-route loop): REQUEST CHANGES, one item.**
  - `graph.py` lines 205-207 replace `pending_recheck` on every Fraud run, so a request left unanswered at the re-route limit drops out of `pending_messages` after a Challenger re-route to Fraud.
  - Reproduced with the PR's scripted agents: MSG-3 never reached Cash-Flow, yet `pending_messages == ()`. A fix and a test are in the review.
  - Everything else matches my design.
- **CCR-006 (#111) answered:** I agree with `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL`; the formulas match my R-SK-02 note. Three value-rule corrections:
  - debt service 0 is a true value, not INCONCLUSIVE;
  - a missing current maturities affects only `DEBT_SERVICE_ANNUAL`;
  - evidence is per code, and the current-maturities F id comes with #99, not W3-NK-03.

  I build nothing before it is ACCEPTED.

Evidence:
- Real Cash-Flow and Fraud through #107's loop (777ebc4), on scenario A with two planted round-trip pairs and GST cut 20%:
  - one `REQUEST_RECHECK` (2 credit ids), one Cash-Flow recheck, and Fraud's second run sends nothing;
  - `reroute_counts {FRAUD: 1}`, `AWAITING_APPROVAL`;
  - one RANGE `BANK_TO_GST_RATIO` (1.2245) and 0 `RECORD_REPLACED`.
- `make check` on 777ebc4: "All checks passed!", "491 files already formatted", "Success: no issues found in 178 source files", "Contracts: 5 kept, 0 broken.", "2482 passed, 1 xfailed".

In progress: none.
Blocked:
- #99's integration merge waits for Rishith's review (none yet).
- The W2-SW-12 closing check waits for #99 to merge.

Next: W2-SW-10 (`INFLOW_CONCENTRATION`, `MONTH_END_SPIKE_RATIO`), pulled forward on Nikhil's instruction; plan first, here.

Requests: none new.
Risks: Cash-Flow ignores `recheck_message_id` and `recheck_ev_ids` until I implement `TOTAL_INFLOW_ADJ` on recheck (W2-SW-03 rest, unblocked by #107).
Not verified: #107's Policy-stage change (Saket's file; not mine to review).

### Sathwik, Mon 7 Dec 2026 13:43 IST (plan: W2-SW-10, pulled forward on Nikhil's instruction)
Branch `feat/sathwik-inflow-concentration`, stacked on #109 (open) so the status file does not conflict. Estimate [ESTIMATE]: 0.5 day.

Acceptance (board) and what I can prove alone:
- golden values: yes;
- metric id deterministic: yes;
- "POL-CON-001 evaluates PASS or FAIL on scenario A": **not on A as generated today**. All 12 of A's credits carry the same narration naming the applicant itself, with no `counterparty_raw` or `party_key`. So there is no buyer to measure, and v1 is INCONCLUSIVE `MISSING_INPUT` there, never a guess. Reading a "buyer" out of that narration would merge all 12 credits into one party: 100 %, a false FAIL.
  - Needs: buyer names on A's and C's credits (generator, Nikhil, new R-SW-09), and Policy reading the metric (`case_facts.py`, Saket, new R-SW-10).
  - Until then I prove PASS and FAIL through the real policy engine on hand-built cases.

Parts:
1. Kernel `MONTH_END_SPIKE_RATIO` (finance design 2.14): per month, BPS = credits in the last `window_dress_last_days` (3) days over the month's credits.
   - OK for a full month, PARTIAL for a partial one;
   - INCONCLUSIVE `INSUFFICIENT_PERIOD` when the last days are not covered;
   - INCONCLUSIVE `ZERO_DENOMINATOR` with no credit.
   - Golden T-SPK-01 (4500 bp) and a property test. 0.1 day.
2. Kernel `INFLOW_CONCENTRATION` v1 (R-SK-02 note, section 3): top EXACT counterparty's business credits over business credits, 4 dp rounded **up**.
   - Cash and unnamed credits stay in the denominator only.
   - INCONCLUSIVE `ZERO_DENOMINATOR` or `MISSING_INPUT`.
   - Golden worked example (0.4000), the 0.5001 boundary, and a property test. 0.15 day.
3. Cash-Flow agent: one RANGE `INFLOW_CONCENTRATION` (parties from `kernel.recon.parties`, EXACT only) and one MONTH `MONTH_END_SPIKE_RATIO` per month; the config equals `recon.window_dress_last_days` (test).
   - Scenarios A, B, B-single and C through the real graph.
   - POL-CON-001 PASS and FAIL through `kernel.policy` on hand-built cases. 0.15 day.
4. Docs:
   - finance design 2.14 and a new 2.16;
   - correct my R-SK-02 note: `MONTH_END_SPIKE_RATIO` is BPS per MONTH (CCR-003), not "RATIO, not defined";
   - STATUS.md, board row, R-SW-09 and R-SW-10;
   - dry run still 0 mismatches. 0.1 day.

### Sathwik, Mon 7 Dec 2026 14:00 IST (W2-SW-10 done, IN_REVIEW)
Done: W2-SW-10 on `feat/sathwik-inflow-concentration` (#109 has since merged, so the PR goes straight to `integration`), all four parts of the 13:43 plan. Used about 0.5 day, as estimated.
- Kernel: `cashflow.month_end_spikes` (`MONTH_END_SPIKE_RATIO`, design 2.14) and `cashflow.inflow_concentration` (`INFLOW_CONCENTRATION` v1, new design 2.16, the R-SK-02 definition unchanged).
- Cash-Flow agent: one MONTH `MONTH_END_SPIKE_RATIO` per month (BPS) and one RANGE `INFLOW_CONCENTRATION` per run. `month_end_last_days` is pinned to `recon.window_dress_last_days` by T-CFA-10.
- Two changes from the plan:
  - POL-CON-001 PASS and FAIL are proven on scenario A's real statement with payer names set (T-CFA-17), not on hand-built rows.
  - Both metrics cite the denominator's rows after the numerator's, so a reviewer can rebuild the fraction. My R-SK-02 note, section 3, now says so.
- Docs: finance design 2.14 and 2.16, the failure and test-plan tables; R-SK-02 note rows (`MONTH_END_SPIKE_RATIO` is BPS per MONTH, as CCR-003 says) and run counts; STATUS.md; board row W2-SW-10; new R-SW-09 (Nikhil) and R-SW-10 (Saket).

Evidence:
- `make check`: "All checks passed!", "499 files already formatted", "Success: no issues found in 183 source files", "Contracts: 5 kept, 0 broken.", "2689 passed, 1 xfailed" (the xfail is T-FRA-21, unchanged, waiting for #107).
- `kernel/finance` and `agents/cash_flow`: 100 % line and branch (1478 statements, 410 branches).
- Golden values:
  - T-SPK-01 4500 bp; T-CON-01 0.4000; 2,000,001 / 4,000,000 gives 0.5001.
  - T-CFA-17 through the real engine and the real rule: 0.4167 PASS, 0.5834 FAIL, A as generated UNKNOWN. Hand values 4,99,94,986 / 11,99,97,070 and 6,99,99,365 / 11,99,97,070.
- Real graph, seed 1, all four scenarios end in AWAITING_APPROVAL with 0 `RECORD_REPLACED`:
  - A and C: 87 metrics (Cash-Flow 84); `INFLOW_CONCENTRATION` INCONCLUSIVE `MISSING_INPUT`; `MONTH_END_SPIKE_RATIO` 0 bp OK in all 12 months.
  - B and B-single: 33 metrics (Cash-Flow 30); `INFLOW_CONCENTRATION` 0.1725 PARTIAL. Hand value: 5,000,000 / 29,002,022 = 0.172401, rounded up. `MONTH_END_SPIKE_RATIO` 0 bp OK in all 3 months.
  - The hand values were computed from the raw bundle by a separate script, not through the kernel.
- Dry run (`spikes/sathwik/dryrun/compare.py`, regenerated seed-1 cases): mismatches 0.

In progress: none.
Blocked: POL-CON-001 on scenario A as generated stays UNKNOWN (WARN) until R-SW-09 (buyer names in the generator, Nikhil) and R-SW-10 (`case_facts.py` reads the metric, Saket). The board's third acceptance item is PARTIAL until then; the assertion is not weakened.

Next: W2-SW-08 (window dressing, related party, reversal pattern); plan first, here.

Requests: R-SW-09 (Nikhil), R-SW-10 (Saket), both new.
Risks: Once A's credits carry buyer names, A's `INFLOW_CONCENTRATION` gets a value and POL-CON-001 can FAIL if one buyer has more than half. R-SW-09 asks that the top buyer stay below 50 %.
Not verified: Saket's `case_facts.py` reading of the metric (his file, not changed).

### Sathwik, Mon 7 Dec 2026 14:35 IST (self-check, Monday to Thursday rows and today's work)
Checked on GitHub and `integration` 3585c01.

Found and fixed (in this PR):
- Board W2-SW-02 still said IN_REVIEW. Its property tests merged in #108, so it is now DONE.
- Board W2-SW-01, 02 and 03 cited #94, which only carried the stacked branches. They now name the PRs themselves: #86, #88 and #87.
- Board W2-SW-03: `TOTAL_INFLOW_ADJ` on re-check no longer "waits for R-SW-04". R-SW-04 is answered; the work waits for #107 to merge.
- Board R-SW-03, R-SW-04 and R-SW-05 still said OPEN, but all three were answered in section 7. Now ANSWERED, with where each landed: #98; #107 (open); #99 (open).
- STATUS.md: the cycle-search row still said PLANNED (merged in #103), and the Fraud agent row still said STUB (#104, REAL; the row is PARTIAL). Both are rewritten from today's test runs; the header is dated 7 Dec.

Checked, no error:
- `test_cycles.py` has 39 tests, not the 44 in my W2-SW-06 evidence. Both are right: decision Q2 replaced the 7 severity-band cases with 2 tests after #103.
- Rules:
  - no AI attribution in any of my commits since 5 Dec;
  - no contract, `pyproject.toml` or `uv.lock` change;
  - no float in `kernel/`;
  - no hold-out seed generated;
  - files outside my areas only in #99, under the written exception (R-SW-06, R-SW-08);
  - no local branch unpushed.
- `feat/sathwik-fraud-agent` still holds the stray `59bbcfb` (its content reached `integration` through #109). There is no PR from it; Nikhil deletes it.
- Both open PRs, merged with today's `integration` (with #113 and #115), in throwaway worktrees:
  - #116: `make check` "2695 passed, 1 xfailed".
  - #99: `make check` "2690 passed, 1 xfailed"; dry run 74 yes, mismatches 0.
- #107 re-reviewed at `a3ed0bc`: the pending-recheck fix works. The new test fails without it and passes with it; `make check` gives 2739 passed, 1 xfailed. Approval drafted for Sathwik to post.

Blocked:
- #99: no review from Rishith yet, so its one merge of `integration` waits.
- T-FRA-21 and the real loop wait for #107 to merge.

### Sathwik, Mon 7 Dec 2026 14:40 IST (plan: W2-SW-08, pulled forward on Nikhil's instruction)
Branch `feat/sathwik-remaining-detectors`, stacked on #116 (open) so the status file does not conflict. Estimate (board): 1.0 day.

What I checked first:
- The three finding codes and their params (`WINDOW_DRESSING`, `RELATED_PARTY`, `REVERSAL_PATTERN`) are already registered in the contracts, so no CCR is needed.
- `config/app.yaml` (Nikhil's) has only `recon.window_dress_last_days` (3) and `window_dress_inflow_share_bp` (4000). The other thresholds in recon note 8.3 (payout days 5, related-party 2500 bp, reversal count 3, share 500 / 1500 bp, near-end 3 days) become named kernel constants, as for round-trip's HIGH thresholds. I do not edit his file; there is a request to add the keys if he wants them in config.
- Scenarios A, B, B-single and C have no KYC related persons, no reversals and no month-end credits. So none of the three detectors fires on them; every positive case is hand-built, and the four scenarios must stay unchanged.

Parts:
1. Kernel `kernel/recon/window_dressing.py` (8.3 item 3). A month whose last-3-day credits are at least 4000 bp of its credits (exact comparison, from `cashflow.month_end_spikes`), with at least half of that spike paid out to the same EXACT parties in the first 5 days of the next month. MEDIUM; HIGH in 3 or more months. Evidence: the spike credits, then the outflows. T-REC-20..23 (spike plus outflow, no outflow, 4000 vs 3999 bp, a month-end salary debit spike) and a property test. 0.25 day.
2. Kernel `kernel/recon/related_party.py` (8.3 item 4).
   - EXACT: a KYC related person's `party_key` on a party node.
   - POSSIBLE: a PROMOTER or GUARANTOR KYC pack's name against counterparty names, with the existing party matcher. `RelatedPerson` has no name in the contract, so this is the only name source.
   - Severity: INFO with both shares below 2500 bp; LOW from 2500 bp; MEDIUM from 5000 bp (8.3 says "LOW/MEDIUM above" without a split, so I set one and write it down); one level higher when the party is in a round-trip or cycle finding; POSSIBLE capped at MEDIUM.
   - T-REC-30..33. 0.25 day.
3. Kernel `kernel/recon/reversals.py` (8.3 item 5). A credit is reversed by a debit with `reversal_of` naming it, or by a debit with a REVERSAL narration of the same amount within 30 days after it (greedy, earliest first). Reported at 3 or more reversals, at least 500 bp of credits, and at least half of the credits in the last 3 days of a month (a quarter end is a month end). MEDIUM; HIGH from 1500 bp. Both legs as evidence. T-REC-40..43. 0.2 day.
4. Fraud agent: writes the three findings; reversal credits join the re-check set (8.6 lists reversal among the flagged credits). Scenarios A, B, B-single and C through the real graph with no change in their findings. Docs: recon note "as built", STATUS.md, board row. 0.3 day.

### Sathwik, Mon 7 Dec 2026 14:55 IST (W2-SW-08 done, IN_REVIEW)
Done: W2-SW-08 on `feat/sathwik-remaining-detectors` (stacked on #116), all four parts of the 14:40 plan, well inside the 1.0-day estimate.
- Kernel: `kernel/recon/window_dressing.py`, `related_party.py` and `reversals.py`, one commit each.
- The Fraud agent writes `WINDOW_DRESSING`, `RELATED_PARTY` and `REVERSAL_PATTERN`. Reversal credits join the re-check set (recon note 8.6). `FraudConfig` gains the two `window_dress_*` values, pinned to `app.yaml` by T-FRA-10.
- Decisions written into recon note 8.3 ("as built"):
  - Related-party severity split: INFO below 2500 bp, LOW from 2500, MEDIUM from 5000; +1 with a round-trip or cycle; POSSIBLE capped at MEDIUM.
  - Related-party names come only from promoter and guarantor KYC packs, because `RelatedPerson` has no name. Statement holders marked `RELATED_ENTITY` are not used: the definition is the KYC packs.
  - Window dressing matches EXACT parties only. Months whose last days or payout days are not covered are listed as not assessable, never guessed.
  - Reversals: `reversal_of` links first, then REVERSAL narrations to the nearest same-amount credit within 30 days; "near a month end" means the credit is in the last 3 days of its month.

Evidence:
- `make check`: "All checks passed!", "506 files already formatted", "Success: no issues found in 186 source files", "Contracts: 5 kept, 0 broken.", "2725 passed, 1 xfailed" (T-FRA-21, unchanged).
- Coverage, 100 % line and branch: `kernel/recon`, `kernel/finance` and both agents (2886 statements, 806 branches). The new modules: `window_dressing.py` 79/16, `related_party.py` 82/20, `reversals.py` 80/16, `agents/fraud/agent.py` 274/56.
- New tests: 33, all pass. T-REC-20..23, 30..33 and 40..43 as the design lists them, plus T-WD-01..04, T-RP-01..03, T-RV-01..03, P-WD-01, P-RP-01, P-RV-01 and T-FRA-40..44.
- Real graph, seed 1: Fraud's findings on A, B, B-single and C are identical before and after the wiring (`diff` of the two runs: no difference), 0 `RECORD_REPLACED`.
  - A and C: `MULTIHOP_NOT_ASSESSABLE`.
  - B: `CIRCULAR_TRADING` CRITICAL and `MISSING_FILING`.
  - B-single: `MISSING_FILING`, `MULTIHOP_NOT_ASSESSABLE` and `POSSIBLE_SAME_PARTY`.
- Dry run: mismatches 0.
- Two of my own fixtures were wrong at first and the detectors were right; I fixed the tests, not the rules: 28 Dec is not in the last 3 days of a 31-day month, and a statement ending 4 Jul leaves July itself not assessable.

In progress: none.
Blocked: nothing for this row.

Next: W2-SW-11 if still open (board check first).

Requests: R-SW-11 (Nikhil), new:
- (a) config keys for the new thresholds, or keep them as constants;
- (b) a credit reversed by a debit naming the same party also pairs as a round-trip (W2-SW-05 rule); I propose a small follow-up so round-trip skips such debits.

Risks: until R-SW-11 (b) is answered, one reversal to a named party can raise both `ROUND_TRIPPING` and `REVERSAL_PATTERN` (see T-FRA-42's comment).
Not verified: none of the three detectors on real bank statements (synthetic only, as 8.2 says for every rule).

### Sathwik, Mon 7 Dec 2026 16:28 IST (T-FRA-21 and the real loop after #107 merged; integration red)
As Nikhil asked: #107 is merged (`integration` 36e9890), so I ran T-FRA-21 and the real re-route loop on it. I did not edit T-FRA-21.

T-FRA-21 (`tests/fraud/test_fraud_findings.py`), on 36e9890:
- As written: "17 deselected, 1 xfailed" (strict xfail, reason unchanged: the Challenger is a stub and `run_once` has no policy bundle, so nothing turns a CRITICAL fraud finding into an OPEN objection).
- With `--runxfail`: "1 failed". The assertion: "AssertionError: scenario B must refuse APPROVE (E-DEC-002)", "assert []" (no blocking objection on scenario B).
- So it does not flip yet. It needs the Challenger and the policy bundle in the graph, not a Fraud change; Fraud's part (T-FRA-20) passes. It has to pass unweakened at G2b (Tue 15 Dec 18:00).

Real loop on 36e9890 (real Cash-Flow and Fraud agents through `graph.run_once`; scenario A seed 1 with two planted round-trip pairs to one party and GST lowered to 80 %, so bank is above GST):
- "status: AWAITING_APPROVAL node: human_gate reroute_counts: {fraud: 1} pending: ()".
- Messages: one `REQUEST_RECHECK` from fraud to cash_flow, code `RECHECK_INFLOW_EXCLUDING`, 2 ev ids.
- Fraud findings: `GST_BANK_MISMATCH` HIGH, `MULTIHOP_NOT_ASSESSABLE` MEDIUM, `ROUND_TRIPPING` HIGH, all OPEN.
- `BANK_TO_GST_RATIO` RANGE 1.2245, OK. `RECORD_REPLACED`: 0.
- `TOTAL_INFLOW_ADJ` written: none. Cash-Flow does not yet read `recheck_message_id` / `recheck_ev_ids`; that is the rest of W2-SW-03, now unblocked by #107.

Integration is red (stop-and-ask rule; told Nikhil):
- `make check` on 36e9890 and CI on #127: "2 failed, 2794 passed, 1 xfailed". Both failures are in `tests/orchestrator/test_gate_scripted.py` (scenario A approve; scenario C approve after an answered objection): "PolicyBlockedError: no policy results for this run block APPROVE" (E-DEC-006 from #113 against the scripted gate test from #107). Not caused by my code.
- #127 merged with #117 (Nikhil's test-only fix) in a scratch worktree: "All checks passed!", "519 files already formatted", "Success: no issues found in 187 source files", "Contracts: 5 kept, 0 broken.", "2798 passed, 1 xfailed".

#127 (W2-SW-08): approved by Nikhil, head a75e684; he merges after #117. His nit (the comment on `window_dressing.py` line 119 describes the wrong branch) goes in my next PR, as he asked, so the approval stays.

In progress: none.
Blocked: new code waits for integration to go green (#117), or for Nikhil's go-ahead.

Next: TOTAL_INFLOW_ADJ on re-check (W2-SW-03 rest), then W2-SW-11 if still open.

Requests: R-SW-09, R-SW-10 and R-SW-11 still open.
Risks: T-FRA-21 depends on the Challenger and policy wiring, which I do not own, before G2b.
Not verified: the loop on B, B-single and C (only the planted A case above).

### Sathwik, Mon 7 Dec 2026 16:32 IST (plan: W2-SW-03 rest, `TOTAL_INFLOW_ADJ` on re-check)
Row: W2-SW-03, the part left open: "handles `REQUEST_RECHECK`". #107 merged the graph side (`inputs_ref` keys `recheck_message_id` and `recheck_ev_ids`, R-SW-04) and `integration` is green again at 60d233a (#117). Branch `feat/sathwik-recheck-inflow-adj` from `integration`. Estimate 0.5 day, three parts:
1. Cash-Flow reads the two keys and writes one RANGE `TOTAL_INFLOW_ADJ` (applicant window, `cashflow.total_inflow_adjusted`, finance design 2.8). It cites the business credits that stay and the statements. A message id is not an evidence id in the contract, so it is not cited. An unknown id, a debit or only one of the two keys makes the metric INCONCLUSIVE (`MISSING_INPUT`) with an `AgentError` `RECHECK_BAD_EVIDENCE`, and the agent INCONCLUSIVE: never skipped. No key: nothing changes (84 and 30 metrics as now). Tests T-CFA-18..20, hand values.
2. Through the real graph: Nikhil's real-Fraud loop case writes exactly one `TOTAL_INFLOW_ADJ` equal to the hand value, with 0 `RECORD_REPLACED`; a replay writes nothing; a second, larger re-check set replaces it (exactly one `RECORD_REPLACED`, store rule). Tests T-CFA-21..22.
3. Docs: cash-flow design (step 12, section 7, section 9), finance STATUS.md, the metric handover row, the board cell.

Out of this row: Fraud reading `TOTAL_INFLOW_ADJ` (`params.adjusted`, the "already applied" set, recon note 8.6). That is the Fraud agent, which #127 changes, so it follows after #127 merges.

### Sathwik, Mon 7 Dec 2026 16:41 IST (W2-SW-03 rest done, IN_REVIEW: `TOTAL_INFLOW_ADJ` on re-check)
Done: all three parts of the 16:32 plan on `feat/sathwik-recheck-inflow-adj` (from `integration` 60d233a), inside the 0.5-day estimate.
- Cash-Flow reads `inputs_ref` `recheck_message_id` and `recheck_ev_ids` and writes one RANGE `TOTAL_INFLOW_ADJ` (applicant window). It cites the business credits that stay, then the statements. Every other metric keeps the first pass's id and value.
- Fail closed: an unknown id, a debit, an empty id, one key missing or an empty message id gives INCONCLUSIVE `MISSING_INPUT`, the error `RECHECK_BAD_EVIDENCE` and the agent INCONCLUSIVE.
- Docs: cash-flow design sections 7 and 9 ("as built", with the limit that `Metric` cannot list the excluded ids), finance design table, finance STATUS.md, the R-SK-02 handover row, the board cell.

Evidence:
- `make check`: "All checks passed!", "519 files already formatted", "Success: no issues found in 185 source files", "Contracts: 5 kept, 0 broken.", "2793 passed, 1 xfailed" (T-FRA-21, unchanged).
- `agents/cash_flow/agent.py`: 100 % line and branch (209 statements, 22 branches).
- Hand value, scenario A seed 1 without credits seq 0 and 2: 119,997,070 - 9,996,033 - 9,996,931 = 100,004,106 paise (T-CFA-18). With seq 4 too: 90,001,742 (T-CFA-21).
- Real graph, real Fraud agent (Nikhil's planted case from `test_graph_real_fraud.py`): one re-route, the request names credits seq 0 and 2, exactly one `TOTAL_INFLOW_ADJ` = 100,004,106, 0 `RECORD_REPLACED` (T-CFA-22).
- Real store: a replay writes nothing; a second, larger set replaces the one metric with exactly one `RECORD_REPLACED` (T-CFA-21).
- First pass unchanged: 84 metrics on A (T-CFA-18); dry run: mismatches 0.

In progress: none.
Blocked: nothing for this row.

Next: Fraud reads `TOTAL_INFLOW_ADJ` back (`params.adjusted`, "already applied" set, recon 8.6) after #127 merges, with Nikhil's nit on `window_dressing.py` line 119 in the same PR; W2-SW-11 is CUT to Week 3 on the board.
Requests: R-SW-10 and R-SW-11 still open.
Risks: this PR and #127/#128 each add a block at the end of this file, so whichever merges second needs one merge of `integration` (status file only).
Not verified: a second re-route through the real graph (the real Fraud agent sends one request on the planted case; the replace path is proven through the store, T-CFA-21).

### Sathwik, Mon 7 Dec 2026 19:17 IST (W2-SW-12 closing check after #99 merged; board cells)
#99 merged (17:39 IST), so the generator exception has lapsed. Closing check on `integration` dc2b485 (CI green), seed 1, through the generator's own builders (`GENERATOR_VERSION` 0.2.0). Real output:

| Item | A | C | B, B-single |
|---|---|---|---|
| 1. Bureau kind, `history_months` | `COMMERCIAL`, 60 | `COMMERCIAL`, 60 | no bureau report (by design) |
| 2. Application F evidence: name, PAN, GSTIN, commencement | r003, r006, r005, r004; all four in the evidence list | the same | no application |
| 3. Udyam | `UDYAM-TS-00-0000001`, portal format yes | the same | no Udyam record |
| 4. GSTIN | state 36; embedded PAN valid, holder letter C, equal to the application PAN; checksum valid: **False** (invalid on purpose) | the same | no GSTIN |
| 5. F id for `current_maturities_ltd_paise` | `ev:DE4FD6:F:p001:r005`, in the evidence list; `DSCR` OK 3.3333 citing **4** ids | `ev:F05C81:F:p001:r005`; `DSCR` OK 3.3333, 4 ids | no financial statements; `DSCR` INCONCLUSIVE `NO_FINANCIALS` |

- B and B-single are not a gap: before #99 (`60d233a`) and after (`dc2b485`) both scenarios have only bank statements (B 3, B-single 1) and the same evidence count (27 and 9). A and C gained exactly 7 evidence rows each (43 to 50, 44 to 51).
- Dry run on `integration`: mismatches 0.
- Hold-out seeds 1000 to 1019: not generated (seed 1 only).

Board cells updated in this PR (all three rows merged): W2-SW-12 DONE (#99), W2-SW-08 DONE (#127), W2-SW-03 rest DONE (#129).

Nikhil's list, where each item stands:
1. #107 review: done (approved after the fix; merged).
2. CCR-006 (#111): confirmed at 13:27 (formulas match R-SK-02, three value-rule corrections); still open, so CFADS is not built.
3. #99: merged without needing my merge of `integration`.
4. W2-SW-12 closing check: this block.
5. T-FRA-21 and the real loop: the 16:28 block. T-FRA-21 is still a strict xfail and I do not edit it; G2b is Tue 15 Dec 18:00.
6. W2-SW-10 (#116), W2-SW-08 (#127) merged; W2-SW-11 is CUT to Week 3 on the board, so not open; W3-SW-02 waits for Wed 16 Dec, W3-SW-01 for Hansika's parser guide (Tue 15 Dec); W2-SW-09 not built.

In progress: none.
Blocked: CFADS on CCR-006 (#111) merging.
Next: Fraud reads `TOTAL_INFLOW_ADJ` back (`params.adjusted`, the "already applied" set, recon 8.6), with Nikhil's nit on `window_dressing.py` line 119.
Requests: R-SW-10 (Saket) and R-SW-11 (Nikhil) still open.
Not verified: the five items on development seeds 2 to 20 (seed 1 only).

### Sathwik, Mon 7 Dec 2026 19:55 IST (self-check of Monday to Thursday; stale cells fixed)
Checked every row due Mon 7 to Thu 10 Dec against `integration` e5105c8 (CI green; `pytest` 2952 passed, 5 xfailed, 0 failed):
- W2-SW-01, 02, 03 (with the re-check rest, #129), 04, 05, 06: DONE and merged; nothing open.
- W2-SW-07 (due Fri 11 Dec), still PARTIAL, honestly:
  - (1) "scenario B BLOCKED": T-FRA-21 is still a strict xfail after #126. With `--runxfail` it still fails: "scenario B must refuse APPROVE (E-DEC-002)", "assert []".
  - (2) "the re-check loop terminates": now proven through the real graph (#117, #130, T-CFA-22).
  - Left: Fraud reading `TOTAL_INFLOW_ADJ` back. Stopped at 19:39: on Nikhil's planted case the adjusted bank side is within tolerance (200 bp), so the mismatch would be withdrawn and his `test_graph_real_fraud.py` assertion `replaced == []` would no longer hold. Asked Nikhil before writing code; empty local branch `feat/sathwik-fraud-reads-inflow-adj`.
- The 5 xfails: T-FRA-21 and 4 API tests (T-API-121 A/B/C, T-API-122; Rishith's, they need Structuring and the CAM Writer). No unexpected pass, no failure.
- Local branches: every `sathwik` branch is merged or pushed; nothing unpushed. `feat/sathwik-fraud-agent` still exists on GitHub (stray; Nikhil deletes it, no PR from it).

Mistakes found, all mine and stale only, fixed in this PR:
- Board W2-SW-10 still said IN_REVIEW after #116 merged. It is PARTIAL, not DONE: R-SW-09 says DONE needs `POL-CON-001` PASS or FAIL on A through the real graph (W3-SW-03, R-SW-10).
- Board W2-SW-07 still said the loop was proven with a fake store only.
- Requests R-SW-04, R-SW-05 and R-SW-08 still said #107 and #99 "(open)"; both are merged.
- R-NK-03, my two lines:
  - `finance/WEEK1_REPORT.md` item 4 still described both agents as stubs; it now says both are real since Week 2.
  - `finance/STATUS.md` "Post-freeze sync" row said "planned after Sun 6 Dec 12:00; done Fri 4 Dec"; it now just says Fri 4 Dec.
  - The other owners' lines in R-NK-03 are theirs, so the request stays OPEN.

Still open on my side: Nikhil's comment nit on `window_dressing.py` line 119 (goes in the Fraud PR, as he asked: "your next PR"); CFADS waits for CCR-006 (#111, Saket); R-SW-11 (b) waits for Nikhil; R-SW-02 (Hansika) and R-SW-10 (Saket) are theirs to answer.

### Sathwik, Mon 7 Dec 2026 20:07 IST (Week 2 summary for the Friday deck, W2-RS-06; G2a check of my rows)
Written early because all my Week 2 rows are in. I refresh this block on Fri 11 Dec before 16:00 if anything changes.

G2a check of my rows on `integration` 8064a74 (gate Fri 11 Dec 22:00), all green:
- Gate tests: the four T-A69-01, T-FRA-20 (scenario B), B-single, the real re-check loop on A and B (#117, #130) and T-CFA-18..22: "35 passed, 1 xfailed" (T-FRA-21).
- My suites (`tests/finance`, `recon`, `cash_flow`, `fraud`): "626 passed, 1 xfailed". `kernel/finance`, `kernel/recon` and both agents at 100 % line and branch (2914 statements, 812 branches).
- No-float guards "3 passed"; `lint-imports` "Contracts: 5 kept, 0 broken."; dry run "mismatches: 0".

For the deck (WORKING = merged and tested on `integration`; STUB = a placeholder stands in; PLANNED = not built):
- WORKING: real Cash-Flow agent, all metrics from `kernel/finance` with no LLM:
  - scenario A: inflow 119,997,070 paise, `DSCR` 3.3333 citing 4 of 4 inputs;
  - scenario B: PARTIAL, `DSCR` INCONCLUSIVE `NO_FINANCIALS`;
  - one RANGE `ABB`, `BOUNCE_COUNT`, `CASH_DEPOSIT_SHARE`, `MONTHS_COVERED` and one FY `DSCR` per run (A9).
- WORKING: `MONTH_END_SPIKE_RATIO` and `INFLOW_CONCENTRATION` (#116). `POL-CON-001` is PASS (0.4167) or FAIL (0.5834) on A's statement with payer names set. On A as generated it is UNKNOWN, because A names no payer (R-SW-09, W3-SW-03).
- WORKING: real Fraud agent, no LLM:
  - reconciliation of GST against bank, with `BANK_TO_GST_RATIO`;
  - round-tripping, and bounded cycle search: scenario B gives `CIRCULAR_TRADING` CRITICAL with transaction evidence on every edge; B-single gives `MULTIHOP_NOT_ASSESSABLE`;
  - window dressing, related party and reversal pattern (#127): none fires on A, B, B-single or C.
- WORKING: the re-check loop through the real graph. Fraud asks once, Cash-Flow writes `TOTAL_INFLOW_ADJ` (A planted case 100,004,106 paise, equal to the hand value), the loop ends within 2 re-routes.
- WORKING: generator batch W2-SW-12 (#99): bureau kind and history, application evidence, Udyam format, GSTIN state 36 (checksum invalid on purpose), and the current-maturities evidence.
- NOT YET (G2b, Tue 15 Dec): "scenario B ends BLOCKED" (T-FRA-21, strict xfail). It needs the Challenger objection and Credit-Risk registered with its scorecard; neither is mine.
- PLANNED: Fraud reading `TOTAL_INFLOW_ADJ` back (recon 8.6; waiting for Nikhil's decision on his test's `RECORD_REPLACED` assertion). Also `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` (CCR-006, waiting for Saket), payer names in the generator (W3-SW-03, after Wed 16 Dec), and tuning on the development seeds (W2-SW-11, Week 3).

Risks:
- T-FRA-21 at G2b depends on Saket's Challenger and Rishith's registration.
- Scenario B as generated has no GST return, so it never triggers the re-check loop by itself (#130 adds one in the test). A quarterly GST return for B would be a generator change (W3-SW-03 family).
- Every rule is measured on synthetic data only (development seeds; hold-out seeds 1000 to 1019 never generated).

In progress: none. Blocked: the Fraud read-back (Nikhil), CFADS (CCR-006, Saket).
Next: the Fraud read-back once Nikhil answers, with his `window_dressing.py` line 119 nit.

### Sathwik, Mon 7 Dec 2026 20:47 IST (plan: W2-SW-14, `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL`, CCR-006)
Row W2-SW-14 (Nikhil, 7 Dec night: P0, 0.25 day, due Wed 9 Dec 12:00, Structuring needs the numbers). It is not W2-SW-13, which is now scenario B's quarterly GST return (#140). Branch `feat/sathwik-cfads-metrics` cut from #145's head (49a65ce, contracts 1.1.0), because `Metric` refuses an unregistered code. The PR opens only after #145 merges, with one `git pull --no-rebase` of `integration` first.

Built exactly as the final CCR-006 text (f553371), three parts:
1. Kernel, `kernel/finance/dscr.py` `cfads_and_debt_service`, tests first. It uses the one FY statement `DSCR` picks (the same `_choose`), so CFADS / DEBT_SERVICE equals `DSCR`:
   - `CFADS_ANNUAL` = PAT + depreciation + finance cost (signed);
   - `DEBT_SERVICE_ANNUAL` = finance cost + current maturities, where 0 is a true value;
   - no statements: both INCONCLUSIVE `NO_FINANCIALS` on `DSCR`'s fallback FY; two statements for the FY: both `MISSING_INPUT`; part year: PARTIAL; above the paise cap: INCONCLUSIVE `OVERFLOW`;
   - missing current maturities: only `DEBT_SERVICE_ANNUAL` `MISSING_INPUT`;
   - evidence per code: CFADS cites the PAT, depreciation and finance-cost F ids; DEBT_SERVICE cites finance cost and current maturities.
   - Tests T-CFD-01..06 and P-CFD-01 (CFADS / DS = `DSCR` whenever both are numbers).
2. Agent: one FY row each (A9), written next to `DSCR`. Golden values on A and C (200,000,000 and 60,000,000; 200,000,000 / 60,000,000 = 3.3333 = `DSCR`) and on B and B-single (both INCONCLUSIVE `NO_FINANCIALS`). Metric counts: A and C 84 to 86, B and B-single 30 to 32. Tests T-CFA-23..25.
3. Docs: finance design (2.4 and the metric table), cash-flow design, finance STATUS.md, the R-SK-02 handover (section 4), board row W2-SW-14, status block.

A correction of my own, to be confirmed by Nikhil. On #111 I wrote that `dscr.py` makes the value INCONCLUSIVE when a used field has no F evidence id. That is wrong: `DSCR` cites the ids that exist, lists the missing fields, and is INCONCLUSIVE (`MISSING_INPUT`) only when none of its fields has an id. I build the same rule per code: a missing finance-cost id shows on both codes, a missing PAT or depreciation id only on CFADS, and a code is INCONCLUSIVE only when none of its own fields has an id. A stricter rule could make CFADS INCONCLUSIVE while `DSCR` is OK on the same statement, which breaks CFADS / DS = `DSCR`. Generated A and C have every id (#99), so no generated value depends on this.

Then, in this order (Nikhil's order): the Fraud read-back, then W2-SW-13 (B's quarterly GST return, P0, due Mon 14 Dec). Over capacity: I tell Nikhil on the board on Wed morning if one will not make its date.

### Sathwik, Mon 7 Dec 2026 20:59 IST (W2-SW-14 built; the PR waits for #145)
Row W2-SW-14 (`CFADS_ANNUAL`, `DEBT_SERVICE_ANNUAL`, CCR-006): code, tests and docs done on `feat/sathwik-cfads-metrics` (from #145's head 49a65ce). The PR opens only when #145 merges, after one `git pull --no-rebase` of `integration`.
- Kernel: `dscr.cfads_and_debt_service`, same statement and FY as `DSCR`. T-CFD-01..06 and P-CFD-01 (200 examples: `DSCR` equals CFADS / DS rounded half-even to 4 dp, computed exactly by hand; DS = 0 exactly when `DSCR` is `ZERO_DENOMINATOR`).
- Agent: one FY row each, next to `DSCR`. T-CFA-23 A and C: 200,000,000 and 60,000,000 paise, evidence per code, 200,000,000 / 60,000,000 = 3.3333 = `DSCR`. T-CFA-24 B and B-single: both INCONCLUSIVE `NO_FINANCIALS` on `DSCR`'s FY. T-CFA-25: one row each on all four scenarios, a replay writes nothing. Counts: A and C 84 to 86, B and B-single 30 to 32.
- The agent's status still reads `DSCR` only. The two new codes do not change it: B is already `inconclusive` through `DSCR`.
- Evidence rule as in my 20:47 correction: cite the ids that exist; INCONCLUSIVE only when none of that code's ids exists. Like `DSCR`, the agent does not report the missing fields anywhere yet.
- Evidence (in Docker, on this branch): `make check` parts all pass (ruff, format, mypy, 5 of 5 import contracts); `pytest` 2969 passed, 5 xfailed (the same five as at 19:55); `dscr.py` 135 statements, 36 branches and `cash_flow/agent.py` 213 statements, 26 branches, both 100 % line and branch; dry run on A, B, B-single and C seed 1: 0 mismatches.
- Docs: finance_design.md 2.4a, the metric table and edge rows 37 to 37d; cashflow_design.md; finance STATUS.md; R-SK-02 handover sections 1 and 4 (run counts 89 and 35 = the 87 and 33 measured at W2-SW-10 plus 2; not measured again); board row W2-SW-14.
Next: the Fraud read-back (branch recut from fresh `integration`), then W2-SW-13.

### Sathwik, Mon 7 Dec 2026 21:13 IST (plan: Fraud reads `TOTAL_INFLOW_ADJ` back, W2-SW-07 rest, recon 8.6)
W2-SW-14 is in review (#147, CI green; it waits for #145). Next in Nikhil's order: the Fraud read-back. Branch `feat/sathwik-fraud-reads-inflow-adj`, recut from `integration` c7f6278. Nikhil's conditions (his status file, Mon 7 Dec late evening): withdraw only with an OK metric that answers this run's re-check, never when the bank side is below GST; his `replaced == []` in `test_graph_real_fraud.py` and my T-CFA-22 become "exactly one `RECORD_REPLACED`, the SUPERSEDED `GST_BANK_MISMATCH`".

Rules, as I will build them:
1. Fraud reads the run's metrics. It uses one `TOTAL_INFLOW_ADJ` only if all of these hold: Cash-Flow wrote it in this run, RANGE, with a value; the credits it left out (business credits not in its `input_ev_ids`) give exactly its value (business total minus those credits); and those credits are exactly this run's flagged business credits ("answers this run's re-check"). Otherwise Fraud behaves as today (`adjusted=false`).
2. Only an OUTSIDE window with `BANK_ABOVE_GST` is adjusted: adjusted bank = the window's bank side minus the left-out credits inside the window. The ratio metric stays raw (decision (2)).
3. Withdraw only when the metric is OK, the adjusted comparison is WITHIN, and the adjusted bank side is not below GST. The finding is then not raised, so the store writes its SUPERSEDED version under the same id (one `RECORD_REPLACED`).
4. Otherwise the finding stands with the raw severity and `adjusted=true`, `flagged_credits_paise`, `adjusted_bank_paise`, `adjusted_diff_bp` (extra params, no contract change). A PARTIAL metric never withdraws.
5. The re-check's "already applied" set is the credits a used metric left out plus the credits of Fraud's own OPEN flagging findings: a strictly larger flagged set still asks again.

Tests first (new `tests/fraud/test_fraud_readback.py`, T-FRA-45..50): persist with adjusted numbers by hand; withdraw at WITHIN; below GST never withdraws; a metric that answers another set, a PARTIAL or INCONCLUSIVE one, or one whose value does not match, changes nothing; through the real graph on Nikhil's planted case: exactly one `RECORD_REPLACED`, the SUPERSEDED `GST_BANK_MISMATCH` (adjusted bank 100,004,106 against GST 98,000,000: 200 bp, within). Also Nikhil's nit: the comment on `window_dressing.py` line 119.

### Sathwik, Mon 7 Dec 2026 21:24 IST (Fraud read-back built, W2-SW-07 rest)
Built on `feat/sathwik-fraud-reads-inflow-adj` (from `integration` c7f6278) as planned at 21:13, tests first.
- Rule 1 (the metric answers this run's re-check), with one detail added: one usable metric or none. Two candidates are ignored, and so is one that cites a row that is not a business credit.
- Measured on Nikhil's planted A case: the metric is OK at 100,004,106; the mismatch goes from 1833 bp (HIGH) to 200 bp after, so it is withdrawn; exactly one `RECORD_REPLACED` (its SUPERSEDED version). `ROUND_TRIPPING` HIGH stays OPEN, and `BANK_TO_GST_RATIO` stays raw.
- B with Nikhil's added quarterly return (#130): the metric is PARTIAL (24,002,022), so the mismatch stands, CRITICAL, with `adjusted_bank_paise` 24,002,022 and `adjusted_diff_bp` 2459. Also exactly one `RECORD_REPLACED`, from the changed params. Nikhil's B test passes unchanged.
- Tests: T-FRA-45..50 plus 49b and 49c (`tests/fraud/test_fraud_readback.py`). `test_graph_real_fraud.py`: `replaced == []` became exactly one replace, the SUPERSEDED `GST_BANK_MISMATCH` (Nikhil allowed it). T-CFA-22 changed the same way. The FakeStore reader in `test_fraud_findings.py` gained `metrics()`.
- Nikhil's nit is fixed: the comment on `window_dressing.py` line 119 now says the INSUFFICIENT_PERIOD branch is the gap, and ZERO_DENOMINATOR is the no-credit case.
- Evidence (Docker): `make check` parts pass (ruff, format, mypy, 5 of 5 contracts); `pytest` 2969 passed, 5 xfailed; Fraud agent 310 statements, 68 branches and all of `kernel/recon`, 100 % line and branch; dry run 0 mismatches.
- For Saket (policy): on the planted A case `GST_BANK_MISMATCH_MEDIUM_PLUS` turns false after the re-check, while `ROUND_TRIPPING` HIGH stays.
- Docs: recon_design.md 8.6 notes ("Read-back"), cashflow_design.md, finance STATUS.md, the R-SK-02 handover, board W2-SW-07.
Next: W2-SW-13 (B's quarterly GST return, due Mon 14 Dec).
### Sathwik, Mon 7 Dec 2026 21:26 IST (plan: W2-SW-13, scenario B's quarterly GST return)
Row W2-SW-13 (P0, 0.5 day, due Mon 14 Dec; needed for G2b on Tue 15 Dec). It is a written exception to "do not edit the generator", on the same terms as W2-SW-12, and it lapses when the PR merges. Branch `feat/sathwik-b-quarterly-gst`, cut from `integration` c7f6278, so it is measured without the Fraud read-back PR.
- What: one FILED quarterly GSTR-3B for FY2025-26-Q1 (Apr to Jun 2025, the statement quarter), with its own document and F evidence rows, built like A's return (`build_gst_return`, no RNG draw). It goes on scenario B only: B-single is not named in the row, and its expected outcome (`MULTIHOP_NOT_ASSESSABLE` only) would change; that is a question for Nikhil in the PR.
- The amount: A's credits on B are 29,002,022 paise, 4 rows, the cycle's 5,000,000 included. Taxable 20,000,000 + CGST 1,800,000 + SGST 1,800,000 = invoice value 23,600,000.
  - Raw: 5,402,022 / 29,002,022 = 1863 bp, OUTSIDE (MEDIUM up to 2000, one level higher because the cycle's credit is in the window: HIGH). The loop fires.
  - Without the cycle credit: 402,022 / 24,002,022 = 167 bp, within. The cycle alone explains the gap.
- `GENERATOR_VERSION` 0.2.0 to 0.3.0. Nikhil's #139 also takes 0.3.0, so whichever merges second moves to the next number. Labels are not edited.
- A helper `quarter_period` in `synthetic/generator/periods.py`.
- Tests first:
  - B as generated has the one return, its evidence resolves, and nothing of B's statements moved (the committed label's cycle ids still match; dry run);
  - B-single, A and C unchanged;
  - the loop through the real graph: 1 or 2 re-checks, ends at `AWAITING_APPROVAL`.
- Then every B golden re-checked and listed value by value.

### Sathwik, Mon 7 Dec 2026 21:41 IST (W2-SW-13 built: scenario B's quarterly GST return)
Built on `feat/sathwik-b-quarterly-gst` as planned at 21:26, tests first.
- Generator 0.3.0. B gets one FILED quarterly GSTR-3B for FY2025-26-Q1: taxable 20,000,000, CGST 1,800,000, SGST 1,800,000. It comes with its own document `...-DOC-GST` and 4 F evidence rows, and is added after the three statements with no RNG draw. A new helper `quarter_period` sits in `synthetic/generator/periods.py`.
- **Nothing moved.** I generated all four scenarios with the old generator (`integration`, a temporary worktree, removed after) and the new one, and diffed them field by field:
  - B gains 1 document, 4 evidence rows and 1 return, appended after the old rows, which are unchanged; its statements are identical;
  - A, C and B-single are identical;
  - both labels are identical except `generator_version` (labels not edited; Nikhil moves that line in review).
  - Dry run on A, B, B-single and C: 0 mismatches.
- On B as generated, through the real graph (T-FRA-51):
  - the ratio is OK 1.2289 (was INCONCLUSIVE `INSUFFICIENT_PERIOD`);
  - `GST_BANK_MISMATCH` HIGH: 29,002,022 against 23,600,000, 1863 bp, `BANK_ABOVE_GST` (was `MISSING_FILING`);
  - one `REQUEST_RECHECK` naming only the cycle's credit into A; `TOTAL_INFLOW_ADJ` 24,002,022 (PARTIAL, three months);
  - the run ends at `AWAITING_APPROVAL`; `CIRCULAR_TRADING` stays CRITICAL.
- B goldens re-checked:
  - tests/synthetic pass (4 new tests);
  - the T-CFA B values do not move (Cash-Flow reads no GST);
  - recon goldens pass;
  - Nikhil's `test_graph_real_recheck_b.py` passes unchanged (it replaces B's returns with its own);
  - T-FRA-21 is still a strict xfail;
  - the policy, API and orchestrator scenario tests pass.
- Two of my goldens moved, both with the exact new values:
  - T-FRA-07 B ratio: INCONCLUSIVE `INSUFFICIENT_PERIOD` to OK 1.2289;
  - T-FRA-20 B findings: `MISSING_FILING` to `GST_BANK_MISMATCH` HIGH 1863 bp.
- Evidence (Docker): ruff, format, mypy, 5 of 5 contracts; `pytest` 2960 passed, 5 xfailed; Fraud agent and `kernel/recon` 100 % line and branch.
- Questions for Nikhil in the PR:
  - should B-single get the same return? Today it has none, and its outcome is unchanged;
  - #139 also takes 0.3.0, so whichever merges second moves to 0.4.0.
- With the Fraud read-back merged as well, B's mismatch stands, because the metric is PARTIAL. It then carries `adjusted=true`, adjusted bank 24,002,022 and 167 bp.

### Sathwik, Tue 8 Dec 2026 11:52 IST (#149: `integration` merged in after #139 and #148, generator 0.4.0)
Nikhil's order (Mon 7 Dec night): #139, then #148, then #149. #139 merged at 4ba74a6, #148 at 92a3c8c. This merges `integration` b5124a6 into #149: one merge commit, no rebase. That head also carries #152, #146 and #141.
- Conflicts, exactly the three Nikhil named; same resolution as the rehearsal last night (full `make check` on it: 2990 passed, 5 xfailed):
  - this status file: both sides kept, in time order (21:13, 21:24, 21:26, 21:41);
  - R-SK-02 handover: #148's `TOTAL_INFLOW_ADJ` line and #149's `BANK_TO_GST_RATIO` line;
  - `synthetic/generator/version.py`: 0.4.0 for W2-SW-13, with 0.3.0 (#139, R-RS-03) and 0.2.0 kept as history.
- The four label JSONs: only `generator_version` moves, 0.3.0 to 0.4.0, as Nikhil asked.
- W2-SW-13's own mentions of its version now say 0.4.0: `circular.py`, the synthetic README, the generator test, the T-FRA-07 and T-FRA-20 comments, recon_design.md, the handover, board W2-SW-13. #139's R-RS-03 mentions of 0.3.0 are unchanged.

### Sathwik, Tue 8 Dec 2026 12:14 IST (correction to the 20:07 Week 2 summary; integration merged into #144)
The 20:07 block above is a snapshot from Monday evening. Three of its lines are out of date (Nikhil named them on #144). Use these for the Friday deck:
- PLANNED → WORKING: Fraud reads `TOTAL_INFLOW_ADJ` back (recon 8.6, W2-SW-07 rest). Merged in #148 (`integration` 92a3c8c). On the planted A case the mismatch goes from 1833 bp to 200 bp after the re-check and is withdrawn (one `RECORD_REPLACED`, its SUPERSEDED version).
- CFADS: `CFADS_ANNUAL` and `DEBT_SERVICE_ANNUAL` are built (W2-SW-14, #147, CI green). CCR-006 is no longer waiting for Saket: #147 waits only for #145 (Nikhil's contracts) and the ACCEPTED line on #111.
- Scenario B's quarterly GST return is W2-SW-13 (#149, generator 0.4.0, CI green, waiting for approvals), not W3-SW-03. With it, B as generated runs the re-check loop by itself: one ask naming the cycle credit, `TOTAL_INFLOW_ADJ` 24,002,022 PARTIAL, `GST_BANK_MISMATCH` HIGH (1863 bp) stands.
- Unchanged: payer names in the generator (W3-SW-03, after Wed 16 Dec); T-FRA-21 at G2b (Tue 15 Dec) depends on Saket's Challenger and Rishith's Credit-Risk registration.

Board: the W2-SW-07 cell said the read-back PR was open; it now says merged in #148.
Re-measured on `integration` b5124a6 (Docker): my suites (`tests/finance`, `recon`, `cash_flow`, `fraud`) "640 passed, 1 xfailed" (T-FRA-21).
In progress: none. Blocked: #147 (on #145 and CCR-006 ACCEPTED), #149 (approvals).
Next: refresh this summary on Fri 11 Dec before 16:00.

### Sathwik, Tue 8 Dec 2026 20:18 IST (Nikhil's order of Tue 8 Dec: #144, R-SW-11(b), board hygiene)
- #144: `integration` 5cb679b merged in (merge commit c79dd07, no rebase; this status file keeps both sides). `make check` green.
- R-SW-11(b), agreed by Nikhil, is on `feat/sathwik-rt-skips-reversals` (ca3c317). A reversal-linked credit raises `REVERSAL_PATTERN` only. A genuine round trip still raises `ROUND_TRIPPING`. No severity change. T-FRA-21 untouched. Scenarios A, B, B-single, C: findings and metrics identical.
- **B-single does NOT get the quarterly return** (Nikhil, Tue 8 Dec). W2-SW-13 added it to B only. It is not to be added to B-single.
- Board: W2-SW-13 is DONE (#149). W2-SW-07 stays PARTIAL (#104, #148). Its only open acceptance is (1), and that is outside Fraud.
- W2-SW-10 stays PARTIAL until `POL-CON-001` is PASS or FAIL on A through the real graph. Two things are needed. I edit neither.
  - From Nikhil (generator, R-SW-09): payer names (`counterparty_raw`) on A's business credits, with the top buyer below 50 %. This is W3-SW-03. Nikhil's written OK is needed again before any generator edit (not before Wed 16 Dec).
  - From Saket (`case_facts.py`, R-SW-10, due Fri 11 Dec): read `INFLOW_CONCENTRATION` by code **and** period kind RANGE. Pass its Decimal to `POL-CON-001` unchanged.
- On hold: #147 (`CFADS_ANNUAL`, `DEBT_SERVICE_ANNUAL`). It is untouched until #111, then #145, are on `integration`, and not before Wed 9 Dec 12:00 IST.
- Not started: W3-SW-01 parsers. They start Wed 16 Dec, on Hansika's #134.

### Sathwik, Wed 9 Dec 2026 23:06 IST (final Week 2)
Checked on `integration` f1fc616. Every PR number and merge time below comes from `gh pr list --state merged`, with times in IST.

Done:
- W2-SW-01: #86 (Sun 6 Dec 22:55, with the stack in #94).
- W2-SW-02: #88 (Sun 6 Dec 22:55) and the property tests #108 (Mon 7 Dec 13:36).
- W2-SW-03: #87 (Sun 6 Dec 22:55), plus `TOTAL_INFLOW_ADJ` on re-check in #129 (Mon 7 Dec 16:54).
- W2-SW-04: #98 (Mon 7 Dec 11:28).
- W2-SW-05: #100, round-trip (Mon 7 Dec 11:42). R-SW-11(b) followed in #162 (Tue 8 Dec 20:46).
- W2-SW-06: #103, cycles (Mon 7 Dec 11:58).
- W2-SW-08: #127, pulled forward by Nikhil (Mon 7 Dec 16:40). The board row is DONE and nothing of it is left. The cut table's "W2-SW-08, 10, 11 moved to Week 3 and 4" predates that pull-forward.
- W2-SW-12: #99, generator batch (Mon 7 Dec 17:39).
- W2-SW-13: #149 (Tue 8 Dec 12:47).
- W2-SW-14: #147, CFADS (CCR-006) (Wed 9 Dec 13:30).
- Status and board PRs: #144 (Tue 8 Dec 20:35) and #163 (Wed 9 Dec 10:12).

Evidence (Docker, on f1fc616):
- `docker compose -f docker/docker-compose.yml run --rm dev make check`, run alone, exit 0:
  - "All checks passed!", "616 files already formatted";
  - "Success: no issues found in 215 source files";
  - "Contracts: 5 kept, 0 broken.";
  - "3576 passed, 5 xfailed in 484.00s".
- Fraud through the real graph:
  - `pytest -v tests/fraud/test_fraud_findings.py -k "t_fra_20 or t_fra_21 or t_fra_22 or t_fra_23"`: "4 passed, 13 deselected, 1 xfailed". T-FRA-20 (B) PASSED, T-FRA-21 (B) XFAIL (strict), T-FRA-22 (B-single) PASSED, T-FRA-23 A and C PASSED.
  - `pytest tests/fraud/test_fraud_b_gst.py tests/orchestrator/test_graph_real_fraud.py`: "2 passed".
- Cycles and round-trip, `pytest tests/recon/test_cycles.py tests/recon/test_round_trip.py`: "60 passed".
- `POL-CON-001` PASS and FAIL through the real engine, `pytest tests/cash_flow/test_cash_flow_agent.py::test_t_cfa_17_inflow_concentration_feeds_pol_con_001`: "1 passed".
- CFADS and DSCR, `pytest tests/finance/test_cfads.py tests/cash_flow/test_cash_flow_cfads.py tests/finance/test_dscr_metrics.py`: "31 passed".
- Coverage, `pytest tests/finance tests/cash_flow tests/recon tests/fraud --cov=saakshya.kernel.finance --cov=saakshya.kernel.recon --cov-branch`:
  - "TOTAL 2476 0 744 0 100%" (statements, missed, branches, partial);
  - "662 passed, 1 xfailed"; "23 files skipped due to complete coverage".

Partial:
- W2-SW-07, #104 (Mon 7 Dec 12:32) and #148 (Tue 8 Dec 11:26). Acceptance (1), "Scenario B is BLOCKED" (T-FRA-21, strict xfail), is still open. It needs the Challenger objection on B and Credit-Risk registered with its scorecard (D-8); both are outside Fraud. T-FRA-21 is not edited and flips by itself on Tue 15 Dec (G2b).
- W2-SW-10, #116 (Mon 7 Dec 15:18). `POL-CON-001` stays UNKNOWN on A as generated until two things land:
  - payer names on A (R-SW-09, which is W3-SW-03);
  - `case_facts.py` reading `INFLOW_CONCENTRATION` (R-SW-10, Saket). Line 9 of `case_facts.py` still says the fact has "no contract source yet".
  - Until then, T-CFA-17 proves PASS and FAIL on A's statement with payer names set.

Moved by decision (not started):
- W2-SW-09: the conditional bundle (8.7).
- W2-SW-11: Week 3 (section 8).
- W3-SW-03: payer names (R-SW-09); Week 3, not before Wed 16 Dec, and only with Nikhil's written OK.
- R-SW-10: Saket's `case_facts.py` read.
- R-SW-09: answered by moving it to W3-SW-03.
- W2-SW-08: nothing is left of it, so it is not in this list.

Blocked: none on my side.
Requests still open, as on the board:
- R-SW-02 (Hansika, OPEN). The real Intake agent is merged (#131, commit 4e05d3d). `ctx.ingest` is not wired to the real `IngestionService`: `orchestrator/graph.py` builds `AgentContext` without `ingest` (R-HK-01, accepted, part of W2-NK-06). The fallback, fixtures for the Fraud integrity summary (T-FRA-28), stands.
- R-SW-10 (Saket, OPEN).

Risks:
- T-FRA-21 at G2b depends on others' work.
- T-FRA-21's xfail reason still says "Challenger is a stub; run_once has no policy bundle", while #164 registers the real Challenger when a policy bundle is wired. The test is not mine to edit; Nikhil may want to look at its reason text.
- Every rule is measured on synthetic data only (development seeds; hold-out seeds 1000 to 1019 never generated).

Not verified:
- CI on this PR's own head (it runs on push).
- The full `make check` was run once, on f1fc616, not on this branch. This branch differs from f1fc616 only in this status file and one BOARD state cell (W2-SW-14: IN_REVIEW to DONE, #147).

Next: Fri 11 Dec before 16:00, refresh this summary for the deck if the tip changes; W3-SW-01 from Wed 16 Dec, on #134.

Final verdict (Week 2):
- W2-SW-01 DONE (#86)
- W2-SW-02 DONE (#88, #108)
- W2-SW-03 DONE (#87, #129)
- W2-SW-04 DONE (#98)
- W2-SW-05 DONE (#100; R-SW-11(b) #162)
- W2-SW-06 DONE (#103)
- W2-SW-07 PARTIAL (#104, #148; acceptance (1) outside Fraud)
- W2-SW-08 DONE (#127)
- W2-SW-09 MOVED (conditional bundle 8.7)
- W2-SW-10 PARTIAL (#116; R-SW-09 and R-SW-10)
- W2-SW-11 MOVED (Week 3)
- W2-SW-12 DONE (#99)
- W2-SW-13 DONE (#149)
- W2-SW-14 DONE (#147)

### Sathwik, Tue 15 Dec 2026 11:44 IST (Week 3 acknowledgement and work list)
Sathwik: Cash-Flow and Fraud owner. This week I build the Structuring planner (pure function), then the GST-3B and financial-statement parsers. Fresh clone of `integration` ace5a2f (history cleaned 14 Dec); `make doctor`: "ALL PINNED PACKAGES MATCH".

Done: row 1, T-FRA-21. #203 is open, due 12:00 and opened 11:44. `_graph_run` passes the real policy bundle, the strict xfail is removed, and the assertion is byte-identical. Old setup: "1 failed" (`assert []`); new: "1 passed". `make check`: "3587 passed, 4 xfailed" (5 before; T-FRA-21 left).

Rows, in order:

| Row | Due | Estimate (days) |
|---|---|---|
| 1. T-FRA-21 | Tue 15 12:00 | 0.25, done (#203) |
| 2. Structuring planner | PR by Thu 17 18:00 | 1.6 |
| 3. GST-3B and financial-statement parsers | Thu 17 to Mon 21 | 2.25 |
| 4. R-SW-10 and W3-SW-03 with Saket | Tue 22 18:00 | 0.75 |
| 5. Accuracy report (W2-SW-11), then the chaos suite (W3-SW-02) | Week 4 | 0.75 + 1.5 |

Rows 1 to 4: about 4.85 days against about 5.5 available (Tue 15 afternoon to Tue 22). Row 5 is Week 4. No cut needed. GST-1 and ITR stay unbuilt.

Work list, row 2 (planner). Branch `feat/sathwik-structuring-planner`. Files: `agents/structuring/planner.py` and `tests/structuring/test_planner*.py`. Starts Wed 16, after re-reading `planner_interface.md` (#194 merged). Riskiest first:
- (a) 0.15. Types `PlanInputs`, `PlannedScenario`, `Plan`, and the golden test of note 4.3 through `KernelFormulaPort`: 346,167,208; 346,000,000; 11,994,204; 13,866,132. Risk: copying the design's approximate figures; I take the exact ones from the kernel.
- (b) 0.25. One tenure: grade to rate, EMI capacity, principal capacity, min(requested, policy cap, capacity) with the tie order POLICY_CAP, DSCR_CAPACITY, REQUESTED on exact paise, round down. Risk: the tie test after rounding instead of before.
- (c) 0.2. Effective minimum amount `max(min_ticket, rounding_unit)` and tenure extension upward (D-ST-1, P13). Risk: a request below the smallest allowed tenure.
- (d) 0.1. RECOMMENDED: the largest feasible amount, ties to the shortest tenure (D-ST-2).
- (e) 0.25. Scenarios: REQUESTED, RECOMMENDED, CONSERVATIVE (D-ST-4, D-ST-5; P9, P11, P12). TENURE_LIMIT only when the requested tenure is above the longest allowed one and DSCR_CAPACITY would bind. Risk: CONSERVATIVE below the effective minimum (omitted).
- (f) 0.15. No-structure cases and the five reason codes (D-ST-3, P8, P10). A port stub returning INCONCLUSIVE gives FORMULA_INCONCLUSIVE.
- (g) 0.4. Hypothesis property tests P1 to P13, none dropped, plus tie-order, pricing A to E and failure-table tests.
- (h) 0.1. Self-review, `make check`, PR listing each D-ST with its test.
- Depends on: the formula port (merged, #185) and the contract types (`contracts/proposal.py`).
- Open note items (3, 8, 10, 12): I take the note's plain reading and write it down in the PR.

Work list, row 3 (parsers). Follows Hansika's `PARSER_GUIDE.md` (#134), in her order. GST-3B first, then financial statements, each as:
- renderer with ground truth (CLEAN, TAMPERED, DELETED) 0.25;
- `parse.py` on the clean variant, anchored on header labels 0.25;
- tamper, delete and refusal tests 0.2;
- never-raises and logs-nothing tests 0.1;
- report model and conversion to the contract model 0.2;
- for the second parser only, the child-process and service tests 0.15.

Depends on: R-HK-08 (CODEOWNERS for `parsers/gst/`, `parsers/financials/`, `synthetic/renderers/`, `tests/ingestion/parsers/`) and Hansika's three wires (task, report import, service branch). Rule: never repair a number; a break is a finding.

Work list, row 4. Payer names on A, B and C business credits, the top buyer below 50 % (0.5). Then, with Saket, `POL-CON-001` PASS on A through the real graph (0.25). Every golden value re-checked and listed. Needs Nikhil's written OK first; it moves B's concentration and the demo numbers, so it lands before the freeze.

Blocked: none today.
Needs from Nikhil:
- (1) R-HK-08: CODEOWNERS for the parser folders before Thu 17;
- (2) the written OK for W3-SW-03 (generator) before I start row 4;
- (3) confirm `tests/structuring/` as the planner tests' place (`agents/structuring/` is yours in CODEOWNERS; D-W3-1 gives me the planner).

Risks:
- (1) The planner deadline is Thu 17 18:00; if (g) runs late, I open the PR with P1 to P13 done and the extra example tests listed as left.
- (2) The parsers depend on R-HK-08 and Hansika's wires.
- (3) W3-SW-03 moves golden values and demo numbers, so it must land before the freeze.

Next: row 2 from Wed 16 morning, after re-reading the planner note; today, the T-FRA-21 review answers on #203.
Not verified: CI on #203 (running).

### Sathwik, Tue 15 Dec 2026 16:45 IST (Week 3 status block)
Done today (all merged by Nikhil on `integration`):
- Row 1, T-FRA-21: #203 (`1ca253a`).
- Row 2, Structuring planner: #215 (`e674f5e`), after the planner-note docs #213 (`f0ec6c3`) and D-ST-7.
- Row 3, GST-3B parser: #224 (`0cea961`).
  - Contents: renderer (layout G1), parser, report model and conversion to `GstReturn` with evidence ids.
  - Review fix: every line must be ASCII before anything on it is read, and the regexes use `[0-9]`. T-GST-28 to 35 cover full-width, Devanagari and Arabic-Indic digits, Cyrillic look-alikes, zero-width and direction marks, and `parse_date`.
- Row 3, financial-statements parser: #229 (`8712fb2`), with the same contents and the same ASCII rule (T-FIN-32 to 40).
  - `child/results.py` conflicted with #224, because both appended report classes. I resolved it with a plain merge of `integration` (`eedb510`): both sections kept, unchanged, each class with its own `failure_code`, `failure_detail` and validators.
  - Hansika was asked to look at the file (#229 comment).
- Checks:
  - `make check` on the merge commit: "4244 passed, 4 xfailed"; ingestion module "1299 passed".
  - CI "check" passed (7m48s).

WORKING: GSTR-3B and financial-statement parsers on our synthetic layouts G1 and F1 only. They read and never repair; a break is a finding.
STUB: none of mine.
PLANNED:
- Hansika's three wires for both parsers (her section 6 files: the `ingest_gst3b` and `ingest_financials` tasks, the report imports, the service branches).
  - Until they land, no upload reaches the two parsers.
  - The task lines are in the `report.py` docstrings.
- Row 4 (below).
- Row 5 (Week 4).

Doing next: row 4, R-SW-10 and W3-SW-03 with Saket (due Tue 22 Dec 18:00).

Blocked:
- Row 4 is not started. Nikhil's order is that his generator batch merges first and I start from the new `integration` after it.
- On `integration` `7e86fcf`:
  - #222 (nic_code), #223 (B's own documents) and generator 0.6.0 are merged.
  - The batch's name variants are not in yet: `bank.py` still sets `counterparty_raw` from the planned key, with no variant.
  - R-HK-05 (1-based transaction ids) is not in yet.
- Both touch the same transaction rows that W3-SW-03 changes, and R-HK-05 moves transaction ids. Starting now would break "change no existing evidence id" or conflict with them.
- I start row 4 the day they merge.
- The R-SW-10 half is `case_facts.py`, which is Saket's file: Saket makes that change, or gives written permission.

Risk:
- Row 4 moves scenario B's concentration result and the demo numbers, so it must land before the numbers freeze.
- If the rest of Nikhil's batch lands after Thu 17, row 4 has about 2.5 days left against an estimate of 0.75. That is enough, but it goes into Tier 1 review late.

Honest percent: row 1 100 %, row 2 100 %, row 3 100 % (merged; live use waits on Hansika's wires), row 4 0 %, row 5 0 % (Week 4).

### Sathwik, Tue 15 Dec 2026 21:05 IST (Week 3 status block)
Done since 16:45:
- Merged by Nikhil:
  - #254: T-ICF-01 to 10, the `INFLOW_CONCENTRATION` fact for `POL-CON-001`, tests first (R-SW-10). They are strict xfails until Saket's reading lands.
  - #259: W2-SW-11 accuracy report design note.
- Reviewed Nikhil's #265 (B's label expects `GST_BANK_MISMATCH`, minimum HIGH; generator 0.6.1) after it merged. The expectation follows from the plant's construction, not from the detector's output:
  - GST 23,600,000 against A's credits 29,002,022 paise is 1860 to 1865 bp apart over seeds 1 to 20, so MEDIUM;
  - the cycle sits on the same credits, which raises it to HIGH;
  - the evidence ids come from the plant.

IN_REVIEW (pushed, not merged):
- #263, W2-SW-11 accuracy runner, recalculation, consistency check and report, head `e235e79`; CI `check` running.
  - Run 2, after #265, is in a new folder, `runs/2026-12-15-dev-seeds-gen-0.6.1-label-b2/`; run 1 is unchanged.
  - Measured on development seeds 1 to 20, synthetic only: recall 40/60 (66.7 %), precision 40/40, evidence recall 280/300, recalculation 320/320 exact, consistency 4/4.
  - Run 1 was recall 20/40, precision 20/40.
  - The 20 misses are HIDDEN_TEXT: the scanner wire is PLANNED, on both the seeded and the live path.
- #260, W3-SW-02 chaos suite scope note with Nikhil's decisions (kill points K1 to K16), head `93b8b90` (merge of `integration`, README conflict resolved with both rows); CI `check` pass.

WORKING: the accuracy runner, the independent recalculation and the consistency check, on synthetic development seeds only (#263, in review).
STUB: none of mine.
PLANNED:
- HIDDEN_TEXT detection (scanner wire, Hansika);
- chaos suite code (Week 4; no code yet, by Nikhil's decision);
- the accuracy-report README row update, after #263 merges.

Doing next:
- After #263 merges, the README row ("runner and report PLANNED") in a docs-only commit.
- After generator 0.7.0, re-run the report into a new folder.

Blocked:
- Row 4 (R-SW-10 and W3-SW-03) waits for Nikhil and Saket:
  - Nikhil builds payer names and name variants himself in generator 0.7.0 (target Thu 17 Dec);
  - `party_key` comes from the parser normalizer (`PARTY_KEY_V1`, #256);
  - the `INFLOW_CONCENTRATION` reading (OK RANGE RATIO only) is Saket's `case_facts.py`.
  - By Nikhil's decision I do not touch the generator or `case_facts.py`, and I push nothing for row 4 yet. My tests (#254) are ready.
- `fix/sathwik-gstin-ascii-pattern` (the `gstin_masked` pattern to `[0-9]`) stays local until Hansika agrees. Hansika fixes `account_masked` herself.

Risk: row 4 must land before the numbers freeze. If 0.7.0 slips past Thu 17, the T-ICF xfails and `POL-CON-001` on A through the real graph go into review late.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 25 %: tests first, merged; the rest waits on 0.7.0 and Saket's reading;
- row 5: W2-SW-11 90 % (in review), W3-SW-02 scope 100 % (in review), chaos code 0 % (Week 4).

### Sathwik, Thu 17 Dec 2026 12:15 IST (Week 3 status block; the Wed 16 Dec 21:00 block was missed, this one covers Wed and Thu morning)
Done since Tue 21:05:
- Merged by Nikhil on Tue 15 Dec evening:
  - #263, W2-SW-11 accuracy runner and report, runs 1 and 2;
  - #260, W3-SW-02 chaos suite scope note;
  - #267, the status block.
- Measured on `integration` `65f2065`, after Hansika's scan wiring (#269):
  - HIDDEN_TEXT on the live upload path, seeds 1 to 20. Intake raised `HIDDEN_TEXT` MEDIUM on 20/20 hidden-text PDFs and on 0/20 clean PDFs.
  - Method: throwaway script, not committed; synthetic renderer variant only.
  - The seeded path that the benchmark scores still has no scan signals, so runs 1 and 2 keep their 20 misses.

IN_REVIEW (pushed, not merged):
- #281, head `77fb723`, CI `check` pass. It does two things:
  - changes the accuracy-report row in the benchmarks README from "runner and report PLANNED" to WORKING (#263);
  - adds the live-path HIDDEN_TEXT measurement to report section 3.1.

WORKING:
- the accuracy runner, recalculation and consistency check (synthetic development seeds);
- HIDDEN_TEXT on the live path (synthetic hidden-text variant only).
STUB: none of mine.
PLANNED:
- HIDDEN_TEXT on the seeded benchmark path (the benchmark would need to run the real scanner on the rendered document);
- chaos suite code (Week 4; no code yet, by Nikhil's decision).

Closed without a PR:
- My local `fix/sathwik-gstin-ascii-pattern` (`gstin_masked` to `[0-9]`) is not needed: Hansika's #268 made the same change. The branch stays local and unpushed.

Row 4 (R-SW-10 and W3-SW-03):
- `pytest tests/policy/test_inflow_concentration_fact.py` on `65f2065`: "17 passed, 1 xfailed".
- T-ICF-01 to 03 pass: Saket's reading merged (#255), and Saket removed their xfail markers.
- Only T-ICF-10 (`POL-CON-001` on scenario A through the real graph) is still xfail. It needs payer names on A, which is Nikhil's generator 0.7.0.

Doing next: when 0.7.0 merges, the same day:
- remove the T-ICF-10 marker (assertion unchanged);
- re-run the accuracy report into a new folder next to runs 1 and 2;
- report `POL-CON-001` on A.

Blocked:
- Row 4 waits on generator 0.7.0 (Nikhil, target Thu 17 Dec). On `integration` the generator is 0.6.1, and I see no 0.7.0 branch or PR. By Nikhil's decision I do not touch the generator or `case_facts.py`.

Risk: row 4 is due Tue 22 Dec 18:00 and must land before the numbers freeze. My part after 0.7.0 is about half a day.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 40 % (tests ready, reading merged; waits on 0.7.0);
- row 5: W2-SW-11 100 % (merged; README row in review), W3-SW-02 scope 100 % (merged), chaos code 0 % (Week 4).

### Sathwik, Thu 17 Dec 2026 12:35 IST (Week 3 status block for Thu, posted early in place of the 21:00 block)
Posted at 12:35, not 21:00. Anything that lands after 12:35 is in Fri's block.

Done since the 12:15 block (#282): nothing new. `integration` is still `65f2065`.

IN_REVIEW (pushed, not merged; CI `check` pass on both heads):
- #281, head `77fb723`:
  - benchmarks README: the accuracy-report row changes from PLANNED to WORKING;
  - report section 3.1: HIDDEN_TEXT on the live path, 20/20 hidden-text PDFs and 0/20 clean PDFs, seeds 1 to 20.
- #282, head `f810839`: Thu 12:15 status block (covers the missed Wed 21:00 block).

WORKING:
- the accuracy runner, recalculation and consistency check (synthetic development seeds);
- HIDDEN_TEXT on the live upload path (synthetic hidden-text variant only).
STUB: none of mine.
PLANNED:
- HIDDEN_TEXT on the seeded benchmark path;
- chaos suite code (Week 4; no code yet, by Nikhil's decision).

Doing next: when generator 0.7.0 merges, the same day:
- remove the T-ICF-10 xfail marker (assertion unchanged);
- re-run the accuracy report into a new folder;
- report `POL-CON-001` on scenario A through the real graph.

Blocked:
- Row 4 (R-SW-10 and W3-SW-03) waits on generator 0.7.0 (Nikhil, target Thu 17 Dec).
  - At 12:35 the generator is 0.6.1, and no 0.7.0 branch or PR is visible.
  - `tests/policy/test_inflow_concentration_fact.py` on `65f2065`: "17 passed, 1 xfailed" (only T-ICF-10).
  - By Nikhil's decision, I do not touch the generator or `case_facts.py`.

Risk: row 4 is due Tue 22 Dec 18:00, before the numbers freeze. My part after 0.7.0 is about half a day.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 40 % (tests ready, Saket's reading merged; waits on 0.7.0);
- row 5: W2-SW-11 100 % (merged; README row in review in #281), W3-SW-02 scope 100 % (merged), chaos code 0 % (Week 4).

### Sathwik, Sun 20 Dec 2026 20:22 IST (Week 3 status block; the Fri 18 and Sat 19 Dec blocks were missed, this one covers Fri to Sun)
Done since Thu 12:35: nothing new. `integration` is still `65f2065`; nothing has merged since Wed 16 Dec.

IN_REVIEW (pushed, not merged; CI `check` pass on every head):
- #281: the accuracy-report README row becomes WORKING, and report section 3.1 records HIDDEN_TEXT on the live path (20/20 hidden PDFs, 0/20 clean, seeds 1 to 20).
- #282 and #283: the two Thu 17 Dec status blocks. This PR merges both branches (merge commits, both blocks kept in order), so merging this PR also lands them.
- #284: `BOARD.md` status cells for W2-SW-11 (DONE, #263) and W3-SW-03 (BLOCKED on generator 0.7.0).

WORKING:
- the accuracy runner, recalculation and consistency check (synthetic development seeds);
- HIDDEN_TEXT on the live upload path (synthetic hidden-text variant only).
STUB: none of mine.
PLANNED:
- HIDDEN_TEXT on the seeded benchmark path (hardening item 32, not mine);
- chaos suite code (W3-SW-02, Week 4).

Blocked:
- Row 4 (R-SW-10 and W3-SW-03) waits on generator 0.7.0 (Nikhil, target was Thu 17 Dec).
  - At 20:22 IST on Sun 20 Dec, the generator on `integration` is 0.6.1, and I see no 0.7.0 branch or PR.
  - `tests/policy/test_inflow_concentration_fact.py` on `65f2065`: "17 passed, 1 xfailed". Only T-ICF-10 is left (`POL-CON-001` on scenario A through the real graph).
  - By Nikhil's decision, I do not touch the generator or `case_facts.py`.

Risk: row 4 is due Tue 22 Dec 18:00, and my part after 0.7.0 is about half a day:
- remove the T-ICF-10 marker (assertion unchanged);
- re-run the accuracy report into a new folder;
- report `POL-CON-001` on A.

If 0.7.0 merges by Tue 12:00, row 4 lands on time. If it lands later, row 4 misses Tue 18:00, and I will say so in Tuesday's block the moment that is clear.

Doing next (Week 4 starts Mon 21 Dec):
- W3-SW-02 chaos suite, per `chaos_suite_design.md` (K1 to K16), from Mon. K15 is tested after Nikhil's hardening item 30 fix (abandoned job: run FAILED, case INTERRUPTED), planned for Mon 21 Dec.
- Row 4 the same day 0.7.0 merges.
- Hardening item 25 (metric note) once named payers exist; item 26 (POSSIBLE merge) measured on 0.7.0's variants, for Nikhil's decision.
- Needs from Nikhil: the date for 0.7.0, and whether the conditional parsers (8.7, W2-SW-09) are in for Week 4 (review date Mon 21 Dec).

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 40 % (tests ready, Saket's reading merged; waits on 0.7.0);
- row 5: W2-SW-11 100 % (merged; README row in review in #281), W3-SW-02 scope 100 % (merged), chaos code 0 % (Week 4, starts Mon).

### Sathwik, Mon 21 Dec 2026 13:50 IST (Week 3 status block for Mon, posted early in place of the 21:00 block)
Posted at 13:50, not 21:00. Anything that lands later today goes in Tuesday's block.

Done today:
- Merged by Nikhil this morning:
  - #281: the accuracy-report README row is WORKING, and the HIDDEN_TEXT live-path note is in report section 3.1;
  - #282, #283 and #285: status blocks;
  - #284: `BOARD.md` cells for W2-SW-11 and W3-SW-03.
- #290 (merged, `b28ac44`): the chaos note follows decision 69 (#286). K15 now asserts the run `FAILED`, the case `INTERRUPTED`, `RUN_FAILED` after `JOB_ABANDONED`, and no approval. The note no longer says "pending".
- Reviewed #287 (generator 0.7.0). I diagnosed its red `check`: T-SCN-62's benign corpus grew by the 540 new payer names, (12 A + 12 C + 3 B) × 20 seeds, and 1583 + 540 = 2123.
  - I ran the two scanner text rules directly on all 14 distinct names; neither flags anything.
  - I also confirmed Nikhil's two edits in my files and the share arithmetic (B 0.2760, A true 0.4167).
  - Nikhil pinned the new count (`a0852ce`) and merged #287 (`1e166d6`). CI on `integration` after the merge: success.

Row 4 (R-SW-10 and W3-SW-03): no longer blocked.
- Generator 0.7.0 is on `integration`, and #287 removed the T-ICF-10 marker with its assertion unchanged.
- Measured by Nikhil in #287, and green in CI on `integration`: `POL-CON-001` is PASS on scenario A through the real graph. `INFLOW_CONCENTRATION` on A reads 0.3334 OK, a lower bound; the label's true share is 0.4167.
- I have not re-run this myself today: the dev container is not available on my machine (Docker Desktop is not running).
- Left, mine, before Tue 22 Dec 18:00:
  - the run report's limitation line ("Payer-name variants: not in the generator yet") in `benchmarks/accuracy/run.py`;
  - the accuracy report re-run into a new folder next to runs 1 and 2;
  - the merged-POSSIBLE reading measured next to the shipped one (decision 68, hardening item 26).
  - The re-run and the measurement need the dev container.

IN_REVIEW: none of mine open right now.

WORKING:
- the accuracy runner, recalculation and consistency check (synthetic development seeds);
- HIDDEN_TEXT on the live upload path (synthetic hidden-text variant only);
- `POL-CON-001` PASS on A (seeded data only; a real upload has no payer names, so the rule is UNKNOWN there).
STUB: none of mine.
PLANNED:
- the row 4 re-run and the report line (above);
- HIDDEN_TEXT on the seeded benchmark path (hardening item 32, not mine);
- chaos suite code (W3-SW-02, Week 4);
- generator 0.8.0, seed variety (decision 67, Week 4, mine), before any hold-out run.

Blocked: nothing on others. My local dev container is down, and I am fixing that first.

Risk: if the dev container is not back today, the row 4 re-run slips towards the Tue 22 Dec 18:00 deadline. The work itself is about half a day.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 75 % (generator, reading and tests merged and green; report line and re-run left);
- row 5: W2-SW-11 100 %, W3-SW-02 scope 100 % (K15 settled, #290), chaos code 0 % (Week 4).

### Sathwik, Mon 21 Dec 2026 14:19 IST (Week 3 status block for Mon, update to the 13:50 block, posted in place of the 21:00 block)
Posted at 14:19, not 21:00. Anything that lands later today goes in Tuesday's block.

Done since 13:50:
- Row 4 (R-SW-10 and W3-SW-03): my remaining work is in #295 (IN_REVIEW, head `7035879`, CI `check` pass). It contains three things:
  1. the run report's payer-name limitation line now says generator 0.7.0 is in, and that `INFLOW_CONCENTRATION` on A and C is a lower bound;
  2. accuracy run 3, generator 0.7.0, seeds 1 to 20, in a new folder (`runs/2026-12-21-dev-seeds-gen-0.7.0/`); runs 1 and 2 are unchanged;
  3. report section 8, the decision 68 measurement (below).
- Run 3, measured: every score equals run 2.
  - recall 40/60, precision 40/40, evidence recall 280/300, metrics in range 40/40;
  - recalculation 320/320 exact, consistency 4/4;
  - unexpected LOW findings (A / B / B-single / C) go from 20 / 0 / 60 / 20 to 80 / 0 / 60 / 80: three `POSSIBLE_SAME_PARTY` per seed on A and C, listed, not counted as false positives.
- Decision 68, `INFLOW_CONCENTRATION` from the real Cash-Flow `plan`, seeds 1 to 20:
  - on A and C, shipped is 0.3333 to 0.3334, below the true 0.4167 to 0.4168 on all 20 seeds;
  - merging POSSIBLE links gives the true share, but one of its three links per seed joins two different buyers (the planted look-alike pair);
  - so the shipped reading stays the default; `POL-CON-001` is PASS on A either way;
  - B: all three readings are equal (0.2759 to 0.2761 PARTIAL).
- Targeted tests on #295's branch (dev container): "132 passed" (`tests/benchmarks`, T-ICF including T-ICF-10, `tests/synthetic/test_buyer_payers.py`, `tests/cash_flow`).
- The dev container is back: I started Docker Desktop.

IN_REVIEW: #294 (this status file) and #295 (row 4 finish).

WORKING:
- the accuracy runner, recalculation and consistency check, now on generator 0.7.0 (synthetic development seeds);
- HIDDEN_TEXT on the live upload path (synthetic variant only);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- HIDDEN_TEXT on the seeded benchmark path (hardening item 32, not mine);
- chaos suite code (W3-SW-02, Week 4);
- generator 0.8.0, seed variety (decision 67, Week 4, mine).

Doing next:
- After #295 merges: mark W2-SW-10 and W3-SW-03 DONE in `BOARD.md`.
- Week 4: the chaos suite (K1 to K16; K15 is settled by decision 69), then generator 0.8.0 before any hold-out run.

Blocked: nothing.

Risk: none for row 4. It is due Tue 22 Dec 18:00 and is in review with a green `check`.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 95 % (all work in review in #295; DONE when merged);
- row 5: W2-SW-11 100 %, W3-SW-02 scope 100 %, chaos code 0 % (Week 4).

### Sathwik, Mon 21 Dec 2026 15:35 IST (21:00 status block for Mon, posted early)
Posted at 15:35, not 21:00. Anything that lands later today goes in Tuesday's block.

Done since 14:19:
- #295 (row 4: run report line, accuracy run 3 on generator 0.7.0, report section 8) merged at 14:34.
- Reviewed #306 (chaos harness and K1 to K4) as owner of the design note: a comment, not an approval (https://github.com/NikhilMamilla/JATAYU/pull/306#issuecomment-7908518611). I checked A1 to A6 one by one:
  - A1: evidence and risk assessments are not compared, and superseded findings are hidden by the reader;
  - A2: no raw row count, and the replaced-event check uses the clean baseline, not zero;
  - A3: the sequence check runs on A only;
  - A4: `AWAITING_APPROVAL` and "no job left RUNNING" are not asserted;
  - A5: "exactly once" is not asserted;
  - A6: amounts and the recovery worker's logs are not searched.
  Two rulings are asked of Nikhil: B's clean `RECORD_REPLACED` (baseline or finding), and the extra `CASE_STATUS_CHANGED` from `lifecycle.begin_run`.

IN_REVIEW (mine):
- #302: scenario dry-run re-check on generator 0.7.0 (W3-SW-03 golden re-check). Head `681a437`, `check` pass, base `integration`. 0 mismatches. It carries the `BOARD.md` cells that mark W2-SW-10 and W3-SW-03 DONE, so they count as DONE only once #302 is merged, not before.
- #303: `INFLOW_CONCENTRATION` is a lower bound, how to read and quote it (hardening item 25, decision 68). Head `f099b61`, `check` pass, base `integration`.
- This status file.

Opened on behalf of Sathwik by Nikhil, IN_REVIEW (not my work done):
- #306: chaos harness, kill points K1 to K4, `make chaos` (W3-SW-02 group 1). Head `b66dfa9`, `check` pass. My review is above.

WORKING:
- the accuracy runner, recalculation and consistency check on generator 0.7.0 (synthetic development seeds);
- HIDDEN_TEXT on the live upload path (synthetic variant only);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- generator 0.8.0, seed variety (decision 67, Week 4, mine), before any hold-out run;
- chaos kill points beyond K1 to K4: Nikhil's backstop is building them, and I am not starting any chaos code.

Doing next:
- After #302 merges: W2-SW-10 and W3-SW-03 are DONE on the board.
- Review each further chaos PR against A1 to A6.
- Week 4: generator 0.8.0.

Blocked: nothing of mine. #306 waits on the two rulings above.

Risk: none for row 4 (due Tue 22 Dec 18:00); its last piece, #302, is in review with a green `check`.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 %;
- row 4 95 % (DONE when #302 merges);
- row 5: W2-SW-11 100 %, W3-SW-02 scope 100 %, chaos code 0 % of mine (Nikhil's K1 to K4 backstop is in review).

### Sathwik, Mon 21 Dec 2026 20:18 IST (21:00 status block for Mon, update to the 15:35 block)
Posted at 20:18, not 21:00. Anything that lands later today goes in Tuesday's block.

Done since 15:35:
- W3-SW-01 test gap closed in review: #317 runs the financial-statements parser on scenarios B and B-single, which have carried statements since generator 0.6 and which no test parsed. The parser reads both correctly: every value equals the fixture, with no breaks and no issues. No xfail was needed.
- Chaos design note follows decision 70: #318. A2 now says replacements equal the clean baseline (A 0, B 1, B-single 0, C 0), never above it, with evidence ids unchanged.
- Hardening 44 (K10, decision 77, Nikhil's ruling A): #326.
  - Fraud counts its own stored findings as "already asked" only once this run has a Cash-Flow `TOTAL_INFLOW_ADJ` (any status), so a replay after a kill re-sends the same re-check message.
  - T-LOOP-01 and the third round of T-FRA-29 follow the new rule. The K10 strict xfail is off, and K10 also compares the message rows.
  - Clean runs of A, B, B-single and C are byte-identical before and after the fix.
  - Results: K10 passes ("5 passed, 1 xfailed in 45.98s"); focused tests "124 passed" and "179 passed".
- Reviews as owner of the chaos design note (comments, no approvals):
  - #306 at `08c938a`;
  - #313 (K5 to K8);
  - #321 (K9, K10), with my hardening 44 seam and a list of requirements for K11 to K16, which Nikhil accepted as the contract for those groups.
- Decision 74: my reading is used. Pass 1 and pass 2 judge disjoint rules, so a clean run logs no `POLICY_RESULTS_REPLACED`.
- I agree with both store fixes: hardening 42 (`begin_run` audits only a real status change) and hardening 43 (an identical Policy write logs nothing).

IN_REVIEW (mine):
- #302 (row 4 close; the board cells for W2-SW-10 and W3-SW-03 count only after it merges), head `681a437`, `check` pass.
- #303 (hardening 25 and 26, `INFLOW_CONCENTRATION` quoted as "at least"), head `f099b61`, `check` pass.
- #307 (15:35 status block), head `4d2770a`, `check` pass.
- #317 (financial statements on B and B-single, T-FIN-41 to 43), head `e7d1c56`, `check` pass.
- #318 (chaos note, decision 70), head `149adb2`, `check` pass.
- #326 (hardening 44 fix, T-FRA-55 to 57), head `7636006`, `check` pass. Cap Thu 24 Dec 12:00.
- This status file.

Opened on my behalf by Nikhil (not my work done):
- #306 (harness, K1 to K4), merged 19:14.
- #313 (K5 to K8), merged 19:54.
- #321 (K9, K10), merged 19:54.
- K11 to K16: PLANNED, built by Nikhil's backstop. I am not building them; I review each PR against my list.

WORKING:
- the accuracy runner, recalculation and consistency check on generator 0.7.0 (synthetic development seeds);
- GSTR-3B and financial-statements parsers on our synthetic layouts (A, B, B-single and C);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- recovery from a kill between Fraud's two passes: until #326 merges;
- generator 0.8.0 (decision 67, Week 4, mine), not before this week's PRs merge;
- the accuracy report re-run on `integration` after #306, #308, #311 and Rishith's PRs.

Doing next:
- After #302 merges: a board PR closing W2-SW-10, W3-SW-03 and R-SW-10, and adding status cells for W3-SW-01 and W3-SW-02.
- After hardening 42 and 43: the A3 wording in the chaos note.
- The K5 to K8 placement wording (unblocked, #313 merged): waiting for Nikhil to say on #318 or in a new PR.
- Review the hardening 43 PR and the K11 to K16 chaos PRs.

Blocked: nothing of mine.

Risk: hardening 44 must merge by Thu 24 Dec 12:00. If not, it becomes a known limit, PLANNED, with the xfail put back.

Honest percent:
- row 1 100 %;
- row 2 100 %;
- row 3 100 % (B and B-single tests in review, #317);
- row 4 95 % (DONE when #302 merges);
- row 5: W2-SW-11 100 %, W3-SW-02 design 100 %; chaos code 0 % of mine (Nikhil's backstop: K1 to K10 merged, K11 to K16 PLANNED); hardening 44 in review (#326).

### Sathwik, Mon 21 Dec 2026 21:51 IST (Week 3 close-out, after the evening merges)
Written from `origin/integration` `9a58856`. Since the 20:18 block, Nikhil merged #302, #303, #307, #317, #318, #326 and #331 (and his #324).

Week 3 items I own:

| Item | State | PR |
|---|---|---|
| Row 1: T-FRA-21 setup (real policy bundle in `_graph_run`) | merged 15 Dec | #203 |
| Row 2: Structuring planner (pure `plan`, P1 to P14) | merged 15 Dec | #215 (note #213) |
| Row 3, W3-SW-01: GSTR-3B and financial-statements parsers | merged 15 Dec; B and B-single tests merged 21 Dec | #224, #229, #317 |
| Row 4: W2-SW-10, W3-SW-03, R-SW-10 | merged 21 Dec (W2-SW-10 and W3-SW-03 DONE on the board via #302; R-SW-10 cell in #333) | #254, #295, #302 |
| Row 5: W2-SW-11 accuracy report, runs 1 to 3 | merged | #263, #295 |
| Row 5: W3-SW-02 chaos suite | design merged (#318); code by Nikhil's backstop: K1 to K10 merged (#306, #313, #321); K11 to K16 PLANNED (Nikhil's backstop; I review) | |
| Hardening 25 and 26 (`INFLOW_CONCENTRATION` "at least") | merged 21 Dec | #303 |
| Hardening 44 (K10 recovery) | merged 21 Dec, before its Thu 24 Dec cap | #326 |

IN_REVIEW (mine):
- #332: chaos note, the K5 to K8 placement on the graph factories, and the header status line.
- #333: board status cells for W3-SW-01 and W3-SW-02; R-SW-10 closed as DONE.
- This status file.

Opened on my behalf by Nikhil: #306, #313 and #321, all merged. No K11 to K13 PR is open yet; I review each against my requirements list when it opens.

WORKING:
- GSTR-3B and financial-statements parsers on our synthetic layouts (A, B, B-single and C);
- recovery from a kill at the re-check node, scenario B (K10 passes since #326);
- the accuracy runner, recalculation and consistency check on generator 0.7.0 (synthetic development seeds);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- The chaos note's A3 wording: it waits for hardening 42 (Wed 23 Dec) and 43 (Thu 24 Dec). I have not started it.
- The accuracy report re-run on `integration` (development seeds 1 to 20): it waits for Rishith's #297. #306, #308 and #311 are merged. Not started.
- Generator 0.8.0 (decision 67): Week 4. Not started; it does not start before this week's PRs are merged.

Week 3 items not started: none of mine. The two waiting items are listed under PLANNED with their reasons.

Blocked: nothing of mine.

Risk: none for Week 3. Week 4 risk: generator 0.8.0 must merge before any hold-out run.

Honest percent:
- rows 1 to 4: 100 % (merged);
- row 5: W2-SW-11 100 %; W3-SW-02 design 100 %; chaos code 0 % of mine (Nikhil's backstop: K1 to K10 merged, K11 to K16 PLANNED); hardening 44 100 % (merged).

### Sathwik, Mon 21 Dec 2026 23:43 IST (update after the late merges)
Written from `origin/integration` `2d597f5`. Since the 21:51 block, Nikhil merged #332, #333, #334, #343 and #348 (mine) and #344, #346 and #352 (his).

Done (merged) since 21:51:
- #343: W2-SW-07 DONE on the board. Acceptance (1) is met by T-FRA-21, which passes on `integration`.
- #348: accuracy run 4 on `integration` `46dd886` (generator 0.7.0, development seeds 1 to 20; no hold-out seed). Recall 40/60, precision 40/40, evidence recall 280/300, metrics in range 40/40, recalculation 320/320 exact, consistency 4/4. Every score equals run 3.
- #332, #333, #334: on `integration` byte-identical to my PR heads (checked).

Reviews posted (comments, no approvals):
- #344 (K11 to K13): the must list was met except the metric evidence field. K13 is expected behaviour, not a gap. I asked for a K11 kill at Cash-Flow's last write on B and for zero `RUN_FAILED`.
- #346 (K14 to K16), after its merge: K14 and K15 met. K16 fails closed, which is acceptable, but the missing retry is a gap, now hardening row 45 (#352, PLANNED, a known limit, not before G4; I do not build it). The three #344 fixes were not in #346; Nikhil's follow-up PR carries them, and I review it when it opens (not open at 23:43).

IN_REVIEW (mine): this status file.

Opened on my behalf by Nikhil, merged: #306, #313, #321, #344, #346 (chaos K1 to K16). The follow-up PR with the #344 fixes: not open yet.

WORKING:
- the accuracy runner, recalculation and consistency check on `integration` (generator 0.7.0, synthetic development seeds);
- GSTR-3B and financial-statements parsers on our synthetic layouts (A, B, B-single and C);
- recovery from a kill at the re-check node, scenario B (K10, since #326);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- A6 in the chaos suite (amounts and the recovery worker's logs searched for document text): folded into the final whole-suite chaos PR before G4, tests first.
- Chaos note wording: A3 after hardening 42 (Wed 23 Dec), the Policy replay wording after hardening 43 (Thu 24 Dec), and the K13 and K16 job-status lines with A3. Hardening 42 and 43 are Nikhil's; I review them.
- Hardening 45 (retry a retryable agent error): a known limit, not scheduled before G4; not mine to build.
- Generator 0.8.0 (decision 67): Week 4, when Nikhil selects it. Not started.

Blocked: nothing of mine.

Risk: none for Week 3.

Honest percent:
- rows 1 to 4: 100 % (merged);
- row 5: W2-SW-11 100 % (run 4 merged); W3-SW-02 design 100 %; chaos code 0 % of mine (Nikhil's backstop: K1 to K16 merged, the #344 fix-ups and A6 PLANNED); hardening 44 100 % (merged).

### Sathwik, Tue 22 Dec 2026 15:15 IST (status block for Tue)
Written from `origin/integration` `c4f942d`. Since the Mon 23:43 block, Nikhil merged #358 (mine) and #354, #357, #363, #365 and #366 (his).

Done (merged) since 23:43:
- #358, under Nikhil's written OK [OK-4] for `tests/chaos/`:
  - A6 now searches every document amount (four printed forms, whole tokens only) as well as every narration, in the killed process's output and in the recovery's logs, for K1 to K16.
  - The K11 kill at Cash-Flow's last write on B asserts, before recovery, that the store holds the re-check answer (RANGE `TOTAL_INFLOW_ADJ`).
  - `test_harness_checks.py` is marked `unit`, so `make check` runs it.
  - Check passed on head `4b95038`. Locally: chaos suite 70 passed, 21 strict xfails, 0 failed, on that head, before hardening 42 and 43.
- Confirmed on `integration` `8d9dd7d`: no `xfail` marker is left in `tests/chaos` after hardening 42 (#357) and 43 (#363). That covers K6 to K8, K9 (four scenarios), K12 and the K12 CAM Writer case. Checked by reading the files; not run.

Reviews posted (comments, no approvals):
- #354 (the #344 fix-ups).
- #366 (hardening 46), after its merge: correct, no blocker. Nit: the test helper repeats the id formula.
- #365 (decisions 82 to 87), after its merge: consistent with the code and K16. Nit: hardening row 45 still says "Not decided" although decision 82 is the ruling.

IN_REVIEW (mine):
- #371: chaos note wording (A3 after hardening 42, Policy replay after hardening 43, K13 and K16 outcomes). Check passed on head `97770e4`. It merges after main.
- This status file.

Finding (in #358, not fixed: production code): on every kill point the in-process recovery path logs nothing today. So A6 over the recovery logs passes on empty text, and guards only against log lines added later.

WORKING:
- the accuracy runner, recalculation and consistency check (generator 0.7.0, synthetic development seeds);
- GSTR-3B and financial-statements parsers on our synthetic layouts (A, B, B-single and C);
- recovery from a kill at the re-check node, scenario B (K10);
- A6 in the chaos suite (narrations and amounts, killed output and recovery logs);
- `POL-CON-001` PASS on A (seeded data only).
STUB: none of mine.
PLANNED:
- Closing statement: after Nikhil reports the final chaos result, with the tip SHA he gives.
- Hardening 45 (retry on a brief lock): a known limit (decision 82), not built before G4, not mine.
- Generator 0.8.0 (decision 67): Week 4, not selected. Not started.

Ran today: reading and git only; no tests, no local `make check`. From 15:30 I run nothing heavy until Nikhil says the chaos run is finished. The local demo containers I started this morning are stopped.

Not verified by me: the chaos suite on `integration` after #357 and #363 (Nikhil's final run).

Blocked: nothing of mine.

Risk: none of mine for G4.

Honest percent:
- rows 1 to 4: 100 % (merged);
- row 5: W2-SW-11 100 %; W3-SW-02 design 100 %; A6 and the K11 pin 100 % (merged, #358); chaos note wording 90 % (#371 IN_REVIEW); hardening 44 100 %.

### Sathwik, Wed 23 Dec 2026 13:20 IST (Week 3 closing statement)
Main: `b846c1e`. Chaos (Nikhil's final run): 91 passed, 0 failed, 12 deselected, on 23ebbd8. It was not re-run on b846c1e.

Week 3 is closed for Sathwik at main `b846c1e`. Every Week 3 item below is merged and contained in b846c1e (checked with `git merge-base --is-ancestor` on each merge commit), or PLANNED. Nothing of mine is STUB.

Merged (all in main `b846c1e`):
- W3-SW-01: GSTR-3B and financial-statements parsers, on our synthetic layouts only (#224, #229).
- W2-SW-11: accuracy runner, recalculation and consistency check; accuracy run 4 (#348). Generator 0.7.0, development seeds 1 to 20, no hold-out seed.
- W3-SW-02: chaos suite design note. The code is Nikhil's backstop (#306, #313, #321, #344, #346, #354), opened on my behalf by Nikhil.
- Hardening 44: the Fraud re-check replay (#326).
- A6 in the chaos suite, the K11 re-check pin, and the helper checks running as unit (#358, under [OK-4]).
- Chaos note wording after hardening 42 and 43, with the K13 and K16 outcomes (#371).
- Status files and board cells (#333, #334, #343, #353, #372 and earlier).

Known limits, PLANNED, not built before G4 (not mine to build):
- Hardening 45: a brief database lock fails the run, and an officer starts a new run (decision 82).
- A6 over the recovery logs passes on empty text today, because the in-process recovery path logs nothing (#358 finding).

Week 4: generator 0.8.0 (decision 67), when Nikhil selects it. Not started. No hold-out seed was generated or run.

UI day, Wed 23 Dec (on `integration`, not in main `b846c1e`), Saket's UI work taken over with Nikhil's written OK:
- Merged: #391 (Summary tab and evidence panel, at `bc5c83b`), #394 (audit trail restyle, at `b031f65`), #397 (Rules, Memo and Objections tabs, Summary fixes, audit dates, at `f629df9`). #397 also carries the money-circle fix `32a1298` (the all-trips total said once), pushed after #391 merged.
- Closed: #395 (words.ts came into integration with #391; the branch is kept).
- IN_REVIEW: #401, the tabs polish (Objections tab number, amber Overridable badge, Rules limit column, Summary with no loan), from integration `82d7fcd`, head `b8338fb`. Found, not changed: on a `NONE_FEASIBLE` case the decision banner (`DecisionBanner.tsx`, Rishith's file) still shows Proposed ₹0.00 and EMI ₹0.00.

What I ran:
- Tue 22 Dec, from 15:30 until the chaos run was finished: nothing (no pytest, no make chaos).
- Wed 23 Dec: only the web tests and typecheck in the web container, and the dev app (synthetic data) for screenshots: demo mode, and store mode with the seeded real-worker cases plus one case uploaded (six synthetic PDFs) and run by the real worker. No pytest, no make chaos.
- I did not touch `test_sigterm_on_an_idle_worker_exits_0`.

Not verified by me: the chaos suite on `b846c1e` (not re-run, as Nikhil reports).

Blocked: nothing of mine.

### Sathwik, Mon 28 Dec 2026 00:25 IST (night build, first status)
Base `496c24b`. P0 is in draft #436 and P1 in draft #437, both into `integration`.

Done:
- S1, independent check of the loan figures: WORKING, #436. 5,000 inputs for each of five calculations, 0 differences. The largest loan is always on the safe side of the definition (median ₹2,030 below it).
- S2, independent 14-case benchmark: WORKING, #436. 11 of 13 scored cases right, S2 pending.
  - Expected results were committed before the run (`3c5ca15`).
  - Misses: C2, a deleted row, was refused instead of flagged; C3 was missed, as expected before the run.
  - Found a bug: H4, an honest cash-heavy shop, ends in AGENT_FAILED. The Policy agent builds a finding with 798 evidence ids and the contract allows 60. The fix is the Policy agent owner's.
- S3, trade context per party in a money circle: WORKING, #436. Kernel, API and web are done; tried on the live app (Talari Traders shows one circle).
- S4, same input gives the same output: WORKING, #436. 60/60 in-memory runs and 60/60 runs with restarts identical.
- S6, stress test with a higher rate and higher costs: WORKING in tests and on the demo database, #437.
  - At +3% rate and +10% costs, Talari's cover falls from 1.31 to 1.10 and Meruva's from 1.44 to 1.12; both fail POL-DSCR-001.
- `benchmark_summary.json`: #432 merged; the `independent_14` entry is in #436.

Doing:
- `make check` on the #436 head.
- After it: the same on #437, then both PRs leave draft.

Blocked:
- Screenshots and the browser try of S3 and S6 need a person: my browser and login steps were refused. The live demo app is running from `~/wt/night2` for that.

Assumptions:
- `make build` was not run: its inputs match the demo's, and skipping it keeps the demo laptop's offline image.
- The trade-context API reads the database through `LifecycleServices._conn()`, because `lifecycle_services.py` and `deps.py` are not open to me.
- The stress test is its own endpoint (`/stress`), because `PlanView` lives in `insight_view.py`, which is not open to me.
- Stress costs = one year of bank sales without suspicious money, less the yearly free cash. The screen says so.

Risks:
1. The H4 Policy bug hits any real case where a rule cites more than 60 evidence ids.
2. A statement with a deleted row can be refused instead of flagged as changed (C2).
3. Screenshots depend on a person before 12:00.

Percent: S1 100, S2 100, S3 95 (screenshots), S4 100, S5 0 (runs after the 17:00 merge), S6 85 (browser try, screenshots, `make check`).

### Sathwik, Mon 28 Dec 2026 10:15 IST (08:00 status block, posted late)
Both PRs are merged with `integration` after #433. GitHub shows both mergeable, with the check green on the last commit.

Done:
- #436 (`feat/sathwik-proof`, P0: S1, S2, S3, S4): merged with `integration` at `8870c32`. The `main.tsx` conflict keeps `governance.css` and `trade-context.css`, with `print.css` last. The API files were rebuilt with the documented commands and came out the same as git's merge. `make check`: 7413 passed, 133 deselected. `make web-check`: 71 files, 666 tests passed.
- #437 (`feat/sathwik-proof-2`, P1: S6): merged with #436 at `7ded7c7`, with no conflicts and the API files unchanged. `make check`: 7441 passed, 133 deselected. `make web-check`: 72 files, 672 tests passed.
- The new rule `E-DEC-008` (the officer who opened a case cannot approve it) changes nothing here: no test or runner of mine approves a case.

Doing:
- Nothing else starts. Both PRs leave draft after the browser try.

Blocked:
- The browser try and screenshots of S3 and S6 need a person: my browser and login steps were refused. The live demo app runs from `~/wt/night2` on the merged code.
- The second run of the 14 cases waits for Saket's Policy fix (#443, open). The first run stays as it is, and the second will be written next to it.

Risks:
1. Until #443 is merged, H4 ends in AGENT_FAILED, and so would any real case where a rule cites more than 60 evidence ids.
2. A statement with a deleted row can be refused instead of flagged as changed (C2).
3. Screenshots depend on a person before 12:00.

Percent: S1 100, S2 100 (run 2 after #443), S3 95 (screenshots), S4 100, S5 0 (runs after the last merge, when Nikhil says), S6 95 (browser try, screenshots).

### Sathwik, Mon 28 Dec 2026 14:10 IST (final runs)
#436 and #437 are merged (in #450). The final runs are done on `integration` at `82e7af9`, after the last merge (#454).

Done:
- S5, the 280 lab cases: WORKING. 240 of 240 tricks caught, 40 of 40 honest businesses left alone, no case timed out (25 Dec on `dfe750a`: 236 of 240, four time limits). The same, case by case, as the check on `496c24b` on 27 Dec. Report: `docs/results/final_runs.md`.
- S2, the 14 independent cases, run 3 on the same commit: 12 of 14 right, the same as run 2 on every case. Misses: C2 (deleted row refused, not flagged) and C3 (expected miss). Report: `docs/results/independent_benchmark_run3.md`.
- `benchmark_summary.json` shows both sets on `82e7af9`.

Doing: nothing. Reachable until 20:00.

Blocked: nothing.

Risks:
1. 240 of 240 is on our own generator, which the detectors were built against. It is not real-world accuracy.
2. A statement with a deleted row is refused, not flagged as changed (C2).
3. On a loaded or slower laptop, bank statements can again miss the 120-second read limit (the four misses of 25 Dec).

Percent: S1 100, S2 100, S3 100, S4 100, S5 100, S6 100.
