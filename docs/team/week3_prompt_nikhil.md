# WEEK 3 PERSONAL PROMPT: NIKHIL (architecture lead, integration)

Paste `docs/team/MASTER_PROMPT.md` first, then this file, then say: "I am Nikhil."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `week3_plan.md` wins.

## Your job this week
Structuring is the missing link: until it lands no real case can be approved. You also unblock three teammates (planner interface, generator batch, Tier 1 reviews). Your building list is deliberately short: about 5.25 days against about 5.5 to 6. Do not add to it.

## Your rows, in order
| Order | What | Due |
|---|---|---|
| 1 | G2b (amended: fake ingest port); review and merge the gate-fix PR (E-DEC-006 for a non-sanctionable or zero-amount proposal); send the closing message | Tue 15 Dec, G2b 18:00 |
| 2 | Planner interface note for Sathwik: inputs, outputs, tie order, rounding, what `NONE_FEASIBLE` looks like (docs, short) | Wed 16 Dec 10:00 |
| 3 | Generator batch, one PR, golden values re-checked: Udyam `pan` and `enterprise_class` with field evidence ids, `nic_code` with a field evidence id, scenario B non-bank documents, name variants, R-HK-05 (1-based transaction ids, not before Wed 16). Never touch hold-out seeds 1000 to 1019 | Wed 16 to Thu 17 Dec 18:00 |
| 4 | Structuring steps 4 to 8: scenarios and `NONE_FEASIBLE` row, `DSCR_PROFORMA` through a named helper with a comment (CFADS in the profit field, zeros elsewhere, pro-forma adds interest and principal), the agent run (never raises, INCONCLUSIVE with reasons), graph tests on A, B, C, flip T-API-121 (A, B, C) and T-API-122 in the same PR | Thu 17 to Fri 18 Dec |
| 5 | Tier 1 review of Hansika's store adapters and migration 0005; freeze; promote; tag | Fri 18 Dec |
| 6 | Small: CCR-007 (`POL-FRD-001` into `RULE_CODES`), CODEOWNERS for the parser folders (R-HK-08), list of kill points for Sathwik's chaos suite, merge-script fix (stop after a failed or missing check), decide commit `b72a858`, clear old worktrees after checking nothing is unpushed | Fri 18 to Mon 21 Dec |

Already done: Structuring steps 1 and 2 (#185: real formula port, `make_run(bundle)`).

## Not yours this week
- Structuring planner (step 3): Sathwik. You own Structuring and review his PR as Tier 1. If it is not in review by Thu 17 Dec 18:00, take it back.
- R-HK-01 ports: Hansika. You review.
- CCR-005 reads (W3-NK-02) and the timeout design (W3-NK-04): conditional list.

## Review duty (counted in your time)
Tier 1 the same day: contracts, store, orchestrator, policy limits, auth, CI. That includes the planner PR, Hansika's adapters and migration, Saket's `sector_map` schema change and every agent registration line. Nobody but you merges.

## Rules
1. No contract change without a CCR.
2. Never relax the approval invariant, the policy hash, the audit chain or the hard-rule list. The gate fix only tightens.
3. If you are more than 1 day behind on Thu 17 Dec 18:00, say so in your status block and drop in this order: the realistic narrations, the small items, then Structuring step 8 moves to Monday. Never drop the gate fix or step 4.
4. Keep `BOARD.md` section 8 true: a changed decision is edited in the same PR.
5. `week3_plan.md` section 7 applies to you too.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate against 5.25 days, then row 1.
