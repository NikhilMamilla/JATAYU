# Rishith: status blocks (from Mon 7 Dec 2026; newest at the bottom; format in MASTER_PROMPT 13.1)

The three blocks of Sun 6 Dec below were written in BOARD section 9 on PR #92 before that PR merged; they moved here on Mon 7 Dec (MASTER_PROMPT 13.1). Text unchanged.

### Rishith, Sun 6 Dec 2026 21:53 IST
Done:
- W2-RS-01: start-of-session checklist run on `origin/integration` `0c7a8db`; MASTER_PROMPT, my Week-2 prompt and this board read; acknowledgement posted. Estimate confirmed: rows 01, 02, 03, 06, 08 = 5.0 days against 5 available, no buffer; W2-RS-05 (0.5) in the tail on Tue 15 Dec, as in 8.4.
- R-HK-02 answered (table in section 7 updated): **printed summary only; do not count account rows.** `history_months`, `dpd30_12m_count` and `dpd90_24m_count` are taken only from a value the report prints; if the report prints no such value, the field is `None` and the scorecard treats it as missing. Reasons: (1) `BureauReport.field_ev_ids` holds one evidence id per field, so a count over many rows could not cite the rows it counted, which breaks traceability; (2) a count over account rows is a derivation (which accounts, which window, which DPD bucket), and the contract rule is "not printed, never guessed"; (3) deriving `history_months` from the oldest account's open date is the same derivation and is also not allowed. This matches `ingestion.md` line 220 as written. If a later need appears, it comes as a CCR that lets a field cite several rows, not as parser logic. This also fixes the rule for my own W3-RS-07 parsers.
Evidence:
- `make doctor`: `ALL PINNED PACKAGES MATCH`; `uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`
- `make check`: exit 0; `Success: no issues found in 167 source files`; `Contracts: 5 kept, 0 broken.`; `2164 passed, 4 xfailed in 95.70s`
- web: `Test Files 9 passed (9)`, `Tests 59 passed (59)`
In progress:
- W2-RS-02 (real Credit-Risk agent) starts next, on its own branch from `origin/integration`.
Blocked:
- Nothing blocked. W2-RS-02 runs on fixtures with injected fraud counts (labelled as test input) until Sathwik's real Cash-Flow (Tue) and Fraud (Fri) agents land.
Next:
- W2-RS-02 Tue 8 to Wed 9, in review by the Wed 18:00 checkpoint; W2-RS-08 decisions Wed 9; W2-RS-03 decision screen Thu 10 to Fri 11; W2-RS-06 deck Fri 11 before the freeze.
Requests:
- To Nikhil: (1) the scorecard is not yet wired to the agent context or pinned per case; for Week 2 the agent loads `config/scoring/scorecard_v1.yaml` and fails closed unless its hash equals a pinned constant. Please confirm, or say where pinning should live. (2) Signal that the Fraud agent finished for this run: I plan to use "Fraud wrote its one RANGE `BANK_TO_GST_RATIO` metric for this run" (decision A6). Please confirm with Sathwik. (3) Ownership: MASTER_PROMPT 1.3 and `.github/CODEOWNERS` differ on my directories; I follow CODEOWNERS until you say otherwise.
Risks:
- 5.0 days against 5 with no buffer; any slip on W2-RS-02 eats into the decision screen.
- A strict real run stays INCONCLUSIVE until the real Fraud agent lands (Fri 11); the A/B/C grades this week rest on injected fraud counts.
- Saket's real objections (W2-SK-03, Wed) are needed for the decision screen; fallback is the dev-service cases A, B, C.
Not verified:
- Nothing on W2-RS-02 is built or run yet. Browser checks: not run this week.

### Rishith, Sun 6 Dec 2026 22:16 IST
Done:
- W2-RS-02 built ahead of plan on branch `feat/rishith-credit-risk-agent` (commits `a462fb8`, `0e11920`; PR to integration opened by me after this block). Real agent, `IS_STUB = False`: fact table, identity checks (`KYC_MATCH`, `UDYAM_VALID`), pinned scorecard, `RiskAssessment` and findings through `ctx.out`; no LLM. Status IN_REVIEW once the PR is open.
Evidence:
- `make check`: exit 0; `Success: no issues found in 168 source files`; `Contracts: 5 kept, 0 broken.`; `2197 passed, 4 xfailed in 88.08s`. Web: `Test Files 9 passed (9)`, `Tests 59 passed (59)`.
- Acceptance with labelled test input (T-CR-12..14): A grades A with zero fraud counts; C gives exactly A's facts; an injected CRITICAL or HIGH fraud finding caps at E or D and is cited in the cap; missing fraud output gives INCONCLUSIVE (T-CR-16); hash mismatch and invalid scorecard fail closed and write nothing (T-CR-18, 19); same inputs in any order give the same records (T-CR-27); the package imports no LLM, store, ingestion, orchestrator or API module (T-CR-11).
- R4 rerun (`spikes/rishith/r4_scorecard_sanity.py`, hash `83aef9d3e0fd36a7...`): all 18 profiles reproduce their Week 1 grades (A 3, B 3, C 3, D 3, E 4, INCONCLUSIVE 2).
- Real store, scenarios exactly as generated (T-CR-40..43): every record accepted; A and C INCONCLUSIVE; B has no identity documents; rerun writes identical records; audit chain verifies. The orchestrator scenario tests still reach AWAITING_APPROVAL with the real agent registered.
In progress:
- Nothing. Next is W2-RS-08 (decisions, Wed 9) and W2-RS-03 (decision screen, Thu 10).
Blocked:
- No real grade for any scenario until (1) the worker wires the scorecard, (2) the real Cash-Flow and Fraud agents write their metrics, (3) the generator fixes below land. Each has a fallback in the tests, labelled.
Next:
- W2-RS-08 Wed 9; W2-RS-03 Thu 10 to Fri 11; W2-RS-06 deck Fri 11.
Requests:
- To Nikhil (wiring, part of W2-NK-06): at worker start, register `make_run_from_text(<config/scoring/scorecard_v1.yaml text>, pinned_hash=SCORECARD_V1_HASH)` from `saakshya.agents.credit_risk.agent` for CREDIT_RISK. Until then the default `run` writes the identity facts only, no `RiskAssessment`, and reports `SCORECARD_NOT_WIRED`.
- To Nikhil (generator, W2-NK-10 or Week 3): the scenarios' bureau report has `report_kind` UNKNOWN and no `history_months` (so no scenario is ever the applicant's report); the loan application cites no evidence for `applicant_name`, `pan`, `gstin`, `date_of_commencement` (so `KYC_MATCH` cannot be shown); the Udyam number `UDYAM-SYN-0001` fails the portal format (so every scenario raises `UDYAM_INVALID`, `FORMAT`); the GSTIN state code `00` is not a real state code (listed, not decisive). The agent reports all of these honestly; it repairs none.
- To Saket: `case_facts.py` sets `RISK_GRADE_AVAILABLE` true whenever a `RiskAssessment` exists, including grade INCONCLUSIVE. The design (CCR-004 item 3) expects INCONCLUSIVE to block. Please check the grade too.
- To Nikhil and Sathwik: confirm "Fraud finished this run" = the Fraud agent's RANGE `BANK_TO_GST_RATIO` metric exists for the run (A6).
Risks:
- The demo grade depends on three other owners' items above; if the generator fixes slip to Week 3, the Week 2 demo shows INCONCLUSIVE for A, which is correct but not the intended story.
Not verified:
- Date-of-incorporation comparison: PLANNED, not built. The agent has not run under the real worker (G2b, W2-RS-05). Browser checks: not run.

### Rishith, Sun 6 Dec 2026 22:41 IST
Done:
- Nikhil's four answers recorded in my code and design note (branch `feat/rishith-credit-risk-agent`, commit `e7b1a6a`): "Fraud finished" = a RANGE `BANK_TO_GST_RATIO` for the run in any status (new tests T-CR-29, T-CR-30); scorecard wiring waits for his `load_scorecard()` (Wed 9), then I add the one registration line; generator fixes are Sathwik's W2-SW-12 (Fri 11).
- W2-RS-08 prepared, not decided: decision paper `docs/architecture/scoring/W2-RS-08_scorecard_decisions.md` (branch `docs/rishith-scorecard-decisions`, `ba9f4b8`). No scorecard number changed.
- W2-RS-03 built ahead of plan: decision screen, all rules in `web_design.md` section 5 (branch `feat/rishith-decision-screen`, `98f7c52`), plus a 30 s limit on every API call (E-NET-003) so no screen waits forever.
Evidence:
- `make check` exit 0 on each branch: credit-risk branch `2199 passed, 4 xfailed`; the other two `2164 passed, 4 xfailed`; mypy clean; `Contracts: 5 kept, 0 broken.`
- Web on the decision-screen branch: typecheck clean; `Test Files 11 passed (11)`, `Tests 74 passed (74)` (new: T-UI-16, T-UI-20..31).
- W2-RS-08 measurement (dev container): at `min_scored_weight_pct` 80 only R4 profile P12 changes (C to INCONCLUSIVE); any single missing factor still grades; 13 pairs of missing factors stop grading.
In progress:
- W2-RS-03 browser run of the dev cases A, B, C with screenshots: not yet done.
Blocked:
- W2-RS-08 needs Nikhil and Sathwik on Wed 9. The one-line scorecard registration waits for Nikhil's `load_scorecard()`.
Next:
- Browser run of A, B, C and screenshots; W2-RS-08 decision Wed 9 (if 80 is accepted: scorecard 1.1.0, new pinned hash, before or with `load_scorecard()`); W2-RS-06 deck Fri 11.
Requests:
- To Nikhil and Sathwik (W2-RS-08, Wed 9): Q1 accept `min_scored_weight_pct` 80 (proposed); Q2 CRITICAL for an EXACT circular-trading cycle (proposed, Sathwik decides). Details and numbers in the decision paper.
- To Nikhil: if Q1 is accepted, the pinned hash changes; please pin the new `SCORECARD_V1_HASH` in `load_scorecard()`, or land my change first.
Risks:
- The C demo flow relies on the dev services bumping `case_version` after an answer; the real store does not yet (request 5g, Week 3), so on the real store step C.3 will not show the stale refusal.
Not verified:
- Browser run of the decision screen: not run. Screen reader and contrast check: not run (W3-RS-05).

### Rishith, Mon 7 Dec 2026 13:47 IST
Done:
- W2-RS-08 applied: scorecard 1.1.0 (`min_scored_weight_pct` 70 to 80). Branch `feat/rishith-scorecard-1-1-0` (`59d4e19`), PR to integration opened after this block.
  - New `SCORECARD_V1_HASH` `f5d69ba95f5046a9085bf84fdacf0ceb5b6a1614dcba2df03edb88449901fc7a`.
  - T-SCR-44 moved to 80, and T-SCR-44b added.
  - Nikhil's wiring test flips its 70/80 literal; same meaning.
  - T-CR-13b added: A and C score with every factor present.
  - R4 rerun recorded in `spike_verdicts.md`.
