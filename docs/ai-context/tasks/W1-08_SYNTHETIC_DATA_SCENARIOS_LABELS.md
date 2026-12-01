# W1-08 — Synthetic Data, Scenarios & Labels

**Task ID:** W1-08  
**Owner:** Nikhil  
**Week:** 01  
**Mode:** INSPECT → DESIGN → APPROVAL GATE → IMPLEMENT → VALIDATE → REPORT

## Objective

Create a reliable, privacy-safe synthetic data and scenario foundation for testing Saakshya. The data must support repeatable tests of document intake, evidence extraction, cash-flow analysis, fraud signals, credit risk, policy evaluation, structuring, Challenger objections, CAM generation/verification, lifecycle behavior, and integration—without using real borrower data.

This task focuses on the generator, scenario definitions, and ground-truth labels. It does not implement business modules or change teammate-owned internals.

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
9. W1-04 contracts v0.1
10. W1-05 contract review
11. W1-06 contract freeze and canonical v1.0 contracts, if available
12. Existing test fixtures, generator, labels, benchmark definitions, and teammate requirements
13. Approved architecture, policy/scorecard requirements, and D1-D17 decisions

If the frozen contract or required domain labels are unavailable, identify the gaps and keep the generator schema provisional. Do not invent policy outcomes.

## Ownership boundary

You own:
- Synthetic borrower/case generation.
- Synthetic document data and document-family fixture content, where agreed.
- Scenario composition and scenario catalog.
- Ground-truth labels and expected outcomes for test scenarios.
- Dataset manifest, seed management, reproducibility and safe fixture documentation.
- Generator tests, scenario tests, and benchmark fixtures.
- Integration coordination for fixture formats.

You do **not** own:
- Shared contracts or unilateral contract changes.
- Production document ingestion, OCR, parsing, or evidence extraction internals.
- Finance/reconciliation formulas.
- Credit-risk scoring implementation.
- Policy engine or policy decisions.
- Agents, LLM layer, orchestration graph, API/UI internals.
- Teammate-owned module implementation.
- Git commits, merges, pushes, or branch/config changes unless explicitly requested.

## Safety and data rules

- Synthetic data only. Do not use real borrower, customer, employee, or personal data.
- Never copy identifiable real documents into fixtures.
- Avoid realistic personal identifiers that could accidentally identify real people.
- Use clearly fictional names and safe test identifiers, such as `SYN-CASE-0001`.
- Do not use live PAN, Aadhaar, account numbers, phone numbers, email addresses, or addresses.
- Synthetic IDs must be visibly non-production and rejected by any production-facing workflow.
- Keep fixtures local and clearly labeled `SYNTHETIC / TEST DATA`.
- Document generation seeds and scenario versions.
- Ensure fixture files do not contain secrets, credentials, or real bank data.

## Phase 1 — Inventory and requirements

Inspect:
- Existing synthetic generator and fixture folders.
- Current scenario definitions and labels.
- Test/benchmark expectations from each owner.
- Contract version and evidence reference requirements.
- Document-family support and fixture formats.
- Existing test coverage and duplication.

Produce a scenario/fixture inventory and gap analysis. Do not overwrite or duplicate useful existing fixtures.

## Phase 2 — Scenario design

Design a compact, representative, extensible scenario set. Prefer combinations of realistic conditions over a large number of shallow examples.

At minimum, consider the following categories and define each using explicit ground truth, severity, rationale, and expected system behavior:

### A. Clean / normal cases
- Complete and internally consistent documents.
- Healthy repayment capacity with transparent cash flows.
- Policy-compliant case.
- Expected result: no material fraud flags; coherent analysis; human review still required.

### B. Data-quality / intake cases
- Missing required document.
- Unreadable or partially corrupted file.
- Duplicate upload.
- Mismatched borrower/case metadata.
- Ambiguous or conflicting fields.
- Invalid date, unit, or currency.
- Expected behavior: validation error, warning, or inconclusive result—never silent guessing.

### C. Cash-flow / financial cases
- Stable revenue.
- Seasonal revenue.
- Volatile revenue.
- Insufficient or inconsistent evidence.
- Cash deposits that do not reconcile with declared sales.
- Expense or obligation omitted from declared summary.
- Expected behavior: reproducible calculations with evidence links and explicit uncertainty.

### D. Fraud / integrity signal cases
- Document tampering signal.
- Suspicious metadata or hidden text.
- Contradictory records.
- Duplicate or altered evidence.
- Implausible transaction patterns.
- Expected behavior: explainable flags with traceable evidence; no unsupported fraud conclusion.

### E. Credit / policy boundary cases
- Clearly passing case.
- Clearly failing case.
- Near-threshold case.
- Missing information causing INCONCLUSIVE.
- Conflicting scorecard and policy inputs.
- Expected behavior: correct policy handling, explicit reason codes, no invented inputs.

### F. Structuring / decision-support cases
- Suitable proposal under constraints.
- Proposal that violates one or more policy constraints.
- Proposal that cannot be safely formed due to missing inputs.
- Expected behavior: proposal is traceable and not automatically approved or disbursed.

### G. Challenger / CAM cases
- Correct proposal with no material objections.
- Hard objection that must block.
- Overridable objection with explicit review.
- CAM claim with valid evidence.
- CAM claim with missing, unknown, cross-case, or mismatched evidence ID.
- Numeric claim with placeholder/format mismatch.
- Expected behavior: hard objection blocks; verifier catches unsupported or malformed claims; no cross-case evidence leakage.

