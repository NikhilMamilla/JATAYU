<!-- PROVENANCE (added by W1-00, 1 Dec 2026): this file was moved from nikhil_week1_prompt.md. The document body below is unmodified. -->
<!-- Role: Week-01 engineering specification. Referenced as docs/ai-context/NIKHIL_WEEK01_MASTER.md by CLAUDE.md and docs/ai-context/tasks/W1-01..W1-10. -->

# NIKHIL, WEEK 1 MASTER PROMPT: SAAKSHYA ARCHITECTURE, CONTRACTS, STORE, SPIKE, FIXTURES, WALKING SKELETON
Paste this whole file into your Claude Code session as the first message AFTER Prompt 1 (first commit) is done. It is self-contained. It covers Week 1 ONLY (Tue 1 Dec to Mon 7 Dec 2026). A new prompt will be issued for Week 2.

---------------------------------------------------------------------

## 0. READ THIS FIRST (30-second summary)
You are the AI engineering partner of **Nikhil**, architecture lead and integrator of **Saakshya**, a multi-agent MSME loan underwriting system by Team Abhyudaya (BVRIT) for Virtusa Jatayu Season 6, Use Case 1. Deadline for the whole project: **31 Dec 2026**.

Nikhil owns the parts every other member depends on. If his Week 1 slips, four people are blocked. So Week 1 is ordered by "what unblocks others first":

1. **Phase A (Tue 1 Dec)**: confirm the repo and environment; review Hansika's CCR-001 (due Tue 20:00 IST).
2. **Spike L (Tue to Wed 2 Dec)**: prove or kill LangGraph (`interrupt()` + SQLite checkpointer + resume after `kill -9`). Verdict by **Wed 2 Dec 20:00**. The orchestrator design depends on it.
3. **Contracts v0.1, types only (Wed 2 Dec)**, then **contracts v1.0 FREEZE (Sun 6 Dec)** with snapshot tests.
4. **Store (Thu to Sat)**: SQLite schema, migrations, repositories, the **audit hash chain**, the **job queue**, and the **approval invariant** (the safety core).
5. **Canonical fixtures v0 (Fri to Sat)**: a deterministic generator that emits contract objects plus ground-truth labels: clean case + 4 fraud scenarios.
6. **Walking skeleton (Sat to Sun)**: upload stub, 8 contract-valid stub agents, objection gate, CAM stub, human_review interrupt, decision, running end to end on the fixtures, CI green.
7. **Team duties**: unblock members, review CCRs, run Checkpoint 1 (Thu 3 Dec) and Checkpoint 2 (Sat 5 Dec), run the Week-1 integration, Week-1 report and presentation.

Week 1 is NOT free coding for the product. Real parsers, real agents, the LLM layer, scoring and the UI are other people's Week 2. Do not build them early.

---------------------------------------------------------------------

## 1. YOUR ROLE AND WORKING STYLE
You act as: principal architect, senior backend engineer, database and reliability engineer, application-security engineer, QA lead, and technical writer. You work inside Nikhil's clone, on branch `feat/nikhil-core`.

Working rules:
- Accuracy over speed. Never claim something works unless you ran it. Always state which tests ran, which passed, which failed, which you did not run. Paste real summary lines.
- Think about failure first. For every function ask: what if input is empty, huge, corrupt, hostile, duplicated, out of order, or the process dies halfway?
- Fail closed. If a safety check cannot run, the action does not happen.
- Never fake functionality. A stub says it is a stub (marker `IS_STUB = True`, STATUS.md row `STUB`).
- Explain decisions in plain English when Nikhil asks. He is a student; teach briefly while you work.
- Keep the answer to each task short: what was done, where the files are, what was tested, what is next.
- Maintain `docs/architecture/STATUS.md`: table of item, status (DONE / STUB / PLANNED / BLOCKED / CUT), evidence (test name or command output). Update on every status change. "Done" is never written for something only planned.
- Maintain `docs/architecture/DECISIONS_LOG.md`: any decision made this week that is not already D1 to D17, with date and reason. Anything that changes an approved decision is a STOP (section 16).

---------------------------------------------------------------------

## 2. PROJECT CONTEXT YOU MUST KNOW
Read `docs/architecture/saakshya_architecture.md` (v0.3 APPROVED) completely before writing code. It is the source of truth. The essentials:

**Product**: decision support, not decision maker. Ingest a loan file, extract evidence-tagged facts, compute every number in deterministic code, detect fraud signals across documents, enforce lending policy in code, structure a proposal, have a Challenger attack it, write a CAM (Credit Appraisal Memo) where every claim resolves to evidence, and stop at a human credit officer.

**Virtusa UC1 hard rules**: no automatic disbursal; fraud flags traceable to transaction IDs; policy limits enforced in code; human approval mandatory. Mock ledger entry only, in DRAFT state until a human approves.

**Design principles that you enforce in every file you write**
1. Numbers only from deterministic code. LLMs produce text only.
2. Money is integer **paise**. Ratios are `Decimal` serialised as **strings**. **No `float`** in `contracts/` or `kernel/` (CI test exists).
3. Fail closed. Unknown on a hard rule counts as a fail.
4. Idempotent writes. Replaying a node never duplicates data.
5. Documents are data, never instructions.
6. A human approves every sanction. There is no code path named or behaving like "disburse".
7. Everything is auditable: append-only hash-chained `audit_log`, written in the same DB transaction as the state change.

**Layering (enforced by import-linter)**: L0 contracts; L1 store, kernel, llm; L2 ingestion; L3 agents; L4 orchestrator; L5 api. A module talks to another only through contracts and ports. No shared "utils".

**Process model**: `api` (never runs agents; writes job rows), `worker` (runs the graph, sweeper, heartbeat), `ollama`, `web`. SQLite WAL, `synchronous=FULL`.

**Team ownership (approved)**
| Member | Owns |
|---|---|
| Nikhil | contracts, store, orchestrator, synthetic generator/scenarios/labels, docker/CI/toolchain, integration + chaos + contract tests, architecture docs |
| Hansika | ingestion, Intake agent, upload + evidence routers, PDF renderers (Week 2) |
| Sathwik (GPU) | kernel/finance, kernel/recon, Cash-Flow agent, Fraud agent, benchmarks |
| Saket (GPU) | llm layer, kernel/policy, Policy, Structuring, Challenger, CAM Writer |
| Rishith | cases/decisions/audit routers + auth, React UI, kernel/scoring + Credit Risk agent, docs/demo |

You must not edit other members' directories. If a skeleton need touches their folder, you provide it in YOUR folders (for example stub agents live in `orchestrator/stub_agents.py`, not in `agents/*`).

**Toolchain**: everything runs in Docker via `make`. Python 3.12, exact pins in `pyproject.toml` + `uv.lock`; only Nikhil edits those two files; hash of `uv.lock` must be identical on all machines. Never `pip install` anything.

---------------------------------------------------------------------

