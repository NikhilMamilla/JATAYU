# WEEK 3 PERSONAL PROMPT: RISHITH (parsers, evidence and audit viewers, upload screen, Credit Risk on parsed documents)

Paste `docs/team/MASTER_PROMPT.md` first, then this file, then say: "I am Rishith."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `week3_plan.md` wins.

## Your job this week
Give the officer screens that show what the system found, and build the four parsers that feed the facts you own (identity checks, bureau, application). The viewers come first because they do not depend on anyone; the upload screen waits for Hansika's ports.

## Your rows, in order
| Order | What | Due |
|---|---|---|
| 1 | W2-RS-05: API test on a case completed by the real worker, one per scenario A, B, C | Tue 15 Dec (G2b) |
| 2 | W3-RS-02 evidence viewer and W3-RS-04 audit viewer | Wed 16 to Fri 18 Dec |
| 3 | W3-RS-07: KYC, Udyam, bureau and loan-application parsers with minimal PDF renderers, on Hansika's parser guide (#134). The Udyam parser must extract `pan`, `enterprise_class` and `nic_code`, each with a field evidence id, so the real path gives the same facts as the seeded one (POL-UDY-001 and POL-SEC-001 read them). Settles R-HK-02 | Wed 16 to Wed 23 Dec |
| 4 | W3-RS-03 upload screen, after Hansika's ports are merged (planned Mon 21 Dec 12:00); then W3-RS-01 Credit Risk on parsed documents | from Mon 21 Dec |
| 5 | W2-RS-07: ADR 0005 and `layering.md`, the setup troubleshooting line | first to be cut; hardening window at the latest |

## Heads-up
- Nikhil's Structuring PR flips T-API-121 (A, B, C) and T-API-122 in `tests/api/test_real_worker.py`, your file. He tells you first; you review the change to your file.
- Removing your adapter workarounds (W2-RS-04) moved to the hardening window with CCR-005 reads. They stay and are documented.
- Status block by Tue 22 Dec 18:00. The Week 3 deck is built from the status blocks.

## Not yours / not built
Store-backed login lockout (W3-RS-06) and W3-RS-05 stay P2, decision Mon 21 Dec.

## Rules
1. Every UI claim is marked WORKING, STUB or PLANNED. Demo data stays labelled DEV ONLY.
2. Identity checks look at structure only. Never repair a value; non-ASCII is invalid.
3. Do not edit `contracts/`, the store or other people's agents. Contract change: write a CCR.
4. Prove claims with pasted output and screenshots.
5. `week3_plan.md` section 7 applies.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate for every row, including the sizes of the viewers, the upload screen and W3-RS-01 (the plan did not have them), then row 1.
