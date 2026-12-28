# Final runs of the build: 280 lab cases and 14 independent cases

Run on Mon 28 Dec 2026 by Sathwik, on `integration` at `82e7af97b85b13f1efe714fd0fe4cb0ba9e8a284`, after the last
merge (#454). Both sets ran on this one commit, one after the other, on the demo laptop with none of our other
programs running (three containers of an unrelated project stayed up).
All data is made up. These are measured on synthetic and constructed cases, not real-world accuracy.

## The 280 lab cases (our own generator)

```bash
python -m synthetic.lab.measure run data/lab-final 0 2     # and, at the same time, shard 1 of 2
python -m synthetic.lab.measure report data/lab-final
```

40 cases for each of the seven choices, seeds 9001 to 9040, the same seeds as the measurement of 25 December
2026 (`docs/results/known_misses.md`). Each case went through the real upload, the real worker and all
eight agents, in a database of its own. Started 13:14 IST, all 280 done at 13:45 IST (two shards side by side).

**240 of 240 tricks caught, 40 of 40 honest businesses left alone. No case timed out.**

| Choice | Right | Caught by | Grades |
|---|---|---|---|
| Honest business | 40 of 40 left alone | | 40 A |
| Circle | 40 of 40 | `CIRCULAR_TRADING` | 35 D, 5 E |
| Pay a friend and get it back | 40 of 40 | `ROUND_TRIPPING` | 32 D, 8 A |
| Report less to GST | 40 of 40 | `GST_BANK_MISMATCH` | 40 D |
| Another company's paper | 40 of 40 | `KYC_IDENTITY_MISMATCH` (33), `UDYAM_INVALID` (the 7 Udyam papers) | 33 E, 7 A |
| Changed number in the bank statement | 40 of 40 | `BALANCE_BREAK` | 40 A |
| Hidden sentence | 40 of 40 | `HIDDEN_TEXT` and `CHK_SCAN_SIGNAL` | 40 A |

- Every case ended in `AWAITING_APPROVAL`: none was approved by the app. "Caught" means the finding or objection of
  that trick is on the case. It does not mean the loan is stopped: an officer decides.
- No honest business got a HIGH or CRITICAL finding.
- Time per case: median 12 s, longest 20 s.
- The grade A cases among the caught tricks (8 returned payments, 7 swapped Udyam papers, all changed numbers and
  hidden sentences) carry the finding, but it does not move the risk grade. This is the same as on 25 December.

### Compared with earlier runs of the same 280 cases

| Run | Commit | Tricks caught | Honest left alone | Misses |
|---|---|---|---|---|
| 25 Dec 2026 (in `known_misses.md`) | `dfe750a` | 236 of 240 | 40 of 40 | 4, all bank statements not read within 120 s on a slow laptop |
| 27 Dec 2026, a check before the night build (not published before) | `496c24b` | 240 of 240 | 40 of 40 | none |
| **28 Dec 2026, final** | `82e7af9` | **240 of 240** | **40 of 40** | **none** |

The final run gave exactly what the 27 December check gave, case by case: the same verdict, status, grade, the
codes that caught it and the findings, for all 280 cases. The four misses of 25 December were time limits on a
loaded laptop, not detection misses; on a free laptop they did not come back. This does not prove they cannot come
back on a slower machine.

## The 14 independent cases (separate drawing code)

```bash
python -m benchmarks.independent.run run data/independent-final
python -m benchmarks.independent.run report data/independent-final 82e7af9 \
    docs/results/independent_benchmark_run3.md benchmarks/independent/notes_run3.md
```

Run right after the 280 cases on the same commit, in 2 min 41 s. Report: `docs/results/independent_benchmark_run3.md`.

**12 of 14 right**, the same as run 2 on every case.

| Run | Commit | Right | What changed |
|---|---|---|---|
| 1 | `1fb73e5` | 11 of 13 scored, S2 pending | H4 ended in `AGENT_FAILED` (Policy bug) |
| 2 | `6dc8318` | 12 of 14 | H4 finishes after #443; S2 scored after #442 |
| **3, final** | `82e7af9` | **12 of 14** | nothing |

The two misses are the same as in runs 1 and 2:

- C2, one bank row deleted: the statement is refused (`E-ING-004`), not flagged as changed.
- C3, one credit raised with every later balance recomputed: missed, as written down before run 1. The statement
  adds up everywhere.

## Limits

- The 280 cases come from our own generator, and our detectors were built against it. 240 of 240 says the app
  finds the tricks it was built to find, in the forms the generator makes. It does not measure other forms.
- The 14 independent cases are drawn by separate code, but by the same team, and 14 is a small sample.
- Neither set is real-world accuracy.
