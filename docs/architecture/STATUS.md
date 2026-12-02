<!-- Owner: Nikhil. Updated on every status change (NIKHIL_WEEK01_MASTER.md 1). "DONE" is never
written for something only planned; evidence is a real commit, PR, or test name, never an
assertion. Where the repo does not show enough to judge a row, that row says so. -->

# STATUS.md — Week 1

Snapshot as of the `feat/nikhil-core` branch after PR #11 (contracts v0.2) merged into
`integration` and synced back (merge commit `75a7452`), and after this session's Task B
(store, part 1). States: DONE / STUB / PLANNED / BLOCKED / CUT.

## Week-1 tasks (W1-01 .. W1-11)

| Task | Item | State | Evidence | Next step |
|---|---|---|---|---|
| W1-01 | Repository baseline | DONE | `0409359` scaffold commit; `git status` clean on `feat/nikhil-core` | — |
| W1-02 | Toolchain baseline | STUB | `Makefile`, `docker/`, `pyproject.toml`/`uv.lock` exist and `make check`/`make lint`/`make typecheck`/`make arch` all pass in this session; no `docs/weekly/week1/doctor_matrix.md` exists to show the cross-machine lock-hash comparison the master requires | Collect and record the 5-machine `make doctor` matrix |
| W1-03 | LangGraph recovery spike (D9) | DONE | `docs/architecture/spike_langgraph_verdict.md` (verdict: KEEP), `docs/architecture/spike_L11_persistence_order_8039.md` (follow-up risk, does not change verdict), `docs/adr/0003-orchestration-engine.md` | — |
| W1-04 | Contracts v0.1 | DONE | PR #7 (MERGED); all 22 files in `src/saakshya/contracts/` per master 7.2 | — |
| W1-05 | Contract review/iteration (CCR-003, CCR-004) | DONE | `docs/contracts/decisions/CCR-003-004-decisions.md` (ACCEPTED); PR #11 (MERGED into `integration`, 2026-12-02) | — |
| W1-06 | Contracts v1.0 freeze | PLANNED | `CONTRACT_VERSION = "0.2.0"` (`src/saakshya/contracts/__init__.py`); no snapshot-test enforcement or `contracts-v1.0` tag found | Enable `tests/contracts/snapshots/*.json` as blocking, bump to `1.0.0`, tag, by Sun 6 Dec 12:00 |
| W1-07 | Store, ledger, audit foundations | STUB (part 1 of 2) | This session: `src/saakshya/store/{db.py, migrations/0001_init.sql, repos/*, agent_writer.py, case_reader.py, audit_chain.py, lifecycle.py}`; `tests/store/` (36 tests, all passing); schema, repositories, audit hash chain (with a tamper test), `AgentWriter`/`CaseReader` ports, and the non-decision lifecycle functions are DONE. `store/decisions.py` (`finalize_decision`, the approval invariant) and `store/jobs.py` (the job queue) are explicitly out of scope for this pass — not started | Build the approval invariant and job queue (W1-07 part 2) |
| W1-08 | Synthetic data, scenarios, labels | PLANNED | `synthetic/generator/`, `synthetic/scenarios/`, `synthetic/labels/` each contain only `.gitkeep` | Build the deterministic generator and scenarios A/B/C minimum |
| W1-09 | Orchestrator graph and lifecycle skeleton | PLANNED | `src/saakshya/orchestrator/` contains only `__init__.py` | Needs W1-06 freeze and W1-07 part 2 first |
| W1-10 | CI, integration, contract, failure checks | STUB | `make check` (lint/typecheck/arch/unit) is green on this branch; no separate CI job for `make test`/integration found in `.github/` beyond what Prompt 1 scaffolded | Add the second CI job once W1-09 exists to test |
| W1-11 | Checkpoints and Week-1 report | PLANNED | `docs/weekly/week1/` contains only `slides/` (from Rishith's W1 report work) and `.gitkeep`; no `checkpoint1.md`, `checkpoint2.md`, `doctor_matrix.md`, or `WEEK1_REPORT_NIKHIL.md` | Not due until Thu 3 Dec / Sat 5 Dec / Sun 6 Dec respectively |

## Teammate deliverables verifiable in the repo

This section reports directory contents and the latest touching commit only — it is not a
review of code quality or correctness, which is each owner's own report.

| Item | Owner | State | Evidence | Next step |
|---|---|---|---|---|
| Ingestion (parsers, OCR, classify, scan, validate, upload) | Hansika | PLANNED | `src/saakshya/ingestion/**` has the full subpackage layout (`parsers/{bank,gst,itr,financials,bureau,kyc}`, `ocr/`, `classify/`, `scan/`, `validate/`, `upload/`, `normalize/`) but every one still touches no commit after the `0409359` scaffold — not in the files beyond directory layout | Not this report's call; ask Hansika for her own status |
| Finance/reconciliation kernel, Cash-Flow & Fraud agents | Sathwik | STUB | `kernel/finance` has real work (`fb25e51` refactor and others); `kernel/recon` shows only the scaffold commit; `agents/cash_flow/`, `agents/fraud/` contain only `__init__.py` | Ask Sathwik for his own status |
| LLM layer, policy kernel, Policy/Structuring/Challenger/CAM Writer | Saket | PLANNED | `kernel/policy` shows only the scaffold commit; `agents/{policy,structuring,challenger,cam_writer}/` each contain only `__init__.py`; `src/saakshya/llm/` not inspected in this pass | Ask Saket for his own status |
| Cases/decisions/audit routers, auth, React UI, scoring kernel, Credit Risk agent | Rishith | STUB–DONE (mixed) | `kernel/scoring` has a real engine (`008db29`); `agents/credit_risk/identity.py` exists (`2a30987`); `src/saakshya/api/routers/{health,cases,auth,decisions,audit}.py` and `web/src/{api,auth,components,lib,pages}` exist with real content (`587c129` and others); PRs #4, #5, #6, #8, #10 merged | Ask Rishith for his own status |
| Benchmarks (accuracy harness) | Sathwik/shared | STUB | `benchmarks/accuracy/scoring.py` exists; `benchmarks/consistency/` has only a `README.md` and `.gitkeep` | Ask the owning teammate |

## Not in the files

- A `docs/weekly/week1/doctor_matrix.md` cross-machine lock-hash comparison.
- `docs/architecture/layering.md`, `agent_harness.md` is added this session (see below), `failure_modes.md`, `store.md` — none of these existed before this session except `layering.md`/`failure_modes.md`/`store.md`, which are still absent.
- ADRs 0004 (SQLite/WAL/no-ORM) and 0005 (evidence IDs/hashing) named in the master's documentation list (section 14) — only 0001–0003 exist.
- Any Checkpoint 1/2 record — neither checkpoint date (3 Dec, 5 Dec) has occurred relative to this session's own evidence.
