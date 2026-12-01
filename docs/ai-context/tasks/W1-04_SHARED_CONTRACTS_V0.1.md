# W1-04 — Shared Contracts v0.1 (Initial Interface Proposal)

**Task ID:** W1-04  
**Owner:** Nikhil (contract coordination and initial proposal)  
**Week:** 01  
**Mode:** INVESTIGATE → DRAFT → REVIEW → STOP

## Objective

Create the initial **contracts v0.1 proposal** for the Saakshya Week-01 walking skeleton. This is a shared-interface task: define the smallest set of types, schemas, and interface boundaries that allow the orchestrator and stub/replaceable agents to connect without coupling teammates to internal implementations.

This task produces a proposal for review—not a unilateral contract freeze and not implementation of the underlying modules.

## Required context

Read:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. W1-01 repository baseline report, if available
8. W1-02 toolchain baseline report, if available
9. W1-03 recovery spike report/verdict, if available
10. Approved architecture document and existing contract-related files

If prior reports are missing, do not fabricate their conclusions. Identify which dependencies remain unresolved.

## Scope

Nikhil coordinates the shared contract proposal and owns the architecture-level interface alignment. The goal is to define contract shapes and boundaries—not to implement modules.

Investigate and propose only the contracts necessary for the Week-01 skeleton and its lifecycle. Likely areas to assess, based on architecture, include:
- Case/run identifiers and shared metadata.
- Workflow state and lifecycle/status enums.
- Agent input/output envelopes and typed result/error representation.
- Evidence references and provenance fields.
- Objection records and severity/type distinctions.
- Structuring proposal or decision-proposal reference/hash fields, if needed by the skeleton.
- CAM stub/result representation and claim/evidence linkage at the interface level, without designing the complete CAM internals.
- Human-review pause and decision request/record interface.
- Audit event representation.
- Shared ports/interfaces used by the orchestrator to invoke replaceable agents.

Treat this list as an investigation guide, not a mandate to create every item. Only include contracts supported by architecture needs.

## Prohibited work

Do not:
- Implement agent logic or internal module behavior.
- Implement finance calculations, scoring, fraud rules, policy logic, document parsing, LLM behavior, or UI/API behavior.
- Freeze v1.0 contracts.
- Make unilateral changes to teammate-owned internal types.
- Add dependencies.
- Generate large abstractions for future use.
- Change architecture decisions.
- Commit, push, or alter Git configuration.
- Start W1-05 or any later task automatically.

## Contract design principles

Contracts should:
- Be minimal, explicit, typed, and understandable.
- Avoid circular dependencies.
- Use stable names and clear ownership.
- Keep shared types separate from internal implementation models.
- Represent missing, invalid, or inconclusive information explicitly instead of silently guessing.
- Preserve traceability for evidence and audit requirements.
- Avoid sensitive data in logs and error strings.
- Support deterministic orchestration and replaceable agents.
- Avoid floating-point monetary values; monetary representation must align with the approved paise-integer/Decimal financial-correctness rule.
- Avoid carrying entire document contents through generic shared objects where references are sufficient.
- Avoid allowing an LLM-generated result to bypass deterministic validation or human-review gates.
- Make errors and partial results explicit.
- Follow repository naming, packaging, and serialization conventions where they already exist.

Do not overdesign the interfaces for Week-02+ requirements.

## Phase 1 — Investigate existing contracts and architecture

Inspect:
- Architecture contract/interface requirements.
- Existing code and schemas.
- Repository naming/type/serialization conventions.
- Ownership boundaries and dependency directions.
- Walking skeleton path and lifecycle.
- Evidence-ID shape and resolver expectations.
- Objection gate requirements and human-review pause.
- Persistence/worker integration points.

Report what already exists and what is missing before drafting.

## Phase 2 — Draft contracts v0.1

Prepare a proposal with:
1. A contract inventory and rationale.
2. Proposed type/schema definitions.
3. Agent invocation port(s) and result envelope.
4. Lifecycle/status vocabulary needed by the skeleton.
5. Error/failure representation.
6. Evidence reference fields and validation assumptions.
7. Objection and human-review interface shapes.
8. Audit/event interface needs.
9. Dependency diagram or simple interface flow.
10. Open questions and decisions requiring teammate input.

Keep the proposal as small as possible. If a contract is uncertain or owned by another teammate, label it **PROPOSED — OWNER REVIEW REQUIRED** rather than treating it as settled.

## Phase 3 — Review package

Create a review-ready summary that teammates can use to comment. For each contract, identify:
- Name.
- Purpose.
- Producer(s).
- Consumer(s).
- Owner or reviewer.
- Required fields.
- Optional fields.
- Validation rules.
- Versioning/change implications.
- Any unresolved question.

Clearly separate:
- Architecture-mandated fields.
- Nikhil's proposed design choices.
- Teammate-owned choices needing review.

## Approval gate and stop behavior

This task is proposal-only. Before writing the proposal files, show Nikhil:
- The proposed contract inventory.
- Proposed file paths.
- Key design choices.
- Any ambiguities/conflicts.
- Reviewers needed.

Wait for explicit approval before creating or modifying files. After approval, draft only v0.1 and its review notes.

Do not freeze the contracts. W1-05 is the review/iteration task; W1-06 is the freeze task.

## Validation

For this task, validate only:
- Type/schema consistency.
- Naming and dependency-boundary consistency.
- No circular references.
- Serialization compatibility assumptions.
- Evidence identifiers/reference fields match the approved architecture.
- Contract definitions are sufficient for the planned walking skeleton.
- Contracts do not encode teammate module internals.

Do not implement runtime behavior. If existing tests or schema validators can safely validate definitions, propose them first and run only after approval.

## Acceptance criteria

W1-04 is complete when:
- Existing contract/code baseline was inspected.
- Minimal v0.1 contract inventory is drafted.
- Producer/consumer/owner mapping is included.
- Required vs optional fields and validation assumptions are explicit.
- Architecture-mandated decisions are separated from proposals.
- Cross-owner review questions are clearly listed.
- No implementation logic was added.
- No v1.0 freeze was performed.
- Nikhil has a review-ready proposal to take into W1-05.

## Required report

# W1-04 Shared Contracts v0.1 Report

## 1. Existing baseline
Existing types/interfaces and conventions found.

## 2. Contract inventory
Table: contract | purpose | producer | consumer | owner/reviewer | status.

## 3. Proposed contract definitions
Provide concise, readable definitions and field descriptions. Include required/optional status and validation assumptions.

## 4. Dependency boundaries
Show how contracts flow through the skeleton. Identify any circularity or coupling risks.

## 5. Architecture alignment
Separate mandatory architecture requirements from proposed choices.

## 6. Review questions
Questions for teammates and decisions Nikhil must make.

## 7. Files created/modified
List exact paths and explain scope. No unrelated changes.

## 8. Validation
Checks performed and results. Include any unvalidated assumptions.

## 9. Readiness for W1-05
State whether review/iteration can begin and list unresolved issues.

## 10. Completion confirmation
Confirm no agent/module implementation, no dependency changes, no contract freeze, no commits, and no subsequent task started.

## Stop conditions

Stop and ask Nikhil if:
- The architecture does not define a required interface clearly.
- Contract decisions cross teammate ownership.
- Existing code conflicts with architecture.
- A proposed type introduces a circular dependency.
- A contract requires sensitive data beyond what is necessary.
- The walking skeleton cannot be supported without a design change.

## Final behavior

This task creates a reviewable v0.1 proposal only. After the report, stop. Do not begin W1-05.
