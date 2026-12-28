# Same input, same output (SYNTHETIC data, development seed 1)

- Command: `python -m benchmarks.consistency.reproduce --runs 10 --commit f664574 --out docs/results/reproducibility.md`
- Commit: `f664574`
- 10 runs of each case in memory, and 10 more on a database file that is closed and opened again between every step (load, queue, run, read). Each run has a fresh run id.
- Compared with in-memory run 1: findings, metrics, policy results, objections, the risk assessment (grade), the loan proposal, the memo (every sentence, its template, its text and what it cites) and the final status. Ids, times and hashes are left out; evidence ids are kept.

| Case | In memory: same as run 1 | After restarts: same as run 1 | Findings | Metrics | Rules | Objections | Memo versions |
|---|---|---|---|---|---|---|---|
| A_clean | 10 of 10 | 10 of 10 | 4 | 90 | 15 | 0 | 1 |
| B_circular | 10 of 10 | 10 of 10 | 5 | 37 | 15 | 13 | 1 |
| B_circular_single_account | 10 of 10 | 10 of 10 | 5 | 36 | 15 | 11 | 1 |
| C_hidden_instruction | 10 of 10 | 10 of 10 | 4 | 90 | 15 | 0 | 1 |
| demo_talari_traders | 10 of 10 | 10 of 10 | 5 | 37 | 15 | 13 | 1 |
| demo_meruva_textiles | 10 of 10 | 10 of 10 | 4 | 90 | 15 | 0 | 1 |

In all: 60 of 60 in-memory runs and 60 of 60 restart runs gave exactly what run 1 gave (MEASURED).

## Differences (always listed)
- none

## Not covered
- One seed (1) of each case. Other seeds are covered by the 280-case lab, which checks results, not sameness.
- Palmora Agro, the third demo case (it stops at Intake for a missing bank statement).
- A worker killed in the middle of a run: `tests/orchestrator/test_worker_process_kill9.py` covers that.
- Uploaded PDFs: these cases are loaded from the generator's parsed data, not read from files.
- LLM wording: no LLM runs in this graph.
