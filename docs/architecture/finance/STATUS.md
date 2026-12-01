# Finance / Recon / Fraud / Benchmarks: STATUS
Owner: Sathwik. Status values: DONE / STUB / PLANNED / BLOCKED / CUT. "DONE" means implemented and tested, with evidence.
Last updated: Tue 1 Dec 2026.

## Week 1 items
| Item | Due | Status | Evidence |
|---|---|---|---|
| Phase A: repo, branch, `make doctor`, `make check` | Tue 1 Dec | DONE | branch `feat/sathwik-finance-fraud`; doctor "ALL PINNED PACKAGES MATCH", `uv.lock sha256 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`; check: ruff/mypy/import-linter green, 3 passed |
| `spikes/sathwik/ENV.md` (machine + Docker GPU test) | Tue 1 Dec | DONE | GPU test works in Docker (RTX 3050 Ti, 4 GB VRAM) |
| CCR-003 (with ISSUE-1, ISSUE-2) | Tue 1 Dec 20:00 | DONE (draft sent; awaiting Nikhil's decisions) | `docs/contracts/requests/CCR-003-finance-recon.md` |
| `kernel/finance/numeric.py` | Wed 2 Dec | DONE (1 Dec) | 102 finance tests passed; 100 % line and branch coverage on `numeric.py` (166 stmts, 50 branches) |
| Spike F1 part 1 (float vs int/Decimal, `Decimal ** n` cost) | Wed 2 Dec | DONE (1 Dec) | `spike_verdicts.md` F1: exact Fraction chosen for amortisation |
| `emi_amort`, `max_principal_for_emi` + hand-verified tests | Wed 2 Dec | PLANNED | |
| v0.1 gap list (CCR-003 section 14) | Wed 2 Dec evening | PLANNED | waits for contracts v0.1 |
| Finance design note | Thu 3 Dec (Checkpoint 1) | PLANNED | |
| Recon design note | Fri 4 Dec draft, Sat 5 Dec final | PLANNED | |
| Cash-Flow design note + first calculators | Sat 5 Dec (Checkpoint 2) | PLANNED | |
| Spike F2 cycle search | Fri 4 Dec | PLANNED | |
| Spikes F3, F4, F5 | Fri-Sun | PLANNED | |
| Benchmark design + scoring function | Sat-Sun | PLANNED | |
| Agent stubs (after contracts v1.0) | Sun 6 Dec | PLANNED | |
| Week 1 report | Sun 6 Dec | PLANNED | |

## Modules
| File | Status | Evidence |
|---|---|---|
| `src/saakshya/kernel/finance/numeric.py` | DONE | `tests/finance/test_numeric.py` (T-NUM-01..28, P-NUM-01..06), 100 % line+branch |
| `src/saakshya/kernel/finance/amortisation.py` | PLANNED | |
| `src/saakshya/kernel/finance/registry.py` | PLANNED | |
| `src/saakshya/kernel/finance/cashflow.py` | PLANNED (needs contracts v0.1) | |
| `src/saakshya/kernel/finance/periods.py` | PLANNED (spike F5) | |
| `src/saakshya/kernel/recon/*` | PLANNED (Week 2 code; design Fri/Sat) | |
| `src/saakshya/agents/cash_flow/agent.py` | PLANNED (stub after v1.0) | |
| `src/saakshya/agents/fraud/agent.py` | PLANNED (stub after v1.0) | |
| `benchmarks/accuracy/scoring.py` | PLANNED | |
| `tests/finance/test_kernel_guards.py` (no random/time/pandas/now in kernel/finance + recon) | DONE | T-GUARD-01..03 pass; repo-wide version requested (REQUESTS_TO_NIKHIL #2) |

## Spikes
| Spike | Status | Verdict |
|---|---|---|
| F1 Decimal and paise | part 1 DONE, part 2 PLANNED (Wed 2 Dec) | float and 50-digit Decimal both wrong at exact paise boundaries; amortisation uses exact `Fraction` |
| F2 Cycle search | PLANNED | |
| F3 Fuzzy matching | PLANNED | |
| F4 Narration rules | PLANNED | |
| F5 Period maths | PLANNED | |

## Assumptions taken while waiting for answers (section 19 questions)
| Question | Default taken | Since |
|---|---|---|
| ABB definition | mean of daily closing balances, last balance carried forward | 1 Dec |
| DSCR definition | (PAT + depreciation + finance cost) / (finance cost + current maturities of long-term debt), latest full FY | 1 Dec |
| GST vs bank tolerance | 10 % (1000 bp), spec default | 1 Dec |
| Optional LLM explanation in Fraud agent | skip until deterministic detectors are done | 1 Dec |
| Ratio rounding mode | ROUND_HALF_EVEN, 4 decimal places (provisional; F1 part 1 found no reason to change it) | 1 Dec |

## Skipped tests
None.
