# Saakshya: System Architecture (v0.4, compared with the code on 25 Dec 2026)
Team Abhyudaya, BVRIT. Virtusa Jatayu Season 6, Use Case 1 (MSME Loan Underwriting Desk). Final review 7 Jan 2027.
Status: decisions D1-D17, the ownership in section 11 and the toolchain in section 15 were approved by Nikhil (architecture lead) on 30 Nov 2026 and still hold. Changes go through the Contract Change Request process (section 8) or are made by Nikhil only. Later decisions are in `docs/architecture/DECISIONS_LOG.md`.
How to read it: sections 1, 2 and 5 to 9 describe what the code does today. **PLANNED** marks what is not built. Sections 3, 4 and 12 are the plan of 30 Nov, kept as a record. Changes made after 25 Dec are on `main`, in the README and in the decisions log.
Changelog: v0.1 discovery draft -> v0.2 ownership reassigned -> v0.3 approved on 30 Nov, toolchain section 15 and decisions log section 14 added -> v0.4 sections 2, 5 to 9 and 15 compared with the code and corrected.
Legend: [VERIFIED] checked against a source on 30 Nov; [UNVERIFIED] needed a Week-1 spike; [DECISION] approved decision; [ESTIMATE] judgement, not data; PLANNED not built yet.

## 1. Project understanding (short)
Saakshya is decision support, not a decision maker: ingest an MSME loan file, extract evidence-tagged facts, compute every number in deterministic code, detect cross-document fraud signals, enforce lending policy in code, structure a proposal, have a Challenger attack it, write a CAM (Credit Appraisal Memo) in which every claim resolves to evidence, and stop at a human officer. Hard rules from Virtusa UC1: no auto-disbursal, fraud flags traceable to transaction IDs, policy limits in code, human approval mandatory.

## 2. Repository status
The app is built and runs end to end on made-up data: upload, eight agents, the officer's decision, the audit trail. `main` holds the current version.

Not built, or built and not used:
- Reading scans and photos (OCR): PLANNED. `ingestion/ocr/` is an empty package, and a page without text is reported as not read.
- Parsers for the income tax return and GSTR-1: PLANNED. Both files can be stored. Seven kinds of document are read: the bank statement in our own layout and six common column styles, the GSTR-3B in two layouts (G1, ours; P1, drawn after the public form), and the other five in our own layout only.
- A language model inside the agents: none is used. `llm/` has a tested client, limits and prompts, but the worker passes no model to any agent. A local model can word answers in the question box (section 7), and it is off unless `SAAKSHYA_ASSISTANT_MODEL` is set.
- A worker service in Docker Compose: PLANNED. `spikes/rishith/demo_live.sh` starts the worker for the demo.
- Going on in the middle of a run after a crash: PLANNED (ADR 0004). A run that stopped starts again from its first agent, and writes that were already made are not doubled.
- The Challenger's second check, of the finished memo (D13): PLANNED. The memo's own verifier is built.
- Export of the audit trail as a file: PLANNED (cut first, D12). It can be read and checked on screen.

## 3. Requirement inventory (condensed; IDs for traceability)
As written on 30 Nov. Section 2 lists what is not built. NFR-4 needs no model: without one, the same files give the same figures.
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
As written on 30 Nov. R3 is still open: no real bank's file has been tried.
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
L1 `llm`  Ollama client, call limits, prompt registry, structured output, fakes for tests. Imports contracts. No agent is given a model today.
L2 `ingestion`  upload service, file checks, parsers in child processes, scanners, normalisation, evidence building. Imports contracts + ports, never `store` directly.
L3 `agents/*`  each exposes `run(ctx: AgentContext, inp: AgentInput) -> AgentOutput`. Imports contracts, kernel, ports. Never imports store/llm/orchestrator/ingestion implementations.
L4 `orchestrator`  LangGraph graph, state, message loops, worker, sweeper. Wires the concrete store and the agents into ports.
L5 `api` (FastAPI) and `web` (React).
`assistant` is the question box. It is used by `api` only, gets the stored facts from it, and never writes. It has no import-linter contract yet.
The five import contracts are explained in `docs/architecture/layering.md`.
Rule: a module talks to another only through contracts + ports. No shared "utils" folder; anything shared is a contract or a kernel function with one owner.

