# Week 1 presentation input: Nikhil (contracts, store/ledger/audit, orchestrator, synthetic data, CI)

Written 3 Dec 2026 (night) for the Week-1 presentation. For Rishith to place into
`docs/weekly/slides/week1_slides.md` (owned by Rishith), in the same WORKING / STUB / PLANNED
style as Sathwik's input. Every number below is from a real run in the pinned dev container on
`integration` at `787be3b`, 3 Dec 2026 night. All data is synthetic.

## Slide line (for Rishith to copy into the deck)
- Nikhil: contracts v0.2.4 WORKING (PR #31, merged); store approval invariant and the shared
  `objection_blocks_approval` predicate WORKING (145 store tests pass); orchestrator walking
  skeleton WORKING for the happy/failure paths it covers, STUB for real per-agent timeout
  enforcement (19 orchestrator tests pass); synthetic scenarios A/B/C WORKING (49 synthetic
  tests pass), hold-out seeds 1000-1019 PLANNED (documented, not generated); CI's `make check`
  gate WORKING and blocking, the contract-snapshot check WORKING but non-blocking until the
  v1.0 freeze (Sun 6 Dec).

## Proposed slide: Contracts and store (Nikhil): WORKING
- Contracts v0.2.4 (CCR-002 decisions D1-D4, D6-D11, amendment D-11b): PR #31, merged.
- The approval invariant: an LLM-origin objection is advisory only, never blocks approval; one
  shared function (`objection_blocks_approval`) used identically by all three places that decide
  it (`finalize_decision`, `get_review_packet`, the API's `_blocking_view`) — a 3-site
  consistency test proves they agree across 7 mixed-objection scenarios.
- `start_run` now refuses a second run on a case that is not in `RUN_STARTABLE`, checked inside
  its own `BEGIN IMMEDIATE` transaction, so two concurrent calls on the same case cannot both
  succeed (request 5d, PR #39, open — a concurrency test with 8 threads proves exactly one
  wins).
- 145 `tests/store` tests pass.

## Proposed slide: Orchestrator (Nikhil): WALKING SKELETON (WORKING for what it covers)
- The real graph drives synthetic scenarios A/B/C to `AWAITING_APPROVAL`; a forced agent
  failure routes to a HARD `AGENT_FAILED` objection without reaching the human gate; a crashed
  worker's job is requeued and completed by a second worker; a second run on the same case gets
  `run_no + 1` without touching the first run's rows.
- STUB: no real per-agent wall-clock timeout — the mitigation shipped is a heartbeat lifetime
  cap that bounds how long a hung run can hold its lock, not how long a node may run (D9
  condition 3's gap, `DECISIONS_LOG.md` entry 37's 2026-12-03 amendment; owner Nikhil, due
  Week 2). No LangGraph checkpointer/interrupt yet; no objection gate/loop-back.
- 19 `tests/orchestrator` tests pass.

## Proposed slide: Synthetic data and CI (Nikhil)
- WORKING: scenarios A (clean), B (circular, + single-account variant), C (hidden instruction);
  49 `tests/synthetic` tests pass.
- PLANNED: hold-out seeds 1000-1019 are documented in `synthetic/README.md`, not yet generated.
- WORKING and blocking: `make check` (lint, format, mypy, import-linter, unit tests) is CI's
  required status check.
- WORKING but non-blocking until the freeze: the `Contract JSON-schema snapshots` CI step
  (`continue-on-error: true`); a dry run on a throwaway branch confirms bumping
  `CONTRACT_VERSION` to `1.0.0` changes no snapshot file's shape (only the one version line),
  and `make check` stays green at 1.0.0 — the freeze's version bump itself is low-risk.

## Likely questions and short answers
| Question | Answer |
|---|---|
| Why can't the orchestrator enforce a real per-agent timeout yet? | Every agent reads through the run's one shared SQLite connection, which cannot cross threads; a real wall-clock timeout needs a connection-per-thread design or a cooperative deadline, neither built yet (Week 2). |
| What stops two people starting the same case's run at once? | `start_run`'s status check now runs inside the same database transaction as the run insert, so SQLite's own write-serialization closes the race (PR #39). |
| Why is the contract-snapshot check non-blocking? | Contracts are still moving (v0.2.4, not yet v1.0); making it blocking before the freeze would fail CI on every deliberate contract change. It becomes blocking at the freeze. |
| What happens to an LLM-raised objection? | It is always advisory — shown to the officer, answerable, included in the CAM, but never blocks approval and never forces an answer; only a deterministic RULE-origin objection can block. |
