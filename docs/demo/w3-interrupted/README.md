# Interrupted case in a browser, Mon 21 Dec 2026, 08:50 UTC (synthetic data)
Headless Chrome 159, API in store mode, web and API code of commit `af20397`. CASE-RW-I is scenario A, seeded (not uploaded); its
worker went silent and the real sweep (`jobs.sweep_abandoned`) moved it to INTERRUPTED. No password is in any file here.
- `RW-I-interrupted.png`: the Interrupted chip and box have their own style, no decision panel, no Approve button.
- `RW-I-run-again.png`: after "Run the analysis again" the API queued run 2 and the button is disabled.

**Known limit, seen after this run:** the real worker then ran run 2 and it stopped at "Needs documents". The parsed records belong
to one run and the seeded ones exist only for run 1. For uploaded documents the worker ingests again for each run; that was not
run here.
