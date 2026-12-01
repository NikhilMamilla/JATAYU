# W1-01 — Repository and Baseline Inspection

**Task ID:** W1-01  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** READ-ONLY INVESTIGATION — no implementation changes

## Objective

Establish an accurate baseline of the JATAYU repository before beginning Week-01 implementation. Identify the current repository state, existing structure, toolchain, and any discrepancies against the approved project architecture and Nikhil's ownership boundaries.

The purpose is to report what is actually present—not to assume the repository is empty, scaffold it prematurely, or start W1-02/W1-03.

## Required context to read

Read these project context files first, if present:

1. `docs/ai-context/PROJECT_BRAIN.md`
2. `docs/ai-context/NIKHIL_ROLE.md`
3. `docs/ai-context/WEEK01_PLAN.md`
4. `docs/ai-context/EXECUTION_RULES.md`
5. `docs/ai-context/TASK_MAP.md`
6. `docs/ai-context/NIKHIL_WEEK01_MASTER.md`

If a file is missing, report it. Do not invent its contents or replace it.

## Scope

You may inspect:
- Git repository root, branch, status, recent commits, remotes, and tracked/untracked files.
- Existing folder structure and project files.
- README, project configuration, lockfiles, Docker files, Makefile, CI workflows, tests, and documentation.
- Python, Node, Docker, Git, and relevant tool versions that are already installed.
- Existing conventions, unfinished work, obvious conflicts, and baseline checks that can be safely run.

You must **not**:
- Modify, create, delete, rename, or format repository files.
- Install, upgrade, or remove dependencies.
- Create a branch, commit, push, pull, merge, or alter Git configuration.
- Start W1-02, W1-03, or any other task.
- Implement any module or scaffold that you think is missing.
- Access secrets, print environment-variable values, or inspect credentials. You may note the existence of relevant configuration files without exposing sensitive contents.
- Run destructive, mutating, network-dependent, expensive, or potentially unsafe commands.
- Use real customer or personal data.

## Investigation procedure

### Phase 1 — Confirm context and repository identity

1. Confirm current working directory and repository root.
2. Confirm repository identity and branch.
3. Capture Git status (including whether working tree is clean).
4. Review recent commit history and configured remotes without exposing credentials embedded in remote URLs.
5. Confirm that the repository being inspected is the intended JATAYU repository.

### Phase 2 — Inventory

Inspect and report:
- Top-level folders and files.
- Existing source-code layout.
- Documentation and architecture files.
- Tests and test organization.
- CI workflows.
- Dependency/configuration files and lockfiles.
- Docker/Compose files.
- Makefile and developer commands.
- Existing agent, orchestrator, kernel, ingestion, API, UI, and shared-contract areas—only describe what exists.

Keep the inventory concise. Do not dump entire files into the report.

### Phase 3 — Toolchain baseline

Record installed versions, when safely available, for:
- Git
- Python
- uv
- Docker and Docker Compose
- Node.js and npm (if relevant to the repository)

Do not install or update anything. If a command is unavailable, report `not installed` or `not available`.

### Phase 4 — Safe baseline checks

Identify checks that are already documented and safe to run. Only run read-only or clearly non-mutating checks that do not install dependencies, generate files, alter caches in a meaningful way, or require external services.

If a check's effects are uncertain, do not run it. Instead, list it as a recommended check with the reason it was skipped.

### Phase 5 — Architecture and ownership comparison

Compare repository observations against the approved architecture and Nikhil's role. Classify findings as:

- **Aligned** — evidence suggests the repository matches expectations.
- **Gap** — an expected item appears absent or incomplete.
- **Conflict** — something appears to contradict the approved architecture or ownership.
- **Unknown** — evidence is insufficient.

Do not treat absence in the inventory as proof of a design decision. Do not change anything to resolve findings.

## Required output

Produce a report using this exact structure:

# W1-01 Repository Baseline Report

## 1. Executive summary
- Repository identity and current state.
- Overall readiness for Week-01.
- The most important 3–5 findings.

## 2. Git baseline
- Root path
- Branch
- Working tree state
- Recent commit summary
- Remotes (redact credentials; do not reveal tokens)

## 3. Repository inventory
Summarize the top-level structure and the key relevant files/folders.

## 4. Toolchain baseline
Use a small table with tool, detected version/status, and notes.

## 5. Existing checks
- Checks run and results.
- Checks not run and why.
- Any safe next validation recommendations.

## 6. Architecture alignment
Use a table: area | expected | observed | status (Aligned/Gap/Conflict/Unknown) | evidence.

## 7. Ownership-boundary observations
Identify any work or files that may fall outside Nikhil's ownership. Do not touch them.

## 8. Risks, blockers, and questions
Separate confirmed blockers from questions or risks.

## 9. Recommended next task
Recommend only whether W1-01 is complete and whether W1-02 is ready to begin. Do not start W1-02.

## 10. Completion confirmation
Explicitly confirm:
- No repository files were modified.
- No dependencies were installed/updated.
- No Git history, remotes, or configuration were changed.
- No subsequent task was started.

## Stop conditions

Stop and ask Nikhil if:
- The repository path is unclear or points to the wrong project.
- The project context files contradict each other.
- Git status shows unexpected or potentially important uncommitted work.
- Any inspection would require permissions, external access, secret exposure, or potentially mutating actions.
- You cannot safely determine whether a command is read-only.

## Final behavior

This task is investigation only. After presenting the report, stop. Do not automatically execute the recommended next task.

