# Saakshya: Week 2 deck (source text, DRAFT v0.3, Wed 9 Dec 2026)
Row W2-RS-06. Built by Rishith in the editorial style (MASTER_PROMPT 13.3). Rendered to `week2_deck.pdf` by
`spikes/rishith/build_week2_deck.py`:
    docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week2_deck.py
The build stops on an untagged bullet, a missing speaker or sources line, or a slide that runs into the footer.

**Status: DRAFT v0.3.** Re-measured on Wed 9 Dec 2026 after the real Challenger (#164), the bureau date fix (#165), the real
Intake (#131, #146), CFADS (#147) and the real CAM Writer (#168):
- A, B and C through the real graph on `integration` `b65e59f` (`orchestrator.lifecycle.start_and_run`, shipped policy,
  scorecard 1.1.0); B also through the real worker (`main.prepare` and `main.serve`).
- Two browser runs on `aed8c7d` code: the DEV ONLY demo cases, and the cases the real worker completed
  (`docs/demo/w2-rs-03/`).
- `make check` on this deck's branch (integration `054aa22` plus these docs): `3447 passed, 5 xfailed` (T-API-121 for A, B
  and C, T-API-122, T-FRA-21); mypy clean on 210 source files; `Contracts: 5 kept, 0 broken.`; web `Tests 80 passed (80)`.
- The final v1.0 is built on Fri 11 Dec from the 16:00 status blocks of all five owners, every number re-measured on the
  integration tip. Each owner confirms their slide; speakers are a proposal and Nikhil decides.
- Every claim is marked WORKING, STUB or PLANNED; RISK and ASK mark the rest. WORKING means merged. All data is SYNTHETIC.
- Never say that A can be approved through the real pipeline today: APPROVE is refused on A, B and C (slides 04, 06, 09).

## COVER — WEEK 2 REVIEW · DRAFT V0.3 | Saakshya, Week 2: real agents on the real store
Speaker: Nikhil
Sources: BOARD.md, status files, PR states and real-graph runs on integration b65e59f, Wed 9 Dec 2026
Notes: One sentence on Saakshya, an evidence-driven MSME loan desk where a human credit officer decides. Week 2 replaced the stub agents with real ones; only Structuring is left, and the slides say what that means today.
- Team Abhyudaya · BVRIT · Virtusa Jatayu Season 6 · Use Case 1
- Draft v0.3, Wed 9 Dec 2026 · final v1.0 Fri 11 Dec from the 16:00 status blocks
- Every claim marked WORKING, STUB or PLANNED · all data synthetic

## 02 — THE WEEK IN ONE LINE | Seven agents run for real; a human still decides every case
Speaker: Nikhil
Sources: IS_STUB markers, merged PRs and make check on integration, Wed 9 Dec 2026
Notes: Seven of eight agents run real, deterministic code; no model is called. Structuring is the one stub, so no case has a loan proposal yet, and APPROVE is refused on every real case. Say that plainly.
- WORKING: Real Intake (#131), Cash-Flow (#94, #147), Fraud (#104), Credit Risk (#122), Policy (#143), Challenger (#164), CAM Writer (#168)
- WORKING: All deterministic, no model call; the CAM Writer is template-only
- WORKING: make check 3447 passed, 5 xfailed; web 80 tests passed (integration 054aa22, Wed 9 Dec)
- STUB: Structuring (Week 3): no loan proposal yet, so APPROVE is refused on A, B and C through the real worker
- PLANNED: Upload and ingestion wired into the worker (R-HK-01, #154); the CAM Writer's model rewording (Week 3)

## 03 — FINANCE AND FRAUD | Cash flow and circular trading, computed from transactions with evidence
Speaker: Sathwik
Sources: BOARD rows W2-SW-01 to 13; #94, #104, #107, #147, #149, #162 merged; status/sathwik.md
Notes: Owner to confirm on Friday. Show how one cycle edge links back to the bank transaction it came from.
- WORKING: Real Cash-Flow agent: ABB, bounces, cash share, months covered; CFADS and annual debt service (#147)
- WORKING: GST-to-bank reconciliation, party matching, bounded cycle search; B's quarterly GST return (#149)
- WORKING: Scenario B: an exact circular-trading cycle is a CRITICAL finding with an evidence id on every edge (#104)
- WORKING: Re-route loop reruns Cash-Flow (#107); round-trip skips reversal-linked credits (#162)
- PLANNED: POL-CON-001 stays UNKNOWN on A until the generator has payer names (R-SW-09, Week 3)

## 04 — CREDIT RISK | A grade the officer can trace, or an honest INCONCLUSIVE
Speaker: Rishith
Sources: real graph on integration b65e59f, Wed 9 Dec 2026; #93, #115, #122, #139, #143
Notes: A and C now grade A through the real graph, with evidence on every factor. B is a thin file and stays INCONCLUSIVE, which is the safe answer. A grade A is not an approval: slide 06 shows why APPROVE is still refused.
- WORKING: Registered in the graph with the pinned scorecard 1.1.0; one RiskAssessment per run (#122)
- WORKING: Real graph, A and C: grade A, 97 of 100 points, 100 % of the weight scored, evidence on every factor (#139)
- WORKING: Real graph, B: thin file, INCONCLUSIVE at 70 % weight (under 80 %), so POL-RSK-001 fails
- WORKING: B's circular trading fails the HARD rule POL-FRD-001, FRAUD_CRITICAL_COUNT == 0 (#143)
- PLANNED: Credit Risk on parsed KYC, Udyam and bureau documents (W3-RS-01, W3-RS-07)

## 05 — POLICY, CHALLENGER, CAM | Hard rules that no model output can override
Speaker: Saket
Sources: BOARD rows W2-SK-01 to 12; #89, #90, #95, #143, #157, #164, #168, #169 merged; status/saket.md
Notes: Owner to confirm on Friday. For a non-technical listener: a rule marked HARD can only lead to reject or send back, and the Challenger turns every HARD rule that fails or cannot be checked into an objection.
- WORKING: 15 rules in the shipped bundle; POL-FRD-001 (HARD) fails B (#143); no policy results refuses APPROVE (E-DEC-006)
- WORKING: Real Challenger checklist (#89, #90, #95) in the graph (#164): one HARD objection per HARD rule that fails or is unknown
- WORKING: Real CAM Writer: one verified CAM per run, template-only, no model call (#168)
- WORKING: An LLM-origin objection cannot override a HARD rule (W2-SK-06, #157, #169)
- PLANNED: The CAM Writer's model rewording, Ollama client and prompt registry (Week 3)

## 06 — THE DECISION SCREEN | The officer decides; the server refuses what the rules forbid
Speaker: Rishith
Sources: docs/demo/w2-rs-03/ two browser runs, headless Chrome 158, Wed 9 Dec 2026; #96, #118, #159
Image: docs/demo/w2-rs-03/real-worker/RW-B-no-packet.png | Real-worker case B: no loan proposal, so nothing to approve
Notes: Two runs. On the demo case with a packet, the full screen: words for every objection, no answer box on a HARD one, E-DEC-002 on B, E-DEC-001 and E-DEC-007 on C. On the real-worker cases, the honest screen: no proposal yet, no Approve, and an APPROVE sent anyway is refused.
- WORKING: Demo case with a packet: every objection's class, severity and status in words; HARD ones have no answer box
- WORKING: Demo B: POL-FRD-001 named, no Approve, a direct approve gets E-DEC-002; demo C: E-DEC-001, then E-DEC-007
- WORKING: Real worker, A, B and C: "No review packet yet: this run has no loan proposal"; no Approve button
- WORKING: Real worker: an APPROVE sent anyway gets E-DEC-001 on A, B and C (no proposal, so the hashes cannot match)
- PLANNED: The decision screen on a real-worker case: it needs the proposal Structuring writes in Week 3

## 07 — INGESTION | Untrusted PDFs, read safely, with every row traceable
Speaker: Hansika
Sources: #85, #131, #146, #152 merged; #154 in review; status/hansika.md
Notes: Owner to confirm on Friday. Untrusted PDFs are parsed in a separate child process with limits, so a hostile file cannot take the worker down.
- WORKING: Child-process runner for untrusted PDFs, with a memory limit and process-group clean-up (#85)
- WORKING: Evidence builder and the real Intake agent on seeded synthetic documents (#131)
- WORKING: A case with no applicant bank statement stops at NEEDS_DOCS (#146, R-HK-07)
- STUB: The hidden-text scanner (#152) is merged but not wired through the ingestion service yet
- PLANNED: Upload service (#154, in review) and ingestion wired into the worker (R-HK-01, Week 3)

## 08 — ORCHESTRATOR | One graph, one durable queue, one human gate
Speaker: Nikhil
Sources: BOARD rows W2-NK-01 to 12; #107, #120, #121, #146, #159, #164 merged; status/nikhil.md
Notes: Owner to confirm on Friday. Each case runs through one graph and always stops for a human before any decision.
- WORKING: Objection gate and re-route loop (#107); worker entry point with its start-up gate (#120)
- WORKING: The real Challenger runs when a policy bundle is wired (#164); NEEDS_DOCS routing (#146)
- WORKING: A, B and C reach AWAITING_APPROVAL through the real worker (T-API-120, T-API-123, #121)
- WORKING: With no review packet the API names what is missing: the loan proposal (#159, R-RS-04)
- PLANNED: Structuring writes the proposal (W3-NK-01); then T-API-121 and T-API-122 can pass

## 09 — WHAT IS NOT DONE | What we will not claim this week
Speaker: Nikhil
Sources: IS_STUB markers, BOARD and the real-graph runs on integration b65e59f, Wed 9 Dec 2026
Notes: Read this slide slowly. It is the honest list, and the mentor should hear it from us first.
- STUB: Structuring: no loan proposal, so no review packet and no APPROVE on any real-worker case
- STUB: APPROVE is refused on A, B and C: AMT, DSCR, SEC, TEN and the Udyam record (UDY) are not available yet
- STUB: Upload and ingestion are not wired into the worker; Intake reads seeded synthetic documents (R-HK-01)
- STUB: No model is called anywhere; the CAM Writer is template-only
- PLANNED: Upload screen, evidence viewer and audit viewer in Week 3

## 10 — RISKS AND ASKS | Where Week 2 can still slip
Speaker: Nikhil
Sources: BOARD sections 8.1 and 8.8; requests table, section 7; real-graph runs, Wed 9 Dec
Notes: Name each risk with its fallback. End with the one question for the mentor.
- RISK: Structuring is the missing link: until W3-NK-01, a real case can only be refused, never approved
- RISK: Approvals in the demo run on DEV ONLY demo data; the real path must be shown as refused, with reasons
- RISK: Open PRs (upload service #154) must be reviewed before the Friday 17:00 cut
- ASK: Mentor: is a real-pipeline demo that ends at a refused APPROVE, with its reasons, enough for Week 2?

## 11 — NEXT WEEK | Week 3: documents in through the front door
Speaker: Nikhil
Sources: BOARD section 8.4 Week 3 rows; final plan at the Wed 16 Dec planning
Notes: Everything here is planned, not done. The Wed 16 Dec planning may change it.
- PLANNED: Structuring writes the loan proposal (W3-NK-01): the review packet, then T-API-121 and T-API-122
- PLANNED: KYC, Udyam, bureau and loan-application parsers (W3-RS-07); Credit Risk on parsed documents (W3-RS-01)
- PLANNED: Upload screen (W3-RS-03), evidence viewer (W3-RS-02), ingestion wired into the worker (R-HK-01)
- PLANNED: Ollama client, prompt registry and the CAM Writer's rewording path (Saket, Week 3)
- PLANNED: Payer names in the generator, so POL-CON-001 can PASS or FAIL on A (Sathwik, W3-SW-03)
