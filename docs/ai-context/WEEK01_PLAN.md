# WEEK01_PLAN.md — Nikhil's Week 1 Roadmap

**Source:** `NIKHIL_WEEK01_MASTER.md`  
**Period:** Tue 1 Dec – Mon 7 Dec 2026 (IST)  
**Scope:** Nikhil's Week 1 responsibilities only. This is a roadmap, not authorization to execute all tasks automatically.

## 1. Week 1 objective
Unblock the team by establishing the architecture/contract foundation, proving the orchestration engine, implementing the store safety core, creating deterministic fixtures, and delivering a contract-valid end-to-end walking skeleton.

Week 1 is foundation and integration work—not early implementation of teammates' Week 2 modules (real parsers, real agents, LLM layer, scoring, UI).

## 2. Priority sequence
1. **Phase A — Repository/environment and coordination (Tue 1 Dec):** verify repository state, branch and scaffold checks; create weekly status/decision tracking; review CCR-001 when available; record open questions.
2. **Spike L — LangGraph prove-or-kill (Tue 1–Wed 2 Dec):** validate interrupt, SQLite persistence/checkpointer, and resume after process kill. Deliver evidence-backed KEEP/SWITCH verdict by Wed 2 Dec 20:00 IST. If switching is indicated, present the fallback design and ask Nikhil before changing approved decisions.
3. **Contracts — v0.1 types (Wed 2 Dec):** publish initial types-only contracts by 18:00; decide CCR-001 by 12:00. Continue accepted changes to v0.2 on Fri; freeze v1.0 by Sun 6 Dec 12:00 with blocking snapshot tests and tag.
4. **Store (Thu 3–Sat 5 Dec):** SQLite schema and migration runner, repositories, append-only hash-chained audit, job queue, and approval invariant—all with required tests.
5. **Canonical fixtures v0 (Fri 4–Sat 5 Dec):** deterministic fixture generator with ground-truth labels; scenarios A/B/C minimum, D/E if time.
6. **Orchestrator/walking skeleton (Sat 5–Sun 6 Dec):** guarded flow, routing, objection gate, eight contract-valid stub agents, CAM stub, human-review interrupt, decision; end-to-end tests and CI.
7. **Team integration and closeout (through Mon 7 Dec):** unblock/review members' deliverables without editing their owned modules; checkpoints; integration; Week 1 report and presentation outline.

## 3. Day-by-day plan

### Tue 1 Dec
- Verify `git status`, current branch (`feat/nikhil-core`), and recent commits.
- Run `make doctor` and `make check`; report actual output and repair scaffold issues within scope.
- Create/update `docs/architecture/STATUS.md`, `docs/architecture/DECISIONS_LOG.md`, and `docs/weekly/week1/`.
- Begin Spike L (experiments L1–L4).
- Review Hansika's CCR-001 when it arrives (due 20:00 IST).

### Wed 2 Dec
- Finish Spike L (experiments L5–L10) by midday; verdict documented by 20:00 IST.
- Decide CCR-001 by 12:00 IST.
- Publish contracts v0.1 by 18:00 IST.
- Record spike verdict and contract work in commits/docs.

### Thu 3 Dec — Checkpoint 1 (evening)
Checkpoint evidence: scaffold merged on `main` and pushed by Nikhil; CI green on `main`; spike verdict; contracts v0.1; CCR decisions; member artifacts reviewed; `make doctor` matrix. Record PASS/MISSED/LATE for all five team members in `docs/weekly/week1/checkpoint1.md`.
- Start store: `db.py`, migration `0001`, repository skeleton, audit chain and tests.

### Fri 4 Dec
- Contracts v0.2 incorporating accepted CCRs.
- Store: approval invariant and tests; job queue and tests.
- Fixtures: base generator and scenario A.
- Optional `Dockerfile.web` only if Rishith requests it.

### Sat 5 Dec — Checkpoint 2 (evening)
Checkpoint evidence: store schema, repositories, audit chain, job queue passing; fixtures v0 (A/B/C minimum; D/E if time); orchestrator guarded/routing/gate pieces with unit tests. Record checkpoint results for all members consistently.

