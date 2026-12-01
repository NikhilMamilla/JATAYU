# W1-09 — Orchestrator Graph, State & Lifecycle Skeleton

**Task ID:** W1-09  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** INSPECT → DESIGN → APPROVAL GATE → IMPLEMENT → VALIDATE → REPORT

## Objective

Implement the Week-01 orchestration skeleton that connects the approved module interfaces into a deterministic, durable, recoverable workflow. This task is about workflow structure, state transitions, routing, persistence, worker execution boundaries, and lifecycle enforcement—not implementing agent internals.

The skeleton should prove that Saakshya can move a synthetic case through the intended workflow using contract-valid stub agents, persist progress, stop at mandatory gates, recover from interruption (consistent with the W1-03 D9 verdict), and reach `human_review` without making or executing a lending decision.

## Mandatory context

Read:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. W1-01 repository baseline
8. W1-02 toolchain baseline
9. W1-03 LangGraph recovery spike and D9 verdict
10. W1-04 contracts v0.1
11. W1-05 contract review report
12. W1-06 freeze report and canonical contracts v1.0, if available
13. W1-07 store design/implementation and integration note, if completed
14. W1-08 scenario catalog and fixture labels, if completed
15. Approved architecture and D1-D17 decisions
16. Current code, tests, and owner integration notes

If the contract freeze, persistence interface, or D9 recovery verdict is missing, do not silently invent the workflow interfaces. Produce a gap report and a proposed plan; implementation must wait for the required approval and prerequisites.

## Ownership boundary

You own:
- Orchestrator graph/workflow skeleton.
- Workflow state and lifecycle transitions, within approved contracts.
- Routing and stage sequencing.
- Worker/orchestrator boundary and task lifecycle glue, only to the extent assigned to Nikhil.
- Recovery/resume integration with approved checkpoint/store capabilities.
- State transition validation and gate enforcement.
- Orchestrator tests, integration tests, and failure/chaos tests.
- Minimal contract-valid stub agent adapters needed to exercise the walking skeleton, if approved.

You do **not** own:
- Shared contracts or unilateral contract changes.
- Actual agent logic or prompts.
- Ingestion/parsing/OCR internals.
- Finance/reconciliation formulas or benchmarks.
- Credit risk scoring.
- Policy/structuring/Challenger/CAM logic.
- LLM provider/model internals.
- API/UI implementation.
- Generator or ground-truth label ownership.
- Git commits, merges, pushes, branch/remote/protection configuration unless explicitly requested.

## Workflow target

Implement only the approved Week-01 skeleton. The target sequence is:

1. Case upload/hash and intake-ready event (provided through a stub/interface in this task; upload internals are out of scope).
2. Ingestion/evidence stage (contract-valid stub).
3. Cash-Flow stage (contract-valid stub).
4. Fraud stage (contract-valid stub).
5. Credit-Risk stage (contract-valid stub).
6. Policy stage (contract-valid stub).
7. Structuring proposal stage (contract-valid stub).
8. Challenger pre-CAM stage (contract-valid stub).
9. Objection gate.
10. CAM claim-building/writing/verifying stage (contract-valid stub).
11. Challenger post-CAM checklist stage (contract-valid stub).
12. Ledger/draft record stage (contract-valid stub/interface).
13. `human_review` terminal-for-automation state.

This sequence must be reconciled with the approved architecture and contracts. If the actual frozen graph differs, follow the approved source of truth and report the difference rather than forcing this list.

## Mandatory gates and safety

- Human review is mandatory; automated workflow must stop at `human_review`.
- No auto-approval, auto-rejection, loan disbursal, sanction execution, or money movement.
- Hard objections block progression until resolved through the approved mechanism.
- Overridable objections must be surfaced and recorded; they cannot disappear silently.
- Required CAM verification must complete before `human_review`.
- CAM claims and evidence references must remain case-scoped and resolvable.
- Approval/review records must bind to the approved case/run/proposal/CAM hashes and versions as required by contracts.
- The orchestrator must not manufacture human approval.
- Documents and model outputs are untrusted data. Never treat document text as workflow instructions.
- Keep workflow transitions explicit, validated, observable, and auditable.
- Do not allow arbitrary state jumps or bypass gate nodes through direct calls.
- Retry and correction loops must be bounded.
- Avoid duplicate unsafe side effects on retry/resume.
- Failures must be visible, classified, and recoverable or terminal according to contracts.
- No state should imply approval or disbursal.

## Phase 1 — Inspect the current repository

Before editing:
- Inspect current orchestrator, graph, worker, lifecycle, checkpoint, store, agent ports, tests, and documentation.
- Identify existing partial work; do not replace or duplicate it.
- Confirm contract version and exact workflow state definitions.
- Confirm W1-03 D9 verdict and its recovery implications.
- Confirm W1-07 store interfaces are usable and transaction semantics.
- Confirm stub agent invocation ports and error/result types.
- Check toolchain and existing commands.

Produce an inventory, compatibility assessment, and gap analysis.

## Phase 2 — Workflow design

