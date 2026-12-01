# Requests to Nikhil (files Sathwik does not own)
Each request: exact change, reason, status. Contract changes are in `docs/contracts/requests/CCR-003-finance-recon.md`; this file is for everything else.

| # | Date | File | Exact change | Reason | Status |
|---|---|---|---|---|---|
| 1 | 1 Dec | `config/app.yaml` | Add the `recon:` and `cashflow:` sections listed in CCR-003 item 11; replace `graph.reconcile_tolerance_pct: 10` with `recon.tolerance_bp: 1000` | detector parameters must come from config, not magic numbers; single tolerance source (ISSUE-2) | OPEN |
| 2 | 1 Dec | `tests/contracts/` (new test) | Extend the determinism guard repo-wide: fail if `import random`, `import time`, `import pandas` or `datetime.now` / `date.today` appear anywhere in `src/saakshya/kernel/`. I added the same guard for `kernel/finance` and `kernel/recon` only (`tests/finance/test_kernel_guards.py`), because the other kernel packages are not mine | architecture 5.1: kernel has no clock and must be deterministic | OPEN |
| 3 | 1 Dec | `synthetic/scenarios` (generator) | Scenario B "circular" includes the bank statements of the related entities so that a 3+ hop cycle is visible (CCR-003 ISSUE-1); labels list the T ids on every cycle edge | a single-account case cannot contain a cycle longer than 2 | OPEN |
