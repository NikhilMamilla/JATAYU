# W1-00 — Orchestrator Context & Prompt-System Consistency Fix

## Task ID
W1-00

## Objective
Audit and clean the JATAYU / Saakshya project’s Claude instruction/context system before implementation begins. Resolve duplicate or ambiguous sources, missing references, path inconsistencies, and instruction conflicts while preserving all meaningful project information.

This task is **prompt-system and documentation maintenance only**. It must not implement project code or start W1-01.

## Required Context
Read:
- `CLAUDE.md`
- `docs/ai-context/PROJECT_BRAIN.md`
- `docs/ai-context/NIKHIL_ROLE.md`
- `docs/ai-context/WEEK01_PLAN.md`
- `docs/ai-context/EXECUTION_RULES.md`
- `docs/ai-context/TASK_MAP.md`
- `docs/ai-context/nikhil_week1_prompt.md` (or the actual Master Prompt filename)
- All task files under `docs/ai-context/tasks/`, W1-01 through W1-11
- `docs/architecture/saakshya_architecture.md`
- `CODEOWNERS`
- Relevant ADRs and other referenced files

If a source is missing, record it. Do not fabricate it.

## Authority and Preservation

- Treat the existing Master Prompt / `nikhil_week1_prompt.md` as an important source to preserve and migrate from.
- Do not delete, truncate, or overwrite it before a migration and preservation check.
- Do not silently discard unique requirements, architecture decisions, constraints, ownership, milestones, or safety rules.
- The goal is to remove duplicate content and contradictions—not to reduce detail by indiscriminately deleting information.
- If two sources disagree and the evidence does not clearly establish which is authoritative, propose a resolution and ask Nikhil rather than deciding silently.

## Phase 1 — Read-Only Audit

1. Inspect all required context and task files.
2. Build an inventory of instruction documents, their purpose, references, and overlap.
3. Identify:
   - Exact duplication
   - Partial duplication
   - Contradictions
   - Missing files
   - Broken or inaccurate paths
   - Stale filenames
   - Requirements that exist only in the Master Prompt
   - Requirements duplicated across task prompts
4. Compare the Week-01 Plan and Master Prompt section-by-section.
5. Produce a migration map:
   - Keep in source
   - Move to another file
   - Condense to a reference
   - Preserve as unique content
   - Needs Nikhil's decision

Do not modify anything in Phase 1.

## Phase 2 — Proposed Canonical Structure

Recommend and, after approval, align the documents to this structure:

- `CLAUDE.md` — short entry point, context-loading instructions, workflow, approval boundaries
- `PROJECT_BRAIN.md` — project truth, architecture, constraints, approved decisions
- `NIKHIL_ROLE.md` — role, authority, ownership, boundaries
- `WEEK01_PLAN.md` — Week-01 timeline, milestones, deliverables, dependencies
- `WEEK01_ORCHESTRATION.md` — only Week-01 orchestration-specific information not already defined elsewhere:
  - team coordination and work allocation
  - dependency sequencing
  - parallel-work policy
  - integration strategy
  - checkpoint process
  - risk and blocker escalation
  - weekly completion/readiness decision process
- `EXECUTION_RULES.md` — reusable execution rules, Git safety, validation, approval gates, reporting
- `TASK_MAP.md` — task IDs, sequence, dependencies, entry/exit criteria, links/paths
- `tasks/W1-01...W1-11` — one task's bounded scope and acceptance criteria

The proposed `WEEK01_ORCHESTRATION.md` is not mandatory if audit shows its unique content belongs elsewhere. Avoid creating another file that merely repeats the plan.

## Phase 3 — Authority Hierarchy

Propose one unambiguous hierarchy and apply it consistently only after approval.

Suggested hierarchy:
1. `CLAUDE.md` — entry point and universal operating boundaries
2. `PROJECT_BRAIN.md` — project constraints and approved project truth
3. `NIKHIL_ROLE.md` — ownership and authority
4. `WEEK01_PLAN.md` — schedule and deliverables
5. `WEEK01_ORCHESTRATION.md` — coordination rules, if retained
6. `EXECUTION_RULES.md` — execution process
7. `TASK_MAP.md` — navigation and task dependency map
8. Selected task file — current task scope

Architecture documents, contracts, and approved ADRs are technical constraints that must be consulted as relevant. Flag any conflict rather than silently overriding approved decisions.

## Phase 4 — Reference and Path Repair

