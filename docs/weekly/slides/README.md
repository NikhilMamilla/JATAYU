# Week 1 slides
| File | What |
|---|---|
| `week1_slides.md` | slide text (source); edit this, then rebuild |
| `week1.pdf` | the exported deck (10 slides, no personal data) |
| `screenshot_cases.png` | slide 6 image: the real UI after login (case list), re-captured 3 Dec 2026 with headless Chrome 158 against the dev stack (demo data), after the switch to the contract statuses ("Awaiting approval"); synthetic data only, no password or address bar visible |
Rebuild: `docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week1_slides.py`
(stops with an error if a slide's text would run into the footer).

**Status (3 Dec 2026): v2 DRAFT.** Nikhil's outline (`docs/weekly/week1/presentation_outline.md`) is still not published, so
the deck follows the architecture document and the owners' STATUS files. When the outline lands, the deck is rebuilt to match it.
v2 changes: slide 4 has one status line per member, taken from their STATUS files (Hansika `ingestion/STATUS.md` 3 Dec and
Saket `llm/STATUS.md` 2 Dec on their own branches, Sathwik's own corrected line from PR #23) and, for Nikhil, from the repo
(`docs/architecture/STATUS.md` is an older snapshot); Sathwik's old "stub on contracts v0.1 / 361 tests" line is replaced
(contracts 0.2.2; total updated to the merged branch's `make check` count). Slides 5, 7 and 9 updated: the API runs on the
real store, R4 rerun on the synthetic scenarios, all 8 agents STUB, `make check` 1176 passed and web 48 passed (3 Dec,
Rishith's branch after merging integration). Each owner please check
their own line.

## Who presents what
Proposal (Nikhil decides; the mentor's format is still open). Each owner answers questions on their own module.
| Slides | Presenter | Why |
|---|---|---|
| 1-3 (problem, approach, architecture) | Nikhil | lead; owns the architecture document |
| 4 (team status) | Nikhil, each owner adds one sentence on their line | one voice for the overview, owners for detail |
| 5-7 (API, UI, scorecard) | Rishith | owner |
| 8 (safety) | Saket | policy-in-code and CAM verifier are his; API and store parts can be answered by Rishith / Nikhil |
| 9-10 (status, next week, needs) | Nikhil | lead; owns the plan and the contracts freeze |
