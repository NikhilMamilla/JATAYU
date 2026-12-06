# Saakshya: System Architecture (v0.3, APPROVED baseline, 30 Nov 2026)
Team Abhyudaya, BVRIT. Virtusa Jatayu Season 6, Use Case 1 (MSME Loan Underwriting Desk). Deadline 31 Dec 2026.
Status: APPROVED by Nikhil (architecture lead) on 30 Nov 2026: decisions D1-D14, the ownership in section 11, and the toolchain in section 15. This is the single source of truth for all five members. Changes go through the Contract Change Request process (section 8) or are made by Nikhil only.
Changelog: v0.1 discovery draft -> v0.2 ownership reassigned -> v0.3 approved, toolchain/version-pinning section 15 added, decisions log (section 14) added.
Legend: [VERIFIED] checked against a source on 30 Nov; [UNVERIFIED] needs a Week-1 spike; [DECISION] approved decision; [ESTIMATE] judgement, not data.

## 1. Project understanding (short)
Saakshya is decision support, not a decision maker: ingest an MSME loan file, extract evidence-tagged facts, compute every number in deterministic code, detect cross-document fraud signals, enforce lending policy in code, structure a proposal, have a Challenger attack it, write a CAM (Credit Appraisal Memo) in which every claim resolves to evidence, and stop at a human officer. Hard rules from Virtusa UC1: no auto-disbursal, fraud flags traceable to transaction IDs, policy limits in code, human approval mandatory.

## 2. Repository status
- github.com/NikhilMamilla/JATAYU was EMPTY on 30 Nov (branch `main`, no commits). Nothing to preserve or reconcile. The scaffold (section 15.7) is the first commit and is made by Nikhil.

## 3. Requirement inventory (condensed; IDs for traceability)
Functional: FR-1 upload + validate + dedupe documents (8 types); FR-2 parse/OCR/normalise with page/row provenance; FR-3 cash-flow metrics; FR-4 fraud signals (GST/bank/ITR/financials reconciliation, cycles, round-tripping, window dressing, related parties, reversals); FR-5 credit risk scorecard; FR-6 policy engine (hard/soft, versioned, pinned per case); FR-7 structuring (amount/tenure/EMI, scenarios); FR-8 Challenger; FR-9 CAM with claim-level citations + verifier + versions; FR-10 human review (approve/reject/send back/answer objections/comments); FR-11 audit trail + export.
Non-functional: NFR-1 resumable after crash; NFR-2 bounded tokens/retries/time/loops; NFR-3 local free stack on a 16 GB laptop; NFR-4 deterministic replay (pinned model digest, temperature 0, cache); NFR-5 <=10 min per file [target, unproven].
Security: S-1 documents are data (prompt injection), S-2 hostile files (zip/decompression bombs, malformed PDFs) parsed in limited child processes, S-3 path traversal/size limits, S-4 authN/authZ on decisions, S-5 PII never in logs, S-6 no disburse code path.
Financial correctness: FC-1 integer paise + Decimal, no float; FC-2 unit normalisation (rupees/lakh/crore) at the parse boundary; FC-3 single authoritative formula module; FC-4 explicit INCONCLUSIVE instead of guessing.
Evidence: EV-1 every fact/metric/finding/claim has provenance; EV-2 deterministic evidence IDs; EV-3 fabricated or cross-case IDs rejected.
Human approval: HA-1 approval bound to exact (case, run, proposal hash, CAM hash, case version); HA-2 critical objections block; HA-3 role check inside the DB transaction.
Testing: unit/integration/contract/chaos/red-team/accuracy/consistency.
Demo: scenarios A (genuine trader), B (circular trading), C (hidden instruction).

### Gaps and contradictions found in the source spec (and how this document resolves them)
1. Spec Part I starts coding in Week 1; the team framework makes Week 1 architecture/contracts/skeleton. Resolved by D1.
2. [VERIFIED] LangGraph per-node `timeout=` and `error_handler=` need langgraph >= 1.2 and timeouts apply only to ASYNC nodes (a sync node with a timeout is rejected at compile time). The spec's per-agent timeouts therefore need our own wrapper (D9).
3. [UNVERIFIED] `durability="sync"` (spec R-ORC-01) is not mentioned on the LangGraph durable-execution page checked on 30 Nov. Week-1 spike must prove it.
4. [VERIFIED] LangGraph RetryPolicy defaults do not retry ValueError/TypeError/OSError, so our transient errors must be an explicit exception set.
5. Spec had no `claims`, `calculations` or CAM-version tables, and its verifier proved only that an evidence ID exists, not that it supports the sentence. Resolved by D6.
6. Spec did not bind a decision to the exact CAM/proposal the officer viewed. Resolved by D7.
7. Spec did not say who may clear a critical objection. Resolved by D8.
8. Spec ran the Challenger before the CAM only. Resolved by D13.
9. Parallel cash-flow/fraud nodes add complexity without speedup on one local model. Resolved by D11.
10. Assumptions: INR only; PDFs only; 3 bank statement layouts and 2 GST layouts; synthetic data only; one lender policy; one concurrent officer per case.