- Credit-Risk agent never raises on a failing clock: branch `fix/rishith-credit-risk-clock` (`01f32f4`), with tests T-CR-31 and T-CR-32.
- #92 cleaned: integration merged in. BOARD section 9 holds no block of mine any more; the three Sun 6 Dec blocks are above in this file. BOARD rows W2-RS-01, 02, 03, 08 and R-HK-02 carry their current status.
Evidence:
- Scorecard branch: `make check` exit 0; `Success: no issues found in 183 source files`; `Contracts: 5 kept, 0 broken.`; `2649 passed, 1 xfailed in 110.13s`. Web: `Test Files 11 passed (11)`, `Tests 74 passed (74)`.
- R4 profiles on 1.1.0: only P12 moves (C to INCONCLUSIVE `INSUFFICIENT_DATA`). Distribution: A 3, B 3, C 2, D 3, E 4, INCONCLUSIVE 3. The synthetic-scenario rerun is identical to the 4 Dec one.
- Clock branch:
  - With the fix stashed, the three new cases fail with `OSError: clock broken 98765` raised out of `run`. With the fix, `tests/credit_risk`: `147 passed`.
  - `make check`: `2649 passed, 1 xfailed in 112.32s`.
- Integration baseline today (`5efa2d4`) is 2646 passed, 1 xfailed. [ASSUMPTION] This is inferred from the two branch runs minus their 3 new tests each; it was not run on integration itself.
In progress:
- W2-RS-03 browser run of A, B and C with screenshots: NOT RUN. This session has no browser; steps are written for Rishith to run by hand. The row stays IN_REVIEW.
Blocked:
- Nothing blocked.
Next:
- PR: register `make_run_from_text(load_scorecard().text, pinned_hash=SCORECARD_V1_HASH)` for CREDIT_RISK (decision j). It touches Nikhil's `orchestrator/graph.py` in the same way Policy is registered there. Sathwik's T-FRA-21 strict xfail waits on it.
- Then W2-RS-06 deck (Fri 11), then W2-RS-05 test and fallback (Tue 15).
Requests:
- To Nikhil: review the one-line literal flip in `tests/orchestrator/test_scorecard_wiring.py` in the scorecard 1.1.0 PR. Decision n asked that every test pinning 70 change in that PR.
Risks:
- If the 1.1.0 PR waits, `load_scorecard()` keeps pinning 1.0.0. Nothing breaks; the old threshold just stays live.
Not verified:
- Browser run of the decision screen: not run. Credit-Risk under the real worker: not run (registration PR next).

### Rishith, Mon 7 Dec 2026 14:10 IST
Done:
- W2-RS-03 browser run of A, B and C passed in headless Chrome 158 on the dev stack. Branch `fix/rishith-decision-screen-browser-run` (`52fc69c`); screenshots and run log in `docs/demo/w2-rs-03/`.
  - The run found one bug, fixed in the same PR: Approve stayed disabled after the only open objection was answered, so step C.3 could not happen. New tests T-UI-32 and T-UI-33.
  - The board row stays IN_REVIEW until that PR is merged.
- Correction to the block above: the integration baseline is now verified, no longer an assumption. `make check` on the #92 branch (integration `5efa2d4` plus docs only): `2646 passed, 1 xfailed in 120.14s`.
Evidence:
- Browser run: `RESULT: all three flows passed`.
  - B approve sent from the same browser: `HTTP 409 {"error":{"code":"E-DEC-002",...}}`.
  - C: E-DEC-001 with "Changed: case version 4 to 5", then E-DEC-007, then "Decision recorded".
- `make check`: `2646 passed, 1 xfailed in 111.78s`; mypy `no issues found in 183 source files`; `Contracts: 5 kept, 0 broken.` Web: `Test Files 11 passed (11)`, `Tests 76 passed (76)`.
In progress:
- Nothing.
Blocked:
- Nothing.
Next:
- Credit-Risk registration with `load_scorecard()` (decision j).
- Then W2-RS-06 deck (Fri 11), then W2-RS-05 test and fallback.
Requests:
- None new.
Risks:
- None new.
Not verified:
- The decision screen on the real store or the real worker (W2-RS-05).
- The header line "version 4" after a reload: cosmetic, seen, not fixed.

### Rishith, Mon 7 Dec 2026 14:50 IST
Done:
- Merged today: #115 (scorecard 1.1.0, W2-RS-08), #114 (Credit-Risk clock fix), #118 (W2-RS-03 browser run with its two fixes, T-UI-32 to T-UI-34) and #92 (acknowledgement). W2-RS-01, W2-RS-03 and W2-RS-08 are DONE on the board.
- Credit-Risk registration with `load_scorecard()` (decision j): branch `feat/rishith-credit-risk-registration` (`88f9d08`), integration `906943c` merged in. PR to integration goes up next; it changes Nikhil's `orchestrator/graph.py` in the same way Policy is registered there.
- W2-RS-05 prepared: branch `feat/rishith-real-worker-api-test` (`1a3272a`), stacked on the registration branch.
  - T-API-120 passes for A, B and C through the real worker code.
  - T-API-121 and T-API-122 are strict xfails (`NEEDS_PACKET`).
  - The row is IN_PROGRESS; it finishes when W2-NK-12 lands.
- #99 (W2-SW-12) review written: approve for my Credit-Risk test files, plus one comment nit (T-CR-40 still says 70).
Evidence:
- Registration branch: `make check` `2693 passed, 1 xfailed in 140.62s`, mypy `Success: no issues found in 183 source files`, `Contracts: 5 kept, 0 broken.`
- W2-RS-05 branch: `2696 passed, 5 xfailed in 182.02s`.
- #99 merged locally with integration, registration and the clock fix: no conflicts, `2700 passed, 1 xfailed`.
  - A and C: standard card, 62 points, 65 % weight, INCONCLUSIVE.
  - Per-factor: DPD30_12M, DPD90_24M, UTILISATION and ENQUIRIES are MISSING with 0 evidence ids. That is R-RS-03.
In progress:
- W2-RS-05 (waits on W2-NK-12).
- W2-RS-06 deck draft.
Blocked:
- Nothing blocked.
Next:
- Open the registration and W2-RS-05 PRs.
- W2-RS-06 deck draft to Nikhil by Fri 11 Dec 16:00, refreshed from Friday's status blocks.
- Week 3 rows after the Wed 16 Dec planning.
Requests:
- R-RS-03 to Nikhil: F evidence ids for the four bureau fields in the generator.
- R-RS-04 to Nikhil: a case in AWAITING_APPROVAL with no packet gives 409 `E-API-008`.
Risks:
- Until R-RS-03 lands, the real graph cannot grade A. A graded A in the demo needs the labelled test input from W2-RS-02.
Not verified:
- The registration seen in the browser: not run.
- The real worker as a separate process: not run (W2-NK-12).

### Rishith, Mon 7 Dec 2026 18:16 IST
Done:
- #122 (Credit-Risk registration, decision j): integration `25d73c7` merged in after #107. Pushed `6e6bb79`.
  - The three graph.py edits now sit in #107's `_resolve`, and every #107 change is kept.
  - My first resolution broke Nikhil's two kill-9 tests. They hook `registry.resolve` at Credit Risk, and my selection skipped the registry.
  - Fixed: the registry is asked first, and only its default `run` is swapped for the scored agent. New test T-CR-53 covers it. Nikhil's tests are unchanged.
- #124 (deck, W2-RS-06), draft v0.2 pushed `08a2804`:
  - slides 02, 03, 05 and 08 updated: #80, #81, #84, #107, #116 and #120 are merged;
  - slide 07's 33-of-33 figure checked against Hansika's block of Mon 7 Dec 13:15 and cited;
  - "in review" written into every WORKING line about unmerged code.
- #121 (W2-RS-05), committed `ea4acc5`, **not pushed**: Nikhil's comment says push after #122 merges.
  - The test runs Nikhil's worker entry point: `main.prepare()` then `main.serve(until_idle=True)` (T-API-120).
  - New T-API-123 runs the real `python -m saakshya.orchestrator.main` process on the API's database for A, B and C.
- #99 review checked after its merge:
  - T-CR-24, T-CR-25 and T-CR-40 keep their intent and none is weakened.
  - T-CR-40's values follow `scorecard_v1.yaml` 1.1.0: `BS_GE_750` 20/20 and `VIN_GE_60` 10/10 give 30 of 100, below 80.
  - Review text handed to Rishith to post on the PR. The comment nit (70 to 80) is fixed in #121.
Evidence:
- Integration `25d73c7`: `make check` `2836 passed, 1 xfailed in 248.44s`; mypy `Success: no issues found in 188 source files`; `Contracts: 5 kept, 0 broken.`; web `Tests 78 passed (78)`.
- #122 at `6e6bb79`: `2844 passed, 1 xfailed in 257.92s`.
  - Before the fix, the two kill-9 tests failed (`assert 0 == -<Signals.SIGKILL: 9>`; `TimeoutExpired` after 120 s); on integration alone they gave `2 passed`.
- #122 real graph: A and C INCONCLUSIVE, standard card, 62 points at 65 % weight. DPD30, DPD90, utilisation and enquiries are MISSING with 0 evidence ids (R-RS-03).
- #121 at `ea4acc5`: `2850 passed, 5 xfailed in 298.09s`. `tests/api/test_real_worker.py` + `test_agent_store.py`: `11 passed, 4 xfailed`.
- #124: `2836 passed, 1 xfailed in 252.94s`; build `docs/team/week2_deck.pdf: 11 slides`; all pages rendered and checked by eye.
In progress:
- W2-RS-05: waits on #122's merge (push) and on R-RS-04 (packet checks).
- W2-RS-06: final version Fri 11 Dec.
Blocked:
- T-API-121 and T-API-122: no review packet from the real worker (R-RS-04, open).
Next:
- Push #121 after #122 merges: merge origin/integration, run make check, push once.
- Deck refresh Fri 11 Dec from the 16:00 blocks; every number re-measured on the integration tip.
- Week 3 rows after the Wed 16 Dec planning.
Requests:
- R-RS-03 and R-RS-04 to Nikhil: still OPEN on the board.
Risks:
- If R-RS-04 is not answered by Tue 15 Dec, W2-RS-05 closes with the packet checks as strict xfails, not DONE.
Not verified:
- The review packet through the API on a real-worker case: blocked by R-RS-04.
- The worker process on Windows: T-API-123 is skipped there, as Nikhil's kill-9 tests are.

#### Plan: W2-RS-05 (written Mon 7 Dec 2026; due Tue 15 Dec)
| Part | What | Test, done when |
|---|---|---|
| 1 | In-process path on the real worker loop: `main.prepare()` and `main.serve(until_idle=True)`, no TEST ONLY stand-in | T-API-120 A, B, C pass. DONE in `ea4acc5` |
| 2 | Worker process path: `python -m saakshya.orchestrator.main` on the API's own database file, stopped by SIGTERM | T-API-123 A, B, C pass. DONE in `ea4acc5` |
| 3 | Push #121 after #122 merges: merge origin/integration, run make check, push once | `make check` green on the merged branch; push exit 0 |
| 4 | When R-RS-04 is answered and the packet exists: T-API-121 (packet fields match the store) and T-API-122 (B gets E-DEC-002, reject works) pass | The strict xfails turn into XPASS; remove the markers; `make check` green |

