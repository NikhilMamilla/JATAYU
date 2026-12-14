# Week 3 plan (made Mon 14 Dec 2026, approved by Nikhil in chat)

Sources: Week 2 board and record, Claude Code's read of `origin/integration` (812d26a, then c8719fb), PRs #184 and #185. Where this file and `docs/team/BOARD.md` disagree, the board wins once Nikhil's docs PR puts this text into board section 8. Until then this file wins. All sizes are estimates unless marked.

## 1. What changed since the 6 Dec board
1. Nikhil carried about 11 days of known work against about 5.5 to 6 building days (3.5 a week; 8 working days from Wed 16 to Fri 25 Dec).
2. R-HK-01 and R-HK-10/11 are one piece of work. The upload router answers 503 because `IngestionWriter`, `OriginalFileStore` and `StatementContextProvider` have no implementation.
3. The scanner (#152) and the upload service (#154) are already merged, so Hansika's remaining list is shorter than the 6.25 days the board gave her.
4. Approving A and C needs more than Structuring. POL-UDY-001 needs Udyam evidence ids and POL-SEC-001 needs a NIC-to-sector mapping. Both are UNKNOWN today, and a HARD rule with UNKNOWN blocks.
5. The approval gate never reads `sanctionable` or the amount, so a zero-amount proposal could be approved once its HARD rules pass. Fixed first, in its own PR, reusing E-DEC-006 (no CCR).

## 2. Calendar and gates
| When | What |
|---|---|
| Tue 15 Dec 12:00 | Sathwik: T-FRA-21 setup change (assertion unchanged) |
| Tue 15 Dec 18:00 | Gate G2b, amended: real Intake agent tested with a fake ingest port; the `ctx.ingest` wiring is R-HK-01 (PR #184, DECISIONS_LOG entry 51) |
| Wed 16 Dec | Week 3 planning; every member posts an acknowledgement with an honest estimate |
| Thu 17 Dec | Mentor Connect 11:30 to 12:30 (we present first); mini-sync 18:00 |
| Fri 18 Dec | Gate G3a: PRs open 17:00, reviews 17:00 to 20:00, freeze 20:00, integration to main before 22:00, tag `week3-done` (proposed name) |
| Mon 21 Dec | Week 4 starts; review of the conditional list |
| Tue 22 Dec 18:00 | Status blocks in; numbers for the deck frozen |
| Wed 23 Dec | Week 3 deck and script |
| Thu 24 Dec | Mentor Connect |
| Fri 25 Dec | Gate G4: everything built |
| 26 to 31 Dec | Hardening and the recorded backup demo; 31 Dec last Mentor Connect (whether the live demo is the same event is unconfirmed) |

## 3. Load against capacity (estimates)
| Person | Load before | Change | After |
|---|---|---|---|
| Nikhil | about 11 days against 5.5 to 6 | R-HK-01 ports to Hansika; planner to Sathwik; CCR-005 reads and timeout design to the conditional list; gate fix added (0.5) | about 5.25 |
| Sathwik | parsers 2.0, chaos 1.5, rows of unknown size | planner (about 1.25) | fits if GST-1 and ITR stay unbuilt |
| Hansika | classification, router, upload hardening, OCR (sizes not split) | R-HK-01 ports (about 3.25) | fits, she confirms |
| Rishith | RS-07 2.5, UI rows of unknown size | workaround removal moves to hardening | fits only if the UI rows are about 1 day each |
| Saket | about 3.25 known plus SK-01 to 03 of unknown size | SEC mapping (about 0.75) | tight; LLM items are the cut candidates |
Sizes not seen: W3-RS-01 to 04, W3-SK-01 to 03, W3-HK-03 and 06, W3-SW-03, W2-SW-11. Each owner states them in the acknowledgement.

## 4. Division
| Person | Order |
|---|---|
| Nikhil | 1 Tue 15: G2b, review and merge the gate-fix PR, send the closing message. 2 Wed 16 10:00: planner interface note to Sathwik. 3 Wed 16 to Thu 17 18:00: one generator batch. 4 Thu 17 to Fri 18: Structuring steps 4 to 8, flip the xfails. 5 Fri 18: Tier 1 review of Hansika's store work, freeze, promote. 6 Small items: CCR-007, CODEOWNERS (R-HK-08), kill-point list, merge-script fix, worktree clean-up. |
| Sathwik | 1 Tue 15 12:00: T-FRA-21. 2 Wed 16 to Thu 17 18:00: Structuring planner. 3 Thu 17 to Mon 21: GST-3B and financial-statement parsers. 4 By Tue 22 18:00: R-SW-10 and W3-SW-03 with Saket. 5 Then accuracy report (W2-SW-11) and the chaos suite (W3-SW-02). |
| Hansika | 1 Wed 16: re-run the E-UPL-004 child-runner test a few times. 2 Wed 16 to Thu 17 12:00: migration 0005 note. 3 Wed 16 to Fri 18: the three ports and the `ctx.ingest` hook; PR open Fri 18 17:00, merged by Mon 21 12:00. 4 From Mon 21: classification, evidence router, R-HK-09, upload hardening. |
| Rishith | 1 Tue 15: real-worker API test (G2b). 2 Wed 16 to Fri 18: evidence viewer and audit viewer. 3 Wed 16 to Wed 23: W3-RS-07 parsers. 4 From Mon 21: upload screen, then Credit Risk on parsed documents. 5 ADR 0005 and `layering.md` are first to be cut. |
| Saket | 1 Wed 16 12:00: SEC design note. 2 Thu 17 to Fri 18: sector map in the policy bundle and `case_facts.py`. 3 By Tue 22 18:00: R-SW-10 and W3-SW-03 with Sathwik. 4 Then the LLM items in this order: budgeted `LLMPort` (W3-SK-04), Ollama client and prompt registry, replay, then W3-SK-01 to 03. |

## 5. Moved to the conditional list (decisions)
| Item | Decision | If not built |
|---|---|---|
| CCR-005 reads (W3-NK-02) and removal of Rishith's adapter workarounds (W2-RS-04) | hardening window | the workarounds stay and are documented |
| Timeout design (W3-NK-04) and per-agent timeout (W4-NK-01) | conditional, decision Mon 21 | the 15-minute heartbeat cap is documented as the limit |
| GST-1 and ITR parsers and the ITR/statements reconciliation | not built | the deck says "GST-3B and bank reconciliation only" |
| OCR (W4-HK-01) and extra layouts (W4-HK-02) | not built, decision Mon 21 | "designed, not built"; the demo uses text PDFs |
| Realistic bank narrations (part of W3-NK-03) | only if time, decision Thu 17 | F3 and F4 stay labelled "same-author, synthetic" |

## 6. Handoffs (a ready-by time is a promise to the next person)
| When | Item | From to |
|---|---|---|
| Tue 15, 12:00 | T-FRA-21 setup change PR open | Sathwik to Nikhil |
| Wed 16, 10:00 | Planner interface note (inputs, outputs, tie order) | Nikhil to Sathwik |
| Wed 16, 12:00 | SEC design note (docs-only PR) | Saket to Nikhil |
| Thu 17, 12:00 | Migration 0005 note | Hansika to Nikhil |
| Thu 17, 18:00 | Planner PR open; generator batch merged | Sathwik, Nikhil to Saket |
| Fri 18, 17:00 | All PRs open with check output pasted | everyone to Nikhil |
| Fri 18, 20:00 | Freeze; promotion before 22:00 | Nikhil |
| Mon 21, 12:00 | Hansika's ports merged | Nikhil to Rishith (upload screen) |
| Tue 22, 18:00 | Status blocks; R-SW-10 and W3-SW-03 landed | everyone to Nikhil |

## 7. Rules for everyone
1. Only Nikhil merges. Open a PR to `integration` with the `make check` output pasted in. No force push, no history rewrite, no deleting refs or tags.
2. No Co-Authored-By line and no AI attribution anywhere in the repo or its history.
3. Do not edit another person's files without asking. Contract change: write a CCR first.
4. Late by an hour: say so in the group. Late by a day on a P0 row: a 15-minute call with Nikhil that evening. Never wait silently; use the fallback.
5. Post a status block by 21:00 every day.
6. Claim only what runs. Every deck claim is marked WORKING, STUB or PLANNED.

## 8. Decisions recorded (Nikhil, Mon 14 Dec 2026)
- D-W3-1 Sathwik builds the Structuring planner (pure function); Nikhil owns Structuring and reviews it. If the planner is not in review by Thu 17 18:00, Nikhil takes it back.
- D-W3-2 Hansika builds the R-HK-01 ports (store adapters, file store, context provider, `ctx.ingest` hook); Nikhil reviews as Tier 1. It also clears R-HK-10 and R-HK-11.
- D-W3-3 CCR-005 reads and the timeout design move to the conditional list.
- D-W3-4 GST-1/ITR and OCR stay unbuilt.
- D-W3-5 The approval gate refuses APPROVE on a non-sanctionable or zero-amount proposal, with E-DEC-006 and its own message; no new error code.
- D-W3-6 The NIC-to-sector table lives inside the policy bundle (a `sector_map` key), so the policy hash covers it. This changes the policy hash. No test pins a literal hash and cases pin the hash per run.

## 9. Risks
1. Nikhil is still the bottleneck, now with about 0.5 to 1.0 day of buffer.
2. Hansika's ports are the spine of the live demo's first step. If they slip, the demo uses seeded documents and says so.
3. The planner handoff is a new dependency (fallback in D-W3-1).
4. Saket's LLM items are the most likely to be cut; the demo never depends on a model.
5. The red run on `11a5cdc` (Hansika's child-runner E-UPL-004 test) was never explained.
6. GitGuardian on #154 was never read.

## 10. Not known
Sizes listed in section 3; whether the 31 Dec live demo is a separate event; how the four blocked sector classes map to real NIC codes (Saket's note answers this).
