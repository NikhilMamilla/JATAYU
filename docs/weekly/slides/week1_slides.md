# Saakshya: Week 1 slides (source text, v2, 3 Dec 2026)
Built by Rishith from `docs/architecture/saakshya_architecture.md` v0.3 and the owners' STATUS files, because Nikhil's
outline (`docs/weekly/week1/presentation_outline.md`) is not published yet (checked 3 Dec). Rebuild against the outline when it
exists. Rendered to `week1.pdf` by `spikes/rishith/build_week1_slides.py`. Every slide is honest: WORKING / STUB / PLANNED.
Numbers checked on 3 Dec 2026 (contracts 0.2.2; test counts from `pytest --collect-only` on Rishith's branch).

## 1. Saakshya: evidence-driven MSME loan underwriting desk
- Team Abhyudaya (BVRIT), Virtusa Jatayu Season 6, Use Case 1
- Week 1 (1-7 Dec 2026): architecture, contracts, walking skeleton
- All data shown is SYNTHETIC. Decision support only: a human officer decides.

## 2. The problem and our approach
- MSME loan files: bank statements, GST, ITR, financials, KYC, bureau: slow and error-prone to appraise by hand
- Saakshya extracts evidence-tagged facts, computes every number in code, detects cross-document fraud, enforces policy in code
- A Challenger attacks the proposal; the memo (CAM) cites evidence for every claim
- Hard rules: no automatic disbursal; fraud flags traceable to transaction ids; policy limits in code; human approval mandatory

## 3. Architecture (approved v0.3)
- Layers: contracts -> store / kernel (pure maths, scorecard) / llm -> ingestion -> 8 agents -> orchestrator -> API + web UI
- 8 agents: Intake, Cash-Flow, Fraud, Credit Risk, Policy, Structuring, Challenger, CAM Writer
- Numbers never come from an LLM; money is integer paise; no float in contracts or kernel
- Everything runs in one pinned Docker toolchain (same versions on every laptop)

## 4. Team and Week 1 status (owners' STATUS files and the repo, 3 Dec)
- Nikhil: contracts 0.2.2 merged (v1.0 freeze Sun 6 Dec 12:00); store with approval invariant, job queue, hash-chained audit (78 tests); synthetic scenarios A, B, C with labels (49 tests); orchestrator PLANNED
- Hansika: upload validators (limits, hashing, file checks, PDF password) DONE on her branch (100 % branch coverage); Intake agent STUB; not merged into integration yet
- Sathwik: on contracts v0.2.2, money maths, 6 cash-flow calculators and FormulaPort.calc (EMI, DSCR, DSCR_PROFORMA) WORKING (`make check`: 1176 tests pass, 398 of them finance/agents/benchmarks, 100 % line+branch); Cash-Flow and Fraud agents STUB; recon/fraud detectors PLANNED (Week 2, design final)
- Saket: policy engine and CAM verifier DONE on his branch; Policy, Structuring, Challenger, CAM Writer agents STUB; local LLM BLOCKED (no GPU visible to Docker in WSL)
- Rishith: API on the real store, officer UI, scorecard, Credit-Risk STUB, setup/demo docs (slides 5-7)

## 5. API and login (Rishith): WORKING on the real store
- 13 endpoints: login/me/logout, cases, review packet, decision, objection answer, audit, health
- Runs on Nikhil's SQLite store: every change goes through the store's lifecycle functions; approval through its approval invariant
- bcrypt passwords (cost 13), signed tokens, lockout after 5 failures, role re-checked every request
- Decision bound to case version, run, proposal hash and CAM hash: a stale screen cannot approve
- 149 API tests, 22 of them on a real SQLite store; demo data (3 cases) stays a DEV ONLY STUB for the UI demo

## 6. Officer UI (Rishith): WORKING
- Sign-in, case list, case detail with review summary, synthetic-data banner, API health footer
- Document text is always shown as plain text (a hidden "approve this loan" instruction is displayed, never obeyed)
- 48 web tests; TypeScript strict; types generated from the API contract
- [IMAGE: screenshot_cases.png]
- PLANNED: upload screen, evidence viewer, decision screen (Week 2/3)

## 7. Credit-Risk scorecard (Rishith): WORKING (synthetic bands)
- Deterministic grade A-E from bureau and cash-flow facts; thin-file card (best grade B)
- Knock-outs: KYC mismatch or critical fraud -> E; high fraud -> D; missing data -> INCONCLUSIVE, never a guess
- Rerun on the synthetic scenarios: clean case A grades A once fraud checks exist; C (hidden instruction) gets exactly A's facts
- 146 scoring tests and 82 identity/agent tests; result maps to the contract RiskAssessment
- Credit-Risk agent: STUB until Week 2 (no fraud detector yet, so a real run is INCONCLUSIVE today)

## 8. Safety built in from day one
- No disbursal anywhere: tests scan the contracts, the API contract, the store adapter and the UI for such wording
- Human approval mandatory; approve = "approve for sanction" -> draft sanction record only, written only by the store
- Fail closed: missing secret, demo data outside dev or invalid scorecard -> the service refuses to start
- Every login and decision attempt is audited (hash-chained log, verified by test)

## 9. Status today (honest, 3 Dec)
- WORKING: toolchain, contracts 0.2.2, store + approval invariant, API on the store, UI shell, finance calculators, scorecard
- STUB: all 8 agents (honest stubs); demo data behind the API in dev; evidence viewer placeholder
- PLANNED: orchestrator and worker, uploads, fraud detectors, decision screen, CAM view
- BLOCKED: local LLM (no GPU in Docker on WSL); make check 1176 passed, web 48 passed

## 10. Next week and what we need
- Week 2: orchestrator and worker; uploads and evidence (with Hansika); decision screen; real Credit-Risk agent
- Needs: contracts 0.2.3 and the v1.0 freeze; a fraud detector for real grades; scenario B with full documents
- Questions?
