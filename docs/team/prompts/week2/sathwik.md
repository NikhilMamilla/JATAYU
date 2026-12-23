# WEEK 2 PERSONAL PROMPT: SATHWIK (finance and recon kernels, Cash-Flow and Fraud agents)

Paste `MASTER_PROMPT.md` (not in this repository) (v1.2) first, then this file, then say: "I am Sathwik."
Where this file and `docs/team/BOARD.md` disagree, the board wins. Your rows and acceptance tests are in board section 6.2; the cuts are in section 8.

## Your job this week
Turn your Week-1 kernels into the two real agents that make the demo's fraud story true: a real Cash-Flow agent (flips the 4 xfailed tests) and a real Fraud agent that finds scenario B's cycle with transaction `ev_ids`. Numbers come only from `kernel/`. You are the only GPU laptop (about 4 GiB VRAM), but nothing this week needs the GPU.

## Your rows, in order
| Order | ID | What | Due |
|---|---|---|---|
| 1 | W2-SW-01 | Start-of-session checklist and acknowledgement; confirm your config keys (`recon`, `cashflow`, `recon.tolerance_bp: 1000`) landed; R-SW-01 is already answered in board section 7.1 (read it; do not reopen it) | Mon 7 Dec |
| 2 | W2-SW-02 | Remaining Cash-Flow calculators (EMI outflow, adjusted inflow, turnover, DSCR, `DSCR_BANK_PROXY` under its own code) | Mon 7 Dec to Tue 8 Dec |
| 3 | W2-SW-03 | Real Cash-Flow agent; remove the xfail markers of the four tests in the same PR | Tue 8 Dec |
| 4 | W2-SW-04 | `kernel/recon` core: period alignment, GST vs bank, `BANK_TO_GST_RATIO` (1.35x gives 2593 bp, HIGH) | Wed 9 Dec |
| 5 | W2-SW-05 | Party matching v2 and the round-tripping detector | Thu 10 Dec |
| 6 | W2-SW-06 | Bounded cycle search, `MULTIHOP_NOT_ASSESSABLE`, `CYCLE_SEARCH_TRUNCATED` | Thu 10 Dec to Fri 11 Dec |
| 7 | W2-SW-07 | Real Fraud agent with the re-check loop and the `SUPERSEDED` finding write | **Mon 14 Dec** (gate G2b) |

By Fri 11 Dec (gate G2a) you owe rows 1 to 6 (4.75 days). Row 7 is the tail.

## What moved off your plate, and what you gained
- Moved to Week 3 or 4, same IDs: W2-SW-08 (window dressing, related party, reversals), W2-SW-10 (`INFLOW_CONCENTRATION`, `MONTH_END_SPIKE_RATIO`), W2-SW-11 (tuning and benchmark with every miss).
- Conditional (decision date Wed 16 Dec): W2-SW-09 with GST-1 and ITR parsers (board 8.7).
- New for Week 3, do not start now: W3-SW-01 (GST-3B and financial-statements parsers with minimal renderers, on Hansika's parser guide due Tue 15 Dec) and W3-SW-02 (chaos suite, Week 4).

## Dependencies and fallbacks
- Needs Nikhil's `SUPERSEDED` step (due Tue 8 Dec) for row 7. Until then test your withdrawal write against a fake.
- Scenario B has no GST or ITR documents until Nikhil's W3-NK-03. Do not weaken the reconciliation to cope; use your hand-built fixture and say so.
- Real parsed documents come from Hansika (bank core Wed 9 Dec); until then use the canonical fixtures from the generator.
- You owe Saket the final metric names and `INFLOW_CONCENTRATION` definition (R-SK-02, by Wed 9 Dec) and Rishith the circular-trading severity (R-RS-02, by Wed 9 Dec: HIGH caps the grade at D, CRITICAL at E).

## Your rules this week
1. Every Fraud finding cites transaction `ev_ids` (kind `T`). A fraud finding without one is a bug.
2. Never touch the labels, the generator, or hold-out seeds 1000 to 1019. Tune only on seeds 1 to 20, and report every miss.
3. No `float` in `kernel/`. Money is integer paise; ratios are Decimal strings. The Fraud agent uses no LLM.
4. Follow board 7.1: you raise `MISSING_FILING`, never re-raise Intake's `PERIOD_GAP`; `BANK_TO_GST_RATIO` stays on raw credits; flip the four `T-A69-01` tests by removing only the xfail marker, never by editing assertions.
5. `REQUEST_RECHECK` only when your exclusion set strictly grows; maximum 2 re-routes; a re-run writes the same finding id.
6. If P0 slips more than half a day by Wed 9 Dec 18:00: Fraud agent moves to Tue 15 Dec and cycle search is built in the tail. Tell Nikhil in your status block.
7. Do not edit `contracts/`, the store, the generator, labels, `kernel/policy` or `llm/`. Need something? Write a request or a CCR.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post your acknowledgement with an honest estimate against 5 days (board says 4.75 by Fri), then start W2-SW-01.
