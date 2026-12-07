# Sathwik: status and plan

My status blocks live here from 7 Dec 2026 on (Nikhil, 7 Dec). Earlier blocks stay in `docs/team/BOARD.md` section 9. Format: MASTER_PROMPT 13.1; newest at the bottom.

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