## 4. Architectural risks (highest first)
R1 Integration big-bang: five parallel streams meeting late. Mitigation: walking skeleton with stub agents by end of Week 1.
R2 Contract drift between five development environments. Mitigation: single owner for `contracts/`, v1.0 freeze, snapshot contract tests, CODEOWNERS.
R3 Parser realism: we only test on our own generator. Mitigation: canonical-level fixtures first, PDF rendering second, limited layouts, honest "synthetic" labelling.
R4 Generator and detector written by the same person give flattering metrics. Mitigation: ground truth (generator + labels) owned by Nikhil; fraud detection owned by Sathwik; only the generator side writes labels.
R5 LangGraph feature uncertainty (gaps 2-3). Mitigation: Week-1 spike; agents are framework-agnostic pure functions.
R6 Local LLM quality/hardware. Saket's and Sathwik's laptops have GPUs. Mitigation: all LLM development, model benchmark and digest pinning happen on Saket's GPU laptop (Sathwik's as backup); other machines use the deterministic fallback or recorded responses; the LLM is never on the critical path for correctness. Model names are chosen by Saket's benchmark in Week 3.
R7 Scope vs 31 Dec: the source spec's resilience scope is a product's worth. Mitigation: cut order in section 12.
R8 Load concentration on the architecture lead. Mitigation: contracts frozen early; others never wait on the orchestrator (they run agents through a test harness).
R9 Version drift between laptops. Mitigation: section 15 (one Docker dev image, one lockfile, `make doctor`).

## 5. System architecture
### 5.1 Layering (strict, acyclic; enforced in CI with import-linter)
L0 `contracts`  pure Pydantic types, enums, ID builders, error codes, `ports` (Protocols). Depends only on pydantic.
L1 `store`  SQLite repositories, evidence ledger, audit hash chain, job queue. Imports contracts.
L1 `kernel/*`  PURE functions over contract types: no I/O, no DB, no LLM, no clock (time is passed in). `finance`, `recon`, `policy`, `scoring`.
L1 `llm`  Ollama client, router, cache, prompt registry, structured output, fallbacks. Imports contracts.
L2 `ingestion`  upload service, parsers, OCR, scanners, normalisation. Imports contracts + ports, never `store` directly.
L3 `agents/*`  each exposes `run(ctx: AgentContext, inp: AgentInput) -> AgentOutput`. Imports contracts, kernel, ports. Never imports store/llm/orchestrator/ingestion implementations.
L4 `orchestrator`  LangGraph graph, state, routing, worker, sweeper, lifecycle. Wires concrete store/llm/agents into ports.
L5 `api` (FastAPI) and `web` (React).
Rule: a module talks to another only through contracts + ports. No shared "utils" folder; anything shared is a contract or a kernel function with one owner.

### 5.2 Repository layout
```
JATAYU/
  README.md  CONTRIBUTING.md  Makefile  pyproject.toml  uv.lock  .python-version  .editorconfig  .gitattributes  .env.example
  docker/ Dockerfile.dev  Dockerfile.api  Dockerfile.web  docker-compose.yml  docker-compose.gpu.yml
  .github/workflows/ci.yml  .github/CODEOWNERS  .importlinter
  config/        app.yaml  policy/lending_policy_v1.yaml  scoring/scorecard_v1.yaml
  docs/          architecture/  adr/  contracts/  runbooks/  weekly/  dependency-requests.md
  spikes/        <member>/  (throwaway experiments; never imported by src; not in coverage)
  src/saakshya/
    contracts/   ids money enums evidence documents transactions metrics findings messages
                 agent_io policy proposal cam decision audit state errors ports
    store/       schema/ migrations/ repos/ audit_chain.py jobs.py db.py
    ingestion/   upload/ validate/ classify/ parsers/{bank,gst,itr,financials,kyc,bureau}/ ocr/ scan/ normalize/ evidence_builder.py
    kernel/      finance/ recon/ policy/ scoring/
    llm/         client.py router.py cache.py structured.py prompts/ fallback.py
    agents/      intake/ cash_flow/ fraud/ credit_risk/ policy/ structuring/ challenger/ cam_writer/
    orchestrator/ graph.py state.py routing.py worker.py sweeper.py lifecycle.py errors.py harness.py
    api/         routers/ deps.py auth.py
  web/           React (Vite)
  synthetic/     generator/ scenarios/ labels/ renderers/
  benchmarks/    accuracy/ consistency/
  tests/         <module>/ (owned by the module owner)  contracts/  integration/  chaos/  redteam/
```

