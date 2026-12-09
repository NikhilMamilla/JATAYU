# Week 2 demo clip (W2-RS-06), Mon 7 Dec 2026 (synthetic data, DEV ONLY demo cases)

`demo_clip.gif` is the Week 2 demo clip for the mentor deck: 14 frames, about 50 seconds, looping.

**How it was made**
- It is built **frame by frame from a real browser run**. It is not a screen recording.
- The run: `spikes/rishith/browser_run_w2_rs_03.ps1` drove headless Chrome 158 through the decision screen for A, B and C.
  - Stack: the dev stack with demo data, on `integration` `f07742f`, Mon 7 Dec 2026, 13:05 UTC.
  - Result: `RESULT: all three flows passed`. Every check is in `run_log.txt` next to this file.
- Assembly: `spikes/rishith/build_demo_clip.py`, with Pillow from the dev image (no new dependency).
  - Each frame is one checked step. A caption band says what the step shows.
  - The first card names the run (date and browser), and the last card quotes its RESULT line.
  - The build refuses a run that did not pass or is missing a screenshot.
- The officer password was read from the API container at run time. It appears in no frame, file or log here (checked: 0 matches).

| Frames | What they show |
|---|---|
| Card, sign in, case list | The synthetic-data banner and the three demo cases |
| A | No open objection, so Approve for sanction is enabled; the decision is recorded |
| B | The hard rule POL-FRD-001 failed (HARD, `FRAUD_CRITICAL_COUNT == 0`; Saket's real rule, #143, which the dev demo data now also uses), so there is no Approve button. This clip (7 Dec) predates #143, so its frames show the old demo-data rule id; it is recorded again in the Fri 11 Dec browser run. An approve sent anyway gets `HTTP 409 E-DEC-002`: a text card quoting `run_log.txt`, because the screen has no button to press. Reject with a reason is recorded. |
| C | The hidden instruction is shown as plain text in an objection and answered. Approve on the stale screen gets E-DEC-001 with "Changed: case version 4 to 5". Approve without a reason gets E-DEC-007. With a reason, the decision is recorded. |
| Card | The RESULT line |

**What it does not show**
- The cases are DEV ONLY in-memory demo data, not cases from the real store or the real worker (that is W2-RS-05, #121).
- No screen recording or voice-over. If the mentor slot needs a video, record the same three flows by hand with a screen recorder. This clip is the fallback.

**Rebuild**, after a fresh browser run into `<frames dir>`:
```
docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_demo_clip.py <frames dir> docs/demo/w2-rs-06/demo_clip.gif
```
