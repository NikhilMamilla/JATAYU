# Sathwik's spikes (throwaway experiments)

Spikes are time-boxed experiments. They are never imported by `src/` and are not in coverage.
Each spike ends with a written verdict in `docs/architecture/finance/spike_verdicts.md`.

Run every spike inside the dev container from the repo root:

```
docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/<spike>/<file>.py
```

| Spike | Folder | Question | Status |
|---|---|---|---|
| F1 Decimal and paise | `f1_decimal/` | Do ints + Decimal give exact, repeatable money maths, and what rounding rules follow? | DONE (parts 1 and 2) |
| F2 Cycle search | `f2_cycles/` | networkx `simple_cycles(length_bound=)` vs own budgeted DFS | DONE: own DFS |
| F3 Fuzzy matching | `f3_party_match/` | difflib/token-set thresholds for EXACT/POSSIBLE | DONE: v2 canonical names, EXACT = identical; re-measured on generator names 3 Dec (`f3_generator_names.py`) |
| F4 Narration rules | `f4_narration/` | precision/recall of regex rule lists, false-friend traps | DONE: 144 strings, 7 rules; re-measured on generator narrations 3 Dec (`f4_generator_vocab.py`) |
| F5 Period maths | `f5_periods/` | Indian FY, quarters, QRMP, partial months | DONE: `src/saakshya/kernel/finance/periods.py` (no spike folder needed) |
| Scenario dry run | `dryrun/` | Does the kernel give the hand-derived values on Nikhil's synthetic A, B, C (seed 1)? | DONE 3 Dec: 76 rows, 0 mismatches after fix F-DR-1; rerun 3 Dec on contracts 0.2.3 and the page-1 generator: 0 mismatches, table unchanged (`docs/architecture/finance/scenario_dryrun.md`) |

Machine details: [ENV.md](ENV.md).
