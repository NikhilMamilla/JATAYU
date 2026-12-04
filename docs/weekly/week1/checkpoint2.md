# Checkpoint 2 (Sat 5 Dec 2026, evening)

Draft started Fri 4 Dec 2026; filled Fri 4 Dec 2026 16:30 IST after the contracts v1.0 freeze, updated the same evening after the member merges (PR #73). The checkpoint itself is a presentation only on Sat 5 Dec evening (team rule: work is Monday to Friday, the weekly freeze is Friday before 10 PM). Anything marked PENDING waits for the event named in the row.

## True now (Fri 4 Dec, measured on `integration` at `b2172df`)

- `integration` head `b2172df` (merge of PR #73), Fri 4 Dec 2026 19:14 IST.
- Contracts `CONTRACT_VERSION = "1.0.0"`. The tag `contracts-v1.0` is pushed and points at `36a09a3`, the merge commit of PR #66. No shape change from 0.2.6: no snapshot file changed.
- `make check`: 2164 passed, 4 xfailed. `pytest -q`: 2164 passed, 4 xfailed. Both run at `b2172df`.
- Merged since Checkpoint 1: PRs #48 to #73, all merged except #71 (closed, reopened as #72); 25 PRs. `integration` has 71 "Merge pull request" commits in total.
- `make doctor`: 5 of 5 rows filled, all ALL PINNED PACKAGES MATCH, same `uv.lock` sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` (see `doctor_matrix.md`).
- The four members' `WEEK1_REPORT.md` files are on `integration` with their freeze sync PRs merged (see the table).

## Status table

| Item | Value |
|---|---|
| PR #50 merged (commit on `integration`) | DONE: merge commit `ed53ca5` (`git log --merges --grep='pull request #50 '`) |
| `make check` / `pytest -q` counts on `integration` | Re-measured after the last member merge (PR #73): 2164 passed, 4 xfailed for both, at `b2172df` (Fri 4 Dec). The 4 xfailed are `tests/cash_flow/test_a6_a9_one_metric_per_run.py`. |
| Other members' `make doctor` rows | DONE Fri 4 Dec: 5 of 5 filled, all match (see `doctor_matrix.md`) |
| Contract-snapshot CI step state | Blocking since PR #66 (merge commit `36a09a3`): `continue-on-error` removed from `.github/workflows/ci.yml` (`grep -rn continue-on-error .github` prints nothing); `make test-unit` no longer excludes `contract_snapshot`. The CI check on PR #66 passed (`check`, 2m15s). |
| Contracts v1.0 freeze | DONE Fri 4 Dec 2026: PR #66 merged as `36a09a3`, tag `contracts-v1.0` pushed (`git ls-remote --tags origin contracts-v1.0`). Team announcement: SENT Fri 4 Dec 2026 in the team group by Nikhil. |
| Freeze checklist dry run | Replaced: the real freeze was done Fri 4 Dec (PR #66). |
| Findings removal | Decision recorded (DECISIONS_LOG entry 42); the store change is Week 2, Nikhil. |
| Hansika's report and freeze sync | DONE: report merged in PR #67 (merge `ce7d74b`), freeze sync result and final report merged in PR #70 (merge `0030146`). |
| Saket's report and freeze sync | DONE: freeze sync result and final report merged in PR #73 (merge `b2172df`). |
| Sathwik's report and freeze sync | DONE: freeze sync result and final report merged in PR #72 (merge `9982953`); PR #71 for the same branch was closed unmerged. |
| Rishith's freeze adapters and report | DONE: PR #69 (freeze adapters and report, merge `764be6d`) and PR #64 (Week 1 slides and checks) are merged. |
| Hansika's Intake stub | DONE: PR #65 (merge `e7e231a`). |
| Slide outline reviewed by owners | DONE (reported by Nikhil): Hansika's, Sathwik's and Nikhil's slides are correct; Saket's slide 6 was corrected; Rishith's v5 slides are merged in PR #69. |

## Open risks (as known on Fri 4 Dec)

- No production path exercises the store's replace and conflict rules: the graph runs each node once and does not loop yet (Week 2).
- Nothing sets an objection to `SUPERSEDED` (Week 2, owner Nikhil).
- Removal of a finding that no longer applies is decided but not implemented (entry 42): it will be a replace with status SUPERSEDED, and the agents' reader will hide it (Week 2, Nikhil).
- The first CI run of the blocking snapshot step was green on PR #66. This is the only CI evidence so far for the new blocking setting.
- The CCR-003 and CCR-004 header lines said "decisions pending". They were stale (decisions are recorded in `CCR-003-004-decisions.md`); fixed in the Week 1 final pass PR (status wording only).
- `docs/contracts/CHANGELOG.md` has no 0.2.5 or 0.2.6 entries by design; the 1.0.0 entry points to PR #45, PR #50 and DECISIONS_LOG entries 40 to 43.
- `docs/architecture/STATUS.md` still described the pre-freeze state (W1-06 PLANNED, W1-10 non-blocking); updated in the Week 1 final pass PR. Until that PR is merged, `STATUS.md` on `integration` is stale.

## Next after this checkpoint

Week 2 starts Mon 7 Dec. Nikhil's items, all PROPOSED (not started, not agreed):

- Objection `SUPERSEDED` step.
- `StoreCaseReader.findings()` filter that hides `SUPERSEDED` findings, with a test.
- Per-node timeout (D9).
- Policy bundle wiring at worker start.
- CCR-005 items 5b, 5e, 5f and 5g.