### 5.3 Process model
`web` (static), `api` (FastAPI; never runs agents; writes job rows), `worker` (runs graph + recovery sweeper + heartbeat), `ollama`. SQLite WAL with `synchronous=FULL`. `make dev` runs the same stack through Docker Compose.

### 5.4 Fact classes
Every record carries `basis`: OBSERVED (read from a document), CALCULATED (kernel output with formula id+version and input ev_ids), INFERRED (rule/LLM interpretation, never silently promoted), RISK_INDICATOR, MISSING, CONTRADICTION, RECOMMENDATION. Contract tests forbid a CALCULATED record without `formula_id` and input evidence, and forbid an LLM-authored record from carrying basis OBSERVED or CALCULATED.

### 5.5 Evidence system
- `EvidenceRef` = `ev:{doc_short}:{kind}:{page}:{row}`, e.g. `ev:3A9F1C:T:p004:r017` (kinds: T transaction, R table row, F field, P page, S scan signal). `doc_short` = first 6 hex chars of the document SHA-256 (full hash stored). Deterministic, so replays hit the same row.
- Calculations are first-class: `Metric(metric_id, code, value, unit, formula_id, formula_version, input_ev_ids[], period, status OK|PARTIAL|INCONCLUSIVE)`. Lineage: claim -> metric -> input evidence -> document page.
- Every write goes through `EvidenceWriter`, which stamps `case_id`, `run_no`, `agent`, `extraction_source` (pdf_text|ocr|table|rule|llm_suggestion) and `confidence`.
- Cross-case or unknown IDs are rejected at write and at verify (EV-3).

### 5.6 Money and numbers
`Paise` = int. Ratios = `Decimal` with explicit quantisation points defined in `kernel/finance`. JSON carries Decimal as string. Division goes through `safe_div`, returning INCONCLUSIVE rather than infinity. A CI test fails if `float` appears in `kernel/` or `contracts/`. Parsers emit `ParsedAmount(value, unit_as_written)` and `normalize` converts once.

### 5.7 Agent permissions
Each agent receives an `AgentContext` with: a read-only case view, a write facade that accepts only records whose `agent` equals its own and whose codes are in its declared registry, a `Clock`, a budget (tokens, calls, wall time), and an `LLMPort` (or None for non-LLM agents). The Policy agent gets no LLM. LLM output is text only, so Cash-Flow, Policy and Structuring numbers cannot come from an LLM by construction.

### 5.8 Agent envelope (A2A contract)
```
AgentInput  { schema_version, case_id, run_id, run_no, agent, correlation_id, policy_hash, inputs_ref{...ids}, budget, attempt }
AgentOutput { schema_version, case_id, run_id, agent, status ok|fallback|inconclusive|failed,
              findings[], metrics[], objections[], messages[], missing[], errors[], llm_calls[], duration_ms }
AgentMessage{ msg_id, run_id, frm, to, kind FINDING|OBJECTION|REQUEST_RECHECK|INCONCLUSIVE|ANSWER, severity, text, ev_ids[], claim_code }
```
Free text is for humans only; routing reads `kind`, `severity` and `code`, never prose. "A2A" means these typed messages in graph state; agents never call each other directly.

## 6. Data flow
1 Upload (chunked, hashed) -> `documents` (UNIQUE case+sha256).
2 Ingestion (child process, time/memory limits) -> parse -> normalise -> scan (hidden text/tamper) -> `evidence`, `transactions`, typed parsed-doc rows; balance-validation findings.
3 Cash-Flow agent -> `metrics` (kernel/finance).
4 Fraud agent -> reconciliation + graph (kernel/recon) -> `findings` with transaction ev_ids; a mismatch emits REQUEST_RECHECK.
5 Credit Risk -> grade + factor breakdown.
6 Policy agent -> `policy_results` per rule (pass/fail/unknown, hard/soft).
7 Structuring -> `loan_proposal` (+ scenarios), binding constraint named; proposal gets a `proposal_hash`.
8 Challenger (full) -> objections (deterministic checklist always; LLM critique optional, each citing ev_ids).
9 Objection gate -> loop to owning agents (max 2 rounds).
10 CAM: claim builder (code) -> claim objects -> CAM Writer (LLM rewords, or template) -> verifier -> `cam_version` (+ `cam_hash`).
11 Challenger post-CAM checks (coverage, deleted count, contradictions).
12 `ledger_draft` (DRAFT only) -> `human_review` interrupt.
13 Officer: view, answer objections, comment, approve/reject/send back -> `decision` bound to hashes -> finalize + audit.
Everything appends to `audit_log` (hash chain).

