# Week 1 report (DRAFT): Sathwik (kernel/finance, kernel/recon, Cash-Flow and Fraud agents, benchmarks)
**Status: DRAFT.** Week 1 items still NOT done:
1. ~~the contracts v0.1 gap list~~: DONE 2 Dec 2026 (CCR-003 section 14);
2. the adaptation of the temporary types (`kernel/finance/_temp_types.py`) and the local `FormulaResult` to the contract types: adapter DONE against v0.1 on 2 Dec 2026 (`kernel/finance/contract_adapter.py`); deleting `_temp_types.py` and the local `FormulaResult` waits for contracts v1.0;
3. ~~the Cash-Flow and Fraud agent stubs~~: DONE against v0.1 on 2 Dec 2026 (`agents/*/agent.py`, `IS_STUB = True`); not yet run through the agent harness, which is not published.
Nikhil's CCR-003 decisions are also pending. The report becomes final when these are done.
Period: Week 1 (planned Tue 1 to Sun 6 Dec 2026); all work so far was done on 1 Dec 2026. Branch: `feat/sathwik-finance-fraud`. Written 1 Dec 2026.
All numbers below come from real runs inside the pinned dev container; nothing planned is reported as done.

## 1. Completed
| Item | Evidence |
|---|---|
| Phase A (branch, doctor, check, ENV) | section 11; `spikes/sathwik/ENV.md` (Docker GPU test works, RTX 3050 Ti 4 GB) |
| CCR-003 with ISSUE-1 and ISSUE-2 (items 1-19) | `docs/contracts/requests/CCR-003-finance-recon.md` |
| Finance design note v1.0 | `docs/architecture/finance/finance_design.md`: conventions, 15 formulas with hand-worked examples, metric catalogue, missing-data policy, 53-row edge table, test plan |
| Cash-Flow design note v1.0 | `docs/architecture/finance/cashflow_design.md` (incl. re-check loop and termination argument) |
| Recon / Fraud design note, final v1.0 | `docs/architecture/recon/recon_design.md` (alignment, tolerance, unit anomaly, detectors, bounded cycle search, party matching) |
| Benchmark design v1.0 | `docs/architecture/benchmarks/benchmark_design.md` |
| Spikes F1-F5 with verdicts | `docs/architecture/finance/spike_verdicts.md` |
| STATUS kept current | `docs/architecture/finance/STATUS.md` |

## 2. Implemented (working code)
| Module | What it does |
|---|---|
| `kernel/finance/numeric.py` | safe division, ratio quantisation, bps conversion, integer rounding, paise guards; explicit `Inconclusive` results |
| `kernel/finance/amortisation.py` | `EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI` in exact rational maths (EMI rounded up, principal down) |
| `kernel/finance/registry.py` | formula catalogue and `calc()` (skeleton until contracts define `FormulaPort`) |
| `kernel/finance/periods.py` | calendar months, Indian FY and quarters (QRMP), coverage (full / partial / gap months) |
| `kernel/finance/_temp_types.py` | TEMP: `BankTxn`, `StatementMeta` (stand-ins following CCR-003), canonical ordering; deleted when the contract `Transaction` lands |
| `kernel/finance/narration.py` | rules v1: cash, reversal, loan disbursal, interest, returns/bounces, EMI (SIP/insurance veto), salary, GST payment |
| `kernel/finance/cashflow.py` | credit classification (rules 1-6 with reason codes), monthly and range flows, cash deposit share |
| `kernel/finance/bounces.py` | return events and `BOUNCE_COUNT` (own vs received cheques, ambiguous count) |
| `kernel/finance/balances.py` | `ABB` from daily closing balances (carry-forward, derived balances, overdrafts, several accounts) |
| `kernel/finance/dedupe.py` | removes second copies of rows printed in overlapping statements (content key, multiset max) |
| `benchmarks/accuracy/scoring.py` | recall / precision / evidence recall / metric checks, markdown + JSON, hold-out seeds refused |
Not implemented yet (by plan): EMI detection, month-end spike ratio, DSCR family, `TOTAL_INFLOW_ADJ`, all of `kernel/recon`, both agents.

## 3. Tests
| | Count |
|---|---|
| Written and executed in `make check` | **361** (337 finance, 15 benchmarks, 4 Cash-Flow stub, 5 Fraud stub; re-counted 2 Dec 2026) |
| Passed | 361 |
| Failed | 0 (one intermittent failure found and fixed on 1 Dec 2026, see section 6) |
| Skipped | 0 |
| Coverage | **100 % line and branch** on all 12 `kernel/finance` modules (894 statements, 264 branches), both agent stubs (58 statements, 6 branches) and `benchmarks/accuracy/scoring.py` (233 statements, 56 branches) |
| Stability | full unit suite green 6 times in a row after the fix |
Types of tests: hand-derived golden values (every worked example in the design notes), boundaries, invalid inputs, hostile narrations (NUL, newline, zero-width, look-alike letters, 100,000 characters), false-friend traps, Hypothesis properties (inverse EMI guarantees, shuffle invariance, partition sums, determinism), an independent month-by-month repayment oracle for EMIs, and static guards (no `float`; no `random`/`time`/`pandas`/`now()` in `kernel/finance` and `kernel/recon`).

