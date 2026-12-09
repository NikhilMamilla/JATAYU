# Week 2 demo clip (W2-RS-06), rebuilt Wed 9 Dec 2026 (synthetic data, DEV ONLY demo cases)

`demo_clip.gif` is the Week 2 demo clip for the mentor deck: 14 frames, 50.2 s, looping.

**How it was made**
- It is built **frame by frame from a real browser run**. It is not a screen recording.
- The run: `spikes/rishith/browser_run_w2_rs_03.ps1` drove headless Chrome 158 through the decision screen for A, B and C.
  - Stack: the dev stack with demo data, on `integration` `aed8c7d` code, Wed 9 Dec 2026, 09:00 UTC.
  - Result: `RESULT: all three flows passed`. Every check is in `run_log.txt` next to this file.
- Assembly: `spikes/rishith/build_demo_clip.py`, with Pillow from the dev image (no new dependency).
  - Each frame is one checked step. A caption band says what the step shows.
  - The first card names the run (date and browser), and the last card quotes its RESULT line.
  - The build refuses a run that did not pass or is missing a screenshot.
- The officer password was read from the API container at run time. It appears in no frame, file or log here.
- It replaces the clip of Mon 7 Dec, whose B frames still showed the old demo-data rule id.

| Frames | What they show |
|---|---|
| Card, sign in, case list | The synthetic-data banner and the three demo cases |
| A | Demo data: no open objection, so Approve for sanction is enabled; the decision is recorded |
| B | The hard rule POL-FRD-001 failed (HARD, `FRAUD_CRITICAL_COUNT == 0`, #143), so there is no Approve button. An approve sent anyway gets `HTTP 409 E-DEC-002` (an open objection): a text card quoting `run_log.txt`, because the screen has no button to press. Reject with a reason is recorded. |
| C | The hidden instruction is shown as plain text in an objection and answered. Approve on the stale screen gets E-DEC-001 with "Changed: case version 4 to 5". Approve without a reason gets E-DEC-007. With a reason, the decision is recorded. |
| Card | The RESULT line |

**What it does not show**
- The cases are DEV ONLY in-memory demo data with a full review packet. They are not cases from the real worker.
- Through the real worker today, A, B and C have no review packet (no loan proposal until Structuring, Week 3), the page says
  so, and an APPROVE is refused with E-DEC-001 on all three. That run is in `docs/demo/w2-rs-03/real-worker/`.
- No screen recording or voice-over. If the mentor slot needs a video, record the same three flows by hand with a screen
  recorder. This clip is the fallback.

**Rebuild**, after a fresh browser run into `<frames dir>`:
```
docker compose -f docker/docker-compose.yml run --rm -T dev python spikes/rishith/build_demo_clip.py <frames dir> docs/demo/w2-rs-06/demo_clip.gif
```
