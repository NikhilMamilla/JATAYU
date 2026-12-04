# Checkpoint 2 (Sat 5 Dec 2026, evening): DRAFT

**Draft started Fri 4 Dec 2026.** Only what is true today is filled in. Everything else says
"to fill Sat 5 Dec" and stays empty until it can be checked. No guesses.

## True today (Fri 4 Dec)

- `integration` head `41a2b5a`, contracts v0.2.5. `make check`: 2024 passed, 62 deselected,
  4 xfailed. `pytest -q`: 2086 passed, 4 xfailed.
- Open PR #50 (`feat/contracts-0.2.6`, base `integration`): contracts v0.2.6
  (`AuditAction.RECORD_REPLACED`, `CHK_CAM_INSUFFICIENT_EVIDENCE`), second-write rules for the
  store tables, `docs/architecture/store.md`. On its branch: `make check` 2045 passed,
  `pytest -q` 2107 passed, 4 xfailed. Not merged.
- Merged since Checkpoint 1: PRs #44 to #47 (see `checkpoint1.md`).
- `make doctor`: 5 of 5 rows filled, all ALL PINNED PACKAGES MATCH, same `uv.lock` sha256 (see `doctor_matrix.md`).

## To fill Sat 5 Dec

| Item | Value |
|---|---|
| PR #50 merged (commit on `integration`) | to fill Sat 5 Dec |
| `make check` / `pytest -q` counts on `integration` after the last merge | to fill Sat 5 Dec |
| Other members' `make doctor` rows | DONE Fri 4 Dec: 4 of 4 filled, all match (see `doctor_matrix.md`) |
| Contract-snapshot CI step state | to fill Sat 5 Dec (non-blocking until the freeze) |
| Hansika's report merged | to fill Sat 5 Dec |
| Findings removal | Decision recorded (entry 42); store change is Week 2, Nikhil |
| Freeze checklist dry run on the final branch | to fill Sat 5 Dec |
| Slide outline reviewed by owners | to fill Sat 5 Dec |

## Open risks (as known on Fri 4 Dec)

- No production path exercises the store's replace and conflict rules: the graph runs each
  node once and does not loop yet (Week 2).
- Nothing sets an objection to `SUPERSEDED` (Week 2, owner Nikhil).
- Removal of a finding that no longer applies is decided but not implemented (entry 42): it will be a replace with status SUPERSEDED, and the agents' reader will hide it (Week 2, Nikhil).
