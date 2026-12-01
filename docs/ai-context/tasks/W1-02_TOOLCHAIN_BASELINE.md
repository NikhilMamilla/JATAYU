# W1-02 — Toolchain and Local Development Baseline

**Task ID:** W1-02  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** INSPECT → PLAN → APPROVAL GATE → IMPLEMENT ONLY IF APPROVED

## Objective

Verify and establish a reproducible local development baseline for the JATAYU repository, following the approved architecture and existing repository conventions. Do not assume the repository needs setup changes: first inspect what is already present and identify the smallest necessary work.

The baseline should support the approved development workflow and make setup/check behavior predictable. The project environment is Docker-first; dependency versions must be pinned/locked; direct ad-hoc installs are prohibited.

## Required context

Read:
1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`
7. The completed W1-01 baseline report, if available

If the W1-01 report is missing, do not repeat its investigation blindly. Perform only the minimum repository inspection necessary to understand this task and report the missing prerequisite.

## Ownership and scope

Nikhil owns the project-level toolchain, CI/Docker baseline, Makefile/developer commands, and integration-level checks.

You may propose or implement only changes directly needed for this task and within Nikhil's ownership.

Do not modify teammate-owned modules, agent implementations, ingestion internals, API/UI internals, or finance/policy kernels.

## Expected baseline (architecture constraints)

Use repository evidence and approved architecture context to verify the following, not to blindly recreate it:

- Project development/runtime should be Docker-first.
- Python baseline is Python 3.12 with `uv` and a committed lockfile using exact resolved versions/hashes.
- Tesseract is available inside the approved image when required by the project.
- Node LTS and its lockfile are used if the UI exists in the repository.
- Ollama/model runtime is treated as an approved local runtime dependency, not installed ad hoc by this task.
- `make doctor` should diagnose local prerequisites and versions without mutating the environment.
- `make check` should provide the project-level quality checks.
- `make test` should run the agreed test suite.
- `make test-module M=<module>` should support focused module testing, if established by the repository.
- `make dev` and `make gpu` should be available only if their implementation and purpose are clear from the repository/architecture.
- Docker Compose should provide the intended reproducible development/runtime services, if specified.
- No direct `pip install`, `npm install`, global package installation, or dependency updates outside the approved locked workflow.

Do not invent command semantics. If any command is not defined yet, report it as a gap and propose a minimal implementation.

## Workflow

### Phase 1 — Context and repository inspection

Inspect the required context files and the W1-01 report. Inspect current toolchain configuration, Makefile, Dockerfiles, Compose files, lockfiles, CI, and setup documentation.

Record:
- Current baseline and gaps.
- Existing commands and their actual behavior.
- Tool versions/pins.
- Any conflicting or duplicate setup instructions.
- Which changes are necessary and which are optional.

Do not alter anything during this phase.

### Phase 2 — Plan

Create a small, ordered plan for establishing the baseline.

For each proposed change, include:
- File(s) to create/edit.
- Why the change is necessary.
- Exact behavior.
- Dependencies.
- Validation method.
- Risks or side effects.

Prioritize the minimum viable baseline. Avoid adding abstractions, tooling, dependencies, or extra automation unless required.

### Phase 3 — Approval gate

STOP and present the plan to Nikhil for approval before any modifications.

Do not treat a task prompt as blanket approval to modify files. Wait for explicit approval in the conversation.

### Phase 4 — Implement approved changes

After approval:
- Implement only approved changes.
- Preserve existing working setup.
- Use the approved dependency-management approach.
- Do not install or update dependencies on the host.
- Do not add secrets or real personal/customer data.
- Keep all changes within Nikhil-owned scope.
- Make changes in small, reviewable steps.

If implementation requires a new dependency or a change to shared contracts, stop and ask for approval.

### Phase 5 — Validate

Run only checks appropriate to the environment and approved plan.

Validation should, where applicable, confirm:
- Toolchain versions and expected prerequisites.
- Docker build or configuration validation.
- `make doctor` is read-only and reports actionable diagnostics.
- `make check` behavior is documented and reproducible.
- `make test` behavior is documented and reproducible.
- Developer commands do not silently install/update packages.
- Lockfiles are consistent and not unintentionally changed.
- No unrelated files changed.

If Docker is unavailable or validation needs network access, report the limitation and do not substitute unsafe host installs.

## Acceptance criteria

This task is complete only when:
- Existing environment was inspected before changes.
- The approved minimal plan was followed.
- Toolchain/dependency pins and locks are consistent with the architecture.
- Docker-first development setup is documented and validated to the extent possible.
- `make doctor` (if implemented) is read-only and actionable.
- Project check/test commands are defined accurately or gaps are documented.
- No unapproved dependency or global install was performed.
- All changes are within Nikhil's ownership.
- Validation results and limitations are clearly reported.

## Stop conditions

Stop and ask Nikhil if:
- W1-01 indicates a repository conflict or unexpected uncommitted work.
- The context files disagree about versions, commands, or toolchain decisions.
- A dependency is required but not approved.
- A proposed change crosses into teammate ownership.
- Docker/network/permissions are needed but unavailable.
- A lockfile update or shared-contract change is necessary.
- The safest implementation is unclear.

## Required completion report

Use this format:

# W1-02 Toolchain Baseline Report

## 1. Baseline before changes
Brief summary of existing toolchain and setup.

## 2. Approved plan
List approved steps and any deviations.

## 3. Changes made
Files changed, with concise explanation for each.

## 4. Toolchain and dependency status
Table: tool/dependency | required | observed | status | notes.

## 5. Developer commands
List each command and its verified purpose. Mark commands as implemented, missing, or not validated.

## 6. Validation
Checks run, outputs/results summarized, and checks skipped with reasons.

## 7. Risks/blockers
Remaining issues and decisions required.

## 8. Acceptance criteria
Checklist showing pass/fail/not verified.

## 9. Git change summary
Changed files and diff summary. Do not commit.

## 10. Completion confirmation
Confirm no host/global dependency installations, no unapproved lockfile updates, no teammate-owned files touched, and no next task started.

## Final behavior

After the report, stop. Do not start W1-03 or any other task automatically.
