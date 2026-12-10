# Saakshya: Week 2 deck (source text, v1.0, Thu 10 Dec 2026, for the Friday 11 Dec review)
Row W2-RS-06. Built by Rishith in the editorial style (MASTER_PROMPT 13.3). Rendered to `week2_deck.pdf` by
`spikes/rishith/build_week2_deck.py`:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week2_deck.py
The build stops on an untagged bullet, a missing speaker or sources line, or a slide that runs into the footer.

**Status: v1.0.** Built from the four owners' final blocks: Hansika (Wed 9 Dec 20:50), Saket (Wed 9 Dec 23:05), Sathwik (Wed
9 Dec 23:06) and Nikhil (Thu 10 Dec, read on the branch `docs/nikhil-week2-final` at `e5990a4`, not merged yet).
Measured again on Thu 10 Dec on `integration` `1c1989b`:
- `make check`: `3576 passed, 5 xfailed` (T-API-121 for A, B and C, T-API-122, T-FRA-21); mypy clean on 215 source files;
  `Contracts: 5 kept, 0 broken.`; web `Tests 80 passed`.
- A, B and C through the real graph, and in the browser on the cases the real worker completed (`docs/demo/w2-rs-03/`).
- Not run again: the DEV ONLY demo cases and the demo clip (Wed 9 Dec); the web app and the demo data have not changed since.
- Every claim is marked WORKING, STUB or PLANNED; RISK and ASK mark the rest. WORKING means merged. All data is SYNTHETIC.
- Never say that a case can be approved through the real pipeline: APPROVE is refused on A, B and C (slides 02, 06, 10).

## COVER — WEEK 2 REVIEW · V1.0 | Saakshya, Week 2: real agents on the real store
Speaker: Nikhil
Sources: BOARD.md, owners' final status blocks and runs on integration 1c1989b, Thu 10 Dec 2026
Notes: One sentence on Saakshya, an evidence-driven MSME loan desk where a human credit officer decides. Week 2 replaced the stub agents with real ones; only Structuring is left, and the slides say what that means today.
- Team Abhyudaya · BVRIT · Virtusa Jatayu Season 6 · Use Case 1
- v1.0 for Fri 11 Dec 2026, built on Thu 10 Dec from the owners' status blocks
- Every claim marked WORKING, STUB or PLANNED · all data synthetic

