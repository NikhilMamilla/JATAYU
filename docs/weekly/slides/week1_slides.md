# Saakshya: Week 1 slides (source text, v1, 1 Dec 2026)
Built by Rishith from `docs/architecture/saakshya_architecture.md` v0.3 and `docs/architecture/api/STATUS.md`, because Nikhil's
outline (`docs/weekly/week1/presentation_outline.md`) was not published yet on 1 Dec. Rebuild against the outline when it exists.
Rendered to `week1.pdf` by `spikes/rishith/build_week1_slides.py`. Every slide is honest: WORKING / STUB / PLANNED.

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

## 4. Team and Week 1 ownership
- Nikhil: contracts, store, orchestrator, synthetic data, CI
- Hansika: ingestion, Intake agent, uploads and evidence API
- Sathwik: finance and reconciliation kernels, Cash-Flow and Fraud agents
- Saket: LLM layer, policy engine, Structuring, Challenger, CAM Writer
- Rishith: API + login, React UI, Credit-Risk scorecard, setup and demo docs
- (Each owner adds one line of Week 1 status here: TO BE FILLED BY OWNER)
- Sathwik: on contracts v0.2.2, money maths, 6 cash-flow calculators and FormulaPort.calc (EMI, DSCR, DSCR_PROFORMA) WORKING (`make check`: 1155 tests pass, 398 of them finance/agents/benchmarks, 100 % line+branch); Cash-Flow and Fraud agents STUB; recon/fraud detectors PLANNED (Week 2, design final)

## 5. API and login (Rishith): WORKING on dev data
- 13 endpoints: login/me/logout, cases, review packet, decision, objection answer, audit, health
- One error format with codes; idempotency keys on every write; 1 MB body limit; security headers
- bcrypt passwords (cost 13), signed tokens, lockout after 5 failures, role re-checked every request
- Decision bound to case version, run, proposal hash and CAM hash: a stale screen cannot approve
- 114 API tests passing, 96 % coverage. STUB: data comes from in-memory dev services until the store is wired (Week 2)

## 6. Officer UI (Rishith): WORKING
- Sign-in, case list, case detail with review summary, synthetic-data banner, API health footer
- Document text is always shown as plain text (a hidden "approve this loan" instruction is displayed, never obeyed)
- 47 web tests; TypeScript strict; types generated from the API contract
- [IMAGE: screenshot_cases.png]
- PLANNED: upload screen, evidence viewer, decision screen (Week 2/3)

## 7. Credit-Risk scorecard (Rishith): WORKING (synthetic bands)
- Deterministic grade A-E from bureau and cash-flow facts; thin-file card (best grade B)
- Knock-outs: KYC mismatch or critical fraud -> E; high fraud -> D; missing data -> INCONCLUSIVE, never a guess
- Strict YAML loader: no floats, no duplicate keys, bands checked, total 100; versioned and hashed
- 130 scoring tests incl. property tests; 18 sanity profiles spread across all grades
- PAN / GSTIN / Udyam structure checks and name matching (75 tests); agent itself: Week 2

## 8. Safety built in from day one
- No disbursal anywhere: tests scan the API contract and the UI source for such wording
- Human approval mandatory; approve = "approve for sanction" -> draft sanction record only
- Fail closed: missing secret or invalid scorecard -> the service refuses to start
- Every login and decision attempt is audited (hash-chained log)

## 9. Status today (honest)
- WORKING: toolchain, CCR-004, API skeleton with login, UI shell, scorecard engine, identity checks, setup guide
- STUB: dev services behind the API; evidence viewer placeholder
- PLANNED: real store wiring, uploads, agents, decision screen, CAM view
- BLOCKED on contracts v0.1/v1.0: gap list, Credit-Risk agent stub, contract type adapters

## 10. Next week and what we need
- Week 2: wire the API to the store and lifecycle; uploads and evidence (with Hansika); decision screen; real Credit-Risk agent
- Needs: contracts v1.0; lifecycle signatures; metric definitions (ABB, DSCR); decision on the 70 % data threshold
- Questions?
