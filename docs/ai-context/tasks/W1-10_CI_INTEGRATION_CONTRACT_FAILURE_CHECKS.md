# W1-10 — CI, Integration, Contract & Failure Checks

**Task ID:** W1-10  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** INSPECT → DESIGN → APPROVAL GATE → IMPLEMENT → VALIDATE → REPORT

## Objective

Establish a dependable Week-01 validation layer that automatically detects contract violations, integration breakage, unsafe workflow behavior, regressions, and important failure/recovery defects.

CI must validate the approved walking skeleton and foundational modules without becoming a replacement for human review or silently expanding project scope. The checks should be deterministic, bounded, useful on developer machines, and runnable in the approved local/Docker toolchain.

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
11. W1-05 review report
12. W1-06 contract freeze report and canonical contracts v1.0, if completed
13. W1-07 store report and interfaces, if completed
14. W1-08 synthetic generator/scenario report, if completed
15. W1-09 orchestrator graph/state/lifecycle report, if completed
16. Approved architecture, D1-D17 decisions, current CI/toolchain, and teammate test handoffs

If foundational modules or frozen contracts are missing, inspect and report the gap. Do not fabricate tests against nonexistent interfaces or alter shared contracts without approval.

## Ownership boundary

You own:
- CI workflow configuration and approved checks.
- Root validation commands/Makefile integration, within assigned scope.
- Contract/schema validation tests and compatibility checks.
- Walking-skeleton integration tests.
- Failure, recovery, lifecycle, and gate safety tests.
- Test orchestration, test isolation, and bounded CI execution.
- CI documentation and failure-triage notes.

You do **not** own:
- Shared contract changes without approval.
- Agent internals.
- Ingestion/OCR/parser internals.
- Finance/reconciliation formulas.
- Credit-risk scorecard internals.
- Policy, structuring, Challenger or CAM internals.
- LLM/model/provider internals.
- API/UI implementation.
- Synthetic generator/ground truth ownership (you may consume its approved fixtures).
- Git commit, merge, push, branch protection, secret, or CI credential changes unless explicitly requested.

## CI principles

- CI must be reproducible and bounded.
- Use pinned dependencies and repository lockfiles.
- Prefer local, offline or containerized validation where possible.
- Do not require paid services, cloud credentials, API keys, or network access for core CI.
- No real borrower data; use approved synthetic fixtures.
- Never print secrets, sensitive data, or raw document contents in CI logs.
- Keep checks layered: fast checks first, broader checks after.
- Fail clearly with actionable errors.
- Avoid duplicate checks that add cost without coverage.
- Do not weaken or disable an existing check merely to get green.
- Do not silently skip critical safety tests.
- Test retries/loops must be bounded.
- CI does not make lending decisions and does not substitute for human approval.

## Phase 1 — Inspect the validation landscape

Before edits:
- Inspect existing CI workflows, test structure, Makefile, lint/type checks, contract/schema checks, Docker setup, and toolchain locks.
- Identify currently runnable checks and their duration/failure modes.
- Inventory integration tests and fixtures.
- Verify existing branch/CI conventions; do not change branch protections.
- Review teammate validation requirements and known blockers.
- Confirm the walking skeleton's actual interfaces and frozen contract version.
- Review D9 recovery expectations and W1-09 safety invariants.

Produce a baseline report and gap analysis. Do not duplicate existing CI or remove useful checks.

## Phase 2 — CI and test plan

Design a layered validation plan:

### Layer A — Fast local checks
- Formatting/style check (only if configured).
- Lint/static checks (only if configured/approved).
- Type/schema/contract validation.
- Unit tests.
- Import/dependency boundary checks where practical.

### Layer B — Module checks
- Store and audit tests.
- Generator/scenario/label tests.
- Contract-valid stub adapter tests.
- Orchestrator state/transition tests.
- Gate tests for hard objections, CAM verification, and `human_review` stop.

### Layer C — Integration and recovery
- Walking skeleton normal flow.
- Producer/consumer contract compatibility.
- Failure classification and bounded retry.
- Checkpoint/resume after simulated or real process termination as appropriate to D9.
- Duplicate run/job idempotency.
- Transaction and audit consistency.
- Recovery must not create duplicate unsafe effects.

### Layer D — Packaging/toolchain
- `make doctor`.
- Approved `make check`.
- Approved `make test`.
- `make test-module M=...` if supported.
- Docker build/compose validation where configured.
- Reproducible lockfile/toolchain check.

### Layer E — Safety invariants
- Workflow cannot bypass hard objection gate.
- CAM verification is required before human review.
- Automated execution stops at `human_review`.
- No auto-approval, sanction execution, disbursal, or money movement.
- Synthetic fixtures only.
- No secrets or sensitive data in logs.
- Evidence references remain case-scoped.
- No binary floating-point money usage in approved financial data contracts/modules.