Audit and propose fixes for:
- Master Prompt filename mismatch (`NIKHIL_WEEK01_MASTER.md` vs `nikhil_week1_prompt.md`)
- Task files under `docs/ai-context/tasks/` vs references expecting `docs/ai-context/`
- All references to task files and reports
- Missing architecture status / decisions / failure-mode docs
- Checkpoint output directory (e.g., `docs/weekly/week1/`)
- Any other broken reference discovered

Use actual repository paths. Do not create placeholder documents solely to make references appear valid unless approved.

## Phase 5 — Instruction Conflict Resolution

Review and report conflicts, including (but not limited to):
- `CLAUDE.md` versus `EXECUTION_RULES.md` context-loading order
- Master Prompt versus Week-01 plan scope and schedule
- task prompt rules versus global execution rules
- role ownership versus `CODEOWNERS`
- architecture versus existing scaffold/config
- any task authorization or approval-gate conflict

For each conflict:
- Quote or precisely identify the conflicting rules and file locations
- Explain practical impact
- Recommend a resolution
- Classify as `SAFE TO ALIGN` or `REQUIRES NIKHIL DECISION`

Do not resolve decision-level conflicts without approval.

## Phase 6 — Windows Metadata / Git Hygiene

Investigate `Zone.Identifier` sidecar files and other suspicious untracked files.

- Do not delete files in the initial audit.
- Recommend safe ignore patterns if appropriate.
- Determine whether the patterns should be added to `.gitignore`.
- Confirm whether `web/node_modules/` is ignored and whether its presence without `web/package.json` is explainable.
- Report exact counts and paths where feasible.

Deletion or cleanup of untracked content requires approval unless the execution rules explicitly authorize a safe cleanup.

## Phase 7 — CODEOWNERS Review

Compare:
- Architecture ownership table
- `CODEOWNERS`
- Team role files
- Task ownership

Identify mismatches and propose exact changes. Do not edit ownership rules without approval.

## Phase 8 — Approval Gate

Before any modifications, provide Nikhil with:

1. Audit summary
2. Exact proposed file changes
3. A source-to-destination migration map
4. Unique Master Prompt content that must be preserved
5. Proposed authority hierarchy
6. Conflicts requiring decisions
7. Risk of each change
8. Validation plan

Then STOP and request approval.

## Phase 9 — Approved Execution

Only after explicit approval:

- Make the approved documentation/context changes.
- Preserve source information; use a migration checklist to verify no unique requirement is lost.
- Update references and paths consistently.
- Keep `CLAUDE.md` concise and avoid duplicating detailed policies.
- Create `WEEK01_ORCHESTRATION.md` only if it adds unique value.
- Do not modify application code.
- Do not change dependencies.
- Do not commit, push, merge, rebase, or alter Git configuration.
- Do not start W1-01 or any later task.

## Phase 10 — Validation

After approved changes, verify:

- All expected context files exist.
- All task files W1-01 through W1-11 are discoverable in the correct directory.
- References point to real paths or are explicitly documented as planned.
- No contradictory authority chains remain.
- No unique Master Prompt requirement was lost.
- `CLAUDE.md` remains a concise entry point.
- `TASK_MAP.md` links to correct task paths.
- Task prompts use the same path conventions and stop/approval rules.
- `Zone.Identifier` patterns are safely handled without deleting unrelated files.
- Ownership discrepancies are either resolved with approval or documented as open.
- A final diff shows only approved documentation/context files changed.

Report actual validation results. Do not claim a check passed if it was not run.

## Required Final Report

Use this structure:

# W1-00 Prompt-System Consistency Review

## 1. Summary
Overall result and whether the instruction system is ready.

## 2. Documents Audited
List all files actually read.

## 3. Master Prompt vs Week-01 Plan
Table showing:
- Topic
- Master Prompt content
- Week-01 Plan content
- Duplication / unique content
- Resolution

## 4. Canonical Structure
Final structure, including any orchestration file retained/created and rationale.

## 5. Authority Hierarchy
One final hierarchy with source locations.

## 6. Migration Map
Old source → destination → action → preservation check.

## 7. Conflicts and Decisions
Safe fixes versus decisions needed from Nikhil.

## 8. Path / Missing-File Audit
Actual references and outcomes.

## 9. Git / Windows Metadata Findings
Exact facts, no unapproved cleanup.

## 10. CODEOWNERS Alignment
Findings and proposed changes.

## 11. Changes Made
Only after approval; exact file list and summary. If no approval, say no changes made.

## 12. Validation
Commands/checks and actual outcomes.

## 13. Remaining Issues
Open questions and blockers.

## 14. Recommendation
Whether the prompt system is ready for W1-01. Do not start W1-01.

## Stop Condition
After the report, stop and wait for Nikhil. Do not auto-advance, implement project code, or begin W1-01.
