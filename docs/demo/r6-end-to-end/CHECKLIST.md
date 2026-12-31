# R6: end to end in a real browser

**Run 1 (trial).** Thu 31 Dec 2026, 19:58 to 20:06 IST. Synthetic data only. Rishith.

| | |
|---|---|
| Machine | Rishith's laptop (not the demo laptop) |
| Browser | Chrome, headless, driven over its debugging port, console and policy reports recorded for the whole walk |
| Version walked | `c1e89b5d39a952f53b9b117ae16c8904562a9f6d`: a local tree, never pushed, of `main` at `539be2bb4d063f37fac26b4b1cbe5fa5fb7367db` with these merged in (merge commits): R2 `533e5cca4242aa1bc2c29a751c6da2049c8098c9` (#474), R3 `6add33a9577bcd9d544d6722ba8042d34a8c1b80` (#479), R4 `5b37bdbc590bab6c2ceb5bbbb7317686f96a06c7` (#480), R5 `0cc777219113ef5be82345669388de78c3395f7d` (#483) |
| Demo | `bash spikes/rishith/demo_live.sh up`, a new database `data/demo-live-20261231-142514.db`, after a Docker and WSL restart |
| Screenshots | outside the repo: `Documents\Saakshya R6 walk 2026-12-31\` on that laptop (16 pictures, the step log and the console log) |

## The main flow

| # | Step | Result | What was seen | Screenshot |
|---|---|---|---|---|
| 1 | Sign in (officer1) | PASS | lands on `/cases` | 02-signed-in |
| 2 | New case | PASS | "Vemora Prints" created as `CASE-CC11781800`, the upload page opens | 04-after-create |
| 3 | Upload | PASS | files 1 to 7 into their 7 slots, each "Uploaded"; bank account details typed | 05-uploaded |
| 4 | Start analysis | PASS | opens the step-by-step view | 06-started |
| 5 | Wait | PASS | the real worker finished in 15 s: `AWAITING_APPROVAL` | none |
| 6 | Review | PASS | tabs Summary, Rules, Memo, Objections 0, Documents, Tools, History | 07-review |
| 7 | Objection answered | PASS | on the seeded fraud case (the new case had none): "CRITICAL SEVERITY · ANSWERED" with the typed answer; tab 14 to 13 | 08-objection-answered |
| 8 | Approve | PASS | officer2 (officer1 opened the case): Approve, then "Yes, sign and approve"; status `APPROVED` | 11-are-you-sure, 12-approved |
| 9 | Sanctions | PASS | "Vemora Prints" is listed | 13-sanctions |
| 10 | Certificate | PASS | "All four checks match. 1 thing was not checked: see the box below.", 4 Matches, 0 Does not match | 14-certificate |
| 11 | Sign out | PASS | Your account menu, then Sign out: `/login`, no token left in the tab, the old token gets 401 | 15-signed-out |

## The other cases

| # | Step | Result | What was seen | Screenshot |
|---|---|---|---|---|
| 12 | Fraud case is blocked | PASS | Talari Traders: 14 objections, no Approve button, also after an answer; a hand-made approve request as officer2 gets **409 E-DEC-002** from the server | 09-fraud-blocked-screen |
| 13 | Wrong password | PASS | "The username or password is not correct. Code E-AUTH-001", stays on `/login` | 01-wrong-password |
| 14 | Analyst tries to approve | PASS | no Approve button; a hand-made approve request as analyst1 gets **403 E-AUTH-003** from the server | 10-analyst |

## Console and security policy (R4)

The security policy (R4) is on the **API replies only**. The web page itself has none yet (it is sent by the Vite dev server). Never say the page has it.

- In the whole walk, and in a sweep as admin1 over 18 screens (desk, cases, engine, results, try, sanctions, settings, audit, new case, case, steps, log, memo, report, certificate, upload, compare, an unknown page), the document viewer (a page picture shown), the theme switch both ways, read-aloud, and printing (certificate 1 A4 page, case report 2):
  - **0 security policy errors.**
- Other console lines, all explained:
  - the network errors of the refusals the walk asked for on purpose (401, 403, 409);
  - one 404 from a test request of mine to a route that does not exist;
  - Chrome's notes that the walk moved between pages by script;
  - one form-field naming hint.

## Not covered

- **Not run on merged `main`, and not on the demo laptop.** To do by Sun 3 Jan: repeat the walk on `main` after #474, #479, #480 and #483 are merged, and run it on Sathwik's laptop twice. Add each as a new run here.
- The objection answered was on the fraud case, because the uploaded case had none. Answering it does not unblock that case, which is right.
- The uploaded case was approved here as a test of the flow. In the live demo, never call an uploaded case approvable.
