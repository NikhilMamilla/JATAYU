# Checkpoint 1 (Thu 3 Dec 2026, evening)

**Written Fri 4 Dec 2026 for the record.** This file was not written on Thursday. Every line
below is taken from a merged PR (number, merge commit on `integration`) or a file in the
repository. Nothing here is from memory. Merge times are from GitHub (UTC).

## State at the end of Thu 3 Dec (PRs #1-#43 merged; last merge #43 at 17:13Z)

| Area | Owner | State | Evidence |
|---|---|---|---|
| Contracts v0.2.4 | Nikhil | WORKING | PR #31 (`c228a17`): CCR-002 decisions. Earlier versions: v0.1 PR #7 (`2bcf6c5`), v0.2 PR #11 (`75a7452`), v0.2.1 PR #13 (`a449ae8`), v0.2.3 PR #27 (`be89d13`) |
| Adapters aligned to 0.2.4 | Nikhil | WORKING | PR #35 (`31d5c4b`) |
| Store, hash-chained audit, job queue | Nikhil | WORKING | PR #12 (`589a1ce`, store part 1), PR #13 (`a449ae8`) |
| Approval invariant | Nikhil | WORKING | PR #13 (`a449ae8`); one shared `objection_blocks_approval`, 3-site consistency test; one decision per run and the stale-run guards in PR #25 (`e7fb240`) |
| `start_run` guard (request 5d) | Nikhil | WORKING | PR #39 (`1130e6c`), 8-thread concurrency test |
| Orchestrator walking skeleton | Nikhil | STUB (walking skeleton) | PR #25 (`e7fb240`); no real per-agent timeout, no checkpointer, no objection loop (`docs/architecture/STATUS.md`) |
| Synthetic scenarios A/B/C and labels | Nikhil | WORKING | PR #18 (`826d461`), PR #21 (`b56a9b8`); hold-out seeds 1000-1019 documented, not generated |
| CI | Nikhil | WORKING | `make check` is the blocking gate (PRs #1, #2); contract-snapshot step is non-blocking until the freeze (`STATUS.md` W1-10) |
| CCR-001, CCR-003/004, CCR-002 decisions | Nikhil | recorded | PR #20 (`045e113`), PR #11, PR #22 (`eff4ace`), PR #31 |
| CCR-005 (pre-freeze) | Nikhil | draft only | PR #42 (`c4ca3d8`) |
| Freeze checklist | Nikhil | WORKING | PR #43 (`58683b9`), `docs/contracts/FREEZE_CHECKLIST.md` |
| Ingestion | Hansika | see her file | PR #19 (`0a638c0`); `docs/architecture/ingestion/STATUS.md` (3 Dec) |
| Finance kernel, Cash-Flow and Fraud stubs | Sathwik | see his file | PRs #17, #23, #28, #33; `docs/architecture/finance/WEEK1_REPORT.md` |
| LLM layer, policy, CAM verifier, agent stubs | Saket | see his file | PRs #30, #34, #35, #37, #38; `docs/architecture/llm/WEEK1_REPORT.md` |
| API, UI, scorecard | Rishith | see his file | PRs #24, #29, #36; `docs/architecture/api/WEEK1_REPORT.md` |

Test counts quoted on Thursday are in `docs/architecture/WEEK1_REPORT.md` (`make check` 1999
passed at `787be3b`) and each owner's report. They were not re-run for this file.

## Merged after this checkpoint (Fri 4 Dec, 05:14Z to 05:49Z)

These are not part of Thursday's state. They are listed because they close items this
checkpoint left open.

- PR #45 (`952e522`): contracts v0.2.5 (CCR-005 item 2 request 5a, `E-SYS-003`, `E-API-009`,
  `policy_hash` docstring).
- PR #44 (`6a16741`): CCR-005 ACCEPTED (follow-up to PR #42).
- PR #46 (`31e5528`): the orchestrator registry test no longer depends on a real agent.
- PR #47 (`41a2b5a`): `A_clean` and `C` clear the `DSCR_PROFORMA` HARD threshold with
  headroom (plain DSCR 3.3333, `DSCR_PROFORMA` 1.4315).

## Open at this checkpoint

- Contracts v1.0 freeze: Sun 6 Dec 12:00 (version bump only after CCR-005).
- `doctor_matrix.md`: only Nikhil's row is filled (see that file).
- Orchestrator: objection gate and loop-back, real per-agent timeout, LangGraph checkpointer.
- Cash-Flow and Fraud agents write no metrics yet (4 strict xfails guard this).
