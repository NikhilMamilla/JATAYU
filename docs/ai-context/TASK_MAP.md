# TASK_MAP.md — Nikhil Week 01

**Purpose:** Navigation map for Nikhil's Week-01 work. This file indexes the work; task-specific instructions live in separate files.

**Authority:** The canonical authority hierarchy is defined once, in `CLAUDE.md` under "Canonical Authority Hierarchy". This map is L7 of that hierarchy; it does not restate the order. The approved architecture remains technical authority. If this map conflicts with a higher level, stop and report the conflict.

**Important:** This is an index, not permission to execute tasks automatically. Work on only the task explicitly selected by Nikhil. Do not advance to the next task without a new instruction.

---

## Week-01 outcome

By the end of Week 01, the project should have a reliable, contract-valid walking skeleton: the end-to-end workflow can run using stub/replaceable agent implementations, reaches the objection gate and CAM stub, then pauses at human review and supports a decision path. CI should be green, toolchain checks should be consistent, and known failure modes should be documented.

## Task index

Every task file lives in `docs/ai-context/tasks/` as `<TASK-ID>_<TITLE>.md`. Load only the task explicitly selected by Nikhil.

| Task | Task file |
|---|---|
| W1-00 | `docs/ai-context/tasks/W1-00_ORCHESTRATOR_CONTEXT_PROMPT_SYSTEM_CONSISTENCY_FIX.md` |
| W1-01 | `docs/ai-context/tasks/W1-01_REPOSITORY_BASELINE.md` |
| W1-02 | `docs/ai-context/tasks/W1-02_TOOLCHAIN_BASELINE.md` |
| W1-03 | `docs/ai-context/tasks/W1-03_LANGGRAPH_RECOVERY_SPIKE.md` |
| W1-04 | `docs/ai-context/tasks/W1-04_SHARED_CONTRACTS_V0.1.md` |
| W1-05 | `docs/ai-context/tasks/W1-05_CONTRACT_REVIEW_ITERATION.md` |
| W1-06 | `docs/ai-context/tasks/W1-06_CONTRACTS_V1_FREEZE.md` |
| W1-07 | `docs/ai-context/tasks/W1-07_STORE_LEDGER_AUDIT_FOUNDATIONS.md` |
| W1-08 | `docs/ai-context/tasks/W1-08_SYNTHETIC_DATA_SCENARIOS_LABELS.md` |
| W1-09 | `docs/ai-context/tasks/W1-09_ORCHESTRATOR_GRAPH_STATE_LIFECYCLE_SKELETON.md` |
| W1-10 | `docs/ai-context/tasks/W1-10_CI_INTEGRATION_CONTRACT_FAILURE_CHECKS.md` |
| W1-11 | `docs/ai-context/tasks/W1-11_WEEK01_CHECKPOINTS_PROGRESS_FINAL_REPORT.md` |

W1-00 is pre-Week-01 prompt-system maintenance, not a Week-01 deliverable.

### W1-01 — Repository and baseline inspection
- **Goal:** Verify the repository, current branch/status, existing files, and project constraints before making changes.
- **Deliverable:** A concise baseline report; no unnecessary modifications.
- **Depends on:** None.
- **Gate:** Confirm the repo is in the expected state and identify any mismatch before proceeding.

### W1-02 — Toolchain and local-development baseline
- **Goal:** Establish and verify the approved development environment and commands.
- **Focus:** Docker-based project environment, pinned dependencies/lockfiles, `make doctor`, and approved setup conventions.
- **Deliverable:** Reproducible baseline and documented setup/check commands.
- **Depends on:** W1-01.
- **Gate:** `make doctor` behavior is understood and any blocker is reported.

### W1-03 — LangGraph persistence/recovery spike (D9)
- **Goal:** Test the architecture's required graph persistence, interruption, and resume-after-kill behavior early.
- **Deliverable:** Evidence-based spike result and a clear decision: proceed with LangGraph persistence or invoke the approved deterministic state-machine fallback.
- **Depends on:** W1-01; may run alongside early contract work.
- **Deadline:** Wednesday, 2 Dec 2026.
- **Gate:** Do not leave the recovery approach ambiguous after the spike deadline.

### W1-04 — Contracts v0.1: initial type/interface proposal
- **Goal:** Draft the minimal shared contracts needed for the walking skeleton and replaceable agents.
- **Deliverable:** Initial contracts proposal for review; types/interfaces only at this stage.
- **Depends on:** Architecture review and W1-01.
- **Gate:** Shared-team review before broad implementation against the contracts.

### W1-05 — Contract iteration and cross-owner alignment
- **Goal:** Resolve interface gaps and ensure contracts align with module ownership and architecture boundaries.
- **Deliverable:** Reviewed contracts revision with unresolved questions explicitly listed.
- **Depends on:** W1-04.
- **Gate:** No silent contract changes; communicate changes to affected owners.