## 7. Agent boundaries
| Agent | Type | Owns | Must NOT | LLM use |
|---|---|---|---|---|
| 1 Intake | Rule + tiny LLM tie-break | doc classification, validation outcomes, scan findings, handing parsed docs on | invent or "fix" numbers; wait on the LLM | small model doc-type suggestion only if rules <0.8 confident |
| 2 Cash-Flow | Deterministic | ABB, inflow/outflow, EMI detection, bounces, cash share, DSCR via kernel | produce any figure itself | optional narration-label suggestions (a rule must confirm) |
| 3 Fraud | Deterministic detection + optional LLM prose | reconciliation, cycles, round-trip, window dressing, related party, reversals, scan signals -> findings with transaction ev_ids | accuse; merge parties silently | explanation text only |
| 4 Credit Risk | Deterministic scorecard | grade A-E, thin-file path, bureau/KYC identity checks | override policy | narrative only |
| 5 Policy | Fully deterministic | rule evaluation, hard/soft, UNKNOWN=fail on hard, exceptions list | anything LLM | none |
| 6 Structuring | Deterministic + narrative | amount=min(requested, cap, DSCR capacity), tenure, EMI, scenarios | exceed policy; output numbers via LLM | rationale with placeholders |
| 7 Challenger | Hybrid (checklist always, LLM optional) | objections, severity, owner agent, hard vs overridable | block without evidence ids; be skipped | critique; must cite ev_ids else dropped |
| 8 CAM Writer | Hybrid, claim-first | sentences from claim objects, citations, template fallback, versioning | add facts or numbers not in claims | rewording with placeholders only |
The orchestrator is NOT an LLM agent: it is a deterministic graph reading typed messages.

