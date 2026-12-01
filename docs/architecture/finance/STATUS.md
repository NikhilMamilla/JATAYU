# Finance / Recon / Fraud / Benchmarks: STATUS
Owner: Sathwik. Status values: DONE / STUB / PLANNED / BLOCKED / CUT. "DONE" means implemented and tested, with evidence.
Last updated: Thu 3 Dec 2026, Checkpoint 1 (work done on 1 Dec, ahead of plan).

## Week 1 items
| Item | Due | Status | Evidence |
|---|---|---|---|
| Phase A: repo, branch, `make doctor`, `make check` | Tue 1 Dec | DONE | branch `feat/sathwik-finance-fraud`; doctor "ALL PINNED PACKAGES MATCH", `uv.lock sha256 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`; check: ruff/mypy/import-linter green, 3 passed |
| `spikes/sathwik/ENV.md` (machine + Docker GPU test) | Tue 1 Dec | DONE | GPU test works in Docker (RTX 3050 Ti, 4 GB VRAM) |
| CCR-003 (with ISSUE-1, ISSUE-2) | Tue 1 Dec 20:00; final Thu 3 Dec | DONE (final from requester side; Nikhil's decisions PENDING) | `docs/contracts/requests/CCR-003-finance-recon.md`, items 1-18 |
| `kernel/finance/numeric.py` | Wed 2 Dec | DONE | 100 % line and branch coverage (178 stmts, 58 branches) |
| Spike F1 part 1 (float vs int/Decimal, `Decimal ** n` cost) | Wed 2 Dec | DONE (1 Dec) | `spike_verdicts.md` F1: exact Fraction chosen for amortisation |
| `emi_amort`, `max_principal_for_emi` + hand-verified tests | Wed 2 Dec | DONE | 161 finance tests passed; 100 % line+branch on numeric, amortisation, registry |
| Spike F1 part 2 (inverse grid) | Wed 2 Dec | DONE | 27,000 loans, no failures (`spike_verdicts.md`) |
| v0.1 gap list (CCR-003 section 14) | Wed 2 Dec evening | BLOCKED | contracts v0.1 not on any branch at last fetch (only the scaffold `contracts/__init__.py`) |
| Finance design note | Thu 3 Dec (Checkpoint 1) | DONE (v1.0) | `finance_design.md`: conventions, 15 formulas with hand-worked examples, metric catalogue, missing-data policy, 53-row edge table, test plan, open questions |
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
| `src/saakshya/kernel/finance/numeric.py` | DONE | `test_numeric.py` T-NUM-01..28, P-NUM-01..06; `test_registry.py` T-NUM-29..31; 100 % line+branch |
| `src/saakshya/kernel/finance/amortisation.py` | DONE | `test_amortisation.py` T-AMT-01..08, P-AMT-01..06 (incl. schedule oracle), 100 % line+branch |
| `src/saakshya/kernel/finance/registry.py` | STUB (skeleton) | EMI_AMORT and MAX_PRINCIPAL_FOR_EMI registered; local `FormulaResult` until contracts v0.1; T-REG-01..07 |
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
| F1 Decimal and paise | DONE | exact `Fraction` for amortisation (EMI up, principal down); Decimal 4 dp half-even for ratios; inverse grid clean |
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

## Checkpoint 1 (Thu 3 Dec) evidence
| Required | Status |
|---|---|
| formula skeleton + Decimal/paise tests green (numeric core + EMI + inverse) | DONE: 164 tests pass in `make check`, 100 % line+branch on kernel/finance |
| finance design note, all required sections | DONE: `finance_design.md` v1.0 |
| CCR-003 final | DONE from requester side; decisions on ISSUE-1/ISSUE-2 pending with Nikhil |
| `make check` green | DONE |

## Corrections to the brief
| Item | Correction | Where |
|---|---|---|
| F1 inverse check | brief says `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P`; it is reversed (result is >= P). Structuring relies on `EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E` | finance_design.md 2.3 |
| F1 Decimal precision | 50-digit Decimal is not exact enough for EMI ceilings; exact Fraction used | spike_verdicts.md F1 |
| De-duplication of overlapping statements | brief says "dedupe by transaction ev id", but ev ids contain the document hash, so the same transaction in two statements has two ids; a content key is used | finance_design.md section 4; CCR-003 item 17 |

## Skipped tests
None.
