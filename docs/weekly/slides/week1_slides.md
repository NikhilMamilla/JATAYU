# Saakshya: Week 1 slides (source text, v3, 4 Dec 2026)
Built by Rishith from `docs/architecture/saakshya_architecture.md` v0.3, the owners' STATUS files and merged inputs, because
Nikhil's outline (`docs/weekly/week1/presentation_outline.md`) is not published yet (checked 4 Dec). Rebuild against the outline
when it exists. Rendered to `week1.pdf` by `spikes/rishith/build_week1_slides.py`. Every slide is honest: WORKING / STUB / PLANNED.
Sources (4 Dec 2026, contracts 0.2.5, `integration` at `41a2b5a`): Sathwik's line copied from
`docs/architecture/finance/WEEK1_SLIDES.md`; Nikhil's line and slides 5-7 from `docs/weekly/slides/nikhil_week1_input.md` (labels
kept; PR #39 now merged, contracts now 0.2.5); Hansika's and Saket's lines from their merged STATUS / WEEK1_REPORT files. Test
counts re-measured on 4 Dec with `pytest -q <folder>` in the dev container.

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

## 4. Team and Week 1 status (4 Dec)
- Nikhil: contracts v0.2.5 WORKING (PR #45, merged); store approval invariant and the shared `objection_blocks_approval` predicate WORKING (151 store tests pass); orchestrator walking skeleton WORKING for the happy/failure paths it covers, STUB for real per-agent timeout enforcement (19 orchestrator tests pass); synthetic scenarios A/B/C WORKING (49 synthetic tests pass), hold-out seeds 1000-1019 PLANNED (documented, not generated); CI's `make check` gate WORKING and blocking, the contract-snapshot check WORKING but non-blocking until the v1.0 freeze (Sun 6 Dec)
- Sathwik: on contracts v0.2.4, money maths, 6 cash-flow calculators and FormulaPort.calc (EMI, DSCR, DSCR_PROFORMA) WORKING (406 finance/agent/benchmark tests pass, 100 % line+branch); Cash-Flow and Fraud agents STUB; recon/fraud detectors PLANNED (Week 2, design final); GPU spike on a 4 GiB laptop: only qwen3:1.7b runs fully on the GPU, all three tested models gave 30/30 schema-valid JSON, 4 of 30 answers obeyed injected text
- Hansika: upload validators (limits, hashing, file checks, PDF password) DONE and merged (PR #19; 100 % branch coverage of the validators, 3 Dec; 120 ingestion tests pass); Intake agent STUB
- Saket: policy engine (14 synthetic rules) and CAM verifier WORKING; Policy agent partly real (11 pre-structuring rules), Structuring, Challenger, CAM Writer STUB; local LLM on CPU (qwen3:4b); 322 tests pass
- Rishith: API, officer UI, scorecard, Credit-Risk STUB, setup/demo docs (slides 8-10)

## 5. Contracts and store (Nikhil): WORKING
- Contracts v0.2.5: 0.2.4 (CCR-002 decisions D1-D4, D6-D11, amendment D-11b) in PR #31, 0.2.5 (CCR-005 pre-freeze items) in PR #45; both merged
- The approval invariant: an LLM-origin objection is advisory only, never blocks approval; one shared function (`objection_blocks_approval`) used identically by `finalize_decision`, `get_review_packet` and the API's `_blocking_view`; a 3-site consistency test proves they agree across 7 mixed-objection scenarios
- `start_run` refuses a second run on a case that is not in `RUN_STARTABLE`, checked inside its own `BEGIN IMMEDIATE` transaction, so two concurrent calls on the same case cannot both succeed (request 5d, PR #39, merged; a concurrency test with 8 threads proves exactly one wins)
- 151 `tests/store` tests pass

## 6. Orchestrator (Nikhil): WALKING SKELETON (WORKING for what it covers)
- The real graph drives synthetic scenarios A/B/C to `AWAITING_APPROVAL`; a forced agent failure routes to a HARD `AGENT_FAILED` objection without reaching the human gate
- A crashed worker's job is requeued and completed by a second worker; a second run on the same case gets `run_no + 1` without touching the first run's rows
- STUB: no real per-agent wall-clock timeout; the shipped mitigation is a heartbeat lifetime cap that bounds how long a hung run can hold its lock, not how long a node may run (owner Nikhil, due Week 2). No LangGraph checkpointer/interrupt yet; no objection gate/loop-back
- 19 `tests/orchestrator` tests pass

## 7. Synthetic data and CI (Nikhil)
- WORKING: scenarios A (clean), B (circular, + single-account variant), C (hidden instruction); 49 `tests/synthetic` tests pass
- PLANNED: hold-out seeds 1000-1019 are documented in `synthetic/README.md`, not yet generated
- WORKING and blocking: `make check` (lint, format, mypy, import-linter, unit tests) is CI's required status check
- WORKING but non-blocking until the freeze: the contract JSON-schema snapshot CI step; a dry run confirms bumping `CONTRACT_VERSION` to `1.0.0` changes no snapshot file's shape (only the one version line), and `make check` stays green at 1.0.0

## 8. API and login (Rishith): WORKING on the real store
- 13 endpoints: login/me/logout, cases, review packet, decision, objection answer, audit, health
- Runs on Nikhil's SQLite store: every change goes through the store's lifecycle functions; approval through its approval invariant
- bcrypt passwords (cost 13), signed tokens, lockout after 5 failures, role re-checked every request
- Decision bound to case version, run, proposal hash and CAM hash: a stale screen cannot approve
- On contracts 0.2.5: applicant name shown as plain text; a second "start run" refused by the store's own guard (PR #39)
- 159 API tests, 32 of them on a real SQLite store; demo data (3 cases) stays a DEV ONLY STUB for the UI demo

## 9. Officer UI (Rishith): WORKING
- Sign-in, case list, case detail with review summary, synthetic-data banner, API health footer
- Document text and the applicant name are always shown as plain text (a hidden "approve this loan" instruction is displayed, never obeyed)
- 49 web tests; TypeScript strict; types generated from the API contract
- [IMAGE: screenshot_cases.png]
- PLANNED: upload screen, evidence viewer, decision screen (Week 2/3)

## 10. Credit-Risk scorecard (Rishith): WORKING (synthetic bands)
- Deterministic grade A-E from bureau and cash-flow facts; thin-file card (best grade B)
- Knock-outs: KYC mismatch or critical fraud -> E; high fraud -> D; missing data -> INCONCLUSIVE, never a guess
- Rerun on the synthetic scenarios (4 Dec, after the PR #47 data fix, DSCR 3.3333): clean case A grades A (92 points) once fraud checks exist; C (hidden instruction) gets exactly A's facts
- 146 scoring tests and 108 identity/agent tests; result maps to the contract RiskAssessment
- Credit-Risk agent: STUB until Week 2 (no fraud detector yet, so a real run is INCONCLUSIVE today)

## 11. Safety built in from day one
- No disbursal anywhere: tests scan the contracts, the API contract, the store adapter and the UI for such wording
- Human approval mandatory; approve = "approve for sanction" -> draft sanction record only, written only by the store
- Fail closed: missing secret, demo data outside dev or invalid scorecard -> the service refuses to start
- Every login and decision attempt is audited (hash-chained log, verified by test)

## 12. Status today (honest, 4 Dec)
- WORKING: toolchain, contracts 0.2.5, store + approval invariant + start_run guard, orchestrator skeleton (what it covers), API on the store, UI shell, upload validators, finance calculators, policy engine, scorecard
- STUB: the agents (honest stubs; Policy partly real); per-agent timeout; demo data behind the API in dev; evidence viewer placeholder
- PLANNED: uploads end to end, fraud detectors, decision screen, CAM view, hold-out seeds
- Tests (4 Dec, this branch): `make check` 2032 passed, 4 expected xfails; web 49 passed

## 13. Next week and what we need
- Week 2: per-agent timeouts and the objection gate; uploads and evidence (with Hansika); fraud detectors; decision screen; real Credit-Risk agent
- Needs: the v1.0 contract freeze (Sun 6 Dec 12:00); a fraud detector for real grades; scenario B with full documents (request #7)
- Questions?
