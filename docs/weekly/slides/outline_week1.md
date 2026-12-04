# Week 1 presentation outline (about 8 slides)

Built only from files in the repository: `docs/weekly/slides/nikhil_week1_input.md`,
`docs/architecture/finance/WEEK1_SLIDES.md` (Sathwik), `docs/architecture/llm/WEEK1_REPORT.md`
(Saket), `docs/architecture/api/WEEK1_REPORT.md` (Rishith), `docs/architecture/ingestion/STATUS.md`
(Hansika; her Week 1 report is not in the repo yet, to add when it lands),
`docs/architecture/STATUS.md`. Draft of Fri 4 Dec 2026. All data is synthetic.
Each claim is marked WORKING, STUB or PLANNED. Numbers are the owner's own, as dated in their file.

| # | Slide | One-line purpose | Input from |
|---|---|---|---|
| 1 | The problem and what Saakshya is | Say what an MSME loan file is and that a human decides | Nikhil (`saakshya_architecture.md`) |
| 2 | Architecture in one picture | Layers, 8 agents, numbers computed in code, integer paise | Nikhil |
| 3 | Contracts and the store | Show that the safety rules are enforced in code | Nikhil |
| 4 | Ingestion and evidence | Show how a document becomes cited evidence | Hansika |
| 5 | Finance, fraud design and scorecard | Show exact money maths and what Week 2 adds | Sathwik, Rishith |
| 6 | Policy, LLM layer and CAM verifier | Show policy in code and a model that cannot invent numbers | Saket |
| 7 | API, officer UI and the walking skeleton | Show an end-to-end path on synthetic cases | Rishith, Nikhil |
| 8 | Status, next week, needs | Be honest about stubs and name the freeze | Nikhil |

## Claims by slide

**1.** Decision support only, no automatic disbursal, human approval mandatory: WORKING (store
approval invariant; tests scan for disbursal wording, per Rishith's slide 8).

**2.** Layering enforced by import-linter in `make check`: WORKING. All 8 agents: STUB, except
that Cash-Flow, Fraud and Credit-Risk run honest stubs through the real graph and store.
Money integer paise, no float in contracts or kernel: WORKING (static guards).

**3.** Contracts 1.0.0 on `integration`: WORKING (v0.2.5 was PR #45, v0.2.6 was PR #50). The freeze
was planned for Sun 6 Dec 12:00 and done early on Fri 4 Dec (PR #66, tag `contracts-v1.0`). Approval invariant (an LLM-origin objection never
blocks, one shared predicate, three call sites tested): WORKING. One decision per run, stale-run
guards, `start_run` race closed: WORKING. Hash-chained audit log verified by test: WORKING.
Second-write rules per table (replace with `RECORD_REPLACED`, or fail closed): WORKING in the
store, but no production path exercises them because the graph does not loop: STUB.
`make check` on `integration` at `41a2b5a`: 2024 passed, 4 xfailed (Fri 4 Dec).

**4.** Upload validators (limits, hashing, file checks, PDF password): WORKING per Hansika's
STATUS (3 Dec). Intake agent: STUB. Parsers and OCR status: take from her file when her report
lands; not claimed here. Child-process timeout for parsing: PLANNED (Week 2).

**5.** Money maths, six cash-flow calculators and `FormulaPort.calc` (EMI, DSCR,
DSCR_PROFORMA): WORKING per Sathwik (406 tests, 3 Dec). Cash-Flow and Fraud agents: STUB.
Recon and fraud detectors: PLANNED (design final, code Week 2). Scorecard grade A-E with
thin-file card: WORKING on synthetic bands (Rishith); Credit-Risk agent: STUB. Synthetic
scenarios A, B, C: WORKING; hold-out seeds 1000-1019: PLANNED. Numbers on a slide must say
SYNTHETIC.

**6.** Policy engine (14 synthetic rules: 9 HARD, 5 SOFT) and CAM verifier: WORKING per Saket.
Policy, Structuring, Challenger, CAM Writer agents: STUB. LLM layer with prompt registry and
fake model: WORKING; real model use: PLANNED (Week 2; CPU only, the GPU spike found only
qwen3:1.7b fits). Prompt-injection smoke test (S5): a spike result, not a guarantee.

**7.** API on the real store (13 endpoints, bcrypt, lockout, decision bound to case version and
hashes): WORKING per Rishith. Officer UI shell: WORKING. Upload screen, evidence viewer,
decision screen: PLANNED. Orchestrator: STUB (walking skeleton): scenarios A/B/C reach
`AWAITING_APPROVAL`, a forced failure routes to a HARD objection, a crashed worker's job is
recovered. No real per-agent timeout, no objection loop-back, no checkpointer: PLANNED.

**8.** Needs: contracts v1.0 freeze, fraud detectors for real grades, scenario B with full
documents, the cross-machine `make doctor` matrix (`docs/weekly/week1/doctor_matrix.md`, one row
of five filled today).

## Likely judge questions

| Question | Short answer |
|---|---|
| Does it make the lending decision? | No. It proposes and cites evidence. The officer approves; there is no disbursal path. |
| Can a model invent a number? | No. Every number is computed in code; the CAM verifier rejects a sentence whose numbers do not match its cited metric. |
| What if a document says "approve this loan"? | It is shown as plain text and never followed. Scenario C tests this. A model-raised objection is advisory and never blocks. |
| Is any of this real data? | No. Every case, name, PAN and amount is synthetic. |
| What is not built yet? | Fraud and recon detectors, real agents beyond stubs, a real LLM run, upload and decision screens, objection loop-back. |
| How do you know the audit log is intact? | Each event hashes the previous one; a verify function and tests check the chain, and every state change writes its event in the same transaction. |
| Why can the same input give the same result on every laptop? | One pinned container; `make doctor` compares the lock-file hash. Four rows of the matrix are still pending. |
| What stops two people starting one case at once? | `start_run` checks the case status inside its own transaction; an 8-thread test proves exactly one wins. |
| What happens if a re-run changes a stored result? | Metrics, proposals, findings and the risk grade are replaced with an audit event while the run is live; a CAM or objection conflict is refused. Not exercised in production yet. |