For each check, specify purpose, command, expected result, owner, layer, runtime estimate if known, and whether blocking or informational. Do not invent runtime estimates without measurement.

## Phase 3 — Design approval gate

Present:
- Existing CI baseline.
- Proposed check matrix.
- CI workflow changes.
- Root command changes.
- Test/fixture changes.
- Dependency or action-version changes (if any).
- Runtime/cost considerations.
- Safety coverage.
- Risks and rollback plan.
- Exact files to create/modify.

Wait for explicit approval before implementation. Any new dependency, external action, secret/credential requirement, contract change, or branch-protection change requires explicit separate approval. Do not change branch protection.

## Phase 4 — Implement approved validation

After approval:
- Implement the approved checks in the existing CI style.
- Reuse repository test commands and fixtures.
- Keep CI free of cloud services and secrets for core tests.
- Add clear failure messages and triage hints.
- Use least-privilege permissions in CI workflow.
- Pin workflow actions/versions according to approved repository policy.
- Ensure test isolation and deterministic fixture generation.
- Use bounded timeouts and no unbounded retry loops.
- Keep test logs safe.
- Preserve existing checks unless explicitly approved to change.
- Avoid changing module internals to make CI pass; report module defects to their owners.

## Phase 5 — Validate CI locally and in workflow config

Run relevant checks:
- `make doctor`
- `make check`
- `make test`
- Focused module tests
- Contract validation
- Integration test(s) for walking skeleton
- Recovery/failure checks
- Docker build or compose config validation, if configured
- CI YAML/workflow validation, using available approved tools

Record exact commands, results, duration if measured, and limitations. If CI cannot be triggered or network is unavailable, distinguish local validation from actual hosted CI execution.

## Phase 6 — Failure triage and handoff

Create a concise triage guide:
- Failure category.
- How to reproduce.
- Owner.
- Expected evidence.
- Safe next step.

Classify failures as:
- Contract/schema.
- Toolchain/environment.
- Unit/module.
- Integration.
- Persistence/recovery.
- Safety invariant.
- Flaky/nondeterministic.
- External/CI configuration.

Do not fix teammate-owned internals. Provide actionable owner handoffs.

## Acceptance criteria

W1-10 is complete only when:
- Existing CI and checks were inspected first.
- Validation plan and approval were recorded.
- CI checks are layered, deterministic, and bounded.
- Core validation does not require paid/cloud credentials.
- Contracts and schemas are validated.
- Walking-skeleton integration is tested.
- Failure/recovery and gate safety are tested.
- `human_review` stopping invariant is tested.
- Synthetic-only fixture policy is enforced.
- CI logs are safe.
- Existing checks are not weakened or silently removed.
- Commands/results are accurately reported.
- CI configuration is validated.
- Owner handoff for cross-module failures is documented.
- No unapproved dependencies/contracts or branch-protection changes were introduced.
- No unauthorized Git actions occurred.
- No later task started automatically.

## Required report

# W1-10 CI, Integration, Contract & Failure Checks Report

## 1. CI baseline
Existing workflows, checks, commands, and gaps.

## 2. Contract/toolchain versions
Versions and lockfiles used.

## 3. Check matrix
Check | command | layer | blocking/informational | owner | result.

## 4. CI changes
Workflow and command modifications, with rationale.

## 5. Safety coverage
Hard objections, CAM verification, human-review stopping point, synthetic data, evidence scoping, safe logs.

## 6. Integration and recovery coverage
Walking skeleton, retries, idempotency, checkpoint/resume, failure paths.

## 7. Files changed
Created/modified files and purpose.

## 8. Validation results
Exact commands, pass/fail, measured durations, and checks not run.

## 9. Triage and ownership
Failure categories, reproduction notes, responsible module owners and next safe action.

## 10. Risks and deferred work
Known limitations and follow-ups.

## 11. Completion statement
Confirm boundaries, no unapproved dependencies/contracts, no branch protection or secret changes, no unauthorized Git actions, and no later task started.

## Stop conditions

Stop and ask Nikhil if:
- CI requires unapproved external services, credentials, or dependencies.
- Existing checks conflict with proposed changes.
- Contract/schema mismatch requires a shared contract decision.
- Safety tests fail and cannot be resolved within your ownership.
- Recovery tests reveal duplicate side effects or state corruption.
- CI changes require branch protection or repository permissions.
- Teammate-owned modules need changes to pass.
- The approved scope is unclear.

## Final behavior

Implement only after explicit approval. Validate, report, and stop. Do not begin W1-11 automatically.
