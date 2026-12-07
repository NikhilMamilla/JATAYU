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
