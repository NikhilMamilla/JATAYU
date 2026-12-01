# W1-07 — Store, Ledger & Audit Foundations

**Task ID:** W1-07  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** INSPECT → DESIGN → APPROVAL GATE → IMPLEMENT → VALIDATE → REPORT

## Objective

Build the durable foundation for Saakshya's case/run state, audit trail, job persistence, and store/ledger interfaces. This module must support resumable work, traceable state transitions, and the human-approval invariant without prematurely implementing the full orchestration graph or teammate-owned internals.

## Mandatory context

Read and use:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. W1-01 baseline report
8. W1-02 toolchain report
9. W1-03 LangGraph recovery spike report and D9 verdict
10. W1-04 contracts v0.1
11. W1-05 review report
12. W1-06 freeze report and canonical frozen contracts (if completed)
13. Approved architecture and D1-D17 decisions

If contracts are not frozen, do not invent or prematurely finalize shared interfaces. Work only against the currently approved contract version and clearly mark provisional decisions.

## Ownership boundary

You own:
- Store and persistence foundations.
- Case/run/job records and repository interfaces, within frozen contracts.
- Audit-event recording and query foundations.
- Lifecycle persistence primitives, not the complete workflow graph.
- SQLite configuration and durability setup.
- Store-level tests, migration foundations, and failure/recovery tests.
- Integration notes for orchestrator and API owners.

You do **not** own:
- Shared contract definitions or unilateral contract changes.
- Agent implementations.
- Ingestion/parsing/OCR internals.
- Finance, reconciliation, scoring, or policy logic.
- LLM provider internals.
- API/UI implementations.
- Full orchestration graph, worker scheduling strategy, or workflow decisions beyond store-level interfaces.
- Synthetic-data generator or scenario labels.
- Git commits, merges, pushes, or branch protection changes unless explicitly requested.

## Non-negotiable invariants

### Durability and recovery
- Use SQLite as the approved local persistence foundation unless architecture decisions explicitly supersede it.
- Respect WAL and `synchronous=FULL` configuration where approved.
- Writes must be transactionally consistent.
- Persist state needed for recovery; do not depend solely on in-memory state.
- Define and test behavior for process termination during writes.
- Avoid silently dropping, duplicating, or corrupting audit or state records.
- Keep persistence operations idempotent where contracts and use cases require it.

### Auditability
- Audit events must be append-only through the public store interface.
- Every event must have enough context to trace it to a case and, when relevant, a run/job/actor.
- Preserve timestamps, event type, version, and safe structured details according to frozen contracts.
- Never log or persist secrets unnecessarily.
- Do not include raw sensitive document contents in audit details.
- Record human decisions and approval-related events without allowing the store to infer or manufacture approval.

### Human approval safety
- Store and retrieve proposal/decision records with their bindings intact.
- Approval must remain bound to the appropriate case, run, proposal hash, CAM hash, and version, as required by contracts.
- Do not implement a path that silently finalizes or disburses a loan.
- Do not treat an audit write or state update as a human approval.
- Critical objections or incomplete required review must not be bypassed by persistence code.

### Financial correctness
- Do not implement financial formulas in the store.
- Store monetary values using approved integer paise/Decimal-compatible representations and explicit currency/unit metadata as required by contracts.
- Never introduce binary floating-point values for money.
- Do not silently coerce malformed financial values.

### Dependency boundaries
- Store must not import agent, API, UI, orchestrator, policy, or LLM internals.
- Avoid circular imports and keep interfaces narrow.
- The store is a foundational layer; upper layers depend on it, not vice versa.

## Phase 1 — Inspect repository and contracts

Before changing files:
- Inspect the existing repository structure and current store-related code.
- Inspect frozen contracts and verify their version.
- Locate current schema/migrations, DB connection setup, repositories, audit code, and tests.
- Review architecture constraints and D9 recovery decision.
- Identify gaps, existing patterns, and any partial implementation.
- Verify toolchain commands and current checks.

Produce an inventory and gap analysis. Do not overwrite or duplicate existing work.

## Phase 2 — Design plan and approval gate

