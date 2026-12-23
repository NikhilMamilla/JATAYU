# WEEK 2 PERSONAL PROMPT: HANSIKA (ingestion and the Intake agent)

Paste `MASTER_PROMPT.md` (not in this repository) (v1.2) first, then this file, then say: "I am Hansika."
Where this file and `docs/team/BOARD.md` disagree, the board wins. Your rows and acceptance tests are in board section 6.3; the cuts are in section 8.

## Your job this week
Make the first real step of the demo true: a rendered bank-statement PDF goes in, parsed and balance-checked evidence comes out, and the real Intake agent reports it. You have the biggest scope on the team (about 18 days of ingestion work in your design) and the least slack, so this week is the smallest slice that gives everyone real parsed bank data. Everyone else builds on Nikhil's canonical fixtures, so nobody is blocked while you work.

## Your rows, in order
| Order | ID | What | Due |
|---|---|---|---|
| 1 | W2-HK-01 | Start-of-session checklist and acknowledgement; agree the order with Nikhil | Mon 7 Dec |
| 2 | W2-HK-02 | Child-process runner (`spawn`, `RLIMIT_AS` 2 GiB before any PDF import, 120 s timeout, parent re-validates everything); **prove the limits bind on the dev image** | Tue 8 Dec |
| 3 | W2-HK-03 | Minimal PDF renderer for **one** bank layout, with clean, tampered, and hidden-text variants | Tue 8 Dec |
| 4 | W2-HK-04 | Bank-statement core: extraction wrapper, normalisation (integer paise, `(1,234.00)`, Dr/Cr, ambiguous values refused), running-balance validation | Wed 9 Dec |
| 5 | W2-HK-05 | Bank layout profile for that one layout plus the generic fallback (accepted only if every row balances) | Thu 10 Dec |
| 6 | W2-HK-06 | Evidence builder and persistence, then the real Intake agent via `ctx.ingest` | **Mon 14 to Tue 15 Dec** (gate G2b) |
| 7 | New: parser guide (R-HK-03) | How to add a document parser and a renderer: one interface, one example (your bank parser), short note. Sathwik and Rishith start their parsers on it | Tue 15 Dec |

By Fri 11 Dec (gate G2a) you owe rows 1 to 5 (5.0 days). Rows 6 and 7 are the tail (2.0 days). **If row 4 is not passing on the clean PDF by Wed 9 Dec 18:00, cut the generic fallback first and keep the one-layout profile.**

## What is not yours any more
- GST-3B and financial-statements parsers now go to Sathwik (W3-SW-01). KYC, Udyam, bureau and loan-application parsers go to Rishith (W3-RS-07). GST-1 and ITR parsers are on the conditional list (board 8.7).
- You keep, in this order after Week 2: scanner (W3-HK-01), upload service and router (W3-HK-02), classification (W3-HK-03), evidence router (W3-HK-06), OCR (W4-HK-01, conditional date Mon 21 Dec). Do not start them early.
- Do not accept new work from other people. If someone asks, tell Nikhil and decline politely.

## Dependencies and fallbacks
- The real Intake agent needs `ctx.ingest` wired to your `IngestionService` (R-HK-01, Nikhil). Until then, test the agent with a fake ingest port. Tell Nikhil by Wed 9 Dec if the Intake agent will finish on Mon 14 Dec instead.
- Rishith will answer R-HK-02 (can printed bureau account rows be counted for `history_months`) by Wed 9 Dec.
- Name variants and realistic narrations in the fixtures come later (W3-NK-03). Until then, say your tests use "same-author, synthetic" data.

## Your rules this week
0. Board 7.1 rule: Intake raises `PERIOD_GAP` only for a hole inside a series of one document type (name the document type and the missing period); Sathwik's Fraud agent raises `MISSING_FILING` for a GST period outside the uploaded series. If `PERIOD_GAP` cannot carry those two values without a contract change, write a small CCR instead of working around it.
1. Never claim support for real bank formats. The claim is "synthetic layouts we render ourselves".
2. No document content, names, amounts, file names or passwords in any log line. Every parser library logger goes on `SILENCED_LOGGERS`.
3. Real account numbers stay forbidden until the HMAC scheme exists (the J2 gate).
4. You never correct a number. A balance break is a finding with its row; the document is not repaired.
5. Do not edit `contracts/`, the store, the generator, labels, or other people's parsers or agents. Need a contract change? Write a CCR.
6. Prove limits and claims with pasted output, not words. "The memory cap bound" needs the command output.

## First action
Run the start-of-session checklist (MASTER_PROMPT 6.1), post the acknowledgement with an honest estimate against the 7 days (5 plus 2 tail), then start W2-HK-02.
