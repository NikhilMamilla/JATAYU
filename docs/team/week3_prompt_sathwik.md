# WEEK 3 PERSONAL PROMPT: SATHWIK (finance kernels, Structuring planner, GST-3B and financial-statement parsers)

Paste `docs/team/MASTER_PROMPT.md` first, then this file, then say: "I am Sathwik."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `week3_plan.md` wins.

## Your job this week
You wrote the EMI and max-principal kernels, so you build the pure function that turns them into a loan structure: the Structuring planner. Then the two parsers for GST-3B and financial statements. Numbers come only from `kernel/`.

## Your rows, in order
| Order | What | Due |
|---|---|---|
| 1 | T-FRA-21: change `_graph_run` in `tests/fraud/test_fraud_findings.py` to pass the real policy bundle. The assertion text stays byte-identical and the xfail comes off in the same PR. Show the diff of the assertion lines in the PR description. It must fail (xfail) without the bundle and pass with it | Tue 15 Dec 12:00 |
| 2 | Planner in `agents/structuring/planner.py` (new): rate from the pricing table, `DSCR_EMI_CAPACITY`, tenure loop with `MAX_PRINCIPAL_FOR_EMI`, binding constraint with the tie order, rounding down, `EMI_AMORT`, three scenarios and the `NONE_FEASIBLE` shape. Pure function: integer paise, no store, no LLM, no I/O, money only through `ctx.formulas`. Property tests from the Structuring design section 7: amount never above the request, the cap or the capacity; EMI at most capacity; monotonic in capacity; amount a multiple of the rounding unit; idempotent | Wed 16 Dec to Thu 17 Dec 18:00 (PR open) |
| 3 | W3-SW-01: GST-3B parser and financial-statements parser with a minimal PDF renderer each, on Hansika's parser guide (#134) | Thu 17 to Mon 21 Dec (was Fri 18) |
| 4 | R-SW-10 and W3-SW-03 (payer names, `INFLOW_CONCENTRATION`), with Saket's read. This moves B's soft CON result and the demo numbers, so it needs Nikhil's written OK first and must land before the numbers freeze | by Tue 22 Dec 18:00 |
| 5 | W2-SW-11 accuracy report (every miss listed), then W3-SW-02 chaos suite (needs Nikhil's kill-point list) | Week 4 |

## What you need
- Nikhil's planner interface note by Wed 16 Dec 10:00. If it is unclear, ask him; do not guess an interface.
- The planner is reviewed by Nikhil as Tier 1. If it is not in review by Thu 17 Dec 18:00, Nikhil takes it back.
- Step 3's parsers feed real uploads only. The seeded demo does not wait on them.

## Not yours / not built
GST-1 and ITR parsers and the ITR/statements reconciliation are not built (decision Wed 16 Dec: the claim is "GST-3B and bank reconciliation only").

## Rules
1. Never weaken a test to make it pass. Step 1 changes setup only.
2. No float anywhere in kernel or contracts. The AST test stays.
3. Do not edit `contracts/`, the store, the generator or other people's agents. Contract change: write a CCR.
4. Prove claims with pasted output.
5. `week3_plan.md` section 7 applies.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate (include the size of rows 4 and 5, which the plan did not have), then row 1.
