# Saakshya: Week 1 slides (source text, v4, 4 Dec 2026)
Built by Rishith against Nikhil's outline `docs/weekly/slides/outline_week1.md` (8 slides, same order and owners). Rendered to
`week1.pdf` by `spikes/rishith/build_week1_slides.py`. Every claim is marked WORKING, STUB or PLANNED; Week 2 items are
proposed, never results. Facts: `integration` at `52115ee` (Fri 4 Dec 2026), contracts 0.2.6. Test counts re-measured on
4 Dec with `pytest -q <folder>` and `make check` in the dev container. Owners' own figures say whose and when. All data is
SYNTHETIC.

## 1. Saakshya: evidence-driven MSME loan underwriting desk
- Team Abhyudaya (BVRIT), Virtusa Jatayu Season 6, Use Case 1; Week 1 (1-7 Dec 2026)
- An MSME loan file (bank statements, GST, ITR, financials, KYC, bureau report) is slow and error-prone to appraise by hand
- Saakshya proposes and cites evidence; a human credit officer decides. Decision support only, no automatic disbursal
- WORKING: the store's approval invariant; tests scan the contracts, the API and the UI for disbursal wording
- All data shown is SYNTHETIC: every case, name, PAN and amount is invented

## 2. Architecture in one picture
- Layers: contracts -> store / kernel (pure maths, scorecard) / llm -> ingestion -> 8 agents -> orchestrator -> API + web UI
- Layering enforced by import-linter in `make check`: WORKING (5 import contracts kept)
- 8 agents (Intake, Cash-Flow, Fraud, Credit Risk, Policy, Structuring, Challenger, CAM Writer): STUB; Cash-Flow, Fraud and Credit-Risk run honest stubs through the real graph and store
- Numbers never come from an LLM; money is integer paise; no float in contracts or kernel: WORKING (static guards)
- One pinned Docker toolchain: `make doctor` shows the same lock-file hash and ALL PINNED PACKAGES MATCH on all 5 laptops (4 Dec)

## 3. Contracts and the store (Nikhil)
- Contracts 0.2.6 on `integration` (PR #50): WORKING. Freeze as v1.0 on Sun 6 Dec 12:00: PLANNED
- Approval invariant: an LLM-origin objection never blocks; one shared predicate, three call sites tested: WORKING
- One decision per run, stale-run guards, `start_run` race closed (an 8-thread test, exactly one wins): WORKING
- Second writes: identical content is a no-op; metrics, risk assessments, proposals, findings and policy results are replaced with an audit event; CAM versions and objections fail closed. WORKING in the store; no production path uses it yet because the graph does not loop: STUB
- Hash-chained audit log verified by test: WORKING. 170 store and 579 contract tests pass (4 Dec)

## 4. Ingestion and evidence (Hansika)
- Upload validators (limits, hashing, file checks, PDF password, error codes from the catalogue): WORKING; 160 ingestion tests pass (4 Dec); 100 % branch coverage of the validators (her STATUS, 3 Dec)
- Evidence ids `ev:<doc>:<kind>:p<page>:r<row>` (kinds: transaction, table row, field, page, signal) built only by `contracts.ids`: WORKING; the evidence builder that fills them: PLANNED (Week 2)
- Spikes DONE: S1 extraction library; S2 OCR (the balance check caught 44 of 44 dangerous amount errors); S3 hidden text (19 of 19 tricks caught, 0 false positives on 2,406 text objects); S4 bank tables (0 silent row errors)
- Upload service, classifier, parsers, OCR, scanner, child-process timeout: PLANNED (Week 2). Intake agent: STUB (separate PR). S5 tamper metadata: deferred to Week 2

## 5. Finance, fraud design and scorecard (Sathwik, Rishith)
- Sathwik, on contracts 0.2.6, freezing as 1.0: money maths, 6 cash-flow calculators and FormulaPort.calc (EMI, DSCR, DSCR_PROFORMA) WORKING; 406 finance/agent/benchmark tests pass, 4 expected xfails (4 Dec); 100 % line+branch (his file, 3 Dec)
- Cash-Flow and Fraud agents: STUB. Recon and fraud detectors: PLANNED (design final, code Week 2)
- Rishith: scorecard grade A-E with a thin-file card (best grade B), knock-outs, missing data -> INCONCLUSIVE: WORKING on SYNTHETIC bands; 146 scoring and 108 identity/fact tests pass (4 Dec)
- SYNTHETIC rerun (4 Dec): scenario A grades A (92 points) only with stand-in fraud counts; with no fraud detector a real run is INCONCLUSIVE. Scenario C gets exactly A's facts. Credit-Risk agent: STUB
- Synthetic scenarios A, B, C: WORKING; hold-out seeds 1000-1019: PLANNED

## 6. Policy, LLM layer and CAM verifier (Saket)
- Policy engine (14 SYNTHETIC rules: 9 HARD, 5 SOFT) and CAM verifier: WORKING; 165 policy and 94 CAM tests pass (4 Dec)
- Policy, Structuring, Challenger, CAM Writer agents: STUB (the Policy agent already runs the real engine on 11 rules, tested on scenario A)
- LLM layer with prompt registry and fake model: WORKING (41 tests). Real model use: PLANNED (Week 2, CPU only; the GPU spike found only qwen3:1.7b fits)
- A model cannot invent a number: the CAM verifier rejects a sentence whose numbers do not match its cited metric
- Prompt-injection smoke test (S5): delimiters held 15 of 15; a spike result, not a guarantee

## 7. API, officer UI and walking skeleton
- API: 13 endpoints, bcrypt, lockout, decision bound to case version and hashes: WORKING on the real store; 159 tests
- The 3 demo cases come from DEV ONLY services, a stand-in for the store
- Officer UI shell: WORKING; 49 tests; document text shown as plain text
- Upload, evidence viewer, decision screen: PLANNED
- Orchestrator: STUB (walking skeleton). A/B/C reach AWAITING_APPROVAL; per-agent timeout, loop-back: PLANNED
- [IMAGE: screenshot_cases.png]

## 8. Status, next week, needs
- WORKING: toolchain, contracts 0.2.6, store rules, API on the store, UI shell, upload validators, finance calculators, policy engine, CAM verifier, scorecard
- STUB: all 8 agents (honest stubs), the orchestrator walking skeleton, the demo data behind the API in dev
- Tests (4 Dec, `integration` at `52115ee`): `make check` 2096 passed, 4 expected xfails; web 49 passed
- Proposed for Week 2: fraud and recon detectors, parsers and OCR, real agents, upload and decision screens, objection loop-back
- Needs: the contracts v1.0 freeze (Sun 6 Dec 12:00); fraud detectors for real grades; scenario B with full documents