Prepare a small design with:
- Store package/module boundaries.
- Database connection and transaction strategy.
- Schema/migration approach.
- Repository interfaces and implementations.
- Case/run/job persistence scope (only those approved and needed).
- Audit-event schema and append-only behavior.
- Idempotency/recovery strategy for store operations.
- Error types and validation strategy.
- Test plan, including crash/transaction tests.
- Exact files to create or modify.
- Risks, alternatives, and contract compatibility.

**Stop and wait for explicit approval before implementation**, especially for schema decisions, shared interfaces, dependency additions, or any change affecting contracts.

## Phase 3 — Implement approved foundations

After approval:
- Implement only the approved store/persistence scope.
- Follow frozen contracts.
- Use parameterized queries and safe transaction handling.
- Keep migrations explicit and repeatable.
- Keep audit writes append-only through supported interfaces.
- Validate inputs at store boundaries.
- Make failure behavior explicit and observable.
- Use consistent structured error handling.
- Keep code modular and testable.
- Avoid speculative abstractions or future-week features.

## Phase 4 — Tests

Write and run focused tests for:
- Schema creation and migration behavior.
- Case/run/job CRUD or approved repository operations.
- Transaction commit and rollback.
- Idempotent operations where required.
- Append-only audit behavior (attempted mutation/deletion should be rejected by design/API or prevented by the supported interface).
- Case/run/event scoping.
- Invalid inputs and error paths.
- Concurrent access behavior consistent with the SQLite configuration.
- Recovery after simulated failure or process interruption where practical.
- Approval/proposal binding fields are preserved and cannot be silently altered.
- No sensitive document content in audit records.
- No float-based monetary storage.

Run focused module tests, then the repository checks available and appropriate. Record exact commands and outcomes. Do not claim tests passed if not executed.

## Phase 5 — Integration handoff

Prepare a concise store integration note for:
- Orchestrator owner: available repository operations, lifecycle persistence boundaries, transaction semantics, recovery/idempotency behavior.
- API owner: supported read/write operations, safe query patterns, audit query capabilities, error semantics.
- Contract coordinator: any mismatch or requested contract change.

Do not implement the API or orchestrator integrations yourself.

## Acceptance criteria

W1-07 is complete only when:
- Existing store work was inspected rather than replaced.
- The implementation conforms to the approved contract version.
- Case/run/job persistence scope is clearly defined and implemented as approved.
- Transactions and durability behavior are documented and tested.
- Audit events are append-only through the supported store interface.
- Human-approval binding data is preserved.
- No financial calculation logic was introduced.
- No binary floating-point money representation was introduced.
- Dependency boundaries are respected.
- Relevant tests and checks are executed and reported.
- Integration handoff notes are ready.
- No unrelated modules were changed.
- No Git commit/merge/push occurred unless explicitly requested.
- No later task was started automatically.

## Required report

# W1-07 Store, Ledger & Audit Foundations Report

## 1. Repository baseline
Relevant existing files and status.

## 2. Contract version
Canonical contract version used and any provisional points.

## 3. Design decisions
Database, transaction, migration, repository, audit, idempotency, and error decisions.

## 4. Files changed
Created/modified files with purpose.

## 5. Persistence behavior
Tables/entities, key constraints, transaction boundaries, and recovery expectations.

## 6. Audit behavior
Append-only guarantees, event fields, scope, safe data handling.

## 7. Approval binding
How case/run/proposal/CAM/version binding is preserved; confirm no approval is inferred.

## 8. Tests and validation
Exact commands, results, and any not run.

## 9. Integration handoff
Concrete interfaces and notes for orchestrator/API/contract owners.

## 10. Risks and deferred work
Open issues, blockers, limitations, and items outside W1-07.

## 11. Completion statement
Confirm ownership boundaries, no unrelated modules, no unapproved dependency changes, no Git actions unless authorized, and no later task started.

## Stop conditions

Stop and ask Nikhil if:
- Frozen contracts are missing or materially unclear.
- A store design requires a shared contract change.
- Schema decisions have cross-owner impact.
- The implementation would violate the human-approval invariant.
- D9 recovery findings conflict with the persistence design.
- Existing code is inconsistent with architecture and requires a wider decision.
- Tests reveal integrity or durability problems that cannot be safely resolved within scope.

## Final behavior

After implementing and validating the approved store foundations, produce the report and stop. Do not begin W1-08 or W1-09 automatically.
