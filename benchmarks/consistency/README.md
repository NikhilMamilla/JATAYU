# Consistency benchmark (5-run check): WORKING (15 Dec 2026, W2-SW-11)

Owner: Sathwik. Design: `docs/architecture/benchmarks/benchmark_design.md` section 6.

```bash
python -m benchmarks.consistency.run --seed 1 --runs 5 --out <file>
```

What it does (`run.py`):
1. It runs the same case N times (default 5), each in a fresh in-memory store with a fresh run id and the same inputs. Development seeds only; hold-out seeds are refused.
2. It compares every later run with run 1:
   - finding ids, codes, severities and cited evidence ids;
   - metric ids, codes, periods, values and statuses;
   - policy results (rule, outcome, value shown);
   - the final case status.
3. It reports the share of cases identical across all runs and lists every difference.

Measured on 15 Dec 2026 (generator 0.6.0, seed 1 of A, B, B-single and C): 4/4 cases identical across 5 runs. No LLM runs in the graph today, so there is no wording to exclude. When one does, only claim ids and placeholder values are compared, not wording.

The deck's target (at least 95 % consistency) is a proposed target, not a result. A `make` target for this is a request to Nikhil (he owns the Makefile), not something added here.