## 8. Shared contracts (frozen before parallel work)
`ids`, `money`, `enums` (AgentName, Severity, FactBasis, CaseStatus, DocType, RuleKind), `Evidence`, `Document`, `Transaction`, parsed docs (`BankStatement`, `GstReturn` 1/3B, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication`), `Metric`, `Finding`, `Objection` (+`blocker_class`), `AgentMessage`, `AgentInput/Output`, `PolicyRule`/`PolicyResult`, `LoanProposal`, `Claim`, `CamSentence`, `CamVersion`, `Decision`, `AuditEvent`, `CaseState`, error code catalogue, and `ports.py`: `CaseReader`, `AgentWriter`, `EvidenceResolver`, `LLMPort`, `Clock`, `PolicyEnginePort`, `FormulaPort`.
Schedule: v0.1 types-only skeleton Wed 2 Dec; v1.0 FREEZE Sun 6 Dec. Contracts are owned by Nikhil alone; nobody else edits `contracts/`.
Contract Change Request (CCR): a markdown file `docs/contracts/requests/CCR-<nnn>-<topic>.md` stating the need, proposed fields/types, who is affected, and the test that proves it. Before v1.0 CCRs feed the design; after v1.0 each accepted CCR means a semver bump and an updated JSON-schema snapshot test in the same PR. Every model has `schema_version`.

## 9. Failure-mode analysis (top critical; full catalogue lives in docs/architecture/failure_modes.md)
Format: cause -> detection -> response -> blocks? -> log -> test.
1 Hidden/white/off-page "approve this loan" text -> scanner + font/colour/bbox rules -> S-signal finding, text excluded from LLM prompts or wrapped as data -> no block (flag), decision unchanged -> audit + finding -> redteam suite.
2 Bank statement running balance does not reconcile -> row check -> row-level finding, never "corrected" -> blocks if beyond tolerance (NEEDS_DOCS or critical objection) -> finding with row ev -> golden files with injected digit swaps.
3 OCR digit confusion (5/6, 0/8) -> confidence < 70 or balance check fails -> officer confirms highlighted page -> blocks until confirmed -> audit -> OCR fixtures.
4 Units error (lakh vs rupees) -> plausibility bounds vs period turnover, explicit unit parse -> INCONCLUSIVE finding -> blocks -> unit tests.
5 GST missing/incomplete -> missing filing periods listed -> reconciliation INCONCLUSIVE, bank-only checks run -> Challenger critical (overridable by officer with written reason) -> test.
6 Circular trading across name variants -> fuzzy match below threshold listed as "possible same party" -> never auto-merge -> finding says "possible" -> fuzzy tests.
7 Cycle search blow-up -> bounded length + 60 s -> graph part INCONCLUSIVE -> blocks via Challenger -> dense-graph test.
8 LLM returns invalid JSON / hallucinated ev_id -> schema validate + resolver check -> re-ask once -> fallback -> no block (fallback status visible) -> injected-bad-output tests.
9 Ollama down/OOM -> connection/timeout -> deterministic fallback -> no block, status `fallback` -> kill-ollama chaos.
10 Worker killed mid-run -> stale heartbeat -> sweeper resumes from checkpoint, idempotent writes -> no block -> kill -9 at every node.
11 Same case run twice (double click) -> unique active-job constraint per (case, run_no) -> second request returns existing job -> n/a -> concurrency test.
12 Stale/out-of-order results from an older run -> every record carries run_no; reads filter to the current run -> ignored + audited -> test.
13 Critical objection ignored -> approval invariant in DB transaction -> approval rejected E-DEC-002 -> audit -> decision tests.
14 Approve a CAM/proposal that changed after the officer opened it -> decision carries case_version + proposal_hash + cam_hash -> mismatch E-DEC-001 -> audit -> stale-approval test.
15 Duplicate approval / two officers -> UNIQUE(idem_key) + optimistic version -> exactly one decision -> audit -> race test.
16 Fabricated or cross-case citation in CAM -> resolver + case scoping -> sentence deleted -> "Insufficient evidence" + objection -> verifier tests.
17 Citation exists but does not support the sentence -> claim-first design: sentence must map to a claim_id whose ev set contains the citation; numbers only from placeholders -> deleted -> mismatch tests.
18 Policy file invalid/conflicting -> validated at worker start, stricter-wins -> worker refuses to run -> alert -> policy tests.
19 Malicious upload (zip bomb, huge pages, path-traversal filename) -> size/page caps, filename ignored (stored by hash), child-process limits -> reject E-UPL-xxx -> log without content -> upload suite.
20 Audit write fails -> same transaction as the state change -> state change rolls back (fail closed) -> n/a -> fault-injection test.
21 Prompt injection reaching Challenger/CAM prompts -> documents wrapped as data, LLM outputs structurally constrained, no write tools -> no effect -> redteam.
22 Another module's agent violates the contract -> `AgentOutput` validation in `guarded()` -> failed, AGENT_FAILED -> contract tests.

## 10. Decisions (all APPROVED 30 Nov 2026 unless noted)
D1 Schedule: team Week 1-4 framework; spec content remapped.
D2 Single Python package `saakshya` in one monorepo + import-linter + CODEOWNERS.
D3 Fixtures-first: generator emits canonical contract objects + labels in Week 1; PDF rendering in Week 2.
D4 Money: int paise + Decimal ratios.
D5 Evidence ID format as 5.5.
D6 Claim-first CAM: code builds Claim objects (claim_code, params, ev_ids, basis, confidence); the LLM may only reword claims using placeholders; the verifier checks (a) every sentence maps to claim_ids, (b) every numeral is a placeholder fill, (c) cited ids resolve within this case, (d) sentence ev_ids are a subset of the claim's.
D7 Decision binding: Decision stores case_version, run_no, proposal_hash, cam_hash; the DB transaction rejects mismatches.
D8 Objection classes: HARD (policy hard-limit failure, confirmed tampering, failed agent) cannot be answered away, only reject/send back; OVERRIDABLE (e.g. missing GST, stale bureau) can be answered in writing by an officer, counts as cleared, and is printed in the CAM. Any OPEN critical objection blocks approval.
D8b API / worker / ollama / web split with a durable job table.
D9 LangGraph kept (ADR 0003, finalized 2 Dec 2026), with four mandatory conditions: (1) checkpoint durability `"sync"` for the worker; (2) every replay-prone business-side-effect write is idempotent at the store boundary, keyed on a stable id — never assumed from checkpoint state; (3) timeouts are ours, not the framework's (`run_with_budget` for sync work, per-node `timeout=` for async nodes only); (4) one active job per `(case_id, run_no)` is enforced by the store's partial unique index. Agents stay framework-agnostic pure functions so the deterministic-state-machine fallback remains available.
D10 Local login for the PoC (bcrypt users table, signed session token, roles officer/analyst/admin) so the approval role check is real.
D11 Sequential execution (intake -> cash_flow -> fraud) in the PoC.
D12 Backups/UPS/restore drills, IndexedDB upload resume, signed audit export: cut first.
D13 Challenger runs twice: full pre-CAM, checklist-only post-CAM.
D14 Policy and scorecard YAML validated by Pydantic at load, pinned by hash per case.
D15 One pinned toolchain for everyone, run inside Docker (section 15). Approved with the "everyone same versions" instruction.
D16 Licence rule: no AGPL/GPL-licensed Python libraries without Nikhil's approval (PyMuPDF is excluded for this reason until its licence is confirmed).
D17 Line endings are LF everywhere (`.gitattributes`), because laptops may be Windows and shell scripts break with CRLF inside containers.

## 11. Ownership (APPROVED)
Principles: GPU work goes to the people with GPUs; safety-critical guardrails (policy limits, approval invariant, evidence/audit) sit with Nikhil or Saket; ground truth is owned by someone other than the fraud-detector owner; every module has exactly one owner and no file has two.

| Member | Module(s) owned | Owns directories | Must NOT touch |
|---|---|---|---|
| **Nikhil** (architecture lead, integration) | contracts; store (ledger, audit chain, job queue); orchestrator (graph, state, worker, sweeper, lifecycle, approval invariant); CI + Docker + toolchain; synthetic ground truth: canonical generator, scenarios A/B/C, labels; integration, chaos and contract tests; architecture docs; Structuring agent (moved from Saket, 6 Dec 2026) | `contracts/ store/ orchestrator/ synthetic/{generator,scenarios,labels}/ docker/ .github/ pyproject.toml uv.lock Makefile tests/{contracts,integration,chaos,synthetic,structuring}/ docs/architecture/ docs/adr/ agents/structuring/` | agent, kernel, ingestion, llm and API-router internals (except `agents/structuring/` from Week 3) |
| **Hansika** | ingestion (upload service, validation, classification, parsers for 6 document families, OCR, hidden-text + tamper scanner, normalisation, evidence builder); Intake agent; upload + evidence API routers; PDF renderers that turn Nikhil's canonical fixtures into PDFs (Week 2; max 3 bank layouts, 2 GST layouts) | `src/saakshya/ingestion/ agents/intake/ api/routers/{uploads,evidence}.py synthetic/renderers/ tests/ingestion/ tests/redteam/documents/ docs/architecture/ingestion/ docs/contracts/requests/CCR-*-ingestion*.md spikes/hansika/` | contracts, store, kernel, generator/labels |
| **Sathwik** (GPU) | kernel/finance (formulas, cash-flow metrics); kernel/recon (reconciliation, cycle graph); Cash-Flow agent; Fraud agent; accuracy + consistency benchmark harness; second GPU machine for LLM benchmarks | `kernel/finance/ kernel/recon/ agents/cash_flow/ agents/fraud/ benchmarks/ tests/{finance,recon,fraud,benchmarks}/ spikes/sathwik/` | generator/labels, policy, llm |
| **Saket** (GPU) | llm layer (Ollama client, routing, cache, structured output, prompt registry, fallback) + model benchmark and digest pinning; kernel/policy + Policy agent; Challenger; CAM Writer + claim builder + verifier | `llm/ kernel/policy/ config/policy/ agents/{policy,challenger,cam_writer}/ tests/{llm,policy,challenger,cam}/ spikes/saket/` | contracts, finance formulas (Structuring calls them via port), scoring |
| **Rishith** | API routers for cases/decisions/audit + local auth (thin layer calling Nikhil's lifecycle functions; invariants live in `store`); React UI (3 screens: upload/case status, evidence + CAM viewer, review/decision); Credit Risk scorecard (YAML, deterministic); README, setup guide, demo script, weekly-report slides | `api/routers/{cases,decisions,audit}.py api/auth.py api/deps.py web/ kernel/scoring/ config/scoring/ agents/credit_risk/ docs/{setup,demo,weekly}/ tests/{api,scoring,credit_risk}/ spikes/rishith/` | store, lifecycle, policy, any safety invariant |

Interfaces: Saket's LLM layer supplies `LLMPort` to the Challenger and CAM Writer; Sathwik's detectors consume Nikhil's canonical fixtures; Hansika's parsers produce contract objects that Sathwik consumes; Rishith's API calls Nikhil's lifecycle functions and Hansika's upload service; Nikhil wires everything.

### Checkpoints and fallback owners (apply to every member equally)
Each owner shows a small working artifact at each checkpoint. A missed checkpoint is reported by the owner the next morning, and Nikhil may reassign the item to its fallback owner.
| Checkpoint | Nikhil | Hansika | Sathwik | Saket | Rishith |
|---|---|---|---|---|---|
| Thu 3 Dec | scaffold merged, spike verdict, contracts v0.1 | CCR-001 + ingestion design note + file validators with tests | formula skeleton + Decimal/paise tests + finance design note | Ollama running in Docker on his GPU + one structured-output test + LLMPort draft | API skeleton serving OpenAPI + React shell calling it |
| Sat 5 Dec | store schema, repository, audit chain, job queue, canonical fixtures v0 | spikes S1 + S3 verdicts, Intake stub | cash-flow + recon design notes, first calculators | policy YAML schema + engine skeleton, claim-builder design | login + case list against the real API |
Fallback owners: API routers -> Nikhil; UI decision screen -> Nikhil; Credit Risk scorecard -> Saket; PDF renderers -> Nikhil; Intake agent -> Hansika's work reassigned by Nikhil; model benchmark -> Sathwik; README/demo script -> whoever presents.
UI cut order: polish, audit viewer, evidence side-panel; never cut upload, case status, CAM, approve/reject.

### LLM / GPU plan
Saket's GPU laptop is the reference machine for Ollama: model selection, structured-output reliability, speed, digest pinning, and the 5x consistency run. Sathwik's GPU laptop is the second machine for parallel benchmarks. Everyone else develops against the deterministic fallback or committed recorded responses (`llm_cache` fixtures, synthetic only). Optional: expose Saket's Ollama on the LAN for team demos, synthetic data only, bound to the private network, never to the internet.

## 12. Week plan (calendar assumption: W1 1-7 Dec, W2 8-14, W3 15-21, W4 22-31)
**Week 1: architecture, contracts, walking skeleton. NOT free coding.**
- Mon 30 Nov: architecture approved; toolchain defined.
- Tue 1 Dec: Nikhil scaffolds the repo (section 15.7) and starts the LangGraph spike; members read this document, write design notes and CCRs.
- Wed 2 Dec: contracts v0.1 (types only) published; spike verdict on D9.
- Thu 3 Dec: checkpoint 1 (table above).
- Thu-Sat: members write module design notes against v0.1, build skeletons + fakes + first unit tests; Nikhil ships canonical fixtures v0 (clean + 4 fraud scenarios as contract objects + labels), store schema, repository, audit chain, job queue.
- Sat 5 Dec: checkpoint 2.
- Sat-Sun 5-6 Dec: contracts v1.0 FREEZE; walking skeleton: upload stub -> 8 stub agents (contract-valid) -> objection gate -> CAM stub -> human_review -> decision, on canonical fixtures, CI green. Week-1 presentation 6/7 Dec.
Week-1 exit gate: skeleton green in CI; every agent replaceable via its port; failure-mode doc expanded; every member's `make doctor` output matches.
**W2 (8-14 Dec):** real implementations inside owned modules; PDF renderers v1; parsers against PDFs; owner unit + contract tests; Nikhil merges to `integration` daily.
**W3 (15-21 Dec):** edge cases, adversarial tests, chaos (kill -9 per node), red-team corpus, LLM-down tests, model benchmark and pin, demo A/B/C passing end to end.
**W4 (22-31 Dec):** regression, accuracy run (recall/precision including misses), consistency x5, manual-review comparison, docs, demo hardening, code freeze 28 Dec, buffer to 31 Dec.
Cut order if behind: backups/UPS -> upload resume -> signed audit export -> LLM critique in Challenger (keep checklist) -> scenario count (keep A, B, C) -> UI polish.

## 13. Git workflow
`main` protected (Nikhil only). `integration` (Nikhil merges). Member branches: `feat/nikhil-core`, `feat/hansika-ingestion`, `feat/sathwik-finance-fraud`, `feat/saket-llm-policy-cam`, `feat/rishith-api-ui-risk`. Branch from `main` after the scaffold lands. Conventional commits scoped by module (`feat(ingestion): ...`). CODEOWNERS enforces directory ownership. Nobody force-pushes, rebases shared branches, merges, deletes branches, or edits another owner's directories. Each member pushes their own feature branch; Nikhil merges. No secrets, personal data, model weights or generated junk in commits. Cross-module needs go through a CCR.

## 14. Decisions log
- 30 Nov 2026, Nikhil approved D1-D14 as recommended, the section 11 ownership, and the instruction that every member uses identical tool versions (D15). All members have Docker installed.
- Still open: what exactly is judged on 31 Dec and the weekly presentation format; hardware (RAM/GPU) of Nikhil, Hansika and Rishith; whether the scaffold is made by Nikhil (assumed).

## 15. Toolchain baseline (identical on every machine)
### 15.1 Rule: nobody runs project code on the host
The host needs only Docker, Git and an editor. Python, Tesseract, Node, uv, ruff, mypy, pytest and import-linter all run inside the project's dev image. Developer tooling may run on the host but executes project commands through `make` targets, which call `docker compose run --rm dev ...`. This is what makes versions identical regardless of Windows/macOS/Linux.

### 15.2 What pins what
| Layer | Mechanism | Owner |
|---|---|---|
| OS, Python 3.12, Tesseract, system libs | `docker/Dockerfile.dev` built FROM `python:3.12-slim-bookworm` pinned by image digest (digest recorded at scaffold) | Nikhil |
| Python packages | `pyproject.toml` + `uv.lock` committed; install only with `uv sync --frozen`; exact versions, hashes in the lock | Nikhil (only he edits these two files) |
| Node + web packages | Node LTS line pinned in `Dockerfile.web`; `package-lock.json` committed; `npm ci` only | Rishith (web), pinned image by Nikhil |
| Ollama | image tag pinned in compose; model digests pinned in `config/app.yaml` once chosen | Saket |
| CI | runs the same dev image | Nikhil |
Dependency requests: append to `docs/dependency-requests.md` (package, version, why, licence, size); only Nikhil adds dependencies; no one runs `pip install` or `npm install <pkg>` to "just try".

### 15.3 Python package baseline (latest on PyPI on 30 Nov 2026, checked with `pip index versions`; final compatibility is confirmed when `uv lock` resolves at scaffold)
pydantic 2.14.4, pdfplumber 0.11.11, pdfminer.six 20260107 (pulled by pdfplumber), pypdf 7.2.0, pypdfium2 5.15.2, pytesseract 0.3.13, pillow 13.0.0, pandas 3.1.1, networkx 3.7, pyyaml 6.0.4, structlog 26.1.0, fastapi 0.165.0, uvicorn 0.55.0, python-multipart 0.0.34, langgraph 1.2.24, langgraph-checkpoint-sqlite 3.1.3, ollama (python client) 0.6.3; dev: pytest 9.2.0, pytest-cov 7.1.0, hypothesis 6.170.26, ruff 0.17.6, mypy 2.4.1, import-linter 2.17, reportlab 5.1.2 (fixture/renderer generation only).
If `uv lock` cannot resolve a combination, Nikhil lowers the minimal set of pins and updates this list. The lockfile is then the truth and this list is documentation.
Excluded by D16 pending licence check: PyMuPDF. Tesseract's exact version comes from the base image and is recorded by `make doctor`.

### 15.4 Config applied to all code
Python 3.12; `PYTHONHASHSEED=0`, `TZ=UTC`, `LANG=C.UTF-8` inside containers; ruff for lint+format, line length 100; mypy strict for `contracts/` and `kernel/`, normal elsewhere; import-linter contracts from 5.1; pytest markers `unit`, `integration`, `slow`, `redteam`, `chaos`; `.editorconfig` + `.gitattributes` (`* text=auto eol=lf`) per D17; no `float` in `contracts/` or `kernel/`; structured logging via structlog with no document content, no names, no amounts in log lines.

### 15.5 Make targets (all run in Docker)
`make build` build images; `make doctor` print versions (Python, uv, Tesseract, Docker, key packages) + the SHA-256 of `uv.lock` + git branch; `make check` = ruff + mypy + import-linter + pytest unit; `make test` full test suite; `make test-module M=ingestion` module tests; `make dev` start api, worker, web, ollama; `make gpu` same with `docker-compose.gpu.yml`.
Verification: every member runs `make doctor` after setup and pastes the output in their Week-1 report. The `uv.lock` hash must be identical for everyone; any difference is a blocker.

### 15.6 GPU notes
`docker-compose.gpu.yml` adds NVIDIA GPU access to the Ollama container for Saket and Sathwik (needs the NVIDIA container toolkit [UNVERIFIED on their OS]). If that fails, run Ollama natively on the host and set `OLLAMA_BASE_URL=http://host.docker.internal:11434` for the containers. Model weights are never committed.

### 15.7 Scaffold (Nikhil, Tue 1 Dec, first commit on `main`)
Create: the layout in 5.2 with empty package skeletons carrying owner docstrings; `pyproject.toml`; `uv.lock`; `.python-version`; Dockerfiles + compose files; `Makefile` with section 15.5 targets; `.github/workflows/ci.yml`; `.github/CODEOWNERS` mapping section 11 directories; `.importlinter`; `.editorconfig`; `.gitattributes`; `.env.example`; `docs/dependency-requests.md`; this document at `docs/architecture/saakshya_architecture.md`. Exit test: `make doctor` and `make check` pass on Nikhil's machine from a clean clone, then on each member's machine.
