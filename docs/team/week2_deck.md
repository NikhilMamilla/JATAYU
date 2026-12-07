# Saakshya: Week 2 deck (source text, DRAFT v0.2, Mon 7 Dec 2026)
Row W2-RS-06. Built by Rishith in the editorial style (MASTER_PROMPT 13.3). Rendered to `week2_deck.pdf` by
`spikes/rishith/build_week2_deck.py`:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week2_deck.py
The build stops on an untagged bullet, a missing speaker or sources line, or a slide that runs into the footer.

**Status: DRAFT v0.2.** Facts come from `BOARD.md`, the status files, GitHub PR states and `make check` on
`integration` at `25d73c7` (Mon 7 Dec 2026, evening).
- v0.2 follows Nikhil's review of #124: #80, #81, #84, #99, #107, #116 and #120 are merged.
- Slide 06: the demo clip exists since Mon 7 Dec (`docs/demo/w2-rs-06/`, browser run on integration `f07742f`).
- After #124 merged (Nikhil's note): slides 02 and 08 no longer call the worker entry point planned (merged in #120); slide 06 labels POL-NO-CRITICAL-FRAUD as demo data (the real rule POL-FRD-001 is Saket's W2-SK-12, not built yet).
- It is refreshed on Fri 11 Dec from the 16:00 status blocks, with every number re-measured on the integration tip. The draft goes to Nikhil by 16:00.
- Each owner confirms their slide.
- Speakers are a proposal; Nikhil decides.
- Every claim is marked WORKING, STUB or PLANNED; RISK and ASK mark the rest.
- WORKING means merged. A WORKING line about code that is still on a branch says "in review" in the line itself.
- All data is SYNTHETIC.

## COVER — WEEK 2 REVIEW · DRAFT V0.2 | Saakshya, Week 2: real agents on the real store
Speaker: Nikhil
Sources: BOARD.md, status files and PR states on integration 25d73c7, Mon 7 Dec 2026
Notes: One sentence on Saakshya, an evidence-driven MSME loan desk where a human credit officer decides. Week 2 set out to replace the stub agents with real ones and to put the decision screen in front of the officer.
- Team Abhyudaya · BVRIT · Virtusa Jatayu Season 6 · Use Case 1
- Draft v0.2, Mon 7 Dec 2026 · refreshed Fri 11 Dec from the 16:00 status blocks
- Every claim marked WORKING, STUB or PLANNED · all data synthetic

