# Week 1 slides
| File | What |
|---|---|
| `week1_slides.md` | slide text (source); edit this, then rebuild |
| `week1.pdf` | the exported deck (13 slides, no personal data) |
| `screenshot_cases.png` | slide 9 image: the real UI after login (case list), re-captured 3 Dec 2026 with headless Chrome 158 against the dev stack (demo data), after the switch to the contract statuses ("Awaiting approval"); synthetic data only, no password or address bar visible |
| `nikhil_week1_input.md` | Nikhil's input (3 Dec night); placed into slides 4-7 |
Rebuild: `docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week1_slides.py`
(stops with an error if a slide's text would run into the footer).

**Status (4 Dec 2026): v3 DRAFT.** Nikhil's outline (`docs/weekly/week1/presentation_outline.md`) is still not published, so
the deck follows the architecture document and the merged inputs. When the outline lands, the deck is rebuilt to match it.
v3 changes: slide 4 has Sathwik's line copied from `docs/architecture/finance/WEEK1_SLIDES.md` and Nikhil's line from
`nikhil_week1_input.md` (his WORKING / STUB / PLANNED labels kept; contracts 0.2.4 written as 0.2.5 with PR #45, PR #39 written
as merged; store test count re-measured, 145 -> 151). Hansika's line now says her validators are merged (PR #19); Saket's line
follows his merged `docs/architecture/llm/WEEK1_REPORT.md` (Policy agent partly real, local LLM on CPU). New slides 5-7 are
Nikhil's proposed slides (contracts and store, orchestrator, synthetic data and CI). Slides 8-10 and 12 updated: contracts
0.2.5, API 159 tests (32 on the real store), web 49, R4 rerun after PR #47, `make check` 2032 passed. Every count was
re-measured on 4 Dec with `pytest -q <folder>` in the dev container. Each owner please check their own line.

## Who presents what
Proposal (Nikhil decides; the mentor's format is still open). Each owner answers questions on their own module.
| Slides | Presenter | Why |
|---|---|---|
| 1-3 (problem, approach, architecture) | Nikhil | lead; owns the architecture document |
| 4 (team status) | Nikhil, each owner adds one sentence on their line | one voice for the overview, owners for detail |
| 5-7 (contracts and store, orchestrator, synthetic data and CI) | Nikhil | owner |
| 8-10 (API, UI, scorecard) | Rishith | owner |
| 11 (safety) | Saket | policy-in-code and CAM verifier are his; API and store parts can be answered by Rishith / Nikhil |
| 12-13 (status, next week, needs) | Nikhil | lead; owns the plan and the contracts freeze |