### 5.2 Repository layout
```
JATAYU/
  README.md  CONTRIBUTING.md  Makefile  pyproject.toml  uv.lock  .importlinter  .env.example
  docker/        Dockerfile.dev  Dockerfile.web  docker-compose.yml  docker-compose.gpu.yml
  .github/       workflows/  CODEOWNERS
  config/        app.yaml  policy/lending_policy_v1.yaml  scoring/scorecard_v1.yaml
  docs/          architecture/  adr/  ccr/  contracts/  demo/  results/  setup/  team/  weekly/
  spikes/        <member>/  (experiments and the demo scripts; never imported by src)
  src/saakshya/
    contracts/   the shared types, ids, money, error codes, and ports.py
    store/       db.py  migrations/  repos/  lifecycle.py  decisions.py  jobs.py  audit_chain.py  original_files.py
    ingestion/   upload/ validate/ classify/ child/ parsers/{bank,gst,financials,kyc,udyam,bureau,application}/ scan/ normalize/ identify.py service.py
    kernel/      finance/ recon/ policy/ scoring/
    llm/         ollama_client.py budgeted.py limits.py registry.py prompts/ fakes.py
    agents/      intake/ cash_flow/ fraud/ credit_risk/ policy/ structuring/ challenger/ cam_writer/
    orchestrator/ graph.py loop.py state.py guarded.py budget.py worker.py sweeper.py main.py ingestion_wiring.py
    assistant/   cards.py search.py answer.py desk.py tools.py brief.py model.py
    api/         app.py  auth.py  routers/  the view modules of the pages
  web/           React (Vite)
  synthetic/     generator/ scenarios/ labels/ renderers/ lab/
  benchmarks/    accuracy/ assistant/ consistency/
  tests/         one folder for each module, and contracts/ integration/ chaos/ redteam/ architecture/
```

### 5.3 Process model
- `web`: the pages, served by Vite in development.
- `api`: FastAPI. It never runs an agent; it writes a job row.
- `worker` (`python -m saakshya.orchestrator.main`): takes jobs, reads the files, runs the graph, keeps a heartbeat, and runs the sweeper that picks up abandoned jobs. It refuses to start with an invalid policy or scorecard file.
- For each document the worker starts child processes (find the kind, scan, parse), up to six at once, each with its own time and memory limit.
- `ollama`: optional, only for the question box, in a closed Docker network.

SQLite in WAL mode with `synchronous=FULL`. `make up` starts the API and the pages. `demo_live.sh start` starts the API, the pages, the worker and three prepared cases.

### 5.4 Fact classes
Every record carries `basis`: OBSERVED (read from a document), CALCULATED (kernel output with formula id+version and input ev_ids), INFERRED (rule/LLM interpretation, never silently promoted), RISK_INDICATOR, MISSING, CONTRADICTION, RECOMMENDATION. Contract tests forbid a CALCULATED record without `formula_id` and input evidence, and forbid an LLM-authored record from carrying basis OBSERVED or CALCULATED.

### 5.5 Evidence system
- `EvidenceRef` = `ev:{doc_short}:{kind}:{page}:{row}`, e.g. `ev:3A9F1C:T:p004:r017` (kinds: T transaction, R table row, F field, P page, S scan signal). `doc_short` = first 6 hex chars of the document SHA-256 (full hash stored). Deterministic, so replays hit the same row.
- Calculations are first-class: `Metric(metric_id, code, value, unit, formula_id, formula_version, input_ev_ids[], period, status OK|PARTIAL|INCONCLUSIVE)`. Lineage: claim -> metric -> input evidence -> document page.
- Every write goes through `EvidenceWriter`, which stamps `case_id`, `run_no`, `agent`, `extraction_source` (the values are pdf_text, ocr, table, rule and llm_suggestion; nothing writes `ocr` or `llm_suggestion` today) and `confidence`.
- Cross-case or unknown IDs are rejected at write and at verify (EV-3).

### 5.6 Money and numbers
`Paise` = int. Ratios = `Decimal` with explicit quantisation points defined in `kernel/finance`. JSON carries Decimal as string. Division goes through `safe_div`, returning INCONCLUSIVE rather than infinity. A CI test fails if `float` appears in `kernel/` or `contracts/`. Parsers emit `ParsedAmount(value, unit_as_written)` and `normalize` converts once.

### 5.7 Agent permissions
Each agent receives an `AgentContext` with a read-only view of the case, a write facade that accepts only records of that agent, a `Clock`, a time budget and an `LLMPort`, which is None for every agent today. So no figure can come from a language model.

