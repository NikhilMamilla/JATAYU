# W2-RS-03 browser run, Mon 7 Dec 2026 (synthetic data, DEV ONLY demo cases)

This is the acceptance run of the decision screen in a real browser. It used headless Chrome 158, driven over the DevTools protocol by `spikes/rishith/browser_run_w2_rs_03.ps1`. The stack was the dev one from `docs/setup/SETUP.md` section 7, with demo data and the API freshly started. Every check and its result are in `run_log.txt`. The officer password was read from the API container at run time and appears in no file or screenshot.

| Step | Screenshot | What it shows |
|---|---|---|
| Sign in | `01-login.png`, `02-case-list.png` | synthetic banner, "API: reachable", the three demo cases |
| A | `A1-review.png`, `A2-approved.png` | no open objection, Approve for sanction enabled, decision recorded |
| B | `B1-blocked.png` | no Approve button: hard rule POL-FRD-001 failed (HARD, `FRAUD_CRITICAL_COUNT == 0`, #143). This screenshot (7 Dec) predates #143 and shows the old demo-data rule id; it is re-taken in the Fri 11 Dec browser run; HARD objection "Can only lead to reject or send back." |
| B | (run log) | an approve request sent from the same browser through the UI proxy: `HTTP 409` `E-DEC-002` |
| B | `B3-rejected.png` | Reject needs a reason, then decision recorded |
| C | `C1-open-objection.png`, `C2-answered.png` | the hidden-instruction objection shown as plain text, then answered |
| C | `C3-stale-refused-E-DEC-001.png` | Approve on the stale screen: E-DEC-001, packet reloaded, "Changed: case version 4 to 5", "I have reviewed version 5" |
| C | `C4-reason-required-E-DEC-007.png` | Approve without a reason: E-DEC-007 |
| C | `C5-approved.png` | Approve with a reason, then decision recorded |

**What is not shown here:**
- The cases are DEV ONLY in-memory data, not the real store or the real worker (that is W2-RS-05).
- The B refusal is not pressed through the screen, because the screen offers no Approve button for B.
- The page header now follows the reloaded case version as well (vitest T-UI-34); this was a cosmetic gap seen in the first run and fixed before these screenshots were taken.
