# W1-06 — Shared Contracts v1.0 Freeze

**Task ID:** W1-06  
**Owner:** Nikhil (contract coordinator / integration owner)  
**Week:** 01  
**Mode:** VERIFY CANDIDATE → RESOLVE BLOCKERS → APPROVAL GATE → FREEZE → VALIDATE

## Objective

Finalize the shared Week-01 contracts and publish a versioned **v1.0 frozen baseline** for the walking skeleton. This freeze enables teammates to implement against stable interfaces and reduces integration churn.

Freeze only the contracts required by the approved Week-01 scope. Do not expand into future-week requirements or implement module internals.

## Required context

Read:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. W1-04 v0.1 proposal and report
8. W1-05 review/iteration report and freeze candidate
9. W1-01 baseline report
10. W1-03 recovery verdict, if contracts depend on it
11. Approved architecture and relevant D1-D17 decisions
12. Actual teammate feedback/approval evidence, if available

If the review candidate or approval evidence is missing, do not freeze. Report missing prerequisites and stop.

## Scope

You may:
- Verify the reviewed contract candidate.
- Resolve final Week-01 blockers and necessary ambiguities.
- Produce the final shared contract definitions.
- Version and freeze the Week-01 contracts as v1.0.
- Define a lightweight contract-change process for post-freeze changes.
- Add contract validation/tests that are approved and directly in scope.
- Communicate the frozen contract set and impact to all owners.

You must not:
- Implement agent, API, UI, ingestion, kernel, policy, finance, or CAM internals.
- Change approved architecture decisions.
- Freeze contracts without review evidence and explicit approval.
- Add dependencies without approval.
- Alter teammate-owned internal implementation.
- Commit, push, or change Git configuration.
- Start W1-07 or later tasks automatically.

## Freeze principles

- Freeze the **smallest viable contract set** for the Week-01 walking skeleton.
- Preserve producer/consumer and owner mappings.
- Clearly distinguish required from optional fields.
- Specify types, units, enum values, nullability, serialization, and validation rules where applicable.
- Ensure failure, partial, inconclusive, and retryable outcomes are not conflated where the skeleton needs to distinguish them.
- Keep evidence references traceable and case-scoped.
- Preserve mandatory objection and human-review gates.
- Avoid sensitive data in logs/errors.
- Avoid implementation-specific internals in shared contracts.
- Avoid circular dependencies.
- Freeze only reviewed/approved decisions; unresolved optional items should be deferred, not silently included.
- Use versioning and compatibility notes so changes are visible.

## Phase 1 — Freeze readiness audit

Before any edits, inspect the freeze candidate and confirm:
- All contracts have an owner and producer/consumer.
- Architecture-mandated fields are present.
- Required/optional and validation semantics are explicit.
- Teammate review feedback is recorded accurately.
- Blocker and major issues are resolved or formally accepted.
- Remaining minor/optional items are explicitly deferred.
- Contract set supports the walking skeleton.
- Contract dependency graph is acyclic.
- No unresolved architecture conflict remains.
- Any D9 recovery decision that affects workflow interfaces is reflected.

Produce a readiness table with **READY / BLOCKED / NEEDS DECISION** per contract or issue.

## Phase 2 — Freeze plan and approval gate

Present:
- Proposed final contract inventory.
- Summary of final changes since v0.1.
- Remaining deferred issues.
- Review/approval status by owner.
- Exact files to edit/create.
- Versioning and change-control approach.
- Validation plan.

Wait for explicit Nikhil approval to freeze. If cross-owner approval is required by the project's process and is absent, stop.

## Phase 3 — Freeze approved contracts

After approval:
- Publish the approved contracts as v1.0 in the repository's established location.
- Preserve useful v0.1 and review history rather than overwriting history without trace.
- Add a concise contract index/README if needed and approved.
- Record version, freeze date, owners/reviewers, and scope.
- Clearly mark deferred items.
- Avoid changing unrelated files.
- Do not implement dependent modules.

## Phase 4 — Lightweight change control

Document a small post-freeze process:
1. Requester describes the change and reason.
2. Contract owner identifies affected producers/consumers.
3. Compatibility and walking-skeleton impact are assessed.
4. Reviewers/owners approve or reject the change.
5. Version increment and migration notes are selected according to impact.
6. Implementation/test changes are coordinated.
7. The contract change is merged only after validation and required approvals.

Do not invent a complex governance system. Use existing repository workflow where available.

## Phase 5 — Validation

Validate the frozen contract set:
- Type/schema syntax and serialization.
- Required/optional/nullability and units.
- Producer/consumer compatibility.
- Dependency boundaries and no cycles.
- Evidence reference format and case-scoped validation expectations.
- Lifecycle states and transition assumptions for the skeleton.
- Objection gate and human-review interface cannot be bypassed.
- Version metadata and freeze record are consistent.
- Approved tests/checks pass, where available.

Do not claim validation passed if the relevant checks were not run.

## Acceptance criteria

W1-06 is complete only when:
- The review candidate was audited.
- Required reviews and explicit freeze approval are evidenced.
- Blocking issues are resolved.
- Week-01 contract set is minimal and architecture-aligned.
- Contracts are published as v1.0 and clearly versioned.
- Deferred issues are documented.
- Change-control process is documented.
- Validation results are recorded.
- Teammates have a clear notification summary.
- No implementation internals or later-week scope were added.
- No subsequent task was started automatically.

## Required report

# W1-06 Contract Freeze Report

## 1. Freeze readiness
Overall READY/BLOCKED and evidence.

## 2. Approval/review status
Reviewer/owner | contract areas | approval evidence/status | outstanding comments.

## 3. Final contract inventory
Contract | version | purpose | producers | consumers | owner.

## 4. Final changes
Summary of changes since v0.1 and review candidate.

## 5. Deferred issues
What is explicitly not part of the Week-01 freeze and why.

## 6. Change-control policy
Post-freeze process and versioning approach.

## 7. Validation
Checks run, results, and checks not run.

## 8. Teammate communication
Concise message announcing the freeze, key interface changes, and where the canonical contract files live.

## 9. Risks
Remaining risks, limitations, and required follow-ups.

## 10. Completion confirmation
Confirm v1.0 freeze status, approval evidence, no module internals implemented, no unapproved dependency changes, no commits unless explicitly requested, and no later task started.

## Stop conditions

Stop and ask Nikhil if:
- Review candidate is incomplete or missing.
- Required teammate approvals are missing.
- A blocker or architecture conflict remains.
- A contract change crosses ownership without review.
- Freeze scope is unclear.
- Validation fails in a way that compromises the skeleton.
- The freeze would require a shared architecture change.

## Final behavior

Freeze only after explicit approval and required review evidence. After reporting, stop. Do not begin W1-07 automatically.
