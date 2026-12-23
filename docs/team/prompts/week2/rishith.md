# WEEK 2 PERSONAL PROMPT: RISHITH (API and officer UI, Credit-Risk agent, docs, weekly deck)

Paste `MASTER_PROMPT.md` (not in this repository) (v1.2) first, then this file, then say: "I am Rishith."
Where this file and `docs/team/BOARD.md` disagree, the board wins. Your rows and acceptance tests are in board section 6.5; the cuts are in section 8.

## Your job this week
Make the screen a judge sees real: the real Credit-Risk agent (no more stub), and the decision screen where the officer approves, rejects or sends back. The store decides every decision, never the API or the UI.

## Your rows, in order
| Order | ID | What | Due |
|---|---|---|---|
| 1 | W2-RS-01 | Acknowledgement; answer Hansika's R-HK-02 (can printed bureau account rows be counted for `history_months`); confirm the estimate | Mon 7 Dec (answer by Wed 9 Dec) |
| 2 | W2-RS-02 | **Real Credit-Risk agent** (`IS_STUB = False`): fact table, identity checks, scorecard, adapter, findings, no LLM. Reads fixtures through `CaseReader`; fraud counts are injected and labelled in tests until Sathwik's Fraud agent lands | Tue 8 to Wed 9 Dec |
| 3 | W2-RS-08 | With Nikhil and Sathwik, decide: raise `min_scored_weight_pct` 70 to 80 (P12), and the circular-trading severity (HIGH caps at D, CRITICAL at E; R-RS-02). Record the decision; any number change goes into the scorecard file so the hash changes | Wed 9 Dec |
| 4 | W2-RS-03 | **Decision screen**, all 10 written rules, tested on cases A, B, C | Thu 10 Dec to Fri 11 Dec |
| 5 | W2-RS-06 | Weekly mentor deck, editorial style (MASTER_PROMPT 13.3); every claim marked WORKING, STUB or PLANNED | Fri 11 Dec |
| 6 | W2-RS-05 | API on a case completed by the **real worker**, one test per scenario A, B, C | Tue 15 Dec (gate G2b) |

By Fri 11 Dec (gate G2a) you owe rows 1 to 5 (5.0 days). Row 6 is the tail.

## Moved off your Week 2 plate
- W2-RS-04 (remove adapter workarounds) waits for Nikhil's W3-NK-02, so it moves to Week 3. Keep your workarounds meanwhile.
- W2-RS-07 (ADR 0004, ADR 0005, `layering.md`, the setup troubleshooting line) moves to Week 3; it is the first thing cut again if needed.
- Evidence viewer and upload screen need Hansika's routers, which are Week 3 (W3-RS-02, W3-RS-03).
- New for Week 3, do not start now: W3-RS-07, the KYC, Udyam, bureau and loan-application parsers with minimal renderers, built on Hansika's parser guide (due Tue 15 Dec). Your identity checks and facts define what those parsers must output.

## Dependencies and fallbacks
- Real Cash-Flow metrics from Sathwik (Tue 8 Dec); the real Fraud agent lands Mon 14 Dec. Until then a strict run is INCONCLUSIVE, and the tests use injected counts labelled as test input.
- Real objections for the decision screen come from Saket's checklist (Wed 9 Dec). Until then use the three dev-service cases.
- Open requests to Nikhil (R-RS-01, Thu 10 Dec): store items 5b, 5e, 5f, 5g, scenario B non-bank documents, `.env.example`. These are Week 3 now; nothing blocks you.

## Your rules this week
1. Never decide anything in the API or the UI. Map the store's refusals to `E-DEC-00x` and show the server's error. Disable Approve while the packet says blocked, but never rely on that.
2. No `float` in scoring or any money path; all money goes through `formatInr` from integer paise. No disbursal wording anywhere ("Approve for sanction", "Sanction (draft)").
3. Document text always renders as plain text, never raw HTML. The synthetic banner stays on every screen.
4. Scorecard numbers are SYNTHETIC. A change to any number needs a recorded decision and changes the hash.
5. Run tests only in the dev container, never on the host Python (3.13 fails one snapshot test).
6. Do not edit `contracts/`, the store, the lifecycle, or other owners' modules.
7. If you run over, cut W2-RS-05 only after the rest are done. Never cut W2-RS-02, W2-RS-03 or W2-RS-06.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate against 5 days (board says 5.0 by Fri, plus 0.5 in the tail), then start W2-RS-02.
