# Contracts v1.0 freeze checklist

For the freeze itself, Sun 6 Dec 2026 12:00. This file is preparation, written Thu 3 Dec 2026
(night) — none of these steps are executed by this file; see section "Dry run" below for what
was actually tried ahead of time, on a throwaway branch.

## Steps, in order

1. **Confirm `integration` is green.** `make check` clean; no open PR with a contract change
   waiting to merge.
2. **Set `CONTRACT_VERSION = "1.0.0"`** in `src/saakshya/contracts/__init__.py` (currently
   `"0.2.4"`).
3. **Regenerate the JSON-schema snapshots:**
   ```
   docker compose -f docker/docker-compose.yml run --rm -e SAAKSHYA_UPDATE_SNAPSHOTS=1 dev \
       pytest tests/contracts/test_contract_snapshots.py
   ```
   Review every diff under `tests/contracts/snapshots/` by hand before committing — the
   snapshot test's own docstring requires this. A diff here should only ever be the version
   bump itself; any shape change means a contract change slipped in without a CCR, which blocks
   the freeze (see "Still undecided" below).
4. **Make the snapshot job blocking.** In `.github/workflows/ci.yml`, remove line 28
   (`continue-on-error: true`) from the `Contract JSON-schema snapshots` step, and remove
   `and not contract_snapshot` from `Makefile`'s `test-unit` target (line 29) so the snapshot
   tests run as part of the normal gate, not a separate always-skippable step.
5. **Tag `contracts-v1.0`** on the commit that lands steps 2-4, pushed to `origin`.
6. **Announce** to the team (Rishith, Saket, Sathwik, Hansika): new `CONTRACT_VERSION`, the tag,
   and that the snapshot job is now blocking — a model shape change after this point needs a
   CCR and a new snapshot in the same PR (architecture.md 142).
7. **Who syncs afterwards:** each owner re-syncs their own branch against `integration` and
   re-runs `make check` once post-freeze; already tracked per-owner in their own Week 1 reports'
   "post-freeze sync" sections (see Sathwik's section 13, Saket's report note on re-syncing
   once after the bump).

## Deferred to the freeze itself (not done now)

- Step 4 above (`continue-on-error: true` removal) is listed here, not done in this block —
  removing it now would make CI block on 0.2.4 snapshots that are about to be replaced anyway.

## Dry run (scratch branch, thrown away, not pushed)

Tried on a local-only branch off `integration` (`scratch/freeze-dry-run`): bumped
`CONTRACT_VERSION` to `"1.0.0"` in `src/saakshya/contracts/__init__.py`, regenerated snapshots
with the command in step 3, ran `make check`.

**Result, actually observed:** the snapshot regeneration command reported 62 passed and
produced **zero file diffs** under `tests/contracts/snapshots/` — `CONTRACT_VERSION` is not
embedded in any per-model JSON-schema snapshot, so the version bump alone changes nothing there
(confirmed with `git status`/`git diff` after running it, not assumed). `make check` stayed
green: 2018 passed, 62 deselected, 4 xfailed; no mypy, lint or import-linter break. The only
file the version bump itself touches is `src/saakshya/contracts/__init__.py`'s one line.

Branch discarded (`git branch -D`); nothing from it was pushed or merged.

## Still undecided that would block the freeze

1. **CCR-005 (`docs/ccr/CCR-005_pre_freeze_decisions.md`, PROPOSED)** — none of its five items
   are accepted yet. Items 1, 2 and 4 do not touch the contract schema and so do not block a
   clean version bump; item 3 (`policy_hash` definition) and item 5 (a new `E-SYS-003`) should
   be decided before the freeze if they are to land in the same window, but a clean dry run
   shows the freeze's mechanical steps do not themselves depend on any of the five.
2. **Rishith's request #8 (`E-API-009`, username-taken code)** — his own file says "please
   decide before the freeze"; not part of CCR-005 above since it is the API layer's own request,
   not a Nikhil-owned contract item. Flagging it here so it is not missed at the freeze gate.
3. **Hansika's PR-2 and S3 `scan:` config** (Step 3 of this session) — neither has landed on
   `integration` as of this writing. If either lands between now and Sunday, re-run `make check`
   once more before tagging; this checklist assumes they are absent at freeze time otherwise.