## 02 — THE WEEK IN ONE LINE | Three agents became real; a human still decides every case
Speaker: Nikhil
Sources: IS_STUB markers and make check on integration 25d73c7, Mon 7 Dec 2026
Notes: Three of eight agents are real by their markers, and Policy runs its real rules too. The approval rules held through every change. Say plainly that the review packet needs Structuring and the CAM Writer, which are still stubs.
- WORKING: Real Cash-Flow (#94), Fraud (#104, partial) and Credit-Risk (#93) agents merged: 3 of 8 agents are real
- WORKING: integration at 25d73c7: make check 2836 passed, 1 xfailed; web 78 tests passed (Mon 7 Dec)
- WORKING: APPROVE with no policy results is refused (E-DEC-006, #113); a critical fraud finding refuses approval (E-DEC-002)
- STUB: Intake, Structuring, Challenger and CAM Writer. Policy's pass 2 is merged (#84), but its stub marker stays until the marker test changes
- PLANNED: The real Intake agent (W2-HK-06) by Tue 15 Dec; the worker entry point is already merged (#120)

## 03 — FINANCE AND FRAUD | Cash flow and circular trading, computed from transactions with evidence
Speaker: Sathwik
Sources: BOARD rows W2-SW-01 to 12; status/sathwik.md, Mon 7 Dec; #116 and #107 merged
Notes: Owner to confirm on Friday. Show how one cycle edge links back to the bank transaction it came from.
- WORKING: Real Cash-Flow agent: ABB, bounce count, cash-deposit share and months covered, each citing its transactions (#94)
- WORKING: GST-to-bank reconciliation, party matching and a bounded cycle search (#98, #100, #103)
- WORKING: Scenario B: an exact circular-trading cycle is a CRITICAL finding with an evidence id on every edge (#104)
- WORKING: INFLOW_CONCENTRATION and MONTH_END_SPIKE_RATIO metrics (#116); the re-route loop that reruns Cash-Flow (#107)
- PLANNED: POL-CON-001 stays UNKNOWN on A until the generator has payer names (R-SW-09, Week 3)

## 04 — CREDIT RISK | A grade the officer can trace, or an honest INCONCLUSIVE
Speaker: Rishith
Sources: #93, #114, #115 merged; #122 make check 2844 passed with integration 25d73c7, Mon 7 Dec
Notes: Explain that INCONCLUSIVE is a safe answer: the agent says which data is missing instead of guessing a grade. Then say the cause on today's data and the request that fixes it.
- WORKING: Reads bureau, KYC, Udyam, application, cash-flow metrics and open fraud findings; writes one RiskAssessment pinned to the scorecard hash (#93)
- WORKING: Scorecard 1.1.0: under 80 % of the weight scored gives INCONCLUSIVE, never a grade (decided 6 Dec, #115)
- WORKING: With labelled test input, A grades A and B is capped by its critical fraud finding (#93)
- PLANNED: Registration in the graph with the pinned scorecard (#122, in review)
- RISK: Real graph with #122: A and C INCONCLUSIVE, 62 points at 65 % weight; four bureau fields lack evidence ids (R-RS-03, open)

## 05 — POLICY | Hard rules that no model output can override
Speaker: Saket
Sources: BOARD rows W2-SK-01 to 10; status/saket.md, Mon 7 Dec; #84 and #113 merged
Notes: Owner to confirm on Friday. The point for a non-technical listener: a rule marked HARD can only lead to reject or send back.
- WORKING: APPROVE with no policy results is refused with E-DEC-006 (#113)
- WORKING: Policy pass 2, the proposal rules after Structuring (#84); the stub marker stays until the marker test changes
- PLANNED: Challenger checklist (11 rows) and the template-only CAM Writer, Fri 11 Dec
- PLANNED: End-to-end proof that the LLM cannot override a HARD rule (W2-SK-06), Tue 15 Dec
- STUB: Ollama client and prompt registry move to Week 3: no model is called in Week 2

## 06 — THE DECISION SCREEN | The officer decides; the server refuses what the rules forbid
Speaker: Rishith
Sources: docs/demo/w2-rs-03/ run log, headless Chrome 158, Mon 7 Dec 2026; #96, #118
Image: docs/demo/w2-rs-03/C3-stale-refused-E-DEC-001.png | Scenario C: approval on an old version refused (E-DEC-001)
Notes: This is the one proof. Walk the three flows: A approved; B cannot be approved and the screen says which hard rule; C shows a stale approval refused with what changed.
- WORKING: Four binding values; every objection with its class, severity and status in words
- WORKING: A approved. B: no Approve button (demo-data rule POL-NO-CRITICAL-FRAUD; real rule POL-FRD-001 is W2-SK-12); a direct approve gets E-DEC-002
- WORKING: C: approval on an old version refused with what changed; an answer needs a written reason (E-DEC-007)
- STUB: Runs on the dev demo data, not yet on a case the real worker finished (W2-RS-05, #121, Tue 15 Dec)
- WORKING: Demo clip: the same three flows, 50 s, frame by frame from a real browser run (docs/demo/w2-rs-06/)

## 07 — INGESTION | Bank statements read from the PDF and checked by the balance
Speaker: Hansika
Sources: status/hansika.md block Mon 7 Dec 13:15 (HK-05 at bf622d2); branches feat/hansika-*
Notes: Owner to confirm on Friday. Untrusted PDFs are parsed in a separate child process with limits, so a hostile file cannot take the worker down.
- WORKING: Child-process runner for untrusted PDFs, with a memory limit and process-group clean-up (W2-HK-02, in review)
- WORKING: One bank layout rendered and parsed with a balance check (W2-HK-03, 04, in review)
- WORKING: Generic fallback on the S4 corpus: 33 of 33 statements, 2,847 rows, 0 wrong rows (Hansika's status, Mon 7 Dec; W2-HK-05, in review)
- PLANNED: Evidence builder and the real Intake agent (W2-HK-06), Fri 11 to Tue 15 Dec
- STUB: Intake agent; ctx.ingest is not wired in the orchestrator yet (R-HK-01)

## 08 — ORCHESTRATOR | One graph, one durable queue, one human gate
Speaker: Nikhil
Sources: BOARD rows W2-NK-01 to 12; #80, #81, #107, #120 merged; #121 in review, Mon 7 Dec
Notes: Owner to confirm on Friday. Each case runs through one graph and always stops for a human before any decision.
- WORKING: SUPERSEDED objection step (#80) and the policy bundle loaded at worker start (#81)
- WORKING: Objection gate and re-route loop (#107); worker entry point: start-up gate and claim loop (#120)
- WORKING: A, B and C stop at AWAITING_APPROVAL through the real worker code (T-API-120, #121, in review)
- PLANNED: Gate G2b end-to-end tests on A, B and C (W2-NK-06), Tue 15 Dec
- ASK: R-RS-04: hold a case without a review packet before AWAITING_APPROVAL, or have the API say why

## 09 — WHAT IS STILL A STUB | What we will not claim this week
Speaker: Nikhil
Sources: IS_STUB markers and BOARD on integration 25d73c7, Mon 7 Dec 2026
Notes: Read this slide slowly. It is the honest list, and the mentor should hear it from us first.
- STUB: Structuring, Challenger and CAM Writer: no loan proposal and no CAM yet
- STUB: Intake: documents enter through labelled test input, not the upload screen
- STUB: LLM layer: no model is called anywhere in a Week 2 run
- STUB: A graded A through the real pipeline: waits on R-RS-03
- PLANNED: Upload screen, evidence viewer and audit viewer in Week 3

## 10 — RISKS AND ASKS | Where Week 2 can still slip
Speaker: Nikhil
Sources: BOARD sections 8.1 and 8.8; requests table, section 7, Mon 7 Dec
Notes: Name each risk with its fallback. End with the one question for the mentor.
- RISK: Nikhil is about 1.25 days over capacity in Week 2 plus tail; the first row to move is W2-NK-06 (BOARD 8.1)
- RISK: Stacked PRs (ingestion, credit risk) must be reviewed before the Friday 17:00 cut
- RISK: Until R-RS-03 lands, a graded A in the demo needs labelled test input
- ASK: Mentor: is an INCONCLUSIVE grade with its stated reason acceptable in the demo when data is thin?

## 11 — NEXT WEEK | Week 3: documents in through the front door
Speaker: Nikhil
Sources: BOARD section 8.4 Week 3 rows, Mon 7 Dec; final plan at the Wed 16 Dec planning
Notes: Everything here is planned, not done. The Wed 16 Dec planning may change it.
- PLANNED: KYC, Udyam, bureau and loan-application parsers (W3-RS-07); Credit-Risk on parsed documents (W3-RS-01)
- PLANNED: Upload screen with the OCR wording and password prompt (W3-RS-03); evidence viewer (W3-RS-02)
- PLANNED: Ollama client, prompt registry, replay (Saket, Week 3)
- PLANNED: Store reads that remove the Credit-Risk adapter workarounds (W3-NK-02, W3-RS-04)
- PLANNED: Payer names in the generator, so POL-CON-001 can PASS or FAIL on A (Sathwik, W3-SW-03)