### 5.8 Agent envelope (A2A contract)
```
AgentInput  { schema_version, case_id, run_id, run_no, agent, correlation_id, policy_hash, inputs_ref{...ids}, budget, attempt }
AgentOutput { schema_version, case_id, run_id, agent, status ok|fallback|inconclusive|failed,
              findings[], metrics[], objections[], messages[], missing[], errors[], llm_calls[], duration_ms }
AgentMessage{ msg_id, run_id, frm, to, kind FINDING|OBJECTION|REQUEST_RECHECK|INCONCLUSIVE|ANSWER, severity, text, ev_ids[], claim_code }
```
Free text is for humans only; routing reads `kind`, `severity` and `code`, never prose. Agents never call each other directly: a message is written to the store, and the orchestrator hands it on.

Who writes to whom today, read from the code (every `AgentMessage` that an agent creates):

| From | To | Kind | What it says | When |
|---|---|---|---|---|
| Intake | Cash flow | `FINDING` | which row of the applicant's statement does not add up | a changed row was found |
| Cash flow | Challenger | `ANSWER` | the money in, with and without that row | after that message |
| Fraud | Cash flow | `REQUEST_RECHECK` | count again without these rows | suspicious money was found |
| Cash flow | Fraud | `ANSWER` | the new total | after that request |
| Fraud | Challenger | `FINDING` | which findings about the files (from Intake) still stand | Intake has such a finding |
| Challenger | Structuring | `OBJECTION` | what is the cover with 10% less free cash in a year? | the cover passed, but is close to its limit |
| Structuring | Challenger | `ANSWER` | the cover, the limit and whether it still holds | after that question |

Two of these are loops. The recheck between Fraud and Cash flow runs at most twice. The Challenger's question sends the run back to the agent it asks, at most two rounds, and every later agent then works again. The talk about a changed row and the stress question are only for the officer to read: they change no grade, no rule result and no proposal (decision 99).

## 6. Data flow
1 Upload in pieces, each with a hash -> `documents` (one file once per case). The file kind is suggested from its content; the officer can correct it.
2 The officer starts the analysis -> a job row, one active job for a case and run.
3 The worker reads the documents: scan for hidden text, scripts and orders, then parse and normalise -> evidence, transactions, parsed records and findings. The balance of every bank row is checked.
4 Intake -> what is here and what is missing. With no bank statement of the applicant the run stops, status `NEEDS_DOCS`.
5 Cash flow -> metrics (`kernel/finance`).
6 Fraud -> findings with the ids of the bank rows (`kernel/recon`). A suspicious total sends REQUEST_RECHECK to Cash flow, and Cash flow answers (5.8).
7 Credit risk -> grade and points of each factor.
8 Policy, first pass -> a result for each rule: PASS, FAIL or UNKNOWN. UNKNOWN on a hard rule counts as failed.
9 Structuring -> loan proposal with its hash, and what limited it. Policy, second pass -> the rules about the loan itself.
10 Challenger -> objections, HARD or OVERRIDABLE.
11 Memo writer -> claims built by code, sentences from fixed templates, a verifier that deletes a sentence without a source -> `cam_version` with its hash. A second Challenger check of the finished memo (D13) is PLANNED.
12 The run ends with status `AWAITING_APPROVAL`. The graph never decides.
13 The officer answers objections, then approves, rejects or sends back. The decision is tied to case version, run, proposal hash and memo hash, and checked in one database transaction. An approval saves a `ledger_draft`; nothing pays money out.
Every change of state writes a line to `audit_log`, a chain of hashes, in the same transaction.

## 7. Agent boundaries
Every agent is plain code. None uses a language model.

| Agent | Owns | Must NOT |
|---|---|---|
| 1 Intake | what each file is, scan findings, balance check, missing documents | invent or "fix" numbers |
| 2 Cash flow | money in and out, average balance, bounces, cash share, largest payer, cover (DSCR), through the kernel | work out a figure outside the kernel |
| 3 Fraud | circles, money out and back, bank against GST, month-end show, related parties, reversals, missing GST returns, names that look alike | accuse; join two parties silently |
| 4 Credit risk | the grade A to E from the scorecard, a second card for thin files, the match of names and numbers | override policy |
| 5 Policy | 15 rules, 10 hard and 5 soft, in two passes | guess an unknown fact |
| 6 Structuring | amount = the smallest of request, policy limit and what the cash can carry; time, EMI, alternatives | go over the policy |
| 7 Challenger | objections from a fixed checklist, each with its class and its owner | block without evidence; be skipped |
| 8 Memo (CAM writer) | sentences from claims, sources, the verifier, versions | add a fact or a number that no agent stored |

