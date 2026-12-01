# W1-05 — Contract Review and Iteration

**Task ID:** W1-05  
**Owner:** Nikhil (contract coordinator)  
**Week:** 01  
**Mode:** REVIEW → COLLECT FEEDBACK → ANALYZE → PROPOSE REVISIONS → STOP

## Objective

Review the Contracts v0.1 proposal from W1-04 with the team and architecture, identify gaps/conflicts/ambiguities, and prepare a revised candidate for v1.0 freeze.

This task is about **review and iteration**, not freezing the contracts or implementing dependent modules.

## Required context

Read:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. W1-04 Contracts v0.1 proposal/report
8. W1-01 baseline report
9. W1-02 toolchain report, if relevant
10. W1-03 recovery spike verdict, if relevant
11. Approved architecture and any recorded D1-D17 decisions

If the v0.1 proposal or feedback is missing, do not fabricate review results. Report missing inputs and ask for them.

## Scope

You may:
- Review v0.1 contracts for completeness and minimality.
- Analyze cross-module producer/consumer compatibility.
- Identify contract naming, typing, versioning, validation, and dependency issues.
- Collect and organize teammate feedback supplied in the repository or conversation.
- Prepare revision suggestions and an updated candidate proposal after approval.
- Produce a review matrix and unresolved decision list.

You must not:
- Implement module internals.
- Change teammate-owned files or internal models.
- Freeze v1.0.
- Change architecture or approved decisions.
- Add dependencies.
- Commit, push, or change Git configuration.
- Start W1-06 or any subsequent task automatically.

## Review principles

For every contract, evaluate:
- **Necessity:** Is it required by the Week-01 skeleton?
- **Producer/consumer alignment:** Do all parties interpret it consistently?
- **Ownership:** Is the owner/reviewer clearly identified?
- **Type clarity:** Are types, enums, units, nullability, and validation explicit?
- **Failure semantics:** Are failure, partial, invalid, inconclusive, and retryable states distinct where necessary?
- **Evidence traceability:** Can evidence references be validated and resolved within the correct case?
- **Determinism:** Can orchestration advance based on explicit state/results?
- **Human gates:** Are objection and review gates represented without bypass?
- **Versioning:** Can changes be managed safely?
- **Minimality:** Is anything over-designed or redundant?

## Phase 1 — Establish review inputs

Inspect the v0.1 proposal and existing code. Gather feedback only from sources that actually exist:
- Teammate comments/review notes.
- PR discussions or issue notes, if available and safely accessible.
- Meeting notes or decisions in the repository.
- Feedback explicitly supplied by Nikhil in the conversation.

Do not invent teammate approvals or assume silence means acceptance. Do not access external/private systems unless explicitly configured and authorized.

Create a feedback register with:
- Reviewer/owner.
- Contract affected.
- Feedback or question.
- Source.
- Status: accepted / rejected / needs discussion / unresolved.
- Rationale.

## Phase 2 — Analyze issues

Classify each issue:
- **BLOCKER:** prevents the Week-01 skeleton or violates architecture.
- **MAJOR:** significant cross-owner ambiguity or likely integration failure.
- **MINOR:** clarity or consistency improvement.
- **OPTIONAL:** nonessential improvement that should not expand Week-01 scope.

For each issue, record:
- Current contract.
- Problem and evidence.
- Proposed change.
- Affected owners.
- Compatibility impact.
- Whether a decision is needed.

## Phase 3 — Revision plan and approval gate

Before modifying any contract file, present:
- Review summary.
- Issue matrix.
- Proposed changes grouped by severity.
- Contracts that should remain unchanged.
- Questions needing team/Nikhil decisions.
- Exact files to edit.
- Versioning recommendation (v0.1 → review candidate; no freeze).

Wait for explicit approval.

## Phase 4 — Implement approved revisions

After approval:
- Update only approved contract proposal files.
- Preserve review history where useful.
- Do not silently remove fields or change meaning.
- Do not alter teammate-owned implementations.
- Do not introduce new dependencies.
- Document compatibility changes and migration implications.
- Keep unresolved items explicitly marked.

## Phase 5 — Validate revised candidate

Check:
- Consistency across contracts.
- Producer/consumer compatibility.
- Dependency graph is acyclic.
- Naming and serialization conventions align.
- Required/optional/nullability semantics are explicit.
- Evidence-reference format aligns with architecture.
- Lifecycle/status definitions support the walking skeleton.
- Human-review and objection gates remain mandatory.
- No implementation internals leaked into shared contracts.

Only run safe, relevant validations after approval.

## Acceptance criteria

W1-05 is complete when:
- Review inputs and their sources are recorded.
- Every v0.1 contract has been reviewed.
- Issues are classified and tracked.
- Feedback is attributed accurately; no approval is fabricated.
- Approved revisions are applied and documented.
- Cross-owner questions are surfaced.
- The result is a coherent **freeze candidate**, not frozen v1.0.
- No implementation or teammate-owned modules were changed.
- Nikhil has a review-ready package for W1-06.

## Required report

# W1-05 Contract Review and Iteration Report

## 1. Review input summary
Sources reviewed and any missing inputs.

## 2. Feedback register
Table: reviewer/source | contract | feedback | status | rationale.

## 3. Issue matrix
Table: issue ID | severity | contract | evidence | proposed resolution | owner(s).

## 4. Revision summary
Changes approved and applied, with before/after explanation.

## 5. Contracts unchanged
List contracts reviewed but intentionally left unchanged, with rationale.

## 6. Cross-owner alignment
Owner/reviewer status and outstanding questions. Do not imply approvals that were not given.

## 7. Validation
Checks performed, results, and limitations.

## 8. Freeze-candidate readiness
State whether the contract set is ready for W1-06, not frozen.

## 9. Risks and unresolved decisions
List blockers, major questions, and deferred optional improvements.

## 10. Completion confirmation
Confirm no implementation work, no architecture change, no contract freeze, no dependencies added, no commits, and no subsequent task started.

## Stop conditions

Stop and ask Nikhil if:
- Feedback conflicts with an approved architecture decision.
- A proposed change affects teammate-owned internal implementation.
- The contract revision requires architecture changes.
- Team feedback is missing and cannot be inferred.
- A blocker cannot be resolved without a cross-owner decision.
- The revision risks expanding Week-01 scope.

## Final behavior

After the report, stop. W1-06 is a separate task and must not be started automatically.