### H. Workflow / recovery cases
- Worker interrupted after a persisted stage.
- Retry of idempotent step.
- Duplicate job/run request.
- Partial agent failure.
- Case/run state mismatch.
- Expected behavior: resumable and deterministic within approved architecture; no duplicate unsafe side effects.

Do not include every category if the Week-01 scope cannot support it. Propose a prioritized minimum viable scenario set first.

## Phase 3 — Label schema

Design explicit labels, aligned with the approved contracts and modules, such as:
- Scenario ID/version/seed.
- Scenario family and tags.
- Synthetic case ID.
- Document inventory and expected validation outcome.
- Expected extracted facts, including units and evidence references where applicable.
- Cash-flow expected outputs or tolerance bounds—only when formula specifications are authoritative.
- Fraud signal ground truth (signal present/absent/unknown), severity and evidence.
- Credit/policy expected state and reason codes—only if approved policy/scorecard definitions exist.
- Structuring constraints and expected proposal characteristics.
- Challenger expected objections and classification.
- CAM expected claims, citations and verifier result.
- Workflow interruption point and expected recovery state.
- Human-review requirement.
- Known limitations and rationale.

Labels must not claim that a scenario is a real fraud case. Use synthetic signal labels, not assertions about real persons.

## Phase 4 — Design and approval gate

Present:
- Proposed generator approach and data model.
- Scenario catalog prioritized as MVP / additional.
- Label schema.
- Seed/reproducibility approach.
- Fixture directory plan.
- Validation and benchmark strategy.
- Exact files to create or modify.
- Risks and limitations.
- Ownership alignment and any requested changes from teammates.

Wait for explicit approval before implementation. Do not add dependencies or modify shared contracts without approval.

## Phase 5 — Implement approved generator and fixtures

After approval:
- Build deterministic generation using explicit seeds.
- Ensure identical seed + version produces equivalent outputs.
- Separate scenario intent from generated document content.
- Keep scenario definitions declarative where practical.
- Include expected labels/ground truth with rationale.
- Use stable synthetic identifiers.
- Make generation bounded and fast enough for tests.
- Avoid random behavior that changes results without version/seed changes.
- Provide a manifest with generator version, scenario version, seed and output inventory.
- Include fixtures only within approved size and test runtime limits.
- Do not implement ingestion, finance, policy, fraud, or agent internals.

## Phase 6 — Validation

Test:
- Deterministic regeneration from same seed.
- Different seeds produce valid variation.
- Schema/contract validation.
- Synthetic identifiers are clearly marked.
- No real or sensitive data in fixtures.
- Scenario labels are complete and internally consistent.
- Expected outputs are not fabricated where formulas/policy are unavailable.
- Each fixture maps to at least one test purpose.
- Duplicate/invalid fixture scenarios behave as labeled.
- Generator is bounded and does not create unbounded files/records.
- Integration with existing tests and repository checks.

Record exact commands and outcomes. Do not claim tests passed if they were not run.

## Phase 7 — Teammate handoff

Provide a fixture catalog and usage note for:
- Hansika: document families, intake validation, parser/OCR, evidence expected values.
- Sathwik: cash-flow and fraud scenarios, benchmark truth, tolerance requirements.
- Saket: policy/structuring/Challenger/CAM scenarios and expected outcomes.
- Rishith: API/UI demo scenarios and expected case states.
- Nikhil: integration/recovery scenarios and CI usage.

Only include requirements that are confirmed or clearly marked proposed.

## Acceptance criteria

W1-08 is complete only when:
- Existing fixtures and generators were inspected first.
- A compact prioritized scenario catalog exists.
- Labels are explicit, versioned and traceable.
- Synthetic data is deterministic and seed-controlled.
- No real or sensitive data is used.
- Fixture outputs are visibly synthetic and safe for tests.
- Expected labels do not invent financial formulas, policy decisions, or evidence.
- Tests validate generator and scenario consistency.
- Validation commands and results are reported.
- Teammate usage/handoff notes are prepared.
- No teammate-owned internals were implemented.
- No unapproved dependencies or contract changes were introduced.
- No Git actions occurred unless explicitly requested.
- No later task was started automatically.

## Required report

# W1-08 Synthetic Data, Scenarios & Labels Report

## 1. Existing fixture inventory
Current generators, fixture folders, scenario definitions and gaps.

## 2. Contract and label version
Contract version used; any provisional labels.

## 3. MVP scenario catalog
Scenario ID | category | tags | expected behavior | ground-truth source.

## 4. Label schema
Fields, types, rationale and version.

## 5. Generator design
Seed, deterministic behavior, versioning, output layout and manifest.

## 6. Files changed
Created/modified files and purpose.

## 7. Safety/privacy review
How synthetic-only status and identifier safety were enforced.

## 8. Validation
Exact checks and results.

## 9. Teammate handoff
Usage examples and fixture coverage by owner.

## 10. Risks and deferred scenarios
What is incomplete and why.

## 11. Completion statement
Confirm scope boundaries, no real data, no unapproved dependencies/contracts, no Git actions unless authorized, and no later task started.

## Stop conditions

Stop and ask Nikhil if:
- Existing generator/fixture architecture is unclear.
- Scenario labels require unapproved policy or scorecard assumptions.
- Financial expected outputs lack authoritative formulas.
- Teammates have conflicting fixture requirements.
- Contract changes are needed.
- A scenario could inadvertently contain real personal or sensitive data.
- MVP scope cannot be agreed without a broader decision.

## Final behavior

Implement only after explicit approval. Report results and stop. Do not begin W1-09 or any subsequent task automatically.