## 4. Spike results
| Spike | One-line verdict | Link |
|---|---|---|
| F1 Decimal and paise | float wrong on 49 % and 50-digit Decimal on 33 % of exact-paise EMI boundaries; exact `Fraction` 0 %; inverse grid of 27,000 loans clean | `spike_verdicts.md` F1 |
| F2 Cycle search | own budgeted DFS: same cycles as networkx and a brute-force oracle, deterministic order, stops at an operation budget; networkx order depends on insertion order and one `next()` ran 20 s | F2 |
| F3 Party matching | keep firm-type words (dropping them merged 3 different firms); EXACT = identical canonical names; POSSIBLE >= 8500 bp (91 % recall) | F3 |
| F4 Narration rules | 144 labelled strings, 7 rules: 0 misses, 2 false matches (contained by usage); same-author corpus, so optimistic | F4 |
| F5 Periods | implemented as `periods.py` with tests (leap years, FY boundaries, QRMP Q4, gaps) | F5 |

## 5. Architecture or contract changes requested
- **ISSUE-1** (decision needed): a single bank statement cannot contain a cycle longer than 2. Proposal: several statements per case (applicant + declared related parties), graph over all of them, `MULTIHOP_NOT_ASSESSABLE` limitation finding otherwise; generator scenario B to include the extra statements. **Decision: PENDING (Nikhil).**
- **ISSUE-2** (decision needed): one reconciliation tolerance, `recon.tolerance_bp: 1000` in `app.yaml` replacing `graph.reconcile_tolerance_pct`; the policy rule reads the finding instead of restating a number. **Decision: PENDING (Nikhil, Saket).**
- Other CCR-003 items: transaction/statement/GST/ITR/FS fields; `PartyMatch` and a validator capping POSSIBLE-based findings at MEDIUM; metric and finding codes with typed params; 60-id evidence cap (not for the re-check message); typed `FormulaPort` requests incl. `DSCR_EMI_CAPACITY`; `Period` type; config keys; `Metric.params` + excluded ids (16); content-key de-duplication (17); pro-forma DSCR for debt-free applicants (18); EXACT party match = identical canonical names (19).
- Requests outside contracts: `docs/architecture/finance/REQUESTS_TO_NIKHIL.md` (config keys, repo-wide determinism guard, scenario B statements).

## 6. Edge cases addressed (highlights)
Exact-paise EMI boundaries; zero/missing denominators -> INCONCLUSIVE, never 0 or infinity; overdraft (negative) balances; missing opening balance (derived) or no balances at all (INCONCLUSIVE); inconsistent printed balances used as printed (Intake reports BALANCE_BREAK); leap days; statements starting mid-month; gap months never bridged; overlapping statements counted once while genuinely identical same-day payments are kept; "I/W RTN" vs "O/W RTN" bank wording (own vs received cheque bounces); SIP/insurance mandates not mistaken for EMIs; false friends (CASHEW, EMILY, RETURN GIFTS, REVENUE, SALARYPRO); hostile narration text; hold-out seeds refused by the benchmark.
Found by a property test on 1 Dec 2026: the de-duplication max rule is not idempotent on its own output (intermittent failure). The test now states the true invariants; the design note says so; the function is only ever applied to raw statements.
Corrections to the brief (STATUS.md): the inverse EMI check was stated the wrong way round; 50-digit Decimal is not exact enough; de-duplication by ev id cannot work; dropping firm-type words merges different firms.

## 7. Remaining work and Week 2 estimate
| Work | Estimate |
|---|---|
| Adapter from contract types to `BankTxn` / `StatementMeta` / `FormulaResult`; `FormulaPort` implementation | 0.5 day after contracts land |
| EMI detection, month-end spike ratio, DSCR, DSCR capacity, bank proxy, `TOTAL_INFLOW_ADJ`, rule 7 | 1.5 days |
| Cash-Flow agent (real) + tests T-CFA-01..06 | 1 day |
| `kernel/recon`: alignment and reconciliation, unit anomaly, party matching v2, round-tripping, window dressing, related party, reversal pattern | 2 days |
| Bounded cycle search (SCC prefilter, budgets) + T-CYC tests | 1 day |
| Fraud agent + re-check loop T-LOOP-01 | 1 day |
| Tuning on development fixtures (seeds 1-20) once they exist | 0.5-1 day |
Week 2 is implementation; the definitions, budgets, tolerances and false-positive controls are already written down.

