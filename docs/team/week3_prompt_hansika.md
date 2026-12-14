# WEEK 3 PERSONAL PROMPT: HANSIKA (ingestion ports, Intake through `ctx.ingest`)

Paste `docs/team/MASTER_PROMPT.md` first, then this file, then say: "I am Hansika."
Where this file and `docs/team/BOARD.md` disagree, the board wins once section 8 carries the Week 3 plan; until then `week3_plan.md` wins.

## Your job this week
Make the first step of the live demo real: a PDF uploaded through the router reaches the real Intake agent through `ctx.ingest`, with store-backed ports. Today the router answers 503 because three ports have no implementation. Your scanner (#152) and upload service (#154) are already merged, so your list is shorter than the board's 6.25 days.

## Your rows, in order
| Order | What | Due |
|---|---|---|
| 1 | Run your E-UPL-004 child-runner test (the one that failed once on `11a5cdc`) several times and report. If it flakes, fix or document it before building on it | Wed 16 Dec |
| 2 | Migration 0005 design note for Nikhil (docs, short): which tables are needed (profiles, scan signals, document checkpoint), checked against `0001_init.sql`, with the rows each port writes | Thu 17 Dec 12:00 |
| 3 | The three ports and the hook. `IngestionWriter` (6 methods) as a store adapter in `store/`, using the existing evidence, bank-statement and parsed-doc repos. `OriginalFileStore`: content-addressed file store, root directory from config or environment. `StatementContextProvider`: a stop-gap that derives holder key, role and account type from the seeded bundle (R-HK-06). The Intake-only `ctx.ingest` hook in `graph.py` (that one hook only). Tests: Intake through `ctx.ingest` on A, B and C with the real ports; the same PDF ingested twice gives the same ids and no extra rows; a worker killed after the rows and before the checkpoint re-parses with no change | Wed 16 to Fri 18 Dec; PR open Fri 18 17:00, merged by Mon 21 Dec 12:00 |
| 4 | W3-HK-03 classification, W3-HK-06 evidence router, R-HK-09 decision (an encrypted statement unlocked but not parsed later), upload hardening, R-HK-04 compose `init: true` | from Mon 21 Dec |

Row 3 also clears R-HK-10 and R-HK-11 (the upload 503). The import-linter contract `ingestion-ports-only` stays: the ingestion package never imports the store, so the adapters live in `store/`.

## Not built
OCR (W4-HK-01) and extra layouts (W4-HK-02): decision Mon 21 Dec, recommended not built. The deck says "designed, not built".

## Nothing waits on you for
`nic_code`, Udyam evidence ids and the sector mapping. That is Nikhil's generator batch and Saket's policy change.

## Rules
1. Never correct a number. A balance break is a finding with its row.
2. No document content, names, amounts, file names or passwords in any log line.
3. Real account numbers stay forbidden until the HMAC scheme exists (the J2 gate).
4. The store adapters change `store/`, which is Nikhil's: expect a Tier 1 review. Do not edit `contracts/`, the generator or other people's agents.
5. Prove limits and claims with pasted output.
6. If row 3 is more than a day late on Thu 17 Dec 18:00, say so; the demo uses seeded documents and the deck says so.
7. `week3_plan.md` section 7 applies.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate for rows 3 and 4 (including the sizes of classification and the evidence router), then row 1.
