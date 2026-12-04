# Checkpoint 2 (Sat 5 Dec 2026, evening)

Draft started Fri 4 Dec 2026; filled Fri 4 Dec 2026 16:30 IST after the contracts v1.0 freeze. The checkpoint itself is a presentation only on Sat 5 Dec evening (team rule: work is Monday to Friday, the weekly freeze is Friday before 10 PM). Anything marked PENDING waits for the event named in the row.

## True now (Fri 4 Dec, measured on `integration` at `ce7d74b`)

- `integration` head `ce7d74b` (merge of PR #67), Fri 4 Dec 2026 16:22 IST.
- Contracts `CONTRACT_VERSION = "1.0.0"`. The tag `contracts-v1.0` is pushed and points at `36a09a3`, the merge commit of PR #66. No shape change from 0.2.6: no snapshot file changed.
- `make check`: 2162 passed, 4 xfailed. `pytest -q`: 2162 passed, 4 xfailed. Both run at `ce7d74b`.
- Merged since Checkpoint 1: PRs #48 to #67, all merged (20 PRs, none closed unmerged). `integration` has 66 "Merge pull request" commits in total.
- `make doctor`: 5 of 5 rows filled, all ALL PINNED PACKAGES MATCH, same `uv.lock` sha256 `1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e` (see `doctor_matrix.md`).
- The four `WEEK1_REPORT.md` files exist on `integration` (ingestion, finance, llm, api). Their state is in the table below.

## Status table

| Item | Value |
|---|---|
| PR #50 merged (commit on `integration`) | DONE: merge commit `ed53ca5` (`git log --merges --grep='pull request #50 '`) |
| `make check` / `pytest -q` counts on `integration` | 2162 passed, 4 xfailed for both, at `ce7d74b` (Fri 4 Dec 16:30 IST). Re-measure after the last Friday merge if more PRs land tonight. |
| Other members' `make doctor` rows | DONE Fri 4 Dec: 5 of 5 filled, all match (see `doctor_matrix.md`) |
| Contract-snapshot CI step state | Blocking since PR #66 (merge commit `36a09a3`): `continue-on-error` removed from `.github/workflows/ci.yml` (`grep -rn continue-on-error .github` prints nothing); `make test-unit` no longer excludes `contract_snapshot`. The CI check on PR #66 passed (`check`, 2m15s). |
| Contracts v1.0 freeze | DONE Fri 4 Dec 2026: PR #66 merged as `36a09a3`, tag `contracts-v1.0` pushed (`git ls-remote --tags origin contracts-v1.0`). Team announcement: PENDING (not confirmed in this session). |
| Freeze checklist dry run | Replaced: the real freeze was done Fri 4 Dec (PR #66). |
| Findings removal | Decision recorded (DECISIONS_LOG entry 42); the store change is Week 2, Nikhil. |
| Hansika's report merged | DONE as a draft: `docs/architecture/ingestion/WEEK1_REPORT.md` on `integration` (commit `bdece28`, PR #67). The report says FINAL after the freeze sync. |
| Saket's report | On `integration` (`docs/architecture/llm/WEEK1_REPORT.md`, last change `dfb1ed7`), headed "Final, Fri 4 Dec 2026". Freeze sync: PENDING, due merged by 22:00 Fri 4 Dec. |
| Sathwik's report | On `integration` (`docs/architecture/finance/WEEK1_REPORT.md`, last change `1fe461a`), headed "final after the v1.0 freeze sync". Freeze sync: PENDING, due merged by 22:00 Fri 4 Dec. |
| Rishith's report and PR-C | `docs/architecture/api/WEEK1_REPORT.md` is on `integration` but is still "DRAFT 1" of Tue 1 Dec (last change `1807750`). PR-C and the final report: PENDING, open by 20:00 or 20:30, merged by 22:00 Fri 4 Dec. PR #64 (Week 1 slides and checks) is merged. |
| Hansika's PR 2 and freeze sync | PENDING, open by 20:00 or 20:30, merged by 22:00 Fri 4 Dec. PR #65 (intake stub) is merged. |
| Slide outline reviewed by owners | PENDING: each owner checks their own slide by 19:00 Fri 4 Dec. |

## Open risks (as known on Fri 4 Dec)

- No production path exercises the store's replace and conflict rules: the graph runs each node once and does not loop yet (Week 2).
- Nothing sets an objection to `SUPERSEDED` (Week 2, owner Nikhil).
- Removal of a finding that no longer applies is decided but not implemented (entry 42): it will be a replace with status SUPERSEDED, and the agents' reader will hide it (Week 2, Nikhil).
- The first CI run of the blocking snapshot step was green on PR #66. This is the only CI evidence so far for the new blocking setting.
- The CCR-003 and CCR-004 header lines still say "decisions pending". They are stale (decisions are recorded in `CCR-003-004-decisions.md`); cosmetic, to fix in the final pass.
- `docs/contracts/CHANGELOG.md` has no 0.2.5 or 0.2.6 entries by design; the 1.0.0 entry points to PR #45, PR #50 and DECISIONS_LOG entries 40 to 43.
- `docs/architecture/STATUS.md` is a snapshot at `52115ee`: its W1-06 row still says "PLANNED" and "0.2.6", and W1-10 still says the snapshot job is non-blocking. It needs a follow-up update for the freeze.

## Next after this checkpoint

Week 2 starts Mon 7 Dec. Nikhil's items, all PROPOSED (not started, not agreed):

- Objection `SUPERSEDED` step.
- `StoreCaseReader.findings()` filter that hides `SUPERSEDED` findings, with a test.
- Per-node timeout (D9).
- Policy bundle wiring at worker start.
- CCR-005 items 5b, 5e, 5f and 5g.
