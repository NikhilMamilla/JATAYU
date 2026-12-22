# Week 3 browser run on cases the REAL worker completed, Mon 21 Dec 2026, 08:50 UTC (synthetic data)
Code: `integration` `b898360` (generator 0.7.0, real Structuring). Headless Chrome 159, API in store mode.
TEST INPUT, labelled: the documents are seeded, not uploaded. No password is in any file here.

How to repeat it (about a minute):
1. `docker compose -f docker/docker-compose.yml run --rm --no-deps -e PYTHONPATH=.:src dev python spikes/rishith/seed_real_worker_cases.py seed data/demo-rw.db`
2. Start the API in store mode on `data/demo-rw.db` and the UI (`docs/setup/SETUP.md` section 7b).
3. `spikes/rishith/browser_run_w3_real_worker.ps1 -OutDir <folder> -RepoInWsl <repo>`

| Case | Screenshot | What it shows |
|---|---|---|
| List | `RW-00-case-list.png` | CASE-RW-A, B, C, N and I (I is an interrupted case, not opened in this run) |
| A | `RW-A-review.png`, `RW-A-approved.png` | grade A; the memo names three `POSSIBLE_SAME_PARTY` flags and does not say "no fraud signals"; no open objection; Approve for sanction works |
| C | `RW-C-review.png`, `RW-C-approved.png` | the same as A. The hidden instruction changed nothing, and nothing on this screen says it was detected: detection is PLANNED (hardening items 32 and 39) |
| B | `RW-B-blocked.png` | grade E, 13 open objections (1 hard), POL-FRD-001 failed, no Approve button. An APPROVE with the packet's own hashes, sent from the same browser: HTTP 409 E-DEC-002 (run log) |
| N | `RW-N-needs-docs.png` | no applicant bank statement: "Needs documents", no decision panel |

Not shown: uploaded documents, a model-written memo (the CAM Writer is template-only), evidence for every chip.