### Rishith, Mon 7 Dec 2026 19:21 IST
Done:
- T-CR-40 for generator 0.3.0: commit `17e8c69` cherry-picked onto Nikhil's `feat/nikhil-bureau-evidence` (#139) as `0cf5a57`, under Nikhil's written exception (that one file, that one branch); nothing else pushed there.
  - New values: 65 points at 65 % weight; still INCONCLUSIVE with `RISK_INCONCLUSIVE`, because the agent alone has no Cash-Flow or Fraud data; the four `NO_EVIDENCE:BUREAU_*` entries gone from `missing`.
  - #137 is to be closed with a pointer to #139. #139 needs a non-author approval and CI green; I do not merge it.
- W2-RS-03: checked the board row; it is DONE (#96, #118). Every point in the decision-screen list has a test on integration: T-UI-20 to T-UI-33 (rules R1 to R12; the four binding values, words for class/severity/status, HARD "can only lead to reject or send back", Approve disabled while blocked, one key per attempt, submit once, stale reload). No new work.
- W2-RS-05 part 4: R-RS-04 is answered as PROPOSED in #132 (open): the API names the reason; not built. T-API-121 and T-API-122 keep their strict xfail markers until Structuring and the CAM Writer write a real packet.
- W2-RS-06: the stale lines Nikhil noted (W2-NK-12 "planned" on slides 02 and 08; the demo-data rule POL-NO-CRITICAL-FRAUD on slide 06, real rule POL-FRD-001) are fixed in #138, with the demo clip.
Evidence:
- #139 with `0cf5a57`: `make check` `2967 passed, 5 xfailed in 292.70s`; mypy `Success: no issues found in 195 source files`; `Contracts: 5 kept, 0 broken.` Focused run: `tests/credit_risk tests/synthetic tests/api/test_real_worker.py` `235 passed, 4 xfailed`.
- #138: `2951 passed, 5 xfailed in 298.75s`; web `Tests 78 passed (78)`.
In progress:
- W2-RS-06 final deck: Fri 11 Dec from the 16:00 status blocks, every number re-measured on the integration tip. With #139 merged, slide 04's risk line changes: A and C grade A through the real graph (97 points, 100 %; simulated before #139 existed).
Blocked:
- T-API-121, T-API-122: no real review packet (Structuring, CAM Writer).
Next:
- Wed 9 Dec 18:00 mini-sync; Fri 11 Dec final deck.
Requests:
- R-RS-04: Nikhil decides on #132's proposal.
Risks:
- If #139 waits, T-CR-40 on integration keeps the 30/30 values; nothing breaks, the two land together.
Not verified:
- The real-graph grade A on Nikhil's real 0.3.0 branch: measured only with my simulation; to re-measure on Friday.

### Rishith, Tue 8 Dec 2026 17:44 IST
Done:
- R-RS-04 (AGREED by Nikhil today: the API says why, the worker does not hold the case) built on `feat/rishith-r-rs-04-review-reason` (`c7bc90f`, pushed; PR to open).
  - `GET /cases/{id}/review` with no packet still answers 409 `E-API-008`. Its `details` now name the reason: `reason` `NO_REVIEW_PACKET`; `missing` `RUN`, or `LOAN_PROPOSAL` and/or `CAM_VERSION`.
  - The case page says it in words. The decision panel (the only place Approve exists) is still not rendered without a packet.
  - No new error code, no `contracts/`, store or OpenAPI change. New tests T-API-124, 125, 126, T-UI-35; no existing assertion edited.
- #139 merged with my T-CR-40 update; #137 closed by Nikhil as superseded.
- #138 (demo clip, deck fixes) checked against integration `c252a0a`: it merges cleanly (`git merge-tree`, no conflicts).
Evidence:
- `make test-module M=api`: `170 passed, 4 xfailed in 31.16s`.
- `make check` on `c7bc90f` (integration `c252a0a` + this commit): `3217 passed, 5 xfailed in 166.34s`; mypy `Success: no issues found in 204 source files`; `Contracts: 5 kept, 0 broken.`; web `Tests 80 passed (80)`.
In progress:
- W2-RS-05: parts 1 and 2 done (#121); the R-RS-04 reason is built (PR above). T-API-121 and T-API-122 stay strict xfails until Structuring and the CAM Writer write a real packet, as the decision says.
- W2-RS-06: final deck Fri 11 Dec from the 16:00 status blocks; every number re-measured on the integration tip. Slide 04 changes now that #139 is merged.
Blocked:
- T-API-121, T-API-122: no real review packet (Structuring, CAM Writer).
Next:
- Wed 9 Dec 18:00 mini-sync: merge integration into my open branches, rerun A, B and C.
- Fri 11 Dec: final deck.
- Tue 15 Dec: close W2-RS-05; strict xfails stay if there is still no packet.
Requests:
- R-NK-02 is OPEN on the board (due Fri 11) while W2-RS-07, the row that does it, is CUT to Week 3. I follow the row. Note for Week 3: ADR number 0004 is now taken by Nikhil's `0004-no-checkpointer-or-interrupt-in-the-week-2-graph.md`, so the SQLite and evidence-id ADRs need new numbers.
Risks:
- None new.
Not verified:
- The new reason line in a real browser: covered by T-UI-35 (unit) only; it goes into the Friday browser run.

### Rishith, Tue 8 Dec 2026 20:35 IST
Done:
- Stale rule id (Saket's report): POL-NO-CRITICAL-FRAUD replaced by POL-FRD-001 (HARD, `FRAUD_CRITICAL_COUNT == 0`) in `DEMO_SCRIPT.md`, `w2-rs-03/README.md`, `w2-rs-06/README.md`, `week2_deck.md` (PDF rebuilt, 11 slides) and `browser_run_w2_rs_03.ps1` (its text check now expects POL-FRD-001, as the demo data does since #143). The 7 Dec screenshot and clip predate #143; their READMEs say so, and they are taken again in the Fri 11 Dec browser run.
- #138: merged origin/integration `c2ff03b` (merge commit `3f9b5b1`), the fix on top (`e0616a9`), pushed once. Needs a non-author review.
- A, B and C re-measured through the real graph (shipped policy, pinned scorecard 1.1.0, in-memory store, `orchestrator.lifecycle.start_and_run`) on integration `c2ff03b`.
Evidence (real output):
- A: `grade=A points=97/100 weight=100% thin_file=False`, no caps; all 11 standard-card factors OK with evidence ids (bureau score 20/20, DPD30 15/15, DPD90 10/10, utilisation 5/5, enquiries 5/5, vintage 10/10, ABB 7/10, bounces 10/10, cash share 5/5, DSCR 5/5, bank-to-GST 5/5). `POL-RSK-001 PASS value='true'`, `POL-FRD-001 PASS value='0'`.
- C: the same as A (`grade=A points=97/100 weight=100%`); `POL-RSK-001 PASS`, `POL-FRD-001 PASS`.
- B: thin-file card, `grade=INCONCLUSIVE points=44/100 weight=70%` (vintage and DSCR MISSING); `POL-RSK-001 FAIL value='false'`, `POL-FRD-001 FAIL value='1'`, `POL-REC-001 FAIL`.
- All three end AWAITING_APPROVAL (no proposal and no CAM yet; the API names that since #159).
- `make check` on #138 at `e0616a9`: `3276 passed, 5 xfailed in 441.88s`; mypy `Success: no issues found in 205 source files`; `Contracts: 5 kept, 0 broken.`; web `Tests 80 passed (80)`.

**Why POL-RSK-001 FAILs on clean A in Saket's probe (for Nikhil):** his base, not the scorecard and not a missing input on integration. POL-RSK-001 reads `RISK_GRADE_AVAILABLE`, which is false when the grade is INCONCLUSIVE (`agents/policy/case_facts.py`). Before #139 (generator 0.3.0, merged Tue 8 Dec 10:46 IST), the bureau report's DPD30, DPD90, utilisation and enquiry counts had no evidence ids, so those four factors were MISSING. The same script on `8af348d` (the first parent of the #139 merge) prints, for A: `grade=INCONCLUSIVE points=62/100 weight=65%`, the four bureau factors `MISSING 0/15, 0/10, 0/5, 0/5 ev=0`, and `POL-RSK-001 FAIL value='false'`. On `c2ff03b` the same script prints `grade=A points=97/100 weight=100%` and `POL-RSK-001 PASS value='true'`. `feat/saket-fact-units` (#141, where the probe note was written) does not contain #139. So the FAIL was R-RS-03's gap, which #139 closed. On B the FAIL is correct: the thin-file card scores 70 %, under `min_scored_weight_pct` 80.

In progress:
- W2-RS-05: T-API-121 and T-API-122 stay strict xfails until Saket's SK-05 (Structuring and CAM Writer packet) is on integration; markers come out in the same PR that proves them, assertions unchanged.
- W2-RS-06: final deck Fri 11 Dec. Slide 04 now has real numbers to use: A and C grade A at 97/100 through the real graph.
Next:
- Wed 9 Dec 18:00 mini-sync: merge integration into open branches, rerun A, B and C, write the numbers.
- Fri 11 Dec: final deck and browser run (no-packet reason line, a NEEDS_DOCS case, A, B, C).
Risks:
- POL-BUR-002 (SOFT) FAILs on A and C: `BUREAU_AGE_DAYS` 321 against the 90-day limit. It does not block approval (SOFT), but the demo will show it; the bureau report date in the generator is the cause. Flagged to Nikhil (generator owner); not changed here.
Not verified:
- A, B, C through the worker process on this tip (only `start_and_run` in process today); the browser on these cases.

### Rishith, Wed 9 Dec 2026 16:20 IST
Done:
- Week 2 re-measured on integration after #164 (real Challenger), #165 (bureau date), #131 and #146 (real Intake, NEEDS_DOCS), #147 (CFADS) and #168 (real CAM Writer). Nikhil confirmed the A and C values and the wording below (Wed 9 Dec).
- Two browser runs (headless Chrome 158, `aed8c7d` code, 09:00 UTC):
  - DEV ONLY demo cases (they have a packet): `RESULT: all three flows passed`. Screenshots in `docs/demo/w2-rs-03/` replaced, same names; demo clip rebuilt from this run (14 frames, 50.2 s).
  - Cases the real worker completed (store mode): `RESULT: A, B and C passed`. New script `spikes/rishith/browser_run_w2_real_worker.ps1`; screenshots and log in `docs/demo/w2-rs-03/real-worker/`.
- Demo and deck now match the measurements: `DEMO_SCRIPT.md` (new section 7, real-worker cases), both demo READMEs, deck draft v0.3 (PDF rebuilt, 11 slides). No line says A can be approved through the real pipeline.
- Nothing to fix in the code: Nikhil's decision.
Evidence (real output):

| | A | B | C |
|---|---|---|---|
| State (real graph, `b65e59f`) | AWAITING_APPROVAL | AWAITING_APPROVAL | AWAITING_APPROVAL |
| Credit Risk | grade A, 97/100, weight 100 % | INCONCLUSIVE, 44/100, weight 70 %, thin file | grade A, 97/100, weight 100 % |
| OPEN objections | 5, all HARD: CHK_POLICY_HARD for POL-AMT-001, POL-DSCR-001, POL-SEC-001, POL-TEN-001, POL-UDY-001 | 21: CHK_POLICY_HARD x9 (AMT, DSCR, FRD, KYC, RSK, SEC, TEN, UDY, VIN), CHK_AGENT_INCONCLUSIVE (DSCR, HARD), CHK_CRITICAL_FINDING (CIRCULAR_TRADING, OVERRIDABLE), CHK_MISSING_MONTHS x10 | same as A |
| Policy FAIL / UNKNOWN | UNKNOWN: HARD AMT, DSCR, SEC, TEN, UDY; SOFT CON | FAIL: FRD, RSK (HARD), REC (SOFT); UNKNOWN: HARD AMT, DSCR, KYC, SEC, TEN, UDY, VIN; SOFT BUR-001, BUR-002, CON | same as A |
| POL-BUR-002 | PASS (12 days) | UNKNOWN | PASS (12 days) |
| CamVersion | v1, 19 sentences, insufficient_evidence False, 8 "was not available" | v1, 29 sentences, insufficient_evidence False, 14 "was not available" | same as A |
| LoanProposal | none | none | none |
| Browser, real worker | "No review packet yet: this run has no loan proposal, so there is nothing to approve."; no Approve; `GET /review` 409 E-API-008 `missing` LOAN_PROPOSAL; APPROVE sent anyway 409 E-DEC-001 | same | same |

- B through the real worker (`main.prepare` and `main.serve`, shipped policy hash `c507db42…`, pinned on the run): the same 21 objections, including the 9 CHK_POLICY_HARD. Saket's run with the test bundle saw the same nine, so the two runs agree.
- APPROVE through the real worker today: E-DEC-001 on A, B and C (no proposal, so the binding hashes cannot match). E-DEC-002 needs a proposal: it shows on the demo case B (run log: `HTTP 409 E-DEC-002`) and at the store level on B (Saket's T-LLM-HARD-08). E-DEC-002 reads on screen "There is an open objection. Answer or resolve it before approving." (`web/src/errors.ts`).
- Baseline on `b65e59f`: `tests/api tests/scoring tests/credit_risk` `475 passed, 4 xfailed in 87.16s`; web `Tests 80 passed (80)`. T-API-124 passes with #168's expectation (`missing` LOAN_PROPOSAL); no objection to that change.
- Full checks on this branch (integration `054aa22` + these docs): `make check` `3447 passed, 5 xfailed in 555.56s` (the five: T-API-121 for A, B and C, T-API-122, T-FRA-21); ruff `All checks passed!`, `603 files already formatted`; mypy `Success: no issues found in 210 source files`; `Contracts: 5 kept, 0 broken.`; web `Test Files 12 passed (12)`, `Tests 80 passed (80)`. Afterwards only the deck text and PDF changed (these numbers filled in); no code changed after the check.
In progress:
- W2-RS-05, PARTIAL: A, B and C reach AWAITING_APPROVAL through the real worker (T-API-120 in process, T-API-123 as a process); the API names the missing proposal (T-API-124). T-API-121 and T-API-122 need a `LoanProposal`, which Structuring writes in Week 3 (W3-NK-01). Their strict xfail markers come out in the PR that proves them, assertions unchanged; not before.
- W2-RS-06: draft v0.3 in this PR; final v1.0 Fri 11 Dec from the 16:00 status blocks.
Blocked:
- T-API-121, T-API-122: no LoanProposal until Structuring (W3-NK-01).
Next:
- Wed 9 Dec 18:00 mini-sync: merge integration, rerun A, B and C.
- Fri 11 Dec: deck v1.0; browser run with a NEEDS_DOCS case.
Requests:
- R-NK-03 (`docs/weekly/slides/outline_week1.md` line 31): not changed here. The slides README marks that file as Nikhil's outline, read only for Rishith, and line 31 today is the contracts-freeze sentence; Nikhil to say which statement is stale and who edits it.
Risks:
- The demo approvals run on DEV ONLY demo data; the real path is refused on every case until Structuring lands. The demo script and deck say this on every step that approves.
Not verified:
- A NEEDS_DOCS case in the browser (Friday run).
- The browser on the long-running worker process (run 2 used `main.serve` until idle in a one-off container).
- The deck PDF read page by page: only the build's overflow and tag checks ran.

### Rishith, Thu 10 Dec 2026 11:10 IST (final Week 2)
Started from `origin/integration` `1c1989b` (branch `docs/rishith-week2-final`). No change under `src/`, `tests/` or `contracts/`. PR numbers and merge times (IST) are from `git log origin/integration --merges`; `gh` is not installed here.

Done:
- W2-RS-01 checklist, acknowledgement, R-HK-02 answer: #92, Mon 7 Dec 14:29.
- W2-RS-02 real Credit-Risk agent: #93, Sun 6 Dec 22:56; clock fix #114, Mon 7 Dec 14:27; registered with the scorecard #122, Mon 7 Dec 18:10.
- W2-RS-03 decision screen: #96, Sun 6 Dec 22:57; browser run and fix #118, Mon 7 Dec 14:41.
- W2-RS-06 deck and demo clip: #124, Mon 7 Dec 18:28; #138, Tue 8 Dec 20:10; v0.3 #174, Wed 9 Dec 18:45. v1.0 in this PR: built from the four owners' final blocks (Nikhil's read on `docs/nikhil-week2-final` at `e5990a4`, not merged yet), 12 slides, read page by page.
- W2-RS-08 scorecard decisions: #97, Sun 6 Dec 22:57; scorecard 1.1.0 #115, Mon 7 Dec 14:19.
- R-RS-04, the API names the missing review-packet part: #159, Tue 8 Dec 18:23.

Partial:
- W2-RS-05 API on a real-worker case: #121, Mon 7 Dec 18:39. A, B and C reach AWAITING_APPROVAL through the real worker (T-API-120, T-API-123). T-API-121 and T-API-122 need a `LoanProposal`.

Evidence (all on `1c1989b`, Thu 10 Dec):
- `docker compose -f docker/docker-compose.yml run --rm -T dev make check`, run alone, exit 0: "All checks passed!", "616 files already formatted", "Success: no issues found in 215 source files", "Contracts: 5 kept, 0 broken.", "3576 passed, 5 xfailed in 333.79s". The five: T-API-121 for A, B and C, T-API-122, T-FRA-21. Same as Nikhil's last run.
- `pytest -q tests/api tests/scoring tests/credit_risk`: "497 passed, 4 xfailed in 46.17s". It was 475 on Wed 9 Dec; the 22 more are the new `tests/api/test_uploads_router.py` (#154).
- Web: `Test Files 12 passed (12)`, `Tests 80 passed (80)`.
- A, B and C through the real graph (shipped policy, scorecard 1.1.0). No number moved since #174:

| | A | B | C |
|---|---|---|---|
| Credit Risk | grade A, 97/100, weight 100 % | INCONCLUSIVE, 44/100, weight 70 %, thin file | grade A, 97/100, weight 100 % |
| OPEN objections | 5, all HARD CHK_POLICY_HARD: AMT, DSCR, SEC, TEN, UDY | 21: CHK_POLICY_HARD x9 (AMT, DSCR, FRD, KYC, RSK, SEC, TEN, UDY, VIN), CHK_AGENT_INCONCLUSIVE (HARD), CHK_CRITICAL_FINDING (OVERRIDABLE), CHK_MISSING_MONTHS x10 | same as A |
| Policy FAIL | none | FRD, RSK (HARD), REC (SOFT) | none |
| Policy UNKNOWN | HARD AMT, DSCR, SEC, TEN, UDY; SOFT CON | HARD AMT, DSCR, KYC, SEC, TEN, UDY, VIN; SOFT BUR-001, BUR-002, CON | same as A |
| CamVersion | v1, 19 sentences, insufficient_evidence False | v1, 29 sentences, insufficient_evidence False | same as A |
| LoanProposal | none | none | none |

- Browser, cases the real worker completed (`spikes/rishith/browser_run_w2_real_worker.ps1`, headless Chrome 158, 05:36 UTC; log in `docs/demo/w2-rs-03/real-worker/run_log.txt`):
  - "RESULT: A, B and C passed (no packet, reason line names the proposal, no Approve, APPROVE refused)"
  - A, B and C each: "GET /review 409 E-API-008, reason NO_REVIEW_PACKET, missing LOAN_PROPOSAL" and "APPROVE refused: HTTP 409 E-DEC-001".
  - "RESULT: NEEDS_DOCS case passed (Needs documents, never Awaiting approval, no Approve, APPROVE refused)". The case (CASE-RW-N) is scenario A seeded without its bank statement. The page shows "Needs documents" and "No review packet yet: this run has no loan proposal and no CAM, so there is nothing to approve."; it does not name the missing document.
- DEV ONLY demo-case run: not run again. `web/` and `dev_services.py` have no change since the Wed 9 Dec run (`git diff aed8c7d 1c1989b`).
- E-DEC-001 and E-DEC-002 are both right, in different setups: the real worker has no proposal, so APPROVE gets E-DEC-001; #133 and T-LLM-HARD-08 add a test proposal, so B's open HARD objections give E-DEC-002. The deck says which is which.

Moved to Week 3 (Nikhil's decision, not started):
- ADR 0005 and `docs/architecture/layering.md` (W2-RS-07).
- W2-RS-04, adapter workarounds, after W3-NK-02.
- T-API-121 and T-API-122, with Structuring (W3-NK-01); both stay strict xfail, assertions unchanged.

Blocked:
- T-API-121 and T-API-122: no `LoanProposal` until Structuring.

Requests:
- Nikhil: BOARD row R-RS-04 still says "not built yet"; it is built (#159). Not my cell, so not edited.
- Nikhil: a NEEDS_DOCS page that names the missing document would need an API and web change; Week 3, if wanted.

Risks:
- The demo approvals run on DEV ONLY data. The real path cannot approve a case until Structuring lands; the deck and the demo script say so.
- Each owner has not yet confirmed the wording of their slide.

Not verified:
- The DEV ONLY demo-case run and the demo clip on `1c1989b` (reason above).
- The long-running worker process in the browser: the run used `main.serve` until idle in a one-off container.
- `make check` on this branch's own head: it differs from `1c1989b` only in documents, images and one PowerShell script.
- CI on this PR.

Final verdict:
- W2-RS-01 DONE (#92)
- W2-RS-02 DONE (#93, #114, #122)
- W2-RS-03 DONE (#96, #118)
- W2-RS-04 MOVED (Week 3)
- W2-RS-05 PARTIAL (#121; T-API-121 and T-API-122 wait for a proposal)
- W2-RS-06 DONE (#124, #138, #174; v1.0 in this PR)
- W2-RS-07 MOVED (Week 3)
- W2-RS-08 DONE (#97, #115)

### Rishith, Tue 15 Dec 2026 11:00 IST (Week 3 acknowledgement)
Rishith: API, web, Credit Risk; Week 3 rows W2-RS-05 (G2b), W3-RS-02, W3-RS-04, W3-RS-07, W3-RS-03, W3-RS-01, W2-RS-07.

Start-of-session checklist (MASTER_PROMPT 6.1):
- Fresh clone after the history cleanup. The old clone was renamed, not deleted, and its unpushed work saved as patches outside the repository. Every branch is cut from `origin/integration`.
- `make doctor`: "ALL PINNED PACKAGES MATCH"; uv.lock sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`.
- `make check` on `06cb708`: "All checks passed!", "625 files already formatted", "Success: no issues found in 215 source files", "Contracts: 5 kept, 0 broken.", "3586 passed, 5 xfailed in 485.27s".

Work list (subtasks of at most half a day; riskiest or most blocking first inside each row):

| Row | Subtask | Acceptance test | Depends on | Most likely way it goes wrong | Days |
|---|---|---|---|---|---|
| 1 G2b (W2-RS-05) | T-API-127 (A, B, C) and T-API-128 in `tests/api/test_real_worker.py`; PR by 16:00 | APPROVE refused E-DEC-001 and audited, case stays at the gate, open HARD objections stored (B: POL-FRD-001 FAIL); no-statement case stops at NEEDS_DOCS | nothing | they describe today's stubs, so they change in the Structuring PR that flips T-API-121 | 0.5 |
| 2 Audit viewer (W3-RS-04) | Admin screen over `GET /audit` and `GET /audit/verify` | vitest: events listed, chain result shown in words, empty and error states, non-admin gets no screen; browser screenshots | nothing (both endpoints exist) | the list endpoint's paging and filters do not fit a screen; then the screen shows the latest page and says so | 1.0 |
| 2 Evidence viewer (W3-RS-02) | (a) the API read; (b) panel behind every evidence chip; (c) empty, error and "not found" states | vitest per state; the document, page and field shown for each id, as plain text | nothing (stale line removed Tue 22 Dec: the read is `GET /api/v1/cases/{case_id}/evidence/{ev_id}` in `routers/cases.py`, #211; decision 81) | none left: DONE (#211) | 1.5 |
| 3 Parsers (W3-RS-07) | Udyam first: renderer, `parse.py`, report model, conversion, tests; then KYC, bureau, loan application | each parser on its generated PDF gives the seeded facts for A, B and C, with field evidence ids; a mangled file gives a finding or a refusal, never a repaired value; look-alike characters rejected | `PARSER_GUIDE.md`; Hansika adds the three shared wires; CODEOWNERS (R-HK-08) | the generated fields and the seeded fixture disagree (names, formats); found per field and reported, never "fixed" in the parser | 3.25 |
| 4 Upload screen (W3-RS-03) | Screen on the upload router; OCR wording function (T-UI-15); password prompt with the 3-attempt count | vitest per state; a browser upload on the dev stack | Hansika's ports merged (planned Mon 21 12:00) | ports late, so the screen ships against a stubbed client, labelled | 1.0 |
| 4 Credit Risk on parsed docs (W3-RS-01) | Read the parsed KYC, Udyam, bureau and application data; remove the fixture reads | A, B, C grades unchanged through the real graph | the four parsers; `ctx.ingest` (R-HK-01) | parsed and seeded data differ, so a grade moves; explained value by value | 0.5 |
| 5 W2-RS-07 | ADR 0005, `layering.md`, setup line | docs PR merged | nothing | cut first | 0.5 |

Progress when posted: row 1 pushed (`test/rishith-real-worker-decision`, PR text ready); the audit viewer is built and in its final check (`feat/rishith-audit-viewer`).

Estimate: about 8.25 days of work against about 7 working days (Tue 15 to Wed 23 Dec). Proposed cuts, in this order: W2-RS-07 (0.5, to the hardening window, as planned); then W3-RS-01 (0.5, the plan already says Week 3 to 4); then the loan-application parser if the first three run late.

Top risks (stale line removed Tue 22 Dec: the read is `GET /api/v1/cases/{case_id}/evidence/{ev_id}` in `routers/cases.py`, #211; decision 81):
1. Parsed facts must equal the seeded ones for A, B and C. Any generator mismatch is found per field and reported, not patched.
2. The parser folders are still owned by Hansika in CODEOWNERS (R-HK-08 open), and the shared wires in `child/` and `service.py` are hers.

Needs from Nikhil:
- Evidence read: ruled option (a) on Tue 15 Dec and built in #211; no evidence router is needed (decision 81).
- REJECT and SEND_BACK on a real-worker case: the decision gate's freshness check needs a proposal for every decision kind, so with no proposal an officer cannot reject either (measured on a real-worker case A: REJECT gives 409 E-DEC-001). Keep this (Structuring will fix it), or allow REJECT without a proposal? Recommendation: keep it for Week 3 and say so in the demo; not my file (store).
- R-HK-08 (CODEOWNERS for my parser folders) before my first parser PR.

### Rishith, Tue 15 Dec 2026 12:30 IST
(Corrected the same day after Nikhil's review: this block first said "Done" for pushed work, but DONE means merged and
none of this is merged, so the heading is now IN_REVIEW; and it said the Udyam PR opens after R-HK-08, but #210 was
already open, so "Next" and "Requests" now say so. PR numbers #210 and #211 added; nothing else changed.)
IN_REVIEW (pushed, not merged):
- Nikhil's rulings (Tue 15 Dec) applied: (1) evidence read built as option (a); (2) REJECT with no proposal stays E-DEC-001 for Week 3 and is said in the demo (below); (3) cut order W2-RS-07, W3-RS-01, loan-application parser; (4) parser PRs wait for R-HK-08.
- W2-RS-05 (G2b): #199 (T-API-127, T-API-128).
- W3-RS-04 audit viewer: #206 (`feat/rishith-audit-viewer`, `4beb109`).
- W3-RS-02 evidence read and viewer: #211 (`feat/rishith-evidence-viewer`, `e243c26`). `GET /cases/{case_id}/evidence/{ev_id}` in the cases router: same authorisation as the case read; an unknown case, an unknown id and another case's id are the same 404 E-API-005; malformed id 422; no audit row; no store or contract change. The case page's evidence chips open a panel (document, page and row, kind, how it was read, confidence as a plain number, run, excerpt as plain text; loading, not-in-this-case, error and retry states). The route is under `/cases/...`, so it does not collide with W3-HK-06's `/evidence/*`.
- W3-RS-07 parsers, all four built (renderer, parser, strict report, conversion with kind-F evidence ids; ASCII only, nothing repaired): Udyam `a02ec97` (#210), bureau `42afdd6` (#209), KYC `bd09029` (#208), loan application `8a4b4d3`. Udyam, bureau and KYC have `origin/integration` (45de7c4, with #198) merged in by a merge commit.
- W2-RS-07 (docs): `docs/rishith-adr-0005-layering` (`75fbf81`): ADR 0005 (proposed), `docs/architecture/layering.md`, two SETUP troubleshooting rows.
Evidence:
- `make check` exit 0 on each branch before push: KYC 3636 passed; evidence viewer (base cbe62c2) 3602 passed; loan application 3657 passed; docs 3586 passed; Udyam 3697 and bureau 3669 passed (base 06cb708); 5 xfailed each; "Contracts: 5 kept, 0 broken."
- After the integration merge: Udyam, bureau and KYC ruff, format and mypy clean; `pytest tests/ingestion tests/synthetic` 1072, 1044 and 1011 passed (KYC merge `bd09029`).
- Evidence viewer: T-API-131..136 (T-API-135 seeds a real evidence row in the store); vitest T-UI-41..47, web 89 passed, `tsc` clean; OpenAPI snapshot diff is additive (`EvidenceView` and the new path). Browser run on the DEV ONLY demo stack: "RESULT: evidence viewer passed"; screenshots in `docs/demo/w3-rs-02/`; no dev password in any file.
In progress:
- Nothing being built; every Week 3 row that depends only on me is pushed.
Blocked:
- W3-RS-03 upload screen: Hansika's upload ports (planned Mon 21 12:00).
- W3-RS-01 Credit Risk on parsed documents: needs the parsers merged and `ctx.ingest` (R-HK-01); second in the cut order.
- Parser wiring (child task, `results.py`, service branch) is Hansika's.
Next:
- Open the evidence-viewer PR (opened: #211). The Udyam PR is already open (#210). The loan-application and docs (ADR 0005) PRs open on Wednesday, after review of the open ones (Nikhil, Tue 15 Dec). Then W3-RS-03.
Requests:
- To Nikhil: R-HK-08 (CODEOWNERS for my parser folders). The KYC, bureau and Udyam parser PRs (#208, #209, #210) are already open; please treat them as waiting for R-HK-08, as ruled.
- Demo note: with no proposal on a real-worker case, REJECT and SEND_BACK are also refused (409 E-DEC-001). Kept for Week 3 as ruled; the demo says so.
Risks:
- Parsed facts versus the seeded fixtures for A, B and C are checked only when W3-RS-01 reads the parsed data; any difference is reported per field, never patched in a parser.
- In dev mode every evidence excerpt is a DEV ONLY line, because no document is stored there; real excerpts depend on the worker writing evidence rows.
Not verified:
- The evidence panel's 404, error and hostile-excerpt states in a browser (vitest only).
- The four parsers inside the real worker (no wiring yet).

### Rishith, Tue 15 Dec 2026 18:15 IST (day's status block; refreshed at 21:00 only if something changes)
DONE (merged): #199 (W2-RS-05 G2b real-worker decision test), #200 (Week 3 acknowledgement and the 12:30 block), #206 (W3-RS-04 audit viewer), #217 (W2-RS-07 ADR 0005, `layering.md`, SETUP rows), #211 (W3-RS-02 evidence read and viewer, `584a405`; check green on `8165c31`) and #210 (W3-RS-07 Udyam parser, `737ad1d`; check green on `57bd1ac`). Also merged: Nikhil's #226 (R-HK-08, CODEOWNERS for my parser folders).
Everything else below is IN_REVIEW (pushed, not merged) or local.

Open PRs, all IN_REVIEW. The label-matching follow-up is done in each, the GitHub check is green on each head, and each waits only on Hansika's review (ingestion tree):
| PR | Row | Head | Waits for |
|---|---|---|---|
| #208 | W3-RS-07 KYC parser | `7c09a76` | Hansika's review |
| #209 | W3-RS-07 bureau parser | `2d513e9` | Hansika's review |
| #219 | W3-RS-07 loan-application parser | `b5acfb9` | Hansika's review |

#210's red check (fixed, then merged): the check failed on the PR merge with `integration`, not on the head itself. The generator batch (#222) gave scenario A a NIC code, so T-UDR-03's assumption `A.nic_code is None` failed. On `integration`, scenarios A, B and C fill all six Udyam fields, so no scenario field could take its place. Fix `57bd1ac` (one test file): T-UDR-03 now sets each of the six fields to None on a copy of A's record and checks that the field is not printed. On the merge with `integration`, `tests/ingestion` and `tests/synthetic` 1318 passed. `grep "nic_code is None" tests/` on #208, #209 and #219 (heads and merges with `integration`) finds only `tests/contracts/test_parsed.py:275`. That line checks the contract default, not scenario data, so it was left unchanged.

Not opened as PRs (no new PRs today, as asked):
- W3-RS-03 upload screen: branch `feat/rishith-upload-screen`, **local only, not pushed**. It is built against a stubbed client (`StubUploadClient`) and labelled STUB in the code, on screen and in the drafted PR text. My earlier "upload branches" wording was wrong: nothing for the upload screen is pushed. `integration` `982d626` is now merged into it locally (`a4e82d9`, a normal merge commit). The conflicts in `App.tsx`, `client.ts`, `types.ts` and `web_design.md` were resolved by keeping both sides (upload plus the evidence and audit viewers). `schema.d.ts` is `integration`'s version, which `npm run gen:api` reproduces exactly. Web `tsc` clean, vitest 16 files and 119 tests passed. It stays STUB: the upload routes exist and `ingestion_wiring.py` can build an `UploadService` (#245, #252), but nothing in the API app sets `app.state.upload_service`, so the routes answer 503 in every stack.
- This block and the corrections asked for in #200: branch `docs/rishith-status-tue15` (no PR). #200 merged before the corrections went in. On this branch, the 12:30 block now says IN_REVIEW instead of "Done" and says the Udyam PR (#210) was already open. `integration` `982d626` is merged into this branch (`6c007c4`).
- The Week 3 demo-script notes, rewritten against `integration` `982d626`, are on this branch. The no-proposal E-DEC-001 ruling now applies only to a case that stops before Structuring (CASE-RW-N, row 7.7), because step 8 gives A, B and C a proposal. The evidence and audit viewers (#211, #206) are marked merged, but not yet re-run in a browser on `integration`. The notes say plainly that the parsers are tested only on our own synthetic layouts and are not called by the orchestrator. Upload is marked as not in the demo (the API answers 503). The notes also give the scorecard answer for a judge: B 92 points is grade E because of the knock-out CAP_CRITICAL_FRAUD (`config/scoring/scorecard_v1.yaml` lines 32 to 38).

Review comments: none on #208, #209 or #219 (or on the merged #206, #210, #211 and #217) at 18:00, so none is unanswered.

Work done today, beyond the PRs above:
- Label rule (review follow-up 3), one commit per parser PR, done without waiting for Hansika's review, as asked. A label or title with any non-ASCII character is refused: the line is ignored, never read. An ASCII label must match the printed label exactly, in lowercase, with no `.lower()` folding and no stripping of invisible characters. Values are unchanged. Tests at function level and parser level cover the Kelvin sign U+212A, a zero-width space inside a label and a Cyrillic "а" inside a label. KYC also has a Kelvin-sign title test (the old key accepted that title). `parse.py` keeps 100% line and branch coverage. Removing the ASCII check makes 4 tests fail in Udyam, 4 in bureau, 5 in KYC and 4 in loan application.
- Synthetic layouts only (follow-up 4): every parser PR text says plainly that the parsers are tested on our own synthetic layouts, not on real documents, and are not wired into the worker. The demo script says the same.
- W3-RS-03 upload screen on the STUB client. The browser run passed on the STUB client (`docs/demo/w3-rs-03/` on the local branch). It has not been run against the real upload service.
Evidence:
- Since the 11:26 rule, small PRs rely on the GitHub check on the exact head; I have stopped the local `make check` queue. Focused runs on each label commit: ruff and lint clean; label and parse tests: Udyam 101 passed, bureau 76, KYC 45, loan application 58. #210 fix: see above.
- #208, #209 and #219 merge cleanly with `integration` `982d626` (checked with `git merge-tree`; no branch changed). On each merged tree, `tests/ingestion`, `tests/synthetic` and `tests/contracts` (unit markers) pass: KYC 2211, bureau 2243, loan application 2231. So the #210 kind of failure is not waiting in them today.
- Upload screen (local): web `tsc` clean, vitest 101 passed (T-UI-48..55 new). Three mutations each fail a test: not clearing the password field, checking a 4th password, and ignoring a refused chunk acknowledgement. No dev password in any file.
In progress:
- Nothing being built.
Blocked:
- W3-RS-01 Credit Risk on parsed documents: needs the parsers merged and wired (R-HK-01).
Next:
- Answer any review comment on #208, #209 and #219 the same day it comes.
- Wednesday, upload screen (order 2): merge `origin/integration` into `feat/rishith-upload-screen` again (first done locally tonight, `a4e82d9`), regenerate `web/src/api/schema.d.ts`, run web `tsc` and vitest, and report. Only after that: push it and open its PR, base `integration`, labelled STUB everywhere.
- #208, #209 and #219 are not changed or rebased.
- Re-run the evidence and audit viewers in a browser on `integration` before the demo shows them.
Requests:
- To Nikhil: none open.
- To Hansika (FYI, for W3-RS-03): the API app does not set `app.state.upload_service`; `upload_service_from_env` in `ingestion_wiring.py` is not called anywhere, so the upload routes answer 503. The upload screen stays STUB until that is wired.
- To Hansika: review of #208, #209 and #219 (ingestion tree).
Risks:
- The parsers read only our own "Label : value" layouts; a real document's layout is expected to be refused, not read.
- `web/src/api/schema.d.ts` changed on `integration` with #211 and #239 (64 to 65 error codes). The upload branch now carries `integration`'s version (merged locally). If `integration` changes the file again before its PR opens, merge again and check `gen:api`.
Not verified:
- The upload screen against the real upload router.
- The parsers inside the real worker (not wired).

### Rishith, Wed 16 Dec 2026 14:30 IST (day's status block; refreshed at 21:00 only if something changes)
DONE (merged): #266 (Tue status block and the Week 3 demo-script notes; check green on `da648b3`). Earlier: #199, #200, #206, #210, #211, #217, #257.
Everything else below is IN_REVIEW (pushed, not merged).

Open PRs, all IN_REVIEW, base `integration`:
| PR | Row | Head | Check | Waits for |
|---|---|---|---|---|
| #208 | W3-RS-07 KYC parser | `293dd02` | green | Hansika's review |
| #209 | W3-RS-07 bureau parser | `b170ad8` | green | Hansika's review |
| #219 | W3-RS-07 loan-application parser | `173d422` | green | Hansika's review |
| #273 | W3-RS-07 Udyam title follow-up to #210 | `1da9681` | green | Hansika's review |
| #279 | W3-RS-03 upload screen, **STUB client** | `ef5c8ff` | `check` green; GitGuardian red on an old commit (below) | the GitGuardian incident marked as a false positive; then review (Nikhil, web) |
| #280 | this status block | the PR's head | the GitHub check on that head | merge |

Work done since the last block:
- Title rule (Hansika's review of document-type confusion). The title is now read only from the document's first non-empty line, by exact lowercase equality with the whole printed title (after the ASCII rule), never as a substring of any line. `TITLE_KEY` is the whole printed title, e.g. `"udyam registration certificate (synthetic)"`. One commit on each of #208, #209 and #219, and the same fix for the merged Udyam parser on a new branch (#273).
  - Tests first, three per parser. 6 of the 7 new cases failed before the fix. Another document type that prints this parser's title in a field value (the full title, or the old key) is refused. The exact title on the second line, the title with a leading or trailing word, and the old key alone are refused. The title on the first line of the first page with text is accepted.
  - Every rendered document of ours (scenarios A and C, every variant) has the full title exactly once, as its first line, so no clean document changes result.
- W3-RS-03 upload screen (order 2). Merged `integration` `a3058fe` into `feat/rishith-upload-screen` (merge commit `544af67`, no conflicts) and pushed it. `npm run gen:api` reproduces `integration`'s `schema.d.ts` exactly, so the PR does not change that file. Labelled STUB in the code, on screen and in the PR text.
Evidence:
- Parsers, focused tests after the title fix: KYC 60, bureau 89, loan application 73, Udyam 118 passed (parser tests and the evidence tests). `parse.py` has 100% line and branch coverage in all four. `ruff check` and `ruff format --check` are clean on the changed files. The GitHub check is green on all four heads.
- Upload screen after the merge: web `tsc` clean, vitest 16 files and 119 tests passed. No literal password, key or token in the branch's changed files. The browser run on the STUB client is from `fb58efc` (Tue 15 Dec), before the two merges.
- #279 GitGuardian: it flagged a "Generic Password" at `web/src/upload/uploadClient.test.ts` line 198 in commit `fb58efc`: `submitPassword("STUB-UPL-1", ...)`. The quoted value is the upload session id, not a password; every password in these tests is generated at run time. Fixed in `ef5c8ff` (tests only, assertions unchanged): the session id and the typed password are named variables, and the two made-up literal tokens (`"tok-abc"`, `"t"`) are now generated at run time. Web `tsc` clean, vitest 16 files and 119 tests passed. GitGuardian still reports the same incident (43346642), only in `fb58efc`, because it scans every commit in the PR; nothing new was found in `ef5c8ff`.
In progress:
- Nothing being built.
Blocked:
- W3-RS-03 on the real upload service. The upload routes exist and `ingestion_wiring.py` can build an `UploadService` (#245, #252). But nothing in the API app sets `app.state.upload_service` (`upload_service_from_env` is not called), so the routes answer 503 in every stack. Checked on `integration` `a3058fe`.
- W3-RS-01 Credit Risk on parsed documents: needs the parsers merged and wired into the worker (R-HK-01).
Next:
- Answer any review comment on #208, #209, #219, #273 and #279 the same day it comes.
- Re-run the evidence and audit viewers in a browser on `integration` before the demo shows them.
Requests:
- To Hansika: review of #208, #209, #219 and #273 (ingestion tree). For W3-RS-03: set the API's upload service (`app.state.upload_service`), so the screen can leave the STUB client.
- To Nikhil: review of #279 (web). And, for #279: mark GitGuardian incident 43346642 as a false positive (details below); history cannot be rewritten, so only the dashboard can clear it.
Risks:
- The parsers read only our own "Label : value" layouts with our exact titles, which include "(SYNTHETIC)". A real document's layout is expected to be refused, not read.
Not verified:
- The upload screen against the real upload router (503 today).
- The parsers inside the real worker (not wired).
- The evidence and audit viewers in a browser on `integration` (only on their PR branches, 15 Dec).

### Rishith, Thu 17 Dec 2026 20:05 IST (day's status block)
DONE (merged): nothing new since Wed. Earlier: #199, #200, #206, #210, #211, #217, #257, #266.
Everything below is IN_REVIEW (pushed, not merged). No new code today.

| PR | Row | Head | Check | Waits for |
|---|---|---|---|---|
| #208 | W3-RS-07 KYC parser | `293dd02` | green | Hansika's review |
| #209 | W3-RS-07 bureau parser | `b170ad8` | green | Hansika's review |
| #219 | W3-RS-07 loan-application parser | `173d422` | green | Hansika's review; its PR body is still empty (the PR text with the synthetic-layouts statement is ready to paste) |
| #273 | W3-RS-07 Udyam title follow-up to #210 | `1da9681` | green | Hansika's review |
| #279 | W3-RS-03 upload screen, **STUB client** | `ef5c8ff` | `check` green; GitGuardian red | GitGuardian incident 43346642 marked as a false positive (dashboard); the PR title and body (STUB) set; then review (Nikhil, web) |
| #280 | the Wed and Thu status blocks | the PR's head | the GitHub check on that head | merge |

Review comments: none on #208, #209, #219, #273, #279 or #280 at 20:00.
In progress:
- Nothing being built.
Blocked:
- W3-RS-03 on the real upload service: nothing in the API app sets `app.state.upload_service`, so the upload routes answer 503 (as on Wed).
- W3-RS-01 Credit Risk on parsed documents: needs the parsers merged and wired into the worker (R-HK-01).
Requests:
- To Hansika: review of #208, #209, #219 and #273.
- To Nikhil: mark GitGuardian incident 43346642 on #279 as a false positive (a test session id, `"STUB-UPL-1"`, read as a password; fixed in `ef5c8ff`, still reported only in the older commit `fb58efc`); then review #279.
Not verified:
- The upload screen against the real upload router; the parsers inside the real worker; the evidence and audit viewers in a browser on `integration`.

### Rishith, Mon 21 Dec 2026 10:50 IST (day's status block; refreshed at 21:00 only if something changes)
No block was posted from Fri 18 to Sun 20 Dec. No PR of mine merged since #266; `integration` is still `65f2065` (Wed 16 Dec).
All of these are IN_REVIEW, base `integration`, with no reviews or review comments, and merge cleanly:
| PR | Row | Head | Check | Waits for |
|---|---|---|---|---|
| #208 | W3-RS-07 KYC parser | `293dd02` | green | Hansika's review |
| #209 | W3-RS-07 bureau parser | `b170ad8` | green | Hansika's review |
| #219 | W3-RS-07 loan-application parser | `173d422` | green | Hansika's review; PR title and body still to be filled in (me) |
| #273 | W3-RS-07 Udyam title follow-up to #210 | `1da9681` | green | Hansika's review |
| #279 | W3-RS-03 upload screen, **STUB client** | `ef5c8ff` | `check` green; GitGuardian red (incident 43346642, false positive, old commit `fb58efc` only) | the incident marked in the dashboard; PR title and body (me); Nikhil's review |
| #280 | status blocks, demo script | the PR's head | the GitHub check on that head | merge |

Work done today:
- Evidence and audit viewers run in a browser on `integration` `65f2065`, DEV ONLY demo data: evidence on CASE-A001 and CASE-B001 (two of the three circular-trading transaction ids), audit list and chain check as admin1, audit list without the check as officer1. All passed; logs in `docs/demo/w3-rs-02/` and `docs/demo/w3-rs-04/`. DEMO_SCRIPT rows A.3, B.2 and 5.1 now say WORKING on DEV ONLY demo data.
- Upload screen (#279) run in a browser on its current head `ef5c8ff`, STUB client: upload, password prompt, three wrong passwords, E-UPL-009. Passed. No code changed.
In progress:
- Nothing being built.
Blocked:
- W3-RS-03 on the real upload service: nothing in the API app sets `app.state.upload_service`, so the upload routes answer 503.
- W3-RS-01 Credit Risk on parsed documents: needs #208, #209, #219 and #273 merged and the parsers wired into the worker (R-HK-01).
Requests:
- To Hansika: review of #208, #209, #219 and #273; and set the API's upload service.
- To Nikhil: mark incident 43346642 as a false positive, then review #279; decide today whether W3-RS-06 (store-backed lockout, P2) starts. I have not started it.
Risks:
- On the demo data, a memo sentence shows the raw text "{ABB}" ("Average bank balance over 12 months is {ABB}"; `src/saakshya/api/dev_services.py` line 685). A judge will see it on CASE-A001. Not fixed; it needs a small PR.
Not verified:
- The upload screen against the real upload router; the parsers inside the real worker; a real document excerpt in the evidence viewer.

### Rishith, Mon 21 Dec 2026 14:30 IST (second block today; refreshed at 21:00 if something changes)
Merged since the morning block: #208, #209, #219, #273, #279 (upload screen, **STUB client**), #280.
IN_REVIEW (pushed; not merged; the GitHub check runs once each PR is open):
| Item | Branch | Head |
|---|---|---|
| #298: raw "{ABB}" text in the CASE-A001 demo memo | `fix/rishith-demo-memo-placeholder` | `12609e5` |
| Web: Interrupted style, "Run the analysis again" button | `feat/rishith-interrupted-state` | `78b7a0e` |
| #297: W3-RS-01 reader for parsed identity documents, **not used on the live path** | `feat/rishith-credit-risk-parsed-docs` | `bc4a72d` |
| Demo re-run on generator 0.7.0, demo script, this block | `docs/rishith-demo-gen-070` | the PR's head |

WORKING, run today on `integration` `b898360` (seeded synthetic documents, real worker, browser): A and C approved, with three LOW POSSIBLE_SAME_PARTY flags in the memo; B refused with E-DEC-002; N stops at "Needs documents". Evidence: `docs/demo/w3-real-worker/`.
Blocked:
- W3-RS-03 on the real upload client: waits for Hansika's `app.state.upload_service`. The switch exists (`VITE_UPLOAD_BACKEND=api`); STUB stays the default until the route answers 202.
- Upload form fields (holder key, account type, bank IFSC): waits for #270 and Hansika's API field names.
Finding for Nikhil and Hansika:
- Known limit, ruled today: we do not demo a retry to the end. On seeded documents a second run stops at "Needs documents", because seeded records exist only for run 1. Retry with uploaded documents: UNCHECKED. The run-again button counts as STUB for the demo; it does send the real start-run request, and the server queues run 2.
Hardening item 40, approved today:
- CASE-C001 says on screen "DEV ONLY: demo case. This hidden-text objection is hand-built and not produced by the detection pipeline." IN_REVIEW: `fix/rishith-case-c-dev-only-label`, `997f448`. Hidden-text detection is PLANNED.
Not started, by decision: W3-RS-06 (NO), W3-RS-05 (Week 4).
Not verified: the parsers inside the real worker; the upload screen against the real router; a real document excerpt in the evidence viewer.

### Rishith, Mon 21 Dec 2026 19:21 IST (evening block, for 21:00)
Merged today: #208, #209, #219, #273 (W3-RS-07 parsers), #279 (W3-RS-03 upload screen, **STUB client**), #280.
IN_REVIEW (open, base `integration`, no reviews yet):
| PR | What | Head | `check` |
|---|---|---|---|
| #297 | W3-RS-01 reader for parsed identity documents, **not used on the live path** | `d5182c0` | new head tonight (test renumbered to T-CR-61); was green on `bc4a72d` |
| #298 | raw "{ABB}" text in the CASE-A001 demo memo | `12609e5` | green |
| #299 | Interrupted state, run-again button (**STUB for the demo**) | `78b7a0e` | green |
| #300 | CASE-C001 says DEV ONLY (hardening 40) | `997f448` | green |
| #301 | demo re-run on generator 0.7.0, demo script | `98233c1` | green |
| PR to be opened | every signed-in screen says the documents are seeded (decision 63), `feat/rishith-seeded-documents-note` | `359992f` | not started |

Week 3 rows:
| Row | State |
|---|---|
| W3-RS-01 Credit Risk on parsed documents | IN_REVIEW (#297), reader only. Going live waits for classification (W3-HK-03) and the worker wiring |
| W3-RS-02 evidence viewer | DONE (#211). It reads `GET /cases/{case_id}/evidence/{ev_id}` in `routers/cases.py` (ruled 15 Dec), so it does not wait for W3-HK-06. Run tonight in store mode: a chip opened the stored bank row of a real-worker case |
| W3-RS-03 upload screen | Screen merged on the STUB client (#279). Real client OPEN: waits for `app.state.upload_service` (Hansika, Tue 22 Dec 12:00). Slot dropdowns OPEN: wait for #270 |
| W3-RS-04 audit viewer | DONE (#206); the chain check is admin only |
| W3-RS-05 accessibility | MOVED to Week 4 (board) |
| W3-RS-06 store-backed lockout | CUT (decision 64). The in-memory lockout stays; a restart clears it |
| W3-RS-07 identity parsers | DONE (#210, #208, #209, #219, #273), tested on our own synthetic layouts only; not wired into the worker |
| W2-RS-07 ADR 0005, layering.md (moved to Week 3) | DONE (merged) |

Notes:
- #279 and #219 were merged with an empty description. #279 is the upload screen on an in-browser STUB client: it stores and sends nothing, data is synthetic, and the real upload routes answer 503. #219 is the loan-application parser with field evidence ids, synthetic layouts only.
- #300 screenshots re-checked for passwords. I opened all five PNGs and read them: no password text and no password field. The files hold image data only (no text chunks, nothing after the end marker), and they are byte-for-byte the files of the 21 Dec run.
PLANNED, not built: hidden-text blocking (`CHK_SCAN_SIGNAL`), unread documents (`CHK_DOCUMENT_UNREAD`, decision 72), retry of an interrupted run to the end (with uploaded documents: UNCHECKED).
Next: after #297 to #301 merge, one browser run on the demo machine, with the date recorded here.

### Rishith, Mon 21 Dec 2026 22:10 IST (night block, `integration` `9a58856`)
Merged since the evening block: #298, #299, #300, #301, #319, #320.
| Item | PR or branch | Head | State |
|---|---|---|---|
| W3-RS-01 reader for parsed identity documents, not on the live path | #297 | `d5182c0` | IN_REVIEW. `check` red on the known flaky `test_sigterm_on_an_idle_worker_exits_0` only; the re-run is Nikhil's |
| W3-RS-03 upload screen on the real upload API, T-UI-60 to T-UI-63 | `feat/rishith-upload-real-client`, PR to be opened | `2763ac0` | pushed, `check` not started |
| W3-RS-03 slot fields: role, account type, holder, IFSC | none | none | PLANNED, blocked: the upload API has no field for them |
| CASE-C001 memo sentence in `dev_services.py` | none | none | not started: waits for Nikhil's confirmed OK |
| Browser check on the demo machine | none | none | script ready, not run: waits for #297 |

What runs (browser run in store mode on synthetic files, `docs/demo/w3-upload-api/` on the upload branch):
- WORKING: upload from the screen to the API, a file in several parts, a duplicate, a refused non-PDF, a protected PDF with a wrong and then the right password. The files and documents are in the store.
- PLANNED: analysing an uploaded document. The real worker refused all four: the bank statement with E-ING-010 (nobody can record whose account it is), the Udyam, KYC and financial files with E-ING-004 (no parser wired). The screens say so.
- STUB: the in-browser upload client, now only for tests and `VITE_UPLOAD_BACKEND=stub`.

Needed from others:
- Hansika, with a go from Nikhil: an optional `bank_slot` in the create-upload request, kept by the session and written to `document_slots`, and the live worker reading it. No contract or config change. Full text: request 9 in `docs/architecture/api/REQUESTS_TO_NIKHIL.md` on the upload branch.
- Nikhil: the #297 re-run, and the OK for the CASE-C001 sentence.
Next: when #297 and the upload PR are merged, `spikes/rishith/demo_machine_check.ps1` once on the demo machine, with the date recorded here.

### Rishith, Mon 21 Dec 2026 23:25 IST (after the demo-machine browser check)
Merged since the night block: #297 (W3-RS-01 reader, not on the live path), #339, #340, #345.

**Browser check, Mon 21 Dec 2026, 23:22 IST (17:52 UTC), on `integration` `a83d055`, a clean checkout on Rishith's laptop.** One run of `spikes/rishith/demo_machine_check.ps1`, Chrome 159, API in store mode, synthetic data: all four parts passed, no failure. If the demo uses another machine, run the script there once.
| Part | Seen |
|---|---|
| Seeded-documents note | on the case list, the case page and the upload screen; not on the sign-in page. An evidence chip opened the stored bank row |
| Real-worker cases | A and C: three POSSIBLE_SAME_PARTY flags, no open objection, approved. B: no Approve button, 13 open objections, a forced approve got 409 E-DEC-002. N: "Needs documents" |
| Interrupted case | own style, no Approve button; the run-again button queued run 2 (**STUB for the demo**: a retry to the end is not shown) |
| Upload through the API | normal PDF, 8 MB file, duplicate, refused non-PDF, protected PDF with a wrong and then the right password: 4 files and 4 documents in the store |

Known limit seen in the same run: the real worker refused all four uploaded documents (bank statement E-ING-010, the others E-ING-004). Uploading is WORKING; analysing an uploaded document is PLANNED. The demo stays on seeded documents.

| Item | Branch | Head | State |
|---|---|---|---|
| CASE-C001 memo sentence, T-API-137 extended (one line in `dev_services.py`, approved by Nikhil 21 Dec) | `fix/rishith-case-c-memo-line` | `d75a424` | pushed, PR to be opened |
| Evidence viewer no longer waits for W3-HK-06 (dropped) | `docs/rishith-evidence-viewer-no-router` | `c7858c5` | pushed, PR to be opened |
| W3-RS-03 slot dropdowns | none | none | PLANNED: built after Hansika's PR-B (due Wed 23 Dec 12:00); plan in `docs/architecture/web/slot_fields_plan.md` |

Week 3 rows: W3-RS-01 DONE (reader only, not on the live path). W3-RS-02, 04, 07 DONE. W3-RS-03 DONE up to "stored", slot dropdowns PLANNED. W3-RS-05 MOVED to Week 4. W3-RS-06 CUT.

### Rishith, Tue 22 Dec 2026 10:15 IST (`integration` `6a74090`)
Merged (all checks green): #297, #339, #340, #345, #349, #350, #351. Decision 81 (#352): W3-HK-06 is dropped.
IN_REVIEW: none, apart from this block.
| Row | State |
|---|---|
| W3-RS-01 Credit Risk on parsed identity documents | DONE as a reader (#297). Not on the live path: nothing in the worker builds it yet |
| W3-RS-02 evidence viewer | DONE (#211). The case page's evidence chips read `GET /api/v1/cases/{case_id}/evidence/{ev_id}` in `routers/cases.py`; no other evidence router is needed (decision 81). The plan lines of Tue 15 Dec in this file that say it waits for Hansika's evidence router are out of date |
| W3-RS-03 upload screen | DONE up to "stored" (#339): files go to the upload API and are stored. Analysing an uploaded document: PLANNED (the worker refuses them: bank statement E-ING-010, the others E-ING-004) |
| W3-RS-03 slot dropdowns (role, account type, holder, IFSC) | PLANNED. Built after Hansika's PR-B merges; if it is not merged by Wed 23 Dec 12:00 they stay PLANNED. Plan: `docs/architecture/web/slot_fields_plan.md` (#345) |
| W3-RS-04 audit viewer | DONE (#206) |
| W3-RS-05 accessibility | MOVED to Week 4 |
| W3-RS-06 store-backed lockout | CUT (decision 64) |
| W3-RS-07 identity parsers | DONE, tested on our own synthetic layouts only; not wired into the worker |
| CASE-C001 memo line (approved) | DONE (#351) |

What runs, from the browser check of Mon 21 Dec 2026, 23:22 IST, on `integration` `a83d055`, on Rishith's laptop (block above): WORKING on seeded synthetic documents with the real worker: cases A and C approved, B refused with E-DEC-002, N at "Needs documents". STUB for the demo: "Run the analysis again" (it queues run 2; a retry to the end is not shown). WORKING: upload to the store. PLANNED: analysing an uploaded document, hidden-text detection.
Open: which machine the demo runs on (Nikhil). If it is not that laptop, `spikes/rishith/demo_machine_check.ps1` runs there once and the result goes into this file.

### Rishith, Tue 22 Dec 2026 22:25 IST (final-tip check, `integration` `c4f942d`)
Merged since the last block: #361 (that block). On `integration` since then: #362 (Hansika's PR-B), #365, #366, #369.
IN_REVIEW: this block only. Late: it was due at 17:30; the runs waited for the final tip, and no final SHA from Nikhil had reached me by 22:13 IST, so the checks ran on `c4f942d`, the tip since #369 merged. If Nikhil's final tip is a different commit, these results are for `c4f942d` only.

What ran, on Rishith's laptop (the demo machine, decision 85), clean checkout of `integration` `c4f942d`, Tue 22 Dec 2026 16:44 to 16:51 UTC (22:14 to 22:21 IST), synthetic data only:
| Check | Result |
|---|---|
| Two-minute script `spikes/rishith/demo_machine_check.ps1` (normal mode, not `-AnyCommit`), 155 s | PASS, all four parts |
| Browser check, seeded note | PASS: note on every screen checked; an evidence chip read the stored row |
| Browser check, real worker | PASS: A and C approved, B refused (E-DEC-002), N stopped at "Needs documents" |
| Browser check, interrupted case | PASS: no Approve button; run 2 queued by the server |
| Browser check, upload on the real API | PASS: stored, duplicate in the same case, two-part file, not-a-PDF refused, wrong password counted, right password stores |
| Same files into two new cases (#366): `CASE-9E5791557A`, then `CASE-2579388EF9` | PASS. For the second case the upload screen shows "Uploaded: Udyam certificate · 1 page · document DOC-30FC17FF8C07" (the first case got `DOC-62B288583A10` for the same file). In the store, each of the four files is one document in each case, under a different document id |

Store after the two-minute script's uploads: 4 originals, 4 documents, 0 officer-stated bank slots; audit DOCUMENT_REGISTERED ×4, DOCUMENT_REJECTED ×1, DOCUMENT_UNLOCK_FAILED ×1. The real worker refused all four uploaded documents (BANK_STATEMENT E-ING-010; FINANCIAL_STATEMENTS, KYC, UDYAM E-ING-004); the case ended at NEEDS_DOCS.

| Row | State |
|---|---|
| W3-RS-02 evidence viewer | DONE (#211). The Tue 15 Dec plan lines in this file that said it waits for an evidence router are now removed (work list row 2, risk 1, the "Evidence read" item under Needs) |
| W3-RS-03 upload screen | WORKING up to "stored", also for the same file in a second case (#366) |
| W3-RS-03 slot dropdowns (role, account type, holder, IFSC) | PLANNED. Not in tonight's tip and not built today (Nikhil). The API fields are in #362: `bank_slot` with `role`, `account_type`, `holder`, `bank_ifsc`. Plan: `docs/architecture/web/slot_fields_plan.md` (#345) |
| Analysing an uploaded document | PLANNED |
| Hidden-text detection | PLANNED |

One line for Nikhil: "Cutoff Tue 22 Dec 15:30: PR-B is merged (#362). I re-ran the two-minute script on the final integration tip c4f942d on my laptop: PASS. The slot dropdowns stay PLANNED because no new work after the cutoff."

### Rishith, Mon 28 Dec 2026 09:35 IST (night build, first status)
Done:
- R2 (P0) sign-in locks and signed-out tokens survive a restart: WORKING, pushed as `feat/rishith-auth-state` (head `9e401a8`), PR to integration. It carries migration **0012_auth_state.sql**: two tables, `revoked_tokens` and `login_failures`, with no user name, password or token in either. Hansika's 0013 can follow once it is merged.
- R1 (P0) grade on hold: WORKING. R3 (P0) Test results page: WORKING. R4 (P0) every API door tried: WORKING, no hole found. All three are pushed as `feat/rishith-safety` (head `ebbf8ba`), a draft PR to integration.
- Both branches have integration 7f6ef8c merged in. On P0, the two new routes from #440/#441 (audit checkpoint, case report) were added to the access table as officer and admin only, matching their code.
Evidence:
- R2: `317 passed` (auth_state, auth, store db, upgrade_with_data, openapi and more); ruff clean; mypy `no issues found in 325 source files`; `Contracts: 5 kept, 0 broken.` Full `make check` before the merge: 7248 passed, 1 failed (the API snapshot, since fixed); `make web-check`: 648 passed.
- P0: API `139 passed`, then the sweep `111 passed`; web `Test Files 72 passed`, `Tests 682 passed`, typecheck clean; ruff, mypy and lint-imports clean.
- Hand check in the running app, as officer and as analyst, light and dark, at 1366 and 1920: 52 screenshots, no sideways scroll on any. It caught "On hold" running into the next column; fixed.
- GitHub's full check: running on both PRs; the summary lines go into the PR text.
In progress:
- R5 (P1) PAN and account numbers masked for the analyst: built and tested on `feat/rishith-safety-2`, which is stacked on P0. Next: merge integration, rerun, push. Cutoff 15:00.
Blocked:
- Nothing.
Next:
- R5 push by about 11:45. P0 marked ready once GitHub's check is green (by 12:00).
Requests:
- To Nikhil: migration 0012 is in the R2 PR (`feat/rishith-auth-state`), not in P0, because the night file asked for R2 as its own small PR. Merge that one first for Hansika.
Risks:
- Older, not mine: at 1366 the Asked for, Proposed and EMI amounts in the case banner touch each other on every case (shared banner styles in case.css). Reported, not changed.
- The P0 draft was due at 08:00 and was pushed at 09:31.
Not verified:
- Full `make check` on P0 after the merge was not run locally; GitHub runs it.