### Sun 6 Dec
- Freeze contracts v1.0 by 12:00 IST; snapshot tests blocking; tag is performed by Nikhil.
- Complete walking skeleton end-to-end, integration tests, and green CI.
- Collect member stubs through `integration`; prepare Week 1 report.

### Mon 7 Dec
- Buffer for remaining work, presentation, review feedback and fixes.
- Prepare Week 2 plan.

## 4. Dependencies and gates
- Orchestrator implementation depends on Spike L verdict (architecture D9) and frozen contracts.
- Team modules depend on contract definitions and the walking skeleton.
- Store approval safety core must be tested before the skeleton's decision flow is considered valid.
- Fixture ground truth must remain owned by Nikhil; detector owners do not author the answer key.
- Contract freeze is a gate: after v1.0, changes require semver/CCR governance.
- Task completion is evidence-based; planned work must not be reported as done.

## 5. Checkpoints
### Checkpoint 1 — Thu 3 Dec evening
Required evidence:
- Scaffold on `main` and pushed by Nikhil; CI green.
- Spike status/verdict available (with evidence collected so far).
- Contracts v0.1 published.
- CCR decisions recorded.
- Member artifacts reviewed.
- Machine/toolchain `make doctor` matrix recorded.

### Checkpoint 2 — Sat 5 Dec evening
Required evidence:
- Store schema, repository layer, audit chain and job queue working and tests passing.
- Fixtures v0 scenarios A/B/C available (D/E optional).
- Orchestrator guarded flow, routing and objection gate implemented with unit tests.
- All five members' checkpoint statuses recorded.

## 6. Week 1 Definition of Done

The canonical Week-01 exit checklist is `docs/ai-context/NIKHIL_WEEK01_MASTER.md` section 18. Completion is judged against that checklist; this plan does not restate it.

Planning facts that are not part of that checklist and remain binding:
- The dependency gates in section 4 (spike verdict before orchestrator; contracts before parallel work; approval safety core before the decision flow; ground truth owned by Nikhil, not by the detector owner).
- The checkpoint schedule and required evidence in section 5 (Checkpoint 1 Thu 3 Dec, Checkpoint 2 Sat 5 Dec).
- The cut order and never-cut list in section 7.
- Work is committed on `feat/nikhil-core`, limited to Nikhil-owned paths.

## 7. If behind: cut order
Cut in this order only, reporting the cut and its impact:
1. Fixtures D and E.
2. Chaos restart test (keep unit-level job-queue tests).
3. LangGraph experiments L5 and L10.
4. ADR polish.
5. Presentation-outline detail.

**Never cut:** Spike L evidence (L1–L4 minimum) and verdict; contracts v0.1 and v1.0 freeze; audit chain; approval invariant and tests; no-disbursal test; fixtures A/B/C; walking skeleton clean + blocked scenarios; `make doctor` matrix; Week 1 report.

## 8. Reporting and tracking
- Update `docs/architecture/STATUS.md` whenever status changes. Use only `DONE / STUB / PLANNED / BLOCKED / CUT`, with evidence (test/command/output). Planned work is not Done.
- Maintain `docs/architecture/DECISIONS_LOG.md` for new decisions not already D1–D17, with date and rationale. Approved-decision changes are STOP-and-ask.
- Final Week 1 report: `docs/weekly/week1/WEEK1_REPORT_NIKHIL.md`, following the 14-section report format in `docs/ai-context/NIKHIL_WEEK01_MASTER.md` section 19.
- Always report actual tests run, passed/failed/not run, real summary output, coverage, risks, blockers, remaining work, integration status and what remains unverified.


## 9. Execution guard
This roadmap is for context and sequencing only. Claude must execute **only the task Nikhil explicitly requests**. It must not automatically start the next task, work outside Nikhil's ownership, bypass approval gates, or interpret the roadmap as permission to implement the entire Week 1 plan at once.
