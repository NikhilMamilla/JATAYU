# W3-RS-02 evidence viewer: browser run

DEV ONLY demo stack (SETUP section 7, `SAAKSHYA_DEMO_DATA=1`), synthetic data. Driver:
`spikes/rishith/browser_run_w3_evidence.ps1` (headless Chrome over the DevTools protocol). The one-time dev password
is read from the API container log at run time and is in no file here.

| File | What it shows |
|---|---|
| `EV-01-memo-chip-evidence.png` | officer1 on CASE-A001 clicks the first memo chip; the panel shows the document, page and row, kind, how it was read, confidence ("Not recorded"), the run, and the excerpt as plain text |
| `EV-02-second-chip-evidence.png` | a chip with another evidence id replaces the row in the panel |
| `run_log.txt` | every check of the run; last line `RESULT: evidence viewer passed` |

In dev mode no document is stored, so every excerpt is the line "DEV ONLY demo evidence: no document is stored in dev
mode." and the document id is `<case>-DOC-DEMO`. Dev services return a row only for an id that the case's own review
packet cites; any other id is 404, as with the store.

Not shown in the browser: the 404, error and retry states, and a hostile excerpt. These are covered by vitest
T-UI-41..47 and by the API tests T-API-131..136 (the store-backed test seeds a real evidence row).

## Run on `integration` (Mon 21 Dec 2026, 05:14 UTC)
The same script passed on `integration` `65f2065`, DEV ONLY demo data: `run_log_integration_case_a.txt` (CASE-A001) and `run_log_integration_case_b.txt` (CASE-B001). The screenshots here are still from the earlier run.
