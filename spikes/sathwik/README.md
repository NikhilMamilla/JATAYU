# Sathwik's spikes (throwaway experiments)

Spikes are time-boxed experiments. They are never imported by `src/` and are not in coverage.
Each spike ends with a written verdict in `docs/architecture/finance/spike_verdicts.md`.

Run every spike inside the dev container from the repo root:

```
docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/<spike>/<file>.py
```

| Spike | Folder | Question | Status |
|---|---|---|---|
| F1 Decimal and paise | `f1_decimal/` | Do ints + Decimal give exact, repeatable money maths, and what rounding rules follow? | IN PROGRESS (part 1 on 1 Dec; inverse-formula grid needs `emi_amort`, Wed 2 Dec) |
| F2 Cycle search | `f2_cycles/` | networkx `simple_cycles(length_bound=)` vs own budgeted DFS | PLANNED (Fri 4 Dec) |
| F3 Fuzzy matching | `f3_party_match/` | difflib/token-set thresholds for EXACT/POSSIBLE | PLANNED |
| F4 Narration rules | `f4_narration/` | precision/recall of regex rule lists, false-friend traps | PLANNED |
| F5 Period maths | `f5_periods/` | Indian FY, quarters, QRMP, partial months | PLANNED (Fri 4 Dec) |

Machine details: [ENV.md](ENV.md).
