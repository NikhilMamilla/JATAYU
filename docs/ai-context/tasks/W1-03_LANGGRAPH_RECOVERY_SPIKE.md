# W1-03 — LangGraph Persistence and Recovery Spike (D9)

**Task ID:** W1-03  
**Owner:** Nikhil  
**Week:** 01  
**Priority:** Critical early technical validation  
**Mode:** INVESTIGATE → DESIGN TEST → APPROVAL GATE → PROTOTYPE → MEASURE → DECIDE

## Objective

Validate the approved architecture's workflow persistence, interruption, crash recovery, and resume behavior early. The spike must provide evidence that the proposed LangGraph approach can support the required durable workflow lifecycle. If it cannot meet the project's recovery requirements by the agreed deadline, evaluate and recommend the architecture-approved deterministic state-machine fallback.

This spike is time-boxed. Do not turn it into production implementation or a broad framework comparison.

**Target decision deadline:** Wednesday, 2 December 2026.  
**Decision required:** Proceed with the chosen LangGraph persistence/resume approach, or activate the deterministic state-machine fallback according to the approved architecture decision.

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
9. Approved architecture document and its D9 decision record, if available in the repository

If the D9 decision details cannot be located, do not invent requirements. Report which decision text is unavailable and use the project context summary only to identify the question requiring validation.

## Scope

Investigate and test only the workflow persistence/recovery capability needed for the Week-01 orchestration skeleton.

Test these properties:
- Workflow state can be persisted at a defined checkpoint.
- A workflow can be interrupted/stopped at a known point.
- Process termination (simulate a crash) does not silently lose committed workflow state.
- The process can restart and resume from persisted state/checkpoint rather than replaying unsafe side effects.
- Resume behavior is understandable and deterministic enough for the project.
- Failure behavior is observable and documented.
- The approach is compatible with the project's selected SQLite-based local persistence strategy and intended worker lifecycle, if confirmed by repository/architecture evidence.

Do not:
- Implement the full orchestrator.
- Implement production agent nodes.
- Change shared contracts.
- Build API/UI.
- Add unrelated infrastructure.
- Benchmark many frameworks.
- Install packages or update dependencies before approval.
- Add production credentials, cloud services, or real customer data.
- Commit, push, or alter Git configuration.
- Begin W1-04 or another task automatically.

## Phase 1 — Verify decision and constraints

Locate the exact architecture/D9 text and record:
- Required persistence/checkpoint behavior.
- Required interrupt/human-review behavior.
- Required resume-after-kill behavior.
- Storage technology and constraints.
- Expected worker restart behavior.
- Deadline and fallback trigger.
- Any known limitations or prior test evidence.

If the architecture is ambiguous, formulate a small list of questions instead of assuming.

## Phase 2 — Define a minimal test

Propose a small test graph/state machine with a few deterministic steps, such as:
1. Start and record a run ID.
2. Execute a first step that increments a durable counter or records a safe test event.
3. Persist a checkpoint.
4. Pause at a controlled interruption point.
5. Simulate process termination (not merely a graceful in-process exception).
6. Start a new process/runtime instance using the same persistence store.
7. Resume the same run.
8. Verify that completed work is not duplicated and remaining work executes once.
9. Verify final state, checkpoint history, and recovery logs.

Keep test side effects isolated and idempotent. Use temporary test data and a disposable persistence database. Do not use production databases or project data.

## Phase 3 — Plan and approval gate

Before creating/modifying files or installing any dependency, present:
- The exact test design.
- Files to create/change.
- Required package(s) and whether already installed/locked.
- Exact commands to run.
- Expected observations and pass/fail conditions.
- Time estimate and fallback implications.

**Stop and wait for explicit Nikhil approval.**

## Phase 4 — Execute approved spike

After approval:
- Use the existing toolchain and repository conventions.
- Use only the minimal dependency set.
- Do not install packages directly on the host.
- Do not change dependency lockfiles unless explicitly approved.
- Keep spike code isolated and clearly removable or reusable.
- Capture the exact environment, configuration, and commands.
- Test interruption and recovery using an actual process restart/termination.
- Repeat the test enough times to detect flaky behavior, but keep the spike time-boxed.
- Record logs/results without exposing secrets or personal data.

If the test needs an unapproved dependency, infrastructure, contract change, or broader modification, stop and request approval.

## Phase 5 — Evaluate and decide

Evaluate the result against these criteria:

| Criterion | Required evidence |
|---|---|
| Durable checkpoint | State is present after process termination |
| Resume | Restart can resume the same workflow/run |
| No unsafe replay | Completed safe test side effect is not duplicated |
| Continuation | Pending steps execute and complete |
| State integrity | Final state matches expected deterministic result |
| Failure visibility | Recovery errors are observable and diagnosable |
| Architecture fit | Compatible with approved storage/worker boundaries |
| Simplicity | Spike is small and implementation can be understood by team |

Classify each criterion as **PASS**, **FAIL**, or **NOT TESTED**. Do not claim pass without evidence.

## Decision rule

- If the critical recovery requirements pass and the approach fits the approved architecture, recommend **PROCEED** with the tested approach.
- If critical recovery behavior fails, is unreliable, or cannot be demonstrated by the deadline, recommend **FALLBACK** to the architecture-approved deterministic state machine.
- If evidence is incomplete, recommend **UNRESOLVED** and state exactly what is missing. Do not make a false pass.
- Do not expand the deadline by silently continuing the spike.

The final recommendation must be concise and unambiguous. Nikhil makes the decision if the architecture/decision process requires his approval.

## Required report

# W1-03 Persistence and Recovery Spike Report

## 1. Architecture/D9 requirement
Quote or accurately paraphrase the exact requirement located. Identify its source. If unavailable, state that.

## 2. Test environment
Runtime versions, package versions, OS/container context, and persistence backend.

## 3. Test design
Graph/state steps, checkpoint location, interruption method, restart method, and side-effect safeguards.

## 4. Commands and changes
Files created/modified, commands executed, and dependency changes (if any).

## 5. Results
Use a PASS/FAIL/NOT TESTED table for each criterion. Include evidence and reproducibility notes.

## 6. Failure observations
Errors, limitations, flaky behavior, or untested scenarios.

## 7. Architecture fit
Compatibility with SQLite/local persistence, worker model, human-review pause, and run lifecycle.

## 8. Decision
Choose exactly one:
- **PROCEED**
- **FALLBACK**
- **UNRESOLVED**

Explain why in 3–7 bullets.

## 9. Recommended next action
Recommend the smallest next step only. Do not execute it automatically.

## 10. Cleanup and confirmation
Confirm spike artifacts are isolated; identify anything left behind; confirm no unapproved packages/lockfile changes, no production data used, no commits made, and no subsequent task started.

## Stop conditions

Stop and ask Nikhil if:
- D9's exact wording or fallback criteria are unclear.
- The test requires an unapproved dependency.
- The test needs a shared-contract change.
- The environment cannot safely simulate process termination.
- Recovery behavior is ambiguous or unsafe.
- Test results contradict the approved architecture.
- The spike is approaching the deadline without a decisive result.

## Final behavior

This is a time-boxed technical spike. After delivering the report and recommendation, stop. Do not start W1-04 or any subsequent task automatically.