## 02 — THE WEEK IN ONE LINE | Six agents run for real, Intake on seeded documents; a human still decides every case
Speaker: Nikhil
Sources: agent code, merged PRs, make check on integration 1c1989b, Thu 10 Dec 2026
Notes: Six of eight agents run for real. The seventh, Intake, is real code too, but it reads seeded synthetic documents: upload and ingestion are not wired into the worker until Week 3. All of it is deterministic; no model is called. Structuring, the eighth, is the one stub. Say the fourth line plainly: the real pipeline cannot approve a case yet.
- WORKING: Six real agents: Cash-Flow (#94, #147), Fraud (#104), Credit Risk (#122), Policy (#143), Challenger (#164), CAM Writer (#168)
- WORKING: make check 3576 passed, 5 xfailed; web 80 tests passed; import contracts 5 kept, 0 broken (Thu 10 Dec)
- WORKING: Contracts 1.1.0 (#145), tagged contracts-v1.1: the CFADS and annual debt service metrics
- STUB: Structuring. No loan proposal until Week 3, so the real pipeline cannot approve a case yet; the approval demo uses DEV ONLY data
- PLANNED: Upload and ingestion wired into the worker (R-HK-01, Week 3); until then the real Intake agent (#131), merged, reads seeded synthetic documents. Also Week 3: the CAM Writer's model rewording

## 03 — FINANCE AND FRAUD | Cash flow and circular trading, computed from transactions with evidence
Speaker: Sathwik
Sources: status/sathwik.md, Wed 9 Dec 23:06; #94, #104, #107, #147, #148, #149, #162 merged
Notes: Show how one cycle edge links back to the bank transaction it came from. Sathwik's coverage run: 100 % on the finance and reconciliation kernels.
- WORKING: Real Cash-Flow agent: ABB, bounces, cash share, months covered; CFADS and annual debt service (#147)
- WORKING: GST-to-bank reconciliation, party matching, bounded cycle search; B's quarterly GST return (#149)
- WORKING: Real Fraud agent: B's exact circular-trading cycle is a CRITICAL finding with an evidence id on every edge (#104)
- WORKING: Re-route loop reruns Cash-Flow (#107); round-trip skips reversal-linked credits (#162)
- PLANNED: POL-CON-001 stays UNKNOWN on A until payer names and the Policy read land in Week 3 (R-SW-09, R-SW-10)

## 04 — CREDIT RISK | A grade the officer can trace, or an honest INCONCLUSIVE
Speaker: Rishith
Sources: real graph on integration 1c1989b, Thu 10 Dec 2026; #93, #115, #122, #139, #143
Notes: A and C grade A through the real graph, with evidence on every factor. B is a thin file and stays INCONCLUSIVE, which is the safe answer. A grade A is not an approval: slide 06 shows why APPROVE is still refused.
- WORKING: Registered in the graph with the pinned scorecard 1.1.0; one RiskAssessment per run (#122)
- WORKING: Real graph, A and C: grade A, 97 of 100 points, 100 % of the weight scored, evidence on every factor (#139)
- WORKING: Real graph, B: thin file, INCONCLUSIVE at 70 % weight (under 80 %), so POL-RSK-001 fails
- WORKING: B's circular trading fails the HARD rule POL-FRD-001, FRAUD_CRITICAL_COUNT == 0 (#143)
- PLANNED: Credit Risk on parsed KYC, Udyam and bureau documents (W3-RS-01, W3-RS-07)

## 05 — POLICY, CHALLENGER, CAM | Hard rules that no model output can override
Speaker: Saket
Sources: status/saket.md, Wed 9 Dec 23:05; #95, #133, #143, #157, #164, #168, #169 merged
Notes: For a non-technical listener: a rule marked HARD can only lead to reject or send back, and the Challenger turns every HARD rule that fails or cannot be checked into an objection. In the E-DEC-002 tests the proposal is test data, because Structuring is a stub; the Challenger, Policy and the gate are the real ones.
- WORKING: Real Challenger checklist (#95) in the graph (#164): one HARD objection per HARD rule that fails or is unknown
- WORKING: Real CAM Writer: one verified CAM per run, template-only, no LLM (#168)
- WORKING: An LLM-origin objection cannot override a HARD rule (W2-SK-06, #157, #169)
- WORKING: With the real Challenger, B is refused with E-DEC-002 through the real graph (test proposal, #133); E-DEC-006 through POL-FRD-001 is proven with the Challenger stubbed; the gate was not changed
- PLANNED: The CAM Writer's model rewording, Ollama client and prompt registry (Week 3)

## 06 — THE DECISION SCREEN | The officer decides; the server refuses what the rules forbid
Speaker: Rishith
Sources: docs/demo/w2-rs-03/real-worker/, headless Chrome, Thu 10 Dec 2026; #96, #118, #159
Image: docs/demo/w2-rs-03/real-worker/RW-B-no-packet.png | Real-worker case B: no loan proposal, so nothing to approve
Notes: This is the honest screen on cases the real worker completed: no proposal yet, no Approve button, and an APPROVE sent anyway is refused with E-DEC-001, because there is no proposal to bind to. The full decision screen is on the next slide, on demo data.
- WORKING: Real worker, A, B and C: "No review packet yet: this run has no loan proposal"; no Approve button
- WORKING: The server names what is missing: E-API-008, LOAN_PROPOSAL (#159)
- WORKING: An APPROVE sent anyway gets E-DEC-001 on A, B and C: there is no proposal
- WORKING: A case with no applicant bank statement shows "Needs documents": no Approve, and an APPROVE is refused
- PLANNED: The decision screen on a real-worker case: it needs the proposal Structuring writes in Week 3

## 07 — DEMO CLIP | The full decision screen, on DEV ONLY demo data
Speaker: Rishith
Sources: docs/demo/w2-rs-06/demo_clip.gif, rebuilt Wed 9 Dec 2026; docs/demo/DEMO_SCRIPT.md
Image: docs/demo/w2-rs-03/B1-blocked.png | DEV ONLY demo case B: a HARD rule failed, so there is no Approve button
Notes: Play docs/demo/w2-rs-06/demo_clip.gif here (50 seconds). Say first that these are labelled demo cases with a ready-made packet, not cases from the real pipeline: the approvals in the clip happen only there.
- WORKING: Clip: w2-rs-06/demo_clip.gif, 50 seconds, DEV ONLY demo cases A, B and C (Wed 9 Dec)
- WORKING: Demo A: no open objection, approved for sanction (draft); demo data only
- WORKING: Demo B: no Approve button; an approve request sent anyway is refused; then rejected with a reason
- WORKING: Demo C: the hidden instruction shown as plain text; a stale screen, then a missing reason, refused; then approved, demo data only

## 08 — INGESTION | Untrusted PDFs, read safely, with every row traceable
Speaker: Hansika
Sources: status/hansika.md, Wed 9 Dec 20:50; #85, #105, #106, #110, #131, #146, #152, #154 merged
Notes: Untrusted PDFs are parsed in a separate child process with limits, so a hostile file cannot take the worker down. W2-HK-06 is partial: the pieces are merged and tested, and wiring ctx.ingest to the real service is Week 3.
- WORKING: Child-process runner for untrusted PDFs, with a memory limit and process-group clean-up (#85)
- WORKING: Bank-statement parser: core, layout profiles and a generic fallback (#106, #110); evidence builder (#131)
- WORKING: Real Intake agent on seeded synthetic documents (#131); no applicant bank statement stops at NEEDS_DOCS (#146)
- STUB: Upload service (#154) and hidden-text scanner (#152) merged, not wired: the upload router answers 503 until Week 3
- PLANNED: The worker calling the real ingestion service through ctx.ingest (R-HK-01, Week 3)

## 09 — ORCHESTRATOR | One graph, one durable queue, one human gate
Speaker: Nikhil
Sources: Nikhil's final block, Thu 10 Dec; #107, #117, #120, #121, #130, #133, #146, #164 merged
Notes: Each case runs through one graph and always stops for a human before any decision.
- WORKING: Objection gate and re-route loop (#107, #117, #130); worker entry point with its start-up gate (#120)
- WORKING: The real Challenger runs when a policy bundle is wired (#164); NEEDS_DOCS routing (#146)
- WORKING: A, B and C reach AWAITING_APPROVAL through the real worker (T-API-120, T-API-123, #121)
- WORKING: Gate G2b tests merged (#133); T-FRA-21 stays a strict xfail until Tue 15 Dec
- PLANNED: Structuring (W3-NK-01), then T-API-121 and T-API-122 can pass; Intake through a wired ctx.ingest (R-HK-01)

## 10 — WHAT IS NOT DONE | What we will not claim this week
Speaker: Nikhil
Sources: agent code, BOARD and the real-graph runs on integration 1c1989b, Thu 10 Dec 2026
Notes: Read this slide slowly. It is the honest list, and the mentor should hear it from us first.
- STUB: Structuring: no review packet and no APPROVE on any real-worker case
- STUB: On A and C, five HARD rules cannot be checked yet: AMT, DSCR, SEC, TEN and the Udyam record (UDY)
- STUB: Intake reads seeded synthetic documents; upload and ingestion are not wired into the worker (R-HK-01)
- STUB: No model is called anywhere; the CAM Writer is template-only
- PLANNED: Upload screen, evidence viewer and audit viewer in Week 3

## 11 — RISKS AND ASKS | Where the plan can still slip
Speaker: Nikhil
Sources: owners' final status blocks; BOARD requests table; real-graph runs, Thu 10 Dec 2026
Notes: Name each risk with its fallback. End with the one question for the mentor.
- RISK: Structuring is the missing link: until W3-NK-01, no real-pipeline case can be approved
- RISK: Approvals in the demo run on DEV ONLY data; the real path must be shown as refused, with reasons
- RISK: Gate G2b (Tue 15 Dec): T-FRA-21 depends on more than one owner's work
- RISK: The SOFT rule POL-CON-001 stays UNKNOWN until Week 3 (R-SW-09 and R-SW-10 moved)
- ASK: Mentor: is a real-pipeline demo that ends at a refused APPROVE, with its reasons, enough for Week 2?

## 12 — NEXT WEEK | Week 3: documents in through the front door
Speaker: Nikhil
Sources: BOARD section 8.4 Week 3 rows; final plan at the Wed 16 Dec planning
Notes: Everything here is planned, not started. The Wed 16 Dec planning may change it.
- PLANNED: Structuring writes the loan proposal (W3-NK-01): the review packet, then T-API-121 and T-API-122
- PLANNED: KYC, Udyam, bureau and loan-application parsers (W3-RS-07); Credit Risk on parsed documents (W3-RS-01)
- PLANNED: Upload screen (W3-RS-03), evidence viewer (W3-RS-02), ingestion wired into the worker (R-HK-01)
- PLANNED: Ollama client, prompt registry and the CAM Writer's rewording path (Saket, Week 3)
- PLANNED: Payer names in the generator, so POL-CON-001 can PASS or FAIL on A (Sathwik, W3-SW-03)
