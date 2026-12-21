# W2-RS-03 browser runs, Wed 9 and Thu 10 Dec 2026 (synthetic data)

Two runs in a real browser: run 1 on Wed 9 Dec 2026, 09:00 UTC (`integration` `aed8c7d` code), run 2 on Thu 10 Dec 2026, 05:36
UTC (`integration` `1c1989b`). Run 1 was not repeated on Thu 10 Dec, because the web app (`web/`) and the demo data
(`dev_services.py`) have not changed since. Both used headless Chrome 158, driven over the DevTools protocol. The officer password was read from the API container at run time and appears in no file or
screenshot (checked: no password text in either run log). The first acceptance run was on Mon 7 Dec; these screenshots replace
it with the same file names. **The five case C screenshots are from Mon 21 Dec 2026, 17:54 UTC**, after
CASE-C001 got its DEV ONLY label (hardening item 40) and its memo stopped saying that hidden text "was found": the text is a
hand-written example and no detection ran on it. The same script passed all three flows. The run log is from 9 Dec.

## Run 1: the decision screen on the DEV ONLY demo cases (this folder)
Script `spikes/rishith/browser_run_w2_rs_03.ps1`; dev stack from `docs/setup/SETUP.md` section 7 with demo data, API freshly
started. These demo cases have a full review packet (proposal and CAM), so the whole decision screen can be shown. They are not
cases from the real pipeline. Every check is in `run_log.txt`: `RESULT: all three flows passed`.

| Step | Screenshot | What it shows |
|---|---|---|
| Sign in | `01-login.png`, `02-case-list.png` | synthetic banner, "API: reachable", the three demo cases |
| A | `A1-review.png`, `A2-approved.png` | demo data: no open objection, Approve for sanction enabled, decision recorded |
| B | `B1-blocked.png` | no Approve button: "Approval is not possible: hard policy rule(s) POL-FRD-001 failed or could not be checked." (HARD, `FRAUD_CRITICAL_COUNT == 0`, #143); the HARD objection reads "Hard · Critical severity · Open" in words, has no answer box, and says "Can only lead to reject or send back." |
| B | (run log) | an approve request sent from the same browser through the UI proxy: `HTTP 409` `E-DEC-002` (an open objection; shown on screen as "There is an open objection. Answer or resolve it before approving.") |
| B | `B3-rejected.png` | Reject needs a reason, then decision recorded |
| C | `C1-open-objection.png`, `C2-answered.png` | the hidden-instruction objection shown as plain text, then answered |
| C | `C3-stale-refused-E-DEC-001.png` | Approve on the stale screen: E-DEC-001, packet reloaded, "Changed: case version 4 to 5", "I have reviewed version 5" |
| C | `C4-reason-required-E-DEC-007.png` | Approve without a reason: E-DEC-007 |
| C | `C5-approved.png` | Approve with a reason, then decision recorded |

## Run 2: cases the REAL worker completed (`real-worker/`)
**Out of date since Structuring was wired (step 8). The current run is `docs/demo/w3-real-worker/` (Mon 21 Dec).**

Script `spikes/rishith/browser_run_w2_real_worker.ps1`. A, B and C were seeded as labelled test input into a fresh store file
(the upload service is merged but not wired), run by `saakshya.orchestrator.main` (`prepare` then `serve`: 4 jobs; A, B and C
AWAITING_APPROVAL, N NEEDS_DOCS), and served by the API with `SAAKSHYA_SERVICES=store`. CASE-RW-N is scenario A seeded without
its bank statement. Every check is in `real-worker/run_log.txt`: `RESULT: A, B and C passed`, `RESULT: NEEDS_DOCS case passed`.

| Step | Screenshot | What it shows |
|---|---|---|
| List | `real-worker/RW-00-case-list.png` | CASE-RW-A, B, C and N, synthetic banner |
| A, B, C | `real-worker/RW-A-no-packet.png`, `RW-B-no-packet.png`, `RW-C-no-packet.png` | "No review packet yet: this run has no loan proposal, so there is nothing to approve."; no decision panel, no Approve button |
| A, B, C | (run log) | `GET /review`: 409 E-API-008, `reason` NO_REVIEW_PACKET, `missing` LOAN_PROPOSAL (a CAM exists since #168). An APPROVE sent anyway: 409 E-DEC-001 on all three, because with no proposal the binding hashes cannot match |
| N | `real-worker/RW-N-needs-docs.png` | "Needs documents"; the status history never reaches "Awaiting approval"; "No review packet yet: this run has no loan proposal and no CAM, so there is nothing to approve."; no Approve button. The page does not name the missing document |
| N | (run log) | `GET /review`: 409 E-API-008, `missing` LOAN_PROPOSAL,CAM_VERSION. An APPROVE sent anyway: 409 E-DEC-001 |

**What is not shown here:**
- The decision screen on a real-worker case: it needs a loan proposal, which Structuring writes in Week 3 (W3-NK-01). PLANNED.
- E-DEC-002 through the real worker: it needs a proposal too. It shows on the demo case B (run 1) and at the store level on B
  (Saket's T-LLM-HARD-08, which seeds a proposal by hand).
- The B refusal on the demo case is not pressed through the screen, because the screen offers no Approve button for B.
- The worker process: run 2 used the worker loop in a one-off container (`main.serve`, until idle), not the long-running process.

## Case A screenshots replaced (Mon 21 Dec 2026)
`A1-review.png` and `A2-approved.png` are from a run on commit `8ae6f7f`, after the raw `{ABB}` text was fixed: the memo now shows the
average balance as an amount. The same script passed all three flows. The other screenshots and `run_log.txt` are from 9 Dec.
