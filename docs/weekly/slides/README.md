# Week 1 slides
| File | What |
|---|---|
| `outline_week1.md` | Nikhil's outline (8 slides, claims per slide, likely judge questions); read only for Rishith |
| `week1_slides.md` | slide text (source), built against the outline; edit this, then rebuild |
| `week1.pdf` | the exported deck (8 slides, no personal data) |
| `screenshot_cases.png` | slide 7 image: the real UI after login (case list), captured 3 Dec 2026 with headless Chrome 158 against the dev stack (demo data); synthetic data only, no password or address bar visible |
| `nikhil_week1_input.md` | Nikhil's input (3 Dec night), used for slide 3 |
Rebuild: `docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_week1_slides.py`
(stops with an error if a slide's text would run into the footer).

**Status (Fri 4 Dec 2026): v5 DRAFT, built against `outline_week1.md`.** Same 8 slides, order and owners as the outline. Its
claims are kept with their WORKING / STUB / PLANNED labels, with these updates from merged files and measured runs:
- Contracts frozen as 1.0.0 (PR #66, tag `contracts-v1.0`, 4 Dec), so the freeze is no longer listed as a need. The
  store's second-write rules (`docs/architecture/store.md`) are on slide 3.
- Sathwik's line says "on the frozen contracts 1.0.0".
- Slide 4 uses Hansika's STATUS of Fri 4 Dec: spikes S1-S4 DONE, S5 deferred, evidence builder PLANNED. The Intake agent
  is a STUB, merged in PR #65.
- The `make doctor` matrix is five of five rows (PR #60), so it is no longer listed as a need.
- Every test count was re-measured on 4 Dec on `integration` at `36a09a3`: `make check` 2162 passed and 4 xfailed; web 59
  (T-UI-01..15); ingestion 159. Every other folder count was unchanged. With the two tests PR #69 adds (T-SCR-99, T-CR-07)
  the slides show scoring 147, identity/fact 109 and `make check` 2164. Figures that only an owner measured (coverage,
  spike results) are quoted from their file with its date.

Owner check (Fri 4 Dec): Nikhil (slides 1, 2, 3, 8), Hansika (slide 4) and Sathwik (slide 5): correct, no change. Saket
(slide 6): two lines replaced exactly as sent (LLM layer status; what the CAM verifier does); nothing else on slide 6 says
the prompt registry works.

## Who presents what
Proposal (Nikhil decides). Presenters follow the outline's "Input from" column; each owner answers questions on their part.
| Slide | Presenter |
|---|---|
| 1 The problem and what Saakshya is | Nikhil |
| 2 Architecture in one picture | Nikhil |
| 3 Contracts and the store | Nikhil |
| 4 Ingestion and evidence | Hansika |
| 5 Finance, fraud design and scorecard | Sathwik (finance, fraud design), then Rishith (scorecard) |
| 6 Policy, LLM layer and CAM verifier | Saket |
| 7 API, officer UI and walking skeleton | Rishith (API, UI), then Nikhil (orchestrator) |
| 8 Status, next week, needs | Nikhil |
Likely judge questions and short answers: `outline_week1.md`, last section.