The Challenger also has a second layer that lets a language model write extra objections, each with evidence. It is built and tested but switched off, and the worker cannot switch it on.

The orchestrator is not an agent: it is a fixed graph that reads typed messages.

**The question box** (`assistant/`) is not an agent either. It answers from the stored facts of a case, the list of cases, the policy file and short help texts, and it shows the source. It refuses orders and has no way to write. If `SAAKSHYA_ASSISTANT_MODEL` is set, a local model may choose among the facts and word the answer; if that fails, the plain answer is used.

**One paper in two cases.** `api/reuse_view.py` compares all live cases: the same file for every kind of paper; the same bank statement, Udyam number, GST return or financial statements saved again as another file; a bank statement nearly the same as one of another case, as an edited copy would be (same bank and last four digits, at least 90% of the rows the same in date, direction and amount); the PAN of the applicant; and the branch with the last four digits of an account, which is only a maybe. The Tools tab of the case then shows a warning with the name of the other case. The same business with a second case is said calmly. It is a read: it changes no grade, finding or decision, and it blocks nothing (decisions 101, 105 and 121).

**Hetu and Sarathi.** The question box of a case is called Hetu ("the reason"): each "why" gets four short parts, with the rows and the next questions as buttons (`assistant/hetu.py`). The box on every page is called Sarathi ("your guide", `assistant/guide.py`, `assistant/desk.py`): pages, buttons, words, polite texts, the cases and the rules. When Sarathi has no answer of its own and an online model is set up and switched on, `api/sarathi.py` may send the question over https (`api/guide_online.py`). This is the only place where a question can leave the computer. First `assistant/guard.py` compares it with every name in the store and looks for amounts, numbers, addresses and other alphabets; if anything is found, it stays. Sent are the question, the name of the page and a fixed instruction. The answer is shown only when it is short, does not talk about approving, gives no rule with a number and holds no known name. The admin can switch it off for everybody (`guide_switch`).

**What changed since the run before.** When two runs of a case have a result, the Summary tab opens with the difference: what became of the problem, a short table before and now, and the decision that led to the second run. `api/changes_view.py` reads both stored runs, `assistant/changes.py` compares them. It says "Gone" only when the check could be made again.

**A message to the customer.** After a decision, or when a case waits for papers, the box "Tell the customer" offers a draft in English, Telugu or Hindi from fixed sentences (`assistant/letters/`). The officer may change it, and it goes out only after a second yes. `api/mailer.py` sends one plain mail over an encrypted connection with a checked certificate, only to the addresses in the settings file, which lies outside the repository. A `*` there allows any valid address, and a mail to one that is not listed by name ends with a line that says it is a student demo. `store/customer_messages.py` stores the message as "sending" first, so a second click or a crash never sends it twice, and writes `CUSTOMER_MESSAGE_SENT` to the audit trail without the text and the address (decision 106, CCR-011).