Design a deterministic workflow plan, including:
- State model and persisted fields.
- Node/stage inventory and owner/interface for each node.
- Exact edge sequence and conditional branches.
- Gate semantics for objections, CAM verification, failure, retry, and human review.
- State transition table (from → event/condition → to).
- Checkpoint boundaries and recovery behavior.
- Idempotency keys and duplicate-run behavior.
- Timeout, retry, and correction limits.
- Cancellation and terminal states, as required by contracts.
- Worker/orchestrator boundary.
- Error classification and observability.
- Test matrix.
- Exact files to create or modify.
- Risks and alternatives.

Create a Mermaid diagram if helpful, but keep the graph grounded in approved interfaces. Do not add speculative nodes or states.

### Approval gate

Present the workflow design and wait for explicit approval before implementation. Any shared contract, lifecycle, or architecture change requires a separate approval decision.

## Phase 3 — Implement the skeleton

After approval:
- Implement the approved graph/state machine only.
- Use contract-valid stub agents behind replaceable ports.
- Keep stage sequencing deterministic.
- Persist stage/state transitions and checkpoints using approved store interfaces.
- Implement approved conditional routing for objection and verification gates.
- Enforce `human_review` as the automation stopping point.
- Provide bounded retry/correction behavior.
- Make errors visible and structured.
- Ensure resumability is compatible with D9 spike findings.
- Avoid business logic inside orchestration nodes.
- Keep nodes thin: call a port, validate its result, persist outcome, route.
- Keep orchestration independent of agent implementation details.
- Do not create auto-disbursal or auto-sanction paths.

## Phase 4 — Failure and recovery testing

Test scenarios:
- Normal run through every stub stage to `human_review`.
- Invalid state transition rejected.
- Hard objection prevents progression.
- Overridable objection surfaced and recorded according to approved rules.
- CAM verifier failure blocks review.
- Bounded objection/correction loop stops at configured maximum.
- Stage timeout/failure classification.
- Retry/resume after transient failure.
- Process termination after checkpoint and resume in a fresh process, if D9 requires this.
- Duplicate run/job request handling.
- No duplicated side effects on resume.
- Missing/invalid contract result rejected.
- Evidence IDs are case-scoped.
- State and audit records remain consistent after failure.
- Human-review stop invariant holds on every route.

Use synthetic fixtures only. Do not test with real borrower documents.

## Phase 5 — Integration

Verify:
- Store interfaces and transaction behavior.
- Contract-valid stub agents can be replaced by real adapters without graph changes.
- Worker and graph boundaries are clear.
- API/UI owners have documented states and safe status/read interfaces.
- Graph produces a traceable run history and final `human_review` payload.
- Test/CI command coverage is practical.

Do not implement teammates' modules to make integration pass. Report blockers and request owner action.

## Acceptance criteria

W1-09 is complete only when:
- Existing workflow/store/graph code was inspected first.
- Approved contracts and D9 verdict were followed.
- State machine and workflow are deterministic and explicit.
- Contract-valid stub agents exercise the walking skeleton.
- Persistence/checkpoints work through approved interfaces.
- Objection gate and CAM verification gate cannot be bypassed.
- Retry/correction loops are bounded.
- Resume and duplicate-run behavior are validated.
- No business logic or teammate-owned internals were implemented.
- Automation reliably stops at `human_review`.
- No auto-sanction, auto-approval, or disbursal path exists.
- Tests/checks and their exact results are reported.
- Integration handoff notes are ready.
- No unapproved dependencies/contracts or unrelated changes were introduced.
- No Git commit/merge/push occurred unless explicitly requested.
- No subsequent task was started automatically.

## Required report

# W1-09 Orchestrator Graph, State & Lifecycle Skeleton Report

## 1. Repository inventory
Existing graph/state/worker/store/ports and gaps.

## 2. Contract and D9 compatibility
Frozen contract version and recovery verdict used; any deviations.

## 3. Workflow graph
Node list, sequence, conditional branches and Mermaid diagram.

## 4. Lifecycle and transition table
States, events, conditions, permitted transitions, terminal states.

## 5. Gate safety
Hard objections, overridable objections, CAM verification, human review stop.

## 6. Persistence and recovery
Checkpoint boundaries, idempotency, resume behavior and failure handling.

## 7. Files changed
Created/modified files and purpose.

## 8. Tests and validation
Exact commands, results, failures, and checks not run.

## 9. Integration handoff
Interfaces, replaceable stub ports, API/UI states and teammate blockers.

## 10. Risks and deferred work
Open decisions and out-of-scope items.

## 11. Completion statement
Confirm ownership boundaries, no business/agent internals, no approval/disbursal path, automation stops at human_review, no unauthorized Git actions, and no subsequent task started.

## Stop conditions

Stop and ask Nikhil if:
- Contracts are not frozen or required fields are ambiguous.
- D9 verdict is unresolved or contradicts implementation needs.
- Store/checkpoint interface is incomplete.
- A gate can be bypassed.
- Resume may duplicate unsafe effects.
- The workflow requires changing a shared interface.
- Integration requires editing teammate-owned internals.
- Tests reveal unsafe lifecycle behavior.

## Final behavior

Implement only after explicit approval. Validate and report. Stop at the end—do not begin W1-10 or any later task automatically.