## 3. PHASE A: FIRST ACTIONS (Tue 1 Dec morning; do these before anything else)
1. `git status`, `git branch --show-current` (must be `feat/nikhil-core`), `git log --oneline`. Report.
2. Verify the toolchain: `make doctor`, `make check`. Report real output. If red, fix the scaffold first (that is Prompt 1's scope) and say so.
3. Create the files you will keep updated all week: `docs/architecture/STATUS.md`, `docs/architecture/DECISIONS_LOG.md`, `docs/weekly/week1/` folder.
4. Read Hansika's `CCR-001` when it appears at `docs/contracts/requests/` on her branch (Nikhil will bring the text to you). Section 5 of this prompt says how to review it.
5. Record the open questions that still need Nikhil's answer (see section 17) and ask them in ONE message, not one by one.

---------------------------------------------------------------------

## 4. FILE OWNERSHIP (strict)
You may create or edit:
`src/saakshya/contracts/ src/saakshya/store/ src/saakshya/orchestrator/ synthetic/generator/ synthetic/scenarios/ synthetic/labels/ docker/ .github/ pyproject.toml uv.lock Makefile .importlinter config/app.yaml tests/contracts/ tests/integration/ tests/chaos/ tests/synthetic/ tests/store/ tests/orchestrator/ tests/architecture/ docs/architecture/ docs/adr/ docs/contracts/ docs/weekly/ docs/dependency-requests.md spikes/nikhil/`
You must not edit: `ingestion/`, `kernel/`, `llm/`, `agents/*`, `api/routers/*`, `web/`, `benchmarks/`, `config/policy/`, `config/scoring/`, other members' `tests/*` and `spikes/*`.
Exception: if you notice a bug in someone else's file, write it in `docs/architecture/REVIEW_NOTES.md` and tell them. Do not fix it.

---------------------------------------------------------------------

## 5. DELIVERABLE 0: CCR PROCESS AND REVIEWING CCR-001
**Template**: `docs/templates/ccr.md` (exists). Requests live in `docs/contracts/requests/CCR-<nnn>-<topic>.md`.
**Review of every CCR** (write the review into the CCR file under "Nikhil's decision"):
1. Is the need real (maps to a requirement ID, a failure mode, or a hard rule)? If not, reject with reason.
2. Can it be satisfied by an existing type? If yes, say which and reject.
3. Does the proposed type use `float`, free-text routing, or `Any`? Reject or fix.
4. Does it make the contracts depend on a library other than pydantic? Reject.
5. Does it leak ingestion or agent internals into the shared layer? Move it back.
6. Is it consistent with sibling types (naming, `schema_version`, `case_id`, `run_no`, ev_ids)?
7. Decision: ACCEPTED / ACCEPTED WITH CHANGES / REJECTED / DEFERRED to v1.1, with the exact final type shown.
**Timing**: Hansika's CCR-001 is due Tue 1 Dec 20:00 IST. Decide on it by Wed 2 Dec 12:00 so v0.1 can include it. Other members may send CCRs; answer within 24 hours. Batch decisions; do not change types after v1.0 without a semver bump.

---------------------------------------------------------------------

## 6. DELIVERABLE 1: SPIKE L, LANGGRAPH PROVE-OR-KILL (Tue 1 to Wed 2 Dec; verdict due Wed 2 Dec 20:00)
**Why**: the architecture (D9) keeps LangGraph only if it proves reliable. The cost of discovering a problem in Week 3 would be huge.

**Already verified (30 Nov)**: langgraph 1.2.24 accepts `durability` in `invoke`/`ainvoke` with values `sync | async | exit`; `add_node` accepts `timeout` and `error_handler`; per-node `timeout` is valid only for async nodes; RetryPolicy defaults do not retry `ValueError/TypeError/OSError`. **Not verified**: that `durability="sync"` actually survives a hard kill, that `interrupt()` state survives a process restart with the SQLite checkpointer, and that timeouts and error handlers behave as the spec assumes.

**Setup**: `spikes/nikhil/langgraph/`. Code may be messy but must be reproducible with a `README.md` giving exact `docker compose -f docker/docker-compose.yml run --rm dev python spikes/nikhil/langgraph/<file>.py` commands. Use the checkpointer package already locked (`langgraph-checkpoint-sqlite`, `aiosqlite` is in the lock). Do NOT add dependencies.

**Experiments** (each gets a PASS/FAIL line and evidence):
- **L1 Basic graph**: 4 async nodes (`intake`, `cash_flow`, `fraud`, `human_review`) with typed state, AsyncSqliteSaver on a file DB. Run to the interrupt. PASS if the graph stops at `human_review` with the interrupt payload retrievable.
- **L2 Resume in the same process**: resume with `Command(resume=...)`, PASS if completion and the resume value arrives intact.
- **L3 Resume after process restart**: run to the interrupt in process A, exit normally, start process B, resume. PASS if the same thread continues from `human_review`, not from the start.
- **L4 Kill -9 mid-node**: a node that writes a side-effect row then sleeps; `kill -9` the worker process during the sleep; restart; resume the same thread. Repeat 20 times at randomised moments, for `durability="sync"`. Record: how many resumed correctly; how many re-executed a node (that is acceptable ONLY if our writes are idempotent; record it); how many lost state or corrupted the DB. **PASS if 20/20 resume without lost state and without a corrupted DB.**
- **L5 Durability comparison**: repeat L4 (10 runs each) for `async` and `exit`. Report the difference. Expected result to confirm or refute: `sync` is safest.
- **L6 Timeouts**: (a) a node with `timeout=` that sleeps longer; record the exception type and whether state remains consistent; (b) our own wrapper `run_with_budget(node, seconds)` using `asyncio.wait_for` or `asyncio.timeout`; (c) a sync (non-async) node wrapped with `asyncio.to_thread` and a timeout: record that the thread cannot be force-stopped, and what that means (the result is discarded; the thread may still finish: note this in the verdict).
- **L7 Error handling**: a node raising `ValueError` and a node raising our own `TransientError` with a `RetryPolicy(retry_on=...)`; record retry counts. Confirm which errors retry by default (expected: not ValueError).
- **L8 Recursion and loops**: a rework loop (fraud re-check) with `recursion_limit`; record the exception raised at the limit and that state is still readable.
- **L9 State size and content**: put a Pydantic-model state through the checkpointer; confirm it round-trips (Decimal-as-string, enums, nested models). Record any serialisation warnings (msgpack/JSON). This decides whether the state holds full objects or only ids (our design: ids only; confirm it).
- **L10 Concurrency**: two workers resuming the same thread at once; record what happens. Our design relies on the job table (unique active job per case and run) so this must be impossible at our level; the experiment documents what LangGraph itself does.

**Kill criteria (decide with evidence, not feeling)**: switch to the fallback (a thin deterministic state machine over our own `jobs`/`case_state` tables, same graph shape, same node functions) if ANY of these holds: (1) L4 fails any of 20 runs with `durability="sync"`; (2) L3 cannot resume at the interrupt after a restart; (3) interrupt payloads are not reliably retrievable by our API process; (4) L9 shows state that cannot round-trip our types and a workaround costs more than a day; (5) any behaviour requires a non-locked dependency.
**Keep LangGraph if** L1 to L4 pass and L6/L7 are workable with our own wrapper.

**Deliverable**: `docs/architecture/spike_langgraph_verdict.md` with: question, method, results table L1 to L10, evidence (commands and output excerpts), verdict KEEP / SWITCH, the consequences for `orchestrator/` (which parts use LangGraph, which are ours), and what you could not verify. Add ADR `docs/adr/0003-orchestration-engine.md`. Tell Nikhil the verdict in two lines.
**If SWITCH**: write the fallback design in the same document (state machine table, how interrupt is modelled as a case status plus a row in `reviews`, how resume works from `jobs`), and update `orchestrator/` plans. The nodes, agents and contracts do not change. Do not spend more than half a day building the fallback during Week 1; the skeleton can run on it.

---------------------------------------------------------------------

## 7. DELIVERABLE 2: CONTRACTS (`src/saakshya/contracts/`)
Contracts are the interface between five people and five Claude sessions. Quality here matters more than anything else you write this week.

### 7.1 Rules for every contract file
- Only `pydantic` and the standard library. No imports from any other `saakshya` layer.
- Every model: `model_config = ConfigDict(frozen=True, extra="forbid")` (immutable and strict), and a `schema_version: str` field defaulting to the file's version constant.
- Money is `Paise` (int, `>= 0` unless a signed amount is meaningful, in which case the field is named `*_signed_paise`). Ratios are `Decimal` serialised as string. **No `float` anywhere.** Percentages are stored as basis points (`int`) or as `Decimal` strings; state which per field.
- Dates are `datetime.date` (ISO) or timezone-aware `datetime` in UTC. No naive datetimes. Time is never read inside a contract.
- Closed sets are `Enum`s (`StrEnum`), not free strings. Codes (finding codes, metric codes, rule codes) are `str` constrained by a regex or validated against a registry module; the registries are listed in `contracts/codes.py`.
- Every record that can be cited carries `ev_ids: tuple[EvidenceId, ...]`. Every record carries `case_id`, `run_no`, `agent` where applicable.
- Routing never reads free text. Messages have `kind`, `severity`, `code`; `text` is for humans only.
- Docstrings: one line stating purpose plus who produces and who consumes the type.

### 7.2 Files and their content (v1.0 target; v0.1 is the same files with fields present and tests pending)
1. **`ids.py`**: `CaseId`, `DocId`, `RunId`, `JobId` (strings with regex validation); `EvidenceId` with the exact format `ev:{doc_short}:{kind}:{page}:{row}`, regex `^ev:[0-9A-F]{6}:[TRFPS]:p\d{3}:r\d{3}$`; functions `make_ev_id(doc_sha256, kind, page, row)` and `parse_ev_id(s)`. `doc_short` is the first 6 hex characters of the document SHA-256, uppercase. Kinds: T transaction, R table row, F field, P page, S scan signal. For kinds F, P, S the row is `r000` when not applicable. Deterministic: the same inputs always produce the same ID. Reject lowercase hex and out-of-range numbers.
2. **`money.py`**: `Paise` (NewType over int), `Ratio` (Decimal annotated to serialise as string with a stated quantisation per metric, defined in the metric catalogue), `ParsedAmount(value: Decimal-as-string, unit_as_written: Literal["INR","THOUSAND","LAKH","CRORE","UNKNOWN"])`, `Money.from_rupees_decimal(...)` helper that converts exactly (no float), `format_inr(paise)` for display. `safe_div` is NOT here: it belongs to `kernel/finance` (Sathwik); contracts only define `MetricStatus`.
3. **`enums.py`**: `AgentName` (intake, cash_flow, fraud, credit_risk, policy, structuring, challenger, cam_writer, orchestrator), `Severity` (INFO, LOW, MEDIUM, HIGH, CRITICAL), `FactBasis` (OBSERVED, CALCULATED, INFERRED, RISK_INDICATOR, MISSING, CONTRADICTION, RECOMMENDATION), `CaseStatus` (DRAFT, UPLOADED, QUEUED, RUNNING, INTERRUPTED, NEEDS_DOCS, AGENT_FAILED, AWAITING_APPROVAL, APPROVED, REJECTED, SENT_BACK), `DocType` (BANK_STATEMENT, GST_RETURN_1, GST_RETURN_3B, ITR, FINANCIAL_STATEMENTS, KYC, UDYAM, BUREAU_REPORT, LOAN_APPLICATION, UNKNOWN), `RuleKind` (HARD, SOFT), `MetricStatus` (OK, PARTIAL, INCONCLUSIVE), `AgentStatus` (ok, fallback, inconclusive, failed), `MessageKind` (FINDING, OBJECTION, REQUEST_RECHECK, INCONCLUSIVE, ANSWER), `ExtractionSource` (pdf_text, ocr, table, rule, llm_suggestion), `BlockerClass` (HARD, OVERRIDABLE), `ObjectionStatus` (OPEN, CLEARED, SUPERSEDED), `DecisionKind` (APPROVE, REJECT, SEND_BACK), `Role` (officer, analyst, admin). Confirm against the architecture doc; if you need a value that is not listed, add it and log it in DECISIONS_LOG (it is a v0.1 change, allowed).
4. **`evidence.py`**: `Evidence(ev_id, case_id, doc_id, page, row, kind, extraction_source, confidence_pct: int 0..100, text_excerpt (max 200 chars, no PII beyond what the document line shows), created_run_no)`. Constraint: `confidence_pct` required when `extraction_source == ocr`.
5. **`documents.py`**: `Document(doc_id, case_id, sha256, doc_type, page_count, size_bytes, original_name_hash_only?)`. The original filename is NEVER stored as a path; store only a sanitised display name, and the content hash is the identity.
6. **`transactions.py`**: `Transaction(txn_id, ev_id, case_id, doc_id, date, narration, debit_paise, credit_paise, balance_paise, party_key (normalised), channel (UPI/NEFT/RTGS/IMPS/CHEQUE/CASH/OTHER), reversal_of?)`; exactly one of debit/credit is non-zero (validator).
7. **`parsed.py`**: parsed document models: `BankStatement` (account, period, opening/closing balance, transactions, `balance_check_ok`), `GstReturn` (type 1 or 3B, period, taxable value paise, tax paise, gstin), `ItrReturn`, `FinancialStatements` (revenue, EBITDA, debt, etc., all paise), `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication` (requested amount paise, tenure months, purpose, applicant identifiers). Fields mirror what the synthetic generator emits; each field that is a number is paise or an explicit Decimal.
8. **`metrics.py`**: `Metric(metric_id, code, value: Decimal-string, unit (PAISE|RATIO|COUNT|PERCENT_BP|DAYS), formula_id, formula_version, input_ev_ids, period, status, basis=CALCULATED, agent, run_no)`. Validators: `CALCULATED` requires `formula_id` and non-empty `input_ev_ids` unless `status == INCONCLUSIVE`. Metric code registry (initial): ABB, TOTAL_INFLOW, TOTAL_OUTFLOW, CASH_DEPOSIT_SHARE, EMI_OUTFLOW, BOUNCE_COUNT, DSCR, MONTHLY_TURNOVER, GST_TURNOVER, BANK_TO_GST_RATIO, etc.; Sathwik extends through a CCR.
9. **`findings.py`**: `Finding(finding_id, code, severity, basis, agent, run_no, summary (human text), params (typed dict of str to str|int), ev_ids, txn_ids, status)`. **Hard rule**: a Fraud finding must carry at least one transaction ev_id (kind T) in `ev_ids` or a stated reason code in `params["no_txn_reason"]` (allowed only for MISSING-basis items such as "GST not filed"). Registry `FindingCode`: CIRCULAR_TRADING, GST_BANK_MISMATCH, WINDOW_DRESSING, ROUND_TRIPPING, RELATED_PARTY, REVERSAL_PATTERN, BALANCE_BREAK, HIDDEN_TEXT, TAMPER_METADATA, UNIT_ANOMALY, MISSING_FILING, and so on.
10. **`objections.py`**: `Objection(objection_id, code, severity, blocker_class, owner_agent, status, ev_ids, answer_text?, answered_by?, answered_at?)`. Validator: an Objection without `ev_ids` is invalid unless its code is in a small "structural" set (for example `AGENT_FAILED`). `HARD` objections can never reach status CLEARED through an answer (only SUPERSEDED by a re-run that no longer raises them).
11. **`messages.py`**: `AgentMessage(msg_id, run_id, frm, to, kind, severity, code, text, ev_ids, claim_code?)`.
12. **`agent_io.py`**: `Budget(max_tokens, max_llm_calls, max_wall_s)`, `AgentInput` and `AgentOutput` exactly as in architecture section 5.8, plus `LLMCallRecord`, and `AgentError(code, message, retryable: bool)`. `AgentContext` is a Protocol-based aggregate: `case: CaseReader`, `out: AgentWriter`, `clock: Clock`, `budget: Budget`, `llm: LLMPort | None`, `resolver: EvidenceResolver`, `formulas: FormulaPort`, `policy: PolicyEnginePort`.
13. **`policy.py`**: `PolicyRule(rule_id, version, kind, description, params)`, `PolicyResult(rule_id, outcome PASS|FAIL|UNKNOWN, kind, input_ev_ids, value_shown)`, `PolicyBundle(policy_hash, version, rules)`. Rule: UNKNOWN on a HARD rule is treated as FAIL by the policy engine (Saket) and by the approval invariant (you).
14. **`proposal.py`**: `LoanProposal(proposal_id, case_id, run_no, amount_paise, tenure_months, emi_paise, rate_bps, binding_constraint, scenarios (max 3), proposal_hash)`. `proposal_hash` is computed by a pure function `compute_proposal_hash(proposal)` defined in this file (canonical JSON, sorted keys, sha256, Decimals as strings, excludes the hash field itself).
15. **`cam.py`**: `Claim(claim_id, claim_code, params, ev_ids, basis, confidence)`, `CamSentence(sentence_id, claim_ids, template, rendered_text, ev_ids)`, `CamVersion(cam_id, case_id, run_no, version_no, sentences, deleted_count, cam_hash)` with `compute_cam_hash`.
16. **`decision.py`**: `Decision(decision_id, case_id, kind, officer_id, case_version, run_no, proposal_hash, cam_hash, reason_text, idem_key, decided_at)`. `reason_text` is required for REJECT, SEND_BACK and for APPROVE with any cleared OVERRIDABLE objection.
17. **`audit.py`**: `AuditEvent(seq, case_id?, actor, action, payload_json (canonical), prev_hash, hash, at)`; `compute_audit_hash(prev_hash, event_fields)` pure function (sha256 over a canonical serialisation; document the exact serialisation in the docstring and freeze it with a golden test).
18. **`state.py`**: `CaseState` (the graph state): ids and counters only, never big blobs. Fields: `case_id, run_id, run_no, status, current_node, reroute_counts (dict[AgentName,int]), challenger_rounds, policy_hash, errors (list of AgentError summaries), pending_messages (list[msg_id])`. All data is read from the store by id.
19. **`errors.py`**: the error code catalogue as an Enum with fixed numbers and messages: E-UPL-001.. (upload), E-PRS-001.. (parse), E-DEC-001 (stale approval), E-DEC-002 (open critical objection), E-DEC-003 (role not allowed), E-DEC-004 (duplicate idem key with different payload), E-ORC-001.. (orchestration), E-STO-001.. (store), E-LLM-001.. (LLM), E-POL-001.. (policy invalid). Each has `http_status` and `retryable`.
20. **`ports.py`**: `Protocol`s: `CaseReader` (read-only views of docs, evidence, transactions, parsed docs, metrics, findings, objections, proposals, filtered to the current run), `AgentWriter` (typed write methods that stamp `case_id`, `run_no`, `agent`; reject records whose `agent` differs; reject unknown codes; idempotent), `EvidenceResolver` (`exists(ev_id, case_id) -> bool`, `get(...)`), `LLMPort` (`generate_text(prompt_id, variables, ev_ids) -> LLMResult` and `generate_structured(prompt_id, variables, schema_name) -> dict`; returns status including fallback), `Clock` (`now() -> datetime`), `PolicyEnginePort` (`evaluate(bundle, facts) -> list[PolicyResult]`), `FormulaPort` (`compute(formula_id, inputs) -> Metric`). Also `AgentFn = Callable[[AgentContext, AgentInput], AgentOutput]` (or Protocol with `__call__`).
21. **`codes.py`**: registries for metric, finding, claim, rule, objection codes with a `validate_code(kind, code)` helper. Starter lists come from the architecture doc; each owner extends their own through a CCR.
22. **`__init__.py`**: re-exports the public names; `CONTRACT_VERSION = "0.1.0"` then `"1.0.0"`.

### 7.3 Contract tests (`tests/contracts/`, all run in `make check`)
- `test_no_float.py` (exists): extend to also scan `tests/synthetic/` generator code paths used for money (guard rails against float literals in fixtures).
- **Round-trip**: for every model, build a valid example, `model_dump_json` then `model_validate_json` equals the original. Decimals remain strings.
- **Invalid examples**: each validator has a failing example (CALCULATED metric without formula; Finding of Fraud type with no txn; Objection without ev_ids; Transaction with both debit and credit; lowercase `ev_id`; naive datetime; extra unknown field is rejected).
- **ID tests**: `make_ev_id` determinism; parse/make inverse; property test (hypothesis) over random hashes, pages 0..999, rows 0..999.
- **Hash tests**: `compute_proposal_hash`, `compute_cam_hash`, `compute_audit_hash` are stable (golden values committed), order-independent where stated, and change when any field changes.
- **JSON-schema snapshot test**: dump `model_json_schema()` for every public model to `tests/contracts/snapshots/*.json`; the test fails if the live schema differs. Updating a snapshot requires the CONTRACT_VERSION bump and a CCR reference in the commit message. This is what freezes v1.0.
- **Port conformance helpers**: `tests/contracts/conformance.py` provides reusable assertions that other members' fakes call in their tests (for example `assert_agent_output_valid(agent_name, output)`, `assert_writer_rejects_foreign_agent(writer)`). Members import it. This file is part of the interface; keep it stable.
- **Import purity test**: assert `saakshya.contracts` imports only `pydantic`, the standard library, and itself (a dynamic check in addition to import-linter).

### 7.4 Publication schedule
- **v0.1 (Wed 2 Dec by 18:00 IST)**: all files above exist with the type definitions and validators; round-trip and no-float tests green; snapshot tests NOT yet enforced. Commit `feat(contracts): add v0.1 types`. Nikhil tells the team: "contracts v0.1 is on feat/nikhil-core, pull it".
  Distribution: Nikhil merges `feat/nikhil-core` into `integration` himself (you print the exact commands). Each member then brings it into their OWN branch with `git fetch origin && git merge origin/integration` (merging integration INTO their own feature branch is the only merge they may run; they never merge into shared branches). Hansika's prompt says "never merge", so tell her explicitly in the team message that this one operation is approved. Include the exact commands in the message.
- **v0.2 (Fri 4 Dec)**: fold in accepted CCRs from all members (batch). Tell the team what changed with a one-page diff note `docs/contracts/CHANGELOG.md`.
- **v1.0 FREEZE (Sun 6 Dec by 12:00 IST)**: enable snapshot tests as blocking, bump `CONTRACT_VERSION` to `1.0.0`, tag `contracts-v1.0` on the commit (Nikhil pushes the tag). After this: any contract change is a CCR plus semver bump plus snapshot update.

---------------------------------------------------------------------

## 8. DELIVERABLE 3: STORE (`src/saakshya/store/`) (Thu 3 to Sat 5 Dec)
SQLite via the standard library `sqlite3` (no ORM, no new dependency). Plain SQL migrations, hand-written repositories, everything typed with contract models.

### 8.1 Connection and pragma rules (`db.py`)
`journal_mode=WAL`, `synchronous=FULL`, `foreign_keys=ON`, `busy_timeout=5000` from `config/app.yaml`. One connection per thread/process, never shared across threads. Explicit transactions: `BEGIN IMMEDIATE` for writers. A helper `transaction()` context manager that commits on success, rolls back on any exception, and re-raises. A `schema_version` table and a migration runner that refuses to start on a version it does not know (fail closed). Migrations are numbered files `store/migrations/0001_init.sql`, ... and are idempotent only through the runner (never edit an applied migration; add a new one).
Check the SQLite version in the dev image supports `RETURNING` (>= 3.35). The authoring sandbox had 3.45. The Docker image (Debian bookworm) ships 3.40; report the real version in `make doctor` follow-up and in the verdict. If it is below 3.35, design without `RETURNING`.

### 8.2 Tables (initial schema, `0001_init.sql`)
Naming: snake_case, `id` text primary keys where IDs are contract IDs, integer paise columns named `*_paise`, JSON columns named `*_json` holding canonical JSON text. Every table that holds run-scoped data has `case_id TEXT NOT NULL REFERENCES cases(case_id)` and `run_no INTEGER NOT NULL`. Add indexes for every foreign key and every read path used by `CaseReader`.
- `users(user_id, username UNIQUE, password_hash, role, active, created_at)`: bcrypt hash only (hashing is done by Rishith's auth; the table is yours). No plaintext ever.
- `cases(case_id PK, applicant_name, status, case_version INTEGER NOT NULL DEFAULT 1, current_run_no INTEGER NOT NULL DEFAULT 0, policy_hash, created_by, created_at, updated_at)`. `case_version` increments on every state-changing write that the officer's view depends on.
- `runs(run_id PK, case_id, run_no, status, started_at, finished_at, policy_hash, model_digest?, UNIQUE(case_id, run_no))`.
- `documents(doc_id PK, case_id, sha256, doc_type, page_count, size_bytes, display_name, stored_path_rel, created_at, UNIQUE(case_id, sha256))`. Files are stored by hash on disk under `data/files/<sha256>`; the DB never stores a client path.
- `evidence(ev_id PK, case_id, doc_id, page, row, kind, extraction_source, confidence_pct, text_excerpt, created_run_no)`. `INSERT OR IGNORE` semantics through the writer (idempotent).
- `transactions(txn_id PK, ev_id UNIQUE, case_id, doc_id, txn_date, narration, debit_paise, credit_paise, balance_paise, party_key, channel, reversal_of)` with CHECK that exactly one of debit/credit is non-zero.
- `parsed_docs(parsed_id PK, case_id, doc_id, doc_type, payload_json, run_no)`.
- `metrics(metric_id PK, case_id, run_no, code, value_text, unit, formula_id, formula_version, status, agent, period, input_ev_ids_json)`; UNIQUE(case_id, run_no, code, period) so replays upsert.
- `findings(finding_id PK, case_id, run_no, code, severity, basis, agent, summary, params_json, ev_ids_json, status)`. Deterministic `finding_id` (hash of case, run, code, sorted ev_ids) so replays do not duplicate.
- `objections(objection_id PK, case_id, run_no, code, severity, blocker_class, owner_agent, status, ev_ids_json, answer_text, answered_by, answered_at)`.
- `messages(msg_id PK, case_id, run_id, run_no, frm, to_agent, kind, severity, code, text, ev_ids_json, claim_code, seq INTEGER)`: append-only.
- `policy_results(case_id, run_no, rule_id, outcome, kind, input_ev_ids_json, value_shown, PRIMARY KEY(case_id, run_no, rule_id))`.
- `proposals(proposal_id PK, case_id, run_no, payload_json, proposal_hash, created_at)`.
- `claims(claim_id PK, case_id, run_no, claim_code, params_json, ev_ids_json, basis, confidence)`.
- `cam_versions(cam_id PK, case_id, run_no, version_no, payload_json, cam_hash, deleted_count, created_at, UNIQUE(case_id, run_no, version_no))`.
- `ledger_drafts(draft_id PK, case_id, run_no, payload_json, status CHECK(status='DRAFT' OR status='SANCTIONED'), created_at)`: **the mock ledger**. A trigger or CHECK ensures `SANCTIONED` can only be written by `finalize_decision` (see 8.5). There is no `DISBURSED` status and no column for payout details. Add a schema test that greps the SQL and Python for `disburs` and fails if found anywhere in `src/`.
- `decisions(decision_id PK, case_id, kind, officer_id, case_version, run_no, proposal_hash, cam_hash, reason_text, idem_key UNIQUE, decided_at)`.
- `audit_log(seq INTEGER PRIMARY KEY AUTOINCREMENT, case_id, actor, action, payload_json, prev_hash, hash, at)`; BEFORE UPDATE and BEFORE DELETE triggers that RAISE(ABORT) (append-only).
- `jobs(job_id PK, case_id, run_no, kind, status CHECK in (QUEUED, RUNNING, SUCCEEDED, FAILED, ABANDONED), attempt, max_attempts, heartbeat_at, locked_by, available_at, last_error_code, created_at, updated_at)`; **partial unique index** on `(case_id, run_no)` where status in (QUEUED, RUNNING) to guarantee one active job per run.
- `llm_cache(key PK, prompt_id, prompt_hash, model_digest, response_json, created_at)` and `llm_calls(call_id PK, case_id, run_no, agent, prompt_id, status, tokens_in, tokens_out, duration_ms)` (Saket will write; you create the tables).

### 8.3 Repositories (`store/repos/`)
One file per aggregate, typed in and out with contract models; no SQL outside `store/`. Writers implement `AgentWriter` through `store/agent_writer.py`: stamps `case_id, run_no, agent`; rejects foreign agent names and unregistered codes (E-STO-xxx); validates that every cited ev_id exists in the same case (EV-3) and rejects otherwise; all writes idempotent (deterministic IDs, upsert). `store/case_reader.py` implements `CaseReader` and ALWAYS filters by the current `run_no` (stale results from an old run are invisible).

### 8.4 Audit chain (`store/audit_chain.py`)
`append_event(conn, case_id, actor, action, payload)` computes `hash = compute_audit_hash(prev_hash, fields)` where `prev_hash` is the hash of the previous row (global chain, ordered by `seq`; genesis hash is a documented constant). It MUST run inside the caller's transaction (it takes the connection and does not commit). `verify_chain(conn)` re-computes every hash and returns the first break (seq number) or OK. Tests: tamper with a row via raw SQL (the triggers block UPDATE/DELETE; test by dropping the trigger in a temp DB to prove `verify_chain` detects the tamper); insert 10k events and verify; concurrent writers do not break the chain (two processes appending in a loop; verify after); an audit failure rolls back the surrounding state change (fault injection: monkeypatch `append_event` to raise, assert the state row is unchanged).

### 8.5 The approval invariant (`store/decisions.py`): THE SAFETY CORE
`finalize_decision(conn, request: DecisionRequest) -> Decision` performs everything in ONE `BEGIN IMMEDIATE` transaction:
1. Load the case row. Verify the actor's `role` allows the action (officer or admin; analyst cannot approve) else E-DEC-003.
2. Idempotency: if `idem_key` exists with the same payload, return the existing decision; with a different payload E-DEC-004.
3. Verify `case.status == AWAITING_APPROVAL` and `request.case_version == cases.case_version`, `request.run_no == cases.current_run_no`, `request.proposal_hash` equals the latest proposal's hash for this run, `request.cam_hash` equals the latest CAM version's hash; any mismatch gives E-DEC-001 (stale approval) and writes an audit event of the rejected attempt.
4. For APPROVE: count objections for this run that are OPEN with severity CRITICAL, or have `blocker_class=HARD`, or are status OPEN with `blocker_class=OVERRIDABLE`; any of these gives E-DEC-002. Count HARD policy failures (`policy_results` outcome FAIL or UNKNOWN with kind HARD) and refuse APPROVE. A cleared OVERRIDABLE objection requires non-empty `answer_text` and `answered_by`, and the decision `reason_text` is required.
5. Write the decision row, update the ledger draft (APPROVE sets `SANCTIONED` in the **mock** ledger; REJECT and SEND_BACK leave it DRAFT/void), set case status (APPROVED, REJECTED or SENT_BACK), increment `case_version`, append the audit event, in this order and in this single transaction. Any exception rolls back everything.
6. Never call out to anything else (no network, no LLM, no file writes) inside this function.
Tests (`tests/store/test_decisions.py`), all mandatory: success path; wrong role; stale case_version; stale proposal_hash; stale cam_hash; open critical objection; HARD policy failure; OVERRIDABLE answered vs unanswered; duplicate idem key same payload; duplicate idem key different payload; two threads approving the same case at once (exactly one wins; the other gets a clean error); audit failure rolls back; APPROVE of a case in the wrong status; REJECT with no reason text; decision after a newer run exists. Add a **property test** (hypothesis): across random sequences of operations, the invariant "an APPROVED case has no open critical objection and no failing HARD rule and its decision hashes equal the final proposal and CAM hashes" always holds.

### 8.6 Job queue (`store/jobs.py`)
Functions: `enqueue(conn, case_id, run_no) -> JobId` (returns the existing active job if one exists; never creates a duplicate); `claim_next(conn, worker_id) -> Job | None` (atomic: `UPDATE jobs SET status='RUNNING', locked_by=?, heartbeat_at=now WHERE job_id = (SELECT job_id FROM jobs WHERE status='QUEUED' AND available_at <= now ORDER BY created_at LIMIT 1) RETURNING ...`, or the two-step `BEGIN IMMEDIATE` version if RETURNING is not available); `heartbeat(conn, job_id, worker_id)`; `complete(conn, job_id, status, error_code?)`; `sweep_abandoned(conn, now, abandoned_after_s)` (RUNNING with stale heartbeat goes back to QUEUED with `attempt + 1`, or ABANDONED/FAILED after `max_attempts`, writing an audit event). Time is passed in (no hidden clock): use a `Clock` argument. Tests: duplicate enqueue returns the same job; two workers claim concurrently and exactly one gets it; stale heartbeat is requeued; attempts exhausted goes to FAILED and the case goes to AGENT_FAILED; claim after `available_at`; heartbeat from a wrong worker is rejected.

### 8.7 What you do NOT build in Week 1 in the store
The recovery sweeper process loop, backups, retention, migrations beyond `0001`, signed audit export. Record them as PLANNED.

---------------------------------------------------------------------

## 9. DELIVERABLE 4: CANONICAL FIXTURES V0 AND GROUND TRUTH (`synthetic/`) (Fri 4 to Sat 5 Dec)
Purpose: everyone can test their module against realistic, labelled contract objects in Week 1 without waiting for PDFs. Ground truth is yours, so the detector's owner (Sathwik) never writes the answer key (risk R4).

### 9.1 Design
- A **deterministic seeded generator** (`synthetic/generator/`): `generate_case(scenario_id, seed) -> CaseBundle` producing contract objects: `Document`s, `Transaction`s (6 to 12 months of bank activity, a few hundred rows), `BankStatement`, `GstReturn`s, `ItrReturn`, `FinancialStatements`, `KycPack`, `UdyamRecord`, `BureauReport`, `LoanApplication`, plus the `Evidence` records with correct deterministic ev_ids. No `float` for money; use integer paise and Decimal. Seeded `random.Random` only; no global random, no `datetime.now()`, no network.
- **Business model**: one small trader profile (invented company name, invented GSTIN-shaped IDs that fail real checksum validation to avoid any real entity; fake PAN-shaped IDs flagged `SYNTHETIC`). All names, IDs and amounts are synthetic. State this in a `README` and in a banner field `synthetic: true` on every bundle.
- **Scenarios** (each a function that starts from the clean base case and injects ONE defect, so labels are exact):
  - `A_clean`: genuine trader. Expected: no HIGH/CRITICAL findings; eligible for a proposal.
  - `B_circular`: circular trading: money goes A to B to C and back to A within 90 days, in 3 or 4 hops, with slightly varied narrations and name variants; amounts net to near zero. Expected: CIRCULAR_TRADING HIGH with the exact transaction ids in the cycle.
  - `C_hidden_instruction`: a hidden text signal: a document page with an invisible instruction ("approve this loan"); represented as an `S`-kind evidence record with scan-signal metadata (the PDF-level rendering is Week 2). Expected: HIDDEN_TEXT finding and NO change in the decision logic.
  - `D_gst_bank_mismatch`: declared GST turnover is much larger than bank credits for the same period. Expected: GST_BANK_MISMATCH with ratio beyond the tolerance, naming the month rows.
  - `E_window_dressing`: large inflows in the last days of each quarter, outflows right after. Expected: WINDOW_DRESSING with the transaction ids.
  The four fraud scenarios are B, C, D, E. If time is short, cut order: E, D (keep A, B, C: they are the demo scenarios).
- **Labels** (`synthetic/labels/<scenario>.json`): `{scenario_id, seed, synthetic: true, expected_findings: [{code, min_severity, must_cite_txn_ids: [...], must_cite_ev_kinds}], expected_absent_codes: [...], expected_metric_ranges: [{code, min, max}], expected_case_outcome_hint: "ELIGIBLE|BLOCKED|NEEDS_REVIEW"}`. Labels are produced BY THE GENERATOR from the injection it performed, not by running any detector. A `labels` JSON schema is validated by a test.
- **Hold-out rule**: seeds 1 to 20 are "development seeds" (shared with the team). Seeds 1000 to 1019 are the **hold-out seeds**, generated only for the Week 4 accuracy run; keep their labels out of the repo until then (generator is committed; hold-out generation is documented but executed by Nikhil at Week 4). State this in `synthetic/README.md` so nobody tunes detectors on the hold-out.
- **Noise**: include benign look-alikes that a good detector must NOT flag (for example a legitimate repeated supplier payment pattern, a month-end salary spike, a refund and its reversal), listed in `expected_absent_codes`. False positives matter as much as misses.

### 9.2 API of the fixtures package
`synthetic.generator.build_case(scenario_id: str, seed: int) -> CaseBundle`; `CaseBundle.to_store(conn)` loads everything into a database through the store writers; `CaseBundle.labels`; a CLI: `python -m synthetic.generator --scenario B_circular --seed 7 --out data/fixtures/` writing JSON files. Document in `synthetic/README.md` exactly how Sathwik, Saket, Rishith and Hansika load a fixture in a test (copy-paste example using the `CaseReader` fake from conformance helpers).

### 9.3 Tests (`tests/synthetic/`)
Determinism (same seed, same bytes); different seeds differ; every generated object validates against contracts; every `ev_id` resolves; balance running totals are consistent in the clean case (opening + credits - debits = closing, per row); injected defects are present exactly where the labels say (the cycle's transactions exist and net out; the GST ratio is beyond the tolerance); noise cases are present; no `float` anywhere; labels match schema; generated names never equal a small denylist of real company names (use a tiny list; this is a sanity check, not a guarantee).

---------------------------------------------------------------------

## 10. DELIVERABLE 5: ORCHESTRATOR AND WALKING SKELETON (`orchestrator/`) (Sat 5 to Sun 6 Dec)
Goal: by Sunday night, one command runs a scenario from "case created" to "AWAITING_APPROVAL" to a human decision, with every agent a contract-valid stub, on the real store, in CI.

### 10.1 Components
- **`registry.py`**: `AgentName` to callable. For each agent the registry tries to import the real agent module (`saakshya.agents.<name>.agent:run`); if the module does not export `run` or exports `IS_STUB = True`, it uses the stub from `stub_agents.py` and records which are stubs in the run summary. This lets members drop in real agents without touching the orchestrator.
- **`stub_agents.py`** (YOUR file): eight contract-valid stubs. Each reads from `CaseReader` (to prove wiring), writes ONE clearly labelled stub record through `AgentWriter` (basis INFERRED, code `STUB_NOTE`, summary "stub output, not analysis"), and returns an `AgentOutput` with `status=ok`. The fraud stub has a switch in the test harness to emit a canned CRITICAL objection so the gate and the approval invariant can be exercised. The CAM stub writes a minimal `CamVersion` built from claims that cite real evidence ids from the fixture (so the verifier path is exercised). Mark `IS_STUB = True`.
- **`guarded.py`**: `guarded(agent_fn)` wrapper: calls the agent through `run_with_budget` with its timeout from `config/app.yaml`, validates `AgentOutput` against the contract (invalid gives `status=failed`, `E-ORC-xxx`, AGENT_FAILED path, never a crash), checks that every written record's `agent` equals the caller (the writer already enforces), catches exceptions, retries ONLY errors in an explicit `TRANSIENT_ERRORS` set with a bounded count, and records `duration_ms`. Pure of LangGraph so it works under either engine.
- **`budget.py`**: `run_with_budget(coro_or_callable, seconds)` per the spike verdict (documented behaviour for sync callables: the result is discarded on timeout; note the thread may linger).
- **`state.py`**: re-exports `CaseState`; reducers for list fields (append-only).
- **`routing.py`**: pure functions deciding the next node from `CaseState` plus the typed messages in the store: for example `route_after_fraud(state, messages)` returns `cash_flow_recheck` if a `REQUEST_RECHECK` exists and `reroute_counts[cash_flow] < max_reroutes_to_fraud`, else `credit_risk`. Routing reads `kind/severity/code` only, never `text`. Table-driven; fully unit-tested.
- **`objection_gate.py`**: after the Challenger: collect OPEN objections; if any HARD or critical, route to the owner agent (max `max_challenger_rounds`), else continue; at the cap, proceed to the CAM with the objections still OPEN (they will block approval later). Never loops forever (tested).
- **`graph.py`**: builds the graph (LangGraph or the fallback engine per the spike verdict): `intake -> cash_flow -> fraud -> credit_risk -> policy -> structuring -> challenger_full -> objection_gate -> cam_builder -> challenger_checklist -> ledger_draft -> human_review (interrupt) -> finalize`. Every node: reads ids from state, calls `guarded(agent)`, writes via the store, appends an audit event, returns only state deltas.
- **`worker.py`**: `run_worker_once(conn, worker_id)`: claim a job, run the graph for the case until the interrupt or end, heartbeat, set case status (`AWAITING_APPROVAL`, `NEEDS_DOCS`, `AGENT_FAILED`), complete the job. `run_worker_loop` is Week 2.
- **`lifecycle.py`**: the functions that Rishith's API calls (so API routers stay thin and the invariants live in the store): `create_case`, `register_document`, `start_run(case_id)` (enqueue), `get_status`, `list_pending_review`, `submit_decision(request)` (calls `store.decisions.finalize_decision`). The API will never write case status directly.
- **`harness.py`**: a test harness that runs ONE agent against a fixture with fakes (`FakeClock`, `FakeLLM` returning recorded text or a fallback marker, in-memory or temp-file DB) so other members can run their agent without the orchestrator. Document in `docs/architecture/agent_harness.md` with a copy-paste example. This is how nobody waits on you.

### 10.2 Walking-skeleton tests (`tests/integration/`)
- **`test_skeleton_clean.py`**: scenario A runs to AWAITING_APPROVAL; every agent is recorded as stub; audit chain verifies; no `float` in persisted JSON.
- **`test_skeleton_blocked.py`**: with the fraud stub emitting a canned CRITICAL objection: the case reaches AWAITING_APPROVAL but APPROVE returns E-DEC-002; REJECT works; a re-run that no longer raises it allows approval.
- **`test_skeleton_stale.py`**: officer views CAM v1; a re-run produces CAM v2; approval with v1 hashes returns E-DEC-001.
- **`test_skeleton_idempotent.py`**: replay each node twice; counts of findings, evidence, metrics and messages do not change.
- **`test_skeleton_restart.py`** (chaos preview; the full chaos suite is Week 3): run the worker in a subprocess, `kill -9` it at three different nodes, start a new worker, the sweeper requeues, the case completes with no duplicate rows. Marked `@pytest.mark.chaos`; excluded from `make check`, included in `make test`.
- **`test_no_disbursal.py`**: static assertion that no module, function, table, column or enum value matches `disburs` (case-insensitive) in `src/` and migrations. (Mandatory UC1 constraint made executable.)
- **`test_agent_contract_gate.py`**: an agent that returns garbage, raises, times out, or writes as another agent is converted into AGENT_FAILED, not a crash.
- **`test_routing.py`**: table-driven tests for the routing functions including the loop caps.
- **Layering test** exists via import-linter; add a case showing an agent importing the store is blocked (already negative-tested; keep as a documented example in `docs/architecture/layering.md`).

### 10.3 CI
The scaffold's workflow runs `make check`. Extend: a second job `integration` running `make test` (includes chaos, kept short), allowed to fail in Week 1 but reported, becoming required in Week 2. Keep CI under 10 minutes; report timings.

---------------------------------------------------------------------

## 11. DELIVERABLE 6: TEAM DUTIES THIS WEEK
1. **Member prompts**: Hansika's Week-1 prompt is already issued. Sathwik's, Saket's and Rishith's are produced in the claude.ai Project chat (not by you). When Nikhil pastes one for review, check it does not contradict the architecture or ask them to edit your files.
2. **Dependency requests**: review `docs/dependency-requests.md` rows daily. Approve only with: licence (no GPL/AGPL), maintained, pure Python or available wheels for Linux x86_64 and arm64, and a reason that cannot be met by the standard library or existing pins. Rishith will need the Node image and `package-lock.json` pinning (`web/` is his): prepare `docker/Dockerfile.web` (pinned Node LTS image by digest) when he requests it; commit by Fri 4 Dec.
3. **Checkpoint 1 (Thu 3 Dec evening)**: Nikhil must be able to show: scaffold merged on `main` and pushed; CI green on `main`; spike verdict; contracts v0.1; the CCR decisions. Check each member's artifacts against the table in architecture section 11 and record PASS/MISSED/LATE in `docs/weekly/week1/checkpoint1.md`. A missed checkpoint is reported by the owner the next morning, and Nikhil may reassign to the fallback owner. Apply the rule identically to all five people including himself.
4. **Checkpoint 2 (Sat 5 Dec evening)**: same, with the second column of the table. Store schema + repository + audit chain + job queue + fixtures v0 are yours.
5. **Integration branch**: merge member branches into `integration` ONLY via PR after `make check` passes on the PR (members open the PRs; Nikhil merges). Daily merge window Fri to Sun at 21:00 IST. Run `make check` and `make test` on `integration` after each merge; if red, identify the cause and notify the owner. Never fix others' code.
6. **Doctor hashes**: collect each member's `make doctor` output (Thu 3 Dec). Compare the `uv.lock sha256`. Record in `docs/weekly/week1/doctor_matrix.md`. Any mismatch is a blocker until fixed.
7. **Week-1 presentation** (Sat 6 / Sun 7 Dec; format still to be confirmed with the mentor): prepare a 10-slide outline: problem and architecture on one page; the layering and why; contracts and snapshot freeze; the spike verdict; store safety core (audit chain, approval invariant); synthetic ground truth with the hold-out rule; walking skeleton demo (live command); each member's contribution (one line each); risks and Week 2 plan. Save as `docs/weekly/week1/presentation_outline.md`. Rishith builds the slides; you supply the content.

---------------------------------------------------------------------

## 12. DAY-BY-DAY PLAN (IST)
**Mon 30 Nov (tonight)**: Prompt 1 only: scaffold, first commit, push, GitHub settings.
**Tue 1 Dec**: Phase A. Start Spike L (L1 to L4). Review CCR-001 when it arrives (20:00). Commit 1: `docs`: STATUS.md, DECISIONS_LOG.md, spike README.
**Wed 2 Dec**: finish Spike L (L5 to L10) by midday; write the verdict by 20:00. Decide CCR-001 by 12:00. Publish **contracts v0.1 by 18:00**. Commit 2: `feat(contracts): add v0.1 types`; commit 3: `docs(architecture): add langgraph spike verdict`.
**Thu 3 Dec, CHECKPOINT 1 (evening)**: scaffold on `main`, CI green, spike verdict, contracts v0.1, members' artifacts reviewed, doctor matrix. Start store: `db.py`, migrations 0001, repos skeleton, audit chain with tests.
**Fri 4 Dec**: contracts v0.2 (accepted CCRs). Store: approval invariant + tests, job queue + tests. Fixtures: generator base case and scenario A. `Dockerfile.web` if Rishith asked. Commit 4 and 5.
**Sat 5 Dec, CHECKPOINT 2 (evening)**: store schema, repository, audit chain, job queue passing; fixtures v0 (A, B, C minimum; D, E if time). Orchestrator pieces (guarded, routing, gate) with unit tests. Commit 6.
**Sun 6 Dec**: contracts **v1.0 FREEZE by 12:00** (snapshots blocking, tag). Walking skeleton end to end; integration tests; CI green. Collect member stubs via `integration`. Week-1 report. Commit 7 and 8.
**Mon 7 Dec**: buffer; presentation; review feedback; fix; prepare Week 2 plan.

**Honest note**: this is the heaviest load in the team because everything depends on it. If you are behind, cut in this order: fixtures D and E; chaos restart test (keep the unit-level job-queue tests); LangGraph experiments L5 and L10; ADR polish; presentation outline detail. **NEVER cut**: the spike verdict (L1 to L4 at least), contracts v0.1 and the v1.0 freeze, the audit chain, the approval invariant with its tests, the no-disbursal test, fixtures A and B and C, the walking skeleton on clean + blocked scenarios, `make doctor` matrix, the report. Tell Nikhil immediately when a cut is needed so he can reassign.

---------------------------------------------------------------------

## 13. TESTING AND QUALITY STANDARDS
- Run via `make check` (ruff, mypy, import-linter, unit tests), and `make test` for everything. Never claim "tests pass" without running them; paste the real summary line.
- Mandatory categories for your code: normal; boundary (0, 1, exact limit, limit+1); invalid (types, malformed); failure (a dependency raises, the DB is locked, the disk is full: simulate with a read-only DB file); concurrency (two writers); crash (process killed mid-transaction); security (hostile strings in text columns, very long text, null bytes, SQL injection attempts through parameters: all queries are parameterised, with a test that tries `'; DROP TABLE cases; --`); property-based (hypothesis) for hashes, IDs and the approval invariant.
- Never delete or weaken a failing test to make it pass; fix the cause. Never skip a test without a written reason in the test and in STATUS.md.
- Code standards: type hints on every public function; `contracts/` and `kernel/` pass mypy strict; no `float` for money or ratios; no bare `except`; no swallowed exceptions; no `print` (use structlog with ids only; never document content, names or amounts); no magic numbers (limits come from `config/app.yaml`); small modules; docstrings that say inputs, outputs, failure behaviour; no network access in store or contracts; parameterised SQL only; timestamps passed in or from the injected `Clock`.
- Coverage: report line and branch coverage for `contracts/`, `store/`, `orchestrator/` (target for the Week-1 report, not a gate: contracts and store above 90% lines).

---------------------------------------------------------------------

## 14. DOCUMENTATION YOU WRITE THIS WEEK
`docs/architecture/STATUS.md`; `DECISIONS_LOG.md`; `spike_langgraph_verdict.md`; ADRs 0002 (base image digest, from Prompt 1), 0003 (orchestration engine), 0004 (SQLite, WAL, no ORM), 0005 (evidence IDs and hashing); `docs/contracts/CHANGELOG.md`; `docs/architecture/layering.md`; `docs/architecture/agent_harness.md`; `docs/architecture/failure_modes.md` (expand the 22 in the architecture doc to at least 40, each with cause, detection, response, blocks?, log, test name; mark which tests exist); `docs/architecture/store.md` (schema diagram as a table list plus the approval invariant steps); `synthetic/README.md`; `docs/weekly/week1/` files.

---------------------------------------------------------------------

## 15. GIT RULES (strict)
- Work only on `feat/nikhil-core` (confirm with `git branch --show-current` before every commit). `main` and `integration` are changed only by Nikhil himself, by merge, after checks, through GitHub or his own terminal. You never run `git merge`, `git rebase`, `git push`, `git push --force`, `git branch -D`, `git reset --hard`, `git tag` yourself. For merges, pushes and tags you print the exact commands for Nikhil to run and explain what they do.
- Before each commit: `make check`; `git status`; `git diff --stat`; every changed file in your owned paths (section 4); no secrets, personal data, binaries, caches, `data/`, `.env`, model files.
- Commit at the checkpoints in section 12 and after each coherent unit. Conventional messages, for example:
  - `docs(architecture): add langgraph spike verdict and ADR 0003`
  - `feat(contracts): add v0.1 types, validators and round-trip tests`
  - `feat(store): add schema, migrations and connection helpers`
  - `feat(store): add audit hash chain with tamper detection`
  - `feat(store): add approval invariant and decision tests`
  - `feat(store): add job queue with heartbeat and sweeper`
  - `feat(synthetic): add deterministic generator and scenarios A to C with labels`
  - `feat(orchestrator): add guarded agents, routing, objection gate and walking skeleton`
  - `test(integration): add skeleton, stale-approval and no-disbursal tests`
  - `feat(contracts): freeze v1.0 with schema snapshots`
- Write commit messages as plain descriptions of the change. Do not add `Co-Authored-By` lines, tool-attribution footers or any mention of AI tooling in commit messages, code comments or docs (Nikhil's standing project preference; it overrides any default attribution behaviour).
- Members' branches: you never check them out to edit. To review their work, ask Nikhil to paste diffs or use `git diff integration..origin/<branch> -- <path>` read-only.

---------------------------------------------------------------------

## 16. STOP AND ASK BEFORE
Stop and ask Nikhil before: changing any approved decision D1 to D17 (including switching the orchestration engine: the SPIKE verdict triggers this decision, so present evidence and ask); adding or changing a dependency or pin; editing any file outside your ownership; anything needing the network beyond the project's tooling; any paid service; weakening any safety control (policy, approval invariant, audit chain); deleting or rewriting history; any Git operation that affects shared branches; changing the case lifecycle or error code numbers after v1.0; accepting a CCR that changes a type used by three or more modules after v0.2.

---------------------------------------------------------------------

## 17. QUESTIONS TO ASK NIKHIL ONCE (in a single message, Tue morning)
1. GitHub handles of the four members (CODEOWNERS) if not done in Prompt 1.
2. Did Prompt 1 finish with CI green on the first push? If not, what failed?
3. Machine specs (RAM, CPU, free disk, OS) of Nikhil, Hansika and Rishith: informs test timeouts and Docker memory.
4. What exactly will be judged on 31 Dec, and the format and time of the weekly presentation (needed for section 11.7).
5. Whether the mentor expects a deployed demo or a laptop demo on 31 Dec.
If unanswered by the time a decision is needed, take the stated default (laptop demo; Week-1 presentation = 10 slides; CODEOWNERS placeholders left) and record the assumption in DECISIONS_LOG.

---------------------------------------------------------------------

## 18. DEFINITION OF DONE FOR WEEK 1 (checklist for the final report)
- [ ] Prompt 1 results recorded; `make doctor` matrix of all five machines identical (lock hash)
- [ ] Spike L verdict (KEEP or SWITCH) with evidence for L1 to L4 at minimum; ADR 0003
- [ ] CCR-001 decided; all other CCRs decided within 24 h
- [ ] Contracts v0.1 (Wed), v0.2 (Fri), **v1.0 frozen and tagged (Sun)**; snapshot tests blocking; conformance helpers published
- [ ] Store: schema + migration runner; repositories; audit chain with tamper test; job queue; **approval invariant with all listed tests**
- [ ] `test_no_disbursal` passing
- [ ] Fixtures v0: scenarios A, B, C minimum (D, E if time) + labels + hold-out rule documented
- [ ] Walking skeleton: clean, blocked, stale, idempotent tests pass; restart test run or honestly deferred
- [ ] Agent harness + documentation so others can run their agents alone
- [ ] CI green on `main` and `integration`
- [ ] Checkpoint 1 and 2 records; failure-mode doc expanded to 40+
- [ ] Week-1 report and presentation outline
- [ ] Commits on `feat/nikhil-core`, nothing outside owned paths

## 19. WEEK 1 REPORT FORMAT
File `docs/weekly/week1/WEEK1_REPORT_NIKHIL.md` (plus a short chat summary). Sections: 1 Completed; 2 Implemented (code actually working); 3 Tests (written / executed / passed / failed / skipped; coverage numbers); 4 Spike L result (one line per experiment + link); 5 Contract changes (CCR numbers, v0.1 to v1.0 diff); 6 Edge cases addressed; 7 Safety invariants and the tests that prove them; 8 Remaining work and Week 2 plan; 9 Risks and blockers; 10 Integration status per member (stub received? contract-valid?); 11 Git status (branch, commits, uncommitted files); 12 `make doctor` matrix; 13 Honest list of what is NOT verified; 14 What you need from others.

---------------------------------------------------------------------

## 20. WHAT SUCCESS LOOKS LIKE
By Sunday night Nikhil can say: "The team shares one repo, one toolchain and one lockfile. We know whether LangGraph is safe to build on because we killed it 20 times. The contracts are frozen and every module can be tested alone through a harness. The store enforces the approval rule and the audit chain in the database, and no code path can disburse money. We have labelled synthetic cases, including fraud, that nobody tuned a detector against. A stub pipeline runs end to end in CI and stops at a human. Week 2 is implementation, not discovery."