## 8. Shared contracts (frozen before parallel work)
`ids`, `money`, `enums` (AgentName, Severity, FactBasis, CaseStatus, DocType, RuleKind), `Evidence`, `Document`, `Transaction`, parsed docs (`BankStatement`, `GstReturn` 1/3B, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication`), `Metric`, `Finding`, `Objection` (+`blocker_class`), `AgentMessage`, `AgentInput/Output`, `PolicyRule`/`PolicyResult`, `LoanProposal`, `Claim`, `CamSentence`, `CamVersion`, `Decision`, `AuditEvent`, `CaseState`, error code catalogue, and `ports.py`: `CaseReader`, `AgentWriter`, `EvidenceResolver`, `LLMPort`, `Clock`, `PolicyEnginePort`, `FormulaPort`.
Frozen as v1.0 in the first week of December. Contracts are owned by Nikhil alone; nobody else edits `contracts/`.
Contract Change Request (CCR): a markdown file `docs/contracts/requests/CCR-<nnn>-<topic>.md` stating the need, proposed fields/types, who is affected, and the test that proves it. Before v1.0 CCRs feed the design; after v1.0 each accepted CCR means a semver bump and an updated JSON-schema snapshot test in the same PR. Every model has `schema_version`.

## 9. Failure-mode analysis (top critical)
The failures with their tests are in `docs/architecture/failure_modes.md`. What happens today:

| Failure | What the system does |
|---|---|
| 1 Hidden or white text such as "approve this loan" | A finding, and the officer has to answer an objection. The text is data; no agent follows it. |
| 2 A bank row does not add up | A finding that names the row. Nothing is corrected. In the applicant's own statement it is a hard objection: nobody can approve until a fresh statement is read (decision 100). |
| 3 A scan or a photo | PLANNED: OCR. Today the file is named as not read. |
| 4 A wrong unit (lakh for rupees) | The amounts are compared with the turnover, `UNIT_ANOMALY`. |
| 5 The GST return is missing | The comparison is INCONCLUSIVE. A hard objection stops the approval. |
| 6 A circle through names that are spelt differently | "Possibly one party" is reported. Names are never joined silently. |
| 7 A very large payment graph | The search has fixed limits. If it stops early, a finding says so. |
| 8, 9 A language model fails | The agents use none. The question box falls back to its plain answer. |
| 10 The worker is killed | The heartbeat gets old, the sweeper puts the job back, and the run starts again. Writes are not doubled. After the last try the case is marked `INTERRUPTED`. `make chaos` kills the worker at each agent. |
| 11 The same case is started twice | One active job for a case and run, enforced by an index in the database. |
| 12 Results of an older run | Every record carries its run number, and the pages read the current run. |
| 13 A blocking objection is ignored | The server refuses the approval, E-DEC-002, also for a request sent by hand. |
| 14 The case changed while the officer was reading | The decision carries version and hashes, and an old one is refused, E-DEC-001. |
| 15 The approval is sent twice, or by two officers | A unique key and the case version: one decision. |
| 16, 17 A sentence in the memo has a wrong source or none | The verifier deletes the sentence, and the memo says how many were deleted. |
| 18 The policy file is invalid | The worker refuses to start. |
| 19 A harmful upload | 25 MB and 300 pages at most, the file name is not used on disk, and parsing runs in child processes with limits. |
| 20 The audit line cannot be written | It is in the same transaction, so the change is rolled back too. |
| 21 A document tries to give orders | It is reported. No agent has a tool that a document could use. |
| 22 An agent breaks the contract | `guarded.py` turns it into FAILED, and the case stops as `AGENT_FAILED`. |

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

## 12. Week plan, as written on 30 Nov (calendar assumption: W1 1-7 Dec, W2 8-14, W3 15-21, W4 22-31)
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
`main` is protected (Nikhil only). Work goes to a branch from `integration`, named as in `CONTRIBUTING.md`, and comes back by a pull request into `integration`, which Nikhil reviews and merges. The last pull requests of the project went into `main`. CODEOWNERS says who owns which folder. Nobody force-pushes, rebases shared branches, deletes branches, or edits another owner's folders. No secrets, personal data, model weights or generated files in commits. Cross-module needs go through a CCR.

## 14. Decisions log
- 30 Nov 2026, Nikhil approved D1-D14 as recommended, the section 11 ownership, and the instruction that every member uses identical tool versions (D15). All members have Docker installed.
- Everything after that is in `docs/architecture/DECISIONS_LOG.md`.
- Open on 30 Nov: what exactly is judged on 31 Dec and the weekly presentation format; hardware (RAM/GPU) of Nikhil, Hansika and Rishith; whether the scaffold is made by Nikhil (assumed).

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
`make build` build the images; `make doctor` print the versions and the SHA-256 of `uv.lock`; `make check` = ruff, mypy, import-linter and the unit tests; `make web-check` the web pages; `make test-contract-snapshot` the shared shapes and the API; `make chaos` kill the worker at each step; `make test` everything; `make test-module M=ingestion` one folder; `make up` and `make down` the API and the pages.
The `uv.lock` hash must be the same for everyone; any difference is a blocker.

### 15.6 GPU notes
`docker-compose.gpu.yml` adds NVIDIA GPU access to the Ollama container for Saket and Sathwik (needs the NVIDIA container toolkit [UNVERIFIED on their OS]). If that fails, run Ollama natively on the host and set `OLLAMA_BASE_URL=http://host.docker.internal:11434` for the containers. Model weights are never committed.

### 15.7 Scaffold (done on 1 Dec, kept as a record)
Create: the layout in 5.2 with empty package skeletons carrying owner docstrings; `pyproject.toml`; `uv.lock`; `.python-version`; Dockerfiles + compose files; `Makefile` with section 15.5 targets; `.github/workflows/ci.yml`; `.github/CODEOWNERS` mapping section 11 directories; `.importlinter`; `.editorconfig`; `.gitattributes`; `.env.example`; `docs/dependency-requests.md`; this document at `docs/architecture/saakshya_architecture.md`. Exit test: `make doctor` and `make check` pass on Nikhil's machine from a clean clone, then on each member's machine.
