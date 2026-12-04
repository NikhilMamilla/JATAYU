# Consistency benchmark (5-run check): PLANNED for Week 4

Owner: Sathwik. Design: `docs/architecture/benchmarks/benchmark_design.md` section 6.

What it will do:
1. Run the same case 5 times with fresh run ids and the same inputs (development seeds only).
2. Compare, run against run: finding codes, severities and cited transaction ids; metric codes, periods and values; CAM claim ids and placeholder values (not the LLM's wording).
3. Report the share of cases identical across all 5 runs, and list every difference.

Deterministic parts (kernel metrics, detector findings) must be identical in 5 out of 5 runs. The deck's target (>= 95 % consistency) is a proposed target, not a result.
A `make` target for this is a request to Nikhil (he owns the Makefile), not something added here.