## 8. Risks and blockers
| Risk / blocker | Impact | Mitigation |
|---|---|---|
| **Contracts v1.0 not published** (v0.1 merged 2 Dec 2026) | `_temp_types.py` cannot be deleted; several metric and finding codes cannot be written (CCR-003 14.3) | adapter from v0.1 types written (2 Dec); agents report what they cannot do in `AgentOutput.missing`, never a made-up value |
| No fixtures / labels yet | detectors cannot be tuned; benchmark cannot run | design and tests use hand-built cases; tuning only on dev seeds when they arrive |
| ISSUE-1 undecided | circular-trading detection may be limited to 2-hop | limitation finding designed; do not build multi-hop on data that cannot contain cycles |
| Same-author test corpora (F3, F4) | optimistic precision/recall | re-measure on the generator's names and narrations |
| 4 GB VRAM on this laptop | only small models in the Week-3 LLM benchmark | noted in ENV.md; numbers not comparable to Saket's for speed |
| C: drive nearly full (Docker data moved to D:) | builds could fail again | keep C: above about 20 GB |

## 9. Integration status
Compatible with contracts: **v0.1** (2 Dec 2026): `kernel/finance/contract_adapter.py` reads contract `Transaction` / `BankStatement`; both agent stubs return a contract-valid `AgentOutput` and have the `AgentFn` signature. Kernel code compiles under mypy strict, keeps every import-linter contract and the no-float rule. Agent harness (`orchestrator/harness.py`) not published, so stubs were not run through it.

## 10. Git status
Branch `feat/sathwik-finance-fraud`; working tree clean after the last commit. Commits this week (oldest first):
`7ee85d7` docs CCR-003 + status + env; `d8e89ec` numeric core + guard + F1 part 1; `951e16e` EMI formulas + registry + F1 part 2; `d9ea511` finance design note + CCR-003 final; `66f732e` periods + first calculators; `441c0fd` F2 verdict + recon draft; `07f5f38` bounce count, ABB, de-duplication; `8bed059` cash-flow and benchmark designs, recon final; `d2ec3d6` scoring function + F3 + F4; `8bcf101` this report + F3/F4 verdicts; `7dbcbbf` review fixes F-1/F-2 (real dates, CCR-003 order); `fb25e51` rename to `_temp_types.py`; plus the commit that marks this report DRAFT. Every changed file is inside Sathwik's owned paths. PR #3 (`7ee85d7`..`d9ea511`) is open into `integration`; after Nikhil merges it, all later commits go to `integration` as ONE pull request (Nikhil's decision, 1 Dec 2026). No later commit has been pushed yet.

## 11. `make doctor` output (1 Dec 2026)
```
== Saakshya toolchain doctor ==
in dev container : True
python           : 3.12.16 (x86_64)
uv               : uv 0.11.32 (x86_64-unknown-linux-gnu)
tesseract        : tesseract 5.3.0
git branch       : feat/sathwik-finance-fraud
uv.lock sha256   : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e
  bcrypt 5.0.0 ok; fastapi 0.165.0 ok; httpx 0.29.0 ok; hypothesis 6.170.26 ok; import-linter 2.17 ok;
  langgraph 1.2.24 ok; langgraph-checkpoint-sqlite 3.1.3 ok; mypy 2.4.1 ok; networkx 3.7 ok;
  ollama 0.6.3 ok; pandas 3.1.1 ok; pdfplumber 0.11.11 ok; pillow 13.0.0 ok; pydantic 2.14.4 ok;
  pyjwt 2.15.1 ok; pypdf 7.2.0 ok; pypdfium2 5.15.2 ok; pytesseract 0.3.13 ok; pytest 9.2.0 ok;
  pytest-cov 7.1.0 ok; python-multipart 0.0.34 ok; pyyaml 6.0.4 ok; reportlab 5.1.2 ok;
  ruff 0.17.6 ok; structlog 26.1.0 ok; types-PyYAML 6.0.12.20261122 ok; uvicorn 0.55.0 ok
ALL PINNED PACKAGES MATCH
```

## 12. What I need from others
- **Nikhil:** contracts v0.1/v1.0; decisions on CCR-003 (ISSUE-1, ISSUE-2, items 3-19); development fixtures and labels (seeds 1-20); the generator's narration vocabulary and name variants; the agent harness; REQUESTS_TO_NIKHIL items 1-3.
- **Hansika:** the `party_key` normalisation she applies; which optional fields parsers fill (`seq`, `channel`, `instrument_ref`, `reversal_of`, `value_date`); one shared `narration_norm` normalisation (needed for de-duplication); GST/ITR/financials field names and period labels (QRMP).
- **Saket:** confirm the fact codes Policy reads (`DSCR`, `BOUNCE_COUNT`, `ABB`, `CASH_DEPOSIT_SHARE`, `BANK_TO_GST_RATIO`); confirm `DSCR_BANK_PROXY` never satisfies a `DSCR` rule; the `FormulaPort` request shapes; the corrected inverse guarantee (`EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E`); pro-forma DSCR for debt-free applicants (item 18); single tolerance source (ISSUE-2).
