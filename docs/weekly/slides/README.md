# Week 1 slides
| File | What |
|---|---|
| `week1_slides.md` | slide text (source); edit this, then rebuild |
| `week1.pdf` | the exported deck (10 slides, no personal data) |
| `screenshot_cases.png` | slide 6 image: the real UI after login (case list), captured 1 Dec 2026 with headless Chrome 158 against the dev stack; synthetic data only, no password or address bar visible |
Rebuild: `docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week1_slides.py`

**Status (1 Dec 2026): v1 DRAFT.** Nikhil's outline (`docs/weekly/week1/presentation_outline.md`) was not published yet, so this
deck follows the architecture document and Rishith's STATUS. When the outline lands, the deck is rebuilt to match it.
Still missing: one line of Week 1 status per member on slide 4 (each owner). The slide 6 screenshot was added on 1 Dec.

## Who presents what
To be decided by Nikhil (the mentor's presentation format is still open). Proposal: slides 1-4 Nikhil; slides 5-7 Rishith;
slide 8 Saket or Nikhil; slides 9-10 Nikhil, with each owner answering questions on their own module.