### W1-06 — Contracts v1.0 freeze
- **Goal:** Freeze the Week-01 shared contracts so teammates can implement against stable interfaces.
- **Deliverable:** Versioned, reviewed contract set and change-control note.
- **Depends on:** W1-05.
- **Target window:** 5–6 Dec 2026.
- **Gate:** Changes after freeze require explicit coordination and impact review.

### W1-07 — Nikhil-owned store, ledger, and audit foundations
- **Goal:** Build the minimal durable foundations needed for orchestrator lifecycle, run/case tracking, auditability, and decision records, within the approved architecture and frozen contracts.
- **Deliverable:** Implemented foundations plus focused tests and clear migration/schema notes, as applicable.
- **Depends on:** Contract decisions; exact implementation order is defined in the task file.
- **Gate:** Integrity, persistence, and ownership boundaries validated before integration.

### W1-08 — Synthetic data, scenarios, and labels
- **Goal:** Create controlled synthetic fixtures/scenarios and labels that support repeatable tests without real customer data.
- **Deliverable:** Synthetic fixture generator, scenario definitions, and labels needed for Week-01 integration/test coverage.
- **Depends on:** Architecture/contract decisions; coordinate any interface dependency.
- **Gate:** Fixtures are deterministic/reproducible and do not contain real PII.

### W1-09 — Orchestrator graph and lifecycle skeleton
- **Goal:** Implement Nikhil-owned orchestrator flow and lifecycle using replaceable stub agents.
- **Skeleton path:** Intake/upload stub → workflow/agent ports → objection gate → CAM stub → human-review pause → decision path, with required state and audit boundaries.
- **Deliverable:** Runnable skeleton and tests for the agreed happy path and key interruption/failure behaviors.
- **Depends on:** W1-03 decision, W1-06 contracts, and store foundations as required.
- **Gate:** End-to-end run reaches human review; no automatic approval/disbursal.

### W1-10 — CI, integration, contract, and failure checks
- **Goal:** Add/verify checks that protect the Week-01 skeleton and its interfaces.
- **Deliverable:** Green CI/check suite with relevant contract, integration, and failure-path tests.
- **Depends on:** Incremental work from W1-02, W1-06, W1-07, and W1-09.
- **Gate:** Checks are reproducible and failures are actionable.

### W1-11 — Checkpoints and Week-01 completion report
- **Goal:** Prepare checkpoint updates and assess Week-01 exit criteria.
- **Checkpoint 1:** 3 Dec 2026.
- **Checkpoint 2:** 5 Dec 2026.
- **Deliverable:** Short progress/risks/blockers report; final Week-01 evidence-based completion report.
- **Depends on:** Progress across tasks.
- **Gate:** Report only verified outcomes; explicitly list incomplete work and risks.

---

## Suggested execution order

This is a dependency-aware guide, not a rigid serial schedule:

1. W1-01 Repository and baseline inspection.
2. W1-02 Toolchain baseline and W1-03 recovery spike early.
3. W1-04 Contracts v0.1 → W1-05 review/iteration → W1-06 freeze.
4. Begin W1-07 store/audit foundations and W1-08 synthetic fixtures as their dependencies become clear.
5. W1-09 orchestrator skeleton after the recovery decision and contracts are stable enough.
6. W1-10 checks continuously; do not postpone validation to the end.
7. W1-11 checkpoint reporting and exit assessment.

Parallelize only when interfaces and ownership are clear. Keep cross-owner work coordinated; do not implement teammates' modules.

## Week-01 exit checklist

The canonical Week-01 exit checklist is `docs/ai-context/NIKHIL_WEEK01_MASTER.md` section 18. Judge completion against it; this map does not restate it.

Additional navigation-level expectations that are not phrased in that checklist:
- [ ] Stub agents can be replaced through the agreed ports/contracts without editing the orchestrator.
- [ ] The walking skeleton reaches the objection gate, the CAM stub, and the human-review pause on the canonical fixtures.
- [ ] Each task's own acceptance criteria (in its task file) are met, not only the global checklist.

## Task-file convention

Task files live in `docs/ai-context/tasks/`, not directly in `docs/ai-context/`. Each task-specific file should contain:
- Task ID, title, and goal
- Allowed scope and prohibited scope
- Context files Claude must read
- Repository investigation checklist
- Acceptance criteria
- Step-by-step execution plan (Claude proposes first)
- Tests/validation commands
- Stop conditions and escalation questions
- Completion report format
- A pointer to `docs/ai-context/NIKHIL_WEEK01_MASTER.md` for the deliverable-level engineering detail the task depends on

Claude Code must read only the task-specific context needed for the selected task, plus the required project/role/execution rules. It must not execute tasks merely because they appear in this map.
