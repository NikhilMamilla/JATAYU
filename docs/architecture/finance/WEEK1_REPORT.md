# Week 1 report (FINAL): Sathwik (kernel/finance, kernel/recon, Cash-Flow and Fraud agents, benchmarks)
**Status: FINAL (2 Dec 2026)**, against contracts **v0.2.2**. Every Week 1 item is done. The items this report listed as waiting for contracts v1.0 were done on 2 Dec 2026 against v0.2.2:
1. the contracts v0.1 gap list: DONE (CCR-003 section 14, now superseded by section 15);
2. the adaptation to the contract types: DONE. The calculators take the contract `Transaction`, `BankStatement` and `Period` directly; `kernel/finance/_temp_types.py` and the local `FormulaResult` are **deleted**;
3. `FormulaPort.calc` (needed by Saket's Structuring): DONE, including `DSCR` and `DSCR_PROFORMA`;
4. the Cash-Flow and Fraud agent stubs: DONE, tested through the real `StoreCaseReader` and `StoreAgentWriter` on in-memory SQLite (the orchestrator harness, W1-09, is not built yet, so not through it);
5. Nikhil's CCR-003 decisions: received 2 Dec 2026, copied into CCR-003 section 15 and applied to both design notes.
**Still to do in Week 1:** after the contracts v1.0 freeze (Sun 6 Dec 12:00), sync with `integration` once more, rerun everything and record the result in section 13 below. Not done yet: the freeze has not happened (this report is written Wed 2 Dec).
Period: Week 1 (planned Tue 1 to Sun 6 Dec 2026); the work was done on 1-2 Dec 2026. Branch: `feat/sathwik-finance-fraud`. Written 1 Dec, finalised 2 Dec 2026.
All numbers below come from real runs inside the pinned dev container; nothing planned is reported as done.

**2 to 3 Dec additions (3 Dec 2026, branch `feat/sathwik-week1-close`).**
- The Week 1 slide line now gives the true state: contracts v0.2.2; 1155 tests pass in
  `make check`, 398 of them finance / agent / benchmark; calculators and `FormulaPort.calc`
  WORKING; agents STUB; detectors PLANNED.
- Dry run of the kernel on Nikhil's synthetic scenarios A, B, B-single-account and C, seed 1
  (`scenario_dryrun.md`): 76 kernel values compared with independent hand values.
  - The first run had 6 mismatches, all in B: the related entities' rows were summed into the
    applicant's flows. Fixed test first (`contract_adapter.applicant_rows`, T-CLS-08), then
    0 mismatches.
  - Behaviour not designed for is recorded as findings, not passes. Main ones: a round-trip
    credit counts as turnover until the Fraud re-check (Week 2); A_clean's DSCR_PROFORMA is
    below 1 for the requested loan even at 0 %, against its ELIGIBLE label (REQUESTS_TO_NIKHIL
    #4); B single-account must give `MULTIHOP_NOT_ASSESSABLE` (Fraud agent, Week 2).
- F3 and F4 were re-measured on the generator's own names and narrations: the generator does
  not exercise either yet. Proposals are listed; nothing was retuned.
- STATUS.md has the 0.2.3 adaptation plan (notes only, about 4 h 30 min).
- No CCR-003 addendum was needed.
- `make check`: 1155 passed. 100 % line+branch on my modules.

## 1. Completed
| Item | Evidence |
|---|---|
| Phase A (branch, doctor, check, ENV) | section 11; `spikes/sathwik/ENV.md` (Docker GPU test works, RTX 3050 Ti 4 GB) |
| CCR-003 with ISSUE-1 and ISSUE-2 (items 1-19); decided 2 Dec | `docs/contracts/requests/CCR-003-finance-recon.md`; decisions in section 15, new open needs N1-N4 in 15.1 |
| Finance design note v1.1 | `docs/architecture/finance/finance_design.md`: conventions, formulas with hand-worked examples (now incl. `DSCR_PROFORMA`, `AVG_MONTHLY_TURNOVER`), metric catalogue with units BPS / MONTHS, missing-data policy, 53-row edge table, test plan; aligned with the decisions on 2 Dec |
| Cash-Flow design note v1.0 | `docs/architecture/finance/cashflow_design.md` (incl. re-check loop and termination argument) |
| Recon / Fraud design note, final v1.1 | `docs/architecture/recon/recon_design.md` (alignment, single tolerance `recon.tolerance_bp`, unit anomaly, detectors, bounded cycle search, party matching; ISSUE-1 accepted) |
| Benchmark design v1.0 | `docs/architecture/benchmarks/benchmark_design.md` |
| Spikes F1-F5 with verdicts | `docs/architecture/finance/spike_verdicts.md` |
| STATUS kept current | `docs/architecture/finance/STATUS.md` |
| Week-1 presentation input | `docs/architecture/finance/WEEK1_SLIDES.md`; owner line on slide 4 of the team deck |

## 2. Implemented (working code)
| Module | What it does |
|---|---|
| `kernel/finance/numeric.py` | safe division, ratio quantisation, bps conversion, integer rounding, paise guards; explicit `Inconclusive` results |
| `kernel/finance/amortisation.py` | `EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI` in exact rational maths (EMI rounded up, principal down) |
| `kernel/finance/registry.py` | the `FormulaPort` implementation: `calc(request) -> FormulaResult` for EMI_AMORT, MAX_PRINCIPAL_FOR_EMI, DSCR, DSCR_EMI_CAPACITY, SAFE_DIV, BPS_TO_RATIO, plus `DSCR_PROFORMA` (first-year service of the proposed loan); a validated request never raises |
| `kernel/finance/periods.py` | builds the contract `Period` (months, Indian FY and quarters, ranges); coverage (full / partial / gap months) |
| `kernel/finance/rows.py` | helpers over the contract rows: direction, signed amount, the kernel's narration text, statement bounds, canonical order |
| `kernel/finance/contract_adapter.py` | case-level checks the contract does not make (row vs statement ids and holder key, kind-T ev ids, uniqueness across the case); kernel reason -> `inconclusive_reason` |
| `kernel/finance/narration.py` | rules v1: cash, reversal, loan disbursal, interest, returns/bounces, EMI (SIP/insurance veto), salary, GST payment |
| `kernel/finance/cashflow.py` | credit classification (rules 1-6 with reason codes), monthly and range flows, cash deposit share |
| `kernel/finance/bounces.py` | return events and `BOUNCE_COUNT` (own vs received cheques, ambiguous count) |
| `kernel/finance/balances.py` | `ABB` from daily closing balances (carry-forward, derived balances, overdrafts, several accounts) |
| `kernel/finance/dedupe.py` | removes second copies of rows printed in overlapping statements (content key, multiset max) |
| `benchmarks/accuracy/scoring.py` | recall / precision / evidence recall / metric checks, markdown + JSON, hold-out seeds refused |
| `agents/cash_flow/agent.py`, `agents/fraud/agent.py` | honest stubs (`IS_STUB = True`): contract-valid `AgentOutput`, nothing written, name missing inputs, fail closed on bad input, never raise, never use `ctx.llm` |
Not implemented yet (by plan, Week 2): EMI detection, month-end spike ratio, the `DSCR` / `AVG_MONTHLY_TURNOVER` metrics from documents, bank proxy, `TOTAL_INFLOW_ADJ`, all of `kernel/recon`, the real agents. Deleted: `kernel/finance/_temp_types.py` (replaced by the contract types).

## 3. Tests
| | Count |
|---|---|
| Written and executed in `make check` | **397** (371 finance, 15 benchmarks, 5 Cash-Flow stub, 6 Fraud stub; counted 2 Dec 2026 on contracts v0.2.2) |
| Passed | 397 (whole repository: `make check` 1080 passed) |
| Failed | 0 (one intermittent failure found and fixed on 1 Dec 2026, see section 6) |
| Skipped | 0 |
| Coverage | **100 % line and branch** on all 11 `kernel/finance` modules (909 statements, 280 branches), both agent stubs (66 statements, 6 branches) and `benchmarks/accuracy/scoring.py` (233 statements, 56 branches) |
| Stability | full unit suite green 6 times in a row after the fix |
Types of tests: hand-derived golden values (every worked example in the design notes; the DSCR, pro-forma and capacity values by hand, the amortisation schedules with independent exact fractions), boundaries, invalid inputs, hostile narrations (NUL, newline, zero-width, look-alike letters, 100,000 characters), false-friend traps, Hypothesis properties (inverse EMI guarantees, shuffle invariance, partition sums, determinism), an independent month-by-month repayment oracle for EMIs, the stubs run against the real store (SQLite in memory), and static guards (no `float`; no `random`/`time`/`pandas`/`now()` in `kernel/finance` and `kernel/recon`).

## 4. Spike results
| Spike | One-line verdict | Link |
|---|---|---|
| F1 Decimal and paise | float wrong on 49 % and 50-digit Decimal on 33 % of exact-paise EMI boundaries; exact `Fraction` 0 %; inverse grid of 27,000 loans clean | `spike_verdicts.md` F1 |
| F2 Cycle search | own budgeted DFS: same cycles as networkx and a brute-force oracle, deterministic order, stops at an operation budget; networkx order depends on insertion order and one `next()` ran 20 s | F2 |
| F3 Party matching | keep firm-type words (dropping them merged 3 different firms); EXACT = identical canonical names; POSSIBLE >= 8500 bp (91 % recall) | F3 |
| F4 Narration rules | 144 labelled strings, 7 rules: 0 misses, 2 false matches (contained by usage); same-author corpus, so optimistic | F4 |
| F5 Periods | implemented as `periods.py` with tests (leap years, FY boundaries, QRMP Q4, gaps) | F5 |

## 5. Architecture or contract changes requested
- **ISSUE-1:** a single bank statement cannot contain a cycle longer than 2. **Decision: ACCEPTED (2 Dec 2026)**: up to 6 statements per case; with one account, `MULTIHOP_NOT_ASSESSABLE`, never a clean bill; scenario B gets the related-party statements.
- **ISSUE-2:** one reconciliation tolerance. **Decision: ACCEPTED (2 Dec 2026)**: `recon.tolerance_bp: 1000` replaces `graph.reconcile_tolerance_pct`.
- **All other CCR-003 items: ACCEPTED or DECIDED (2 Dec 2026)**, landed in contracts v0.2 to v0.2.2; item 18 decided as `DSCR_PROFORMA`. Decisions copied into CCR-003 section 15.
- **New open needs (2 Dec 2026, CCR-003 section 15.1, not decided):** N1 strict ints for paise fields (`True` is accepted as 1); N2 an `inconclusive_reason` for invalid inputs; N3 who fills `narration_norm`; N4 row-vs-statement checks inside `BankStatement`.
- Other CCR-003 items: transaction/statement/GST/ITR/FS fields; `PartyMatch` and a validator capping POSSIBLE-based findings at MEDIUM; metric and finding codes with typed params; 60-id evidence cap (not for the re-check message); typed `FormulaPort` requests incl. `DSCR_EMI_CAPACITY`; `Period` type; config keys; `Metric.params` + excluded ids (16); content-key de-duplication (17); pro-forma DSCR for debt-free applicants (18); EXACT party match = identical canonical names (19).
- Requests outside contracts: `docs/architecture/finance/REQUESTS_TO_NIKHIL.md` (config keys, repo-wide determinism guard, scenario B statements).

## 6. Edge cases addressed (highlights)
Exact-paise EMI boundaries; zero/missing denominators -> INCONCLUSIVE, never 0 or infinity; overdraft (negative) balances; missing opening balance (derived) or no balances at all (INCONCLUSIVE); inconsistent printed balances used as printed (Intake reports BALANCE_BREAK); leap days; statements starting mid-month; gap months never bridged; overlapping statements counted once while genuinely identical same-day payments are kept; "I/W RTN" vs "O/W RTN" bank wording (own vs received cheque bounces); SIP/insurance mandates not mistaken for EMIs; false friends (CASHEW, EMILY, RETURN GIFTS, REVENUE, SALARYPRO); hostile narration text; hold-out seeds refused by the benchmark.
Found by a property test on 1 Dec 2026: the de-duplication max rule is not idempotent on its own output (intermittent failure). The test now states the true invariants; the design note says so; the function is only ever applied to raw statements.
Corrections to the brief (STATUS.md): the inverse EMI check was stated the wrong way round; 50-digit Decimal is not exact enough; de-duplication by ev id cannot work; dropping firm-type words merges different firms.

## 7. Remaining work and Week 2 estimate
| Work | Estimate |
|---|---|
| EMI detection, month-end spike ratio, `DSCR` and `AVG_MONTHLY_TURNOVER` metrics, bank proxy, `TOTAL_INFLOW_ADJ`, rule 7 (the pure DSCR / pro-forma / capacity formulas are done) | 1.5 days |
| Cash-Flow agent (real) + tests T-CFA-01..06 | 1 day |
| `kernel/recon`: alignment and reconciliation, unit anomaly, party matching v2, round-tripping, window dressing, related party, reversal pattern | 2 days |
| Bounded cycle search (SCC prefilter, budgets) + T-CYC tests | 1 day |
| Fraud agent + re-check loop T-LOOP-01 | 1 day |
| Tuning on development fixtures (seeds 1-20) once they exist | 0.5-1 day |
| Benchmark run against Nikhil's scenarios A, B and C in `synthetic/` | 0.5 day |
Week 2 is implementation; the definitions, budgets, tolerances and false-positive controls are already written down.

## 8. Risks and blockers
| Risk / blocker | Impact | Mitigation |
|---|---|---|
| v1.0 freeze (Sun 6 Dec 12:00) may change a type again | a small re-adaptation | the kernel now uses the contract types directly, so a change shows up as a mypy or test failure at the post-freeze sync |
| Open needs N1-N4 undecided | `True` accepted as 1 paise; some INCONCLUSIVE metrics can only be reported in `missing` | kernel and agents never guess a reason; requests in CCR-003 15.1 |
| No fixtures / labels yet; scenario B in Week 2 | detectors cannot be tuned; multi-hop cannot be demonstrated | hand-built cases; tuning only on dev seeds when they arrive |
| Same-author test corpora (F3, F4) | optimistic precision/recall | re-measure on the generator's names and narrations |
| 4 GB VRAM on this laptop | only small models in the Week-3 LLM benchmark | noted in ENV.md; numbers not comparable to Saket's for speed |
| C: drive nearly full (Docker data moved to D:) | builds could fail again | keep C: above about 20 GB |

## 9. Integration status
Compatible with contracts: **v0.2.2** (2 Dec 2026). The kernel uses the contract `Transaction`, `BankStatement`, `Period`, formula requests and `FormulaResult` directly; `KernelFormulaPort` implements `FormulaPort`; both agent stubs have the `AgentFn` signature and were run through the store's real `StoreCaseReader` and `StoreAgentWriter` (in-memory SQLite) as `docs/architecture/agent_harness.md` describes. `make check` (ruff, ruff format, mypy strict, import-linter: 5 contracts kept, unit tests): 1080 passed. The orchestrator harness (W1-09) is not built yet, so the stubs have not run through it.

## 10. Git status
Branch `feat/sathwik-finance-fraud`. Commits of 1 Dec (oldest first): `7ee85d7` docs CCR-003 + status + env; `d8e89ec` numeric core + guard + F1 part 1; `951e16e` EMI formulas + registry + F1 part 2; `d9ea511` finance design note + CCR-003 final; `66f732e` periods + first calculators; `441c0fd` F2 verdict + recon draft; `07f5f38` bounce count, ABB, de-duplication; `8bed059` cash-flow and benchmark designs, recon final; `d2ec3d6` scoring function + F3 + F4; `8bcf101` this report + F3/F4 verdicts; `7dbcbbf` review fixes F-1/F-2; `fb25e51` rename to `_temp_types.py`. PR #3 and PR #10 were merged into `integration`.
Commits of 2 Dec: `7af28aa` v0.1 gap list; `a877b4e` v0.1 adapter and stubs; `a422a50` 5-7 Dec items and presentation input (messages rewritten on 2 Dec under Nikhil's commit-message rule, contents unchanged); `52c4df4` merge of `integration` (contracts v0.2.2, store); `ff9091e` contract types in the kernel and `FormulaPort.calc`; `c716bc7` design notes and CCR-003 section 15; plus the commit that finalises this report. Every changed file is inside Sathwik's owned paths. The 2 Dec commits go to `integration` as ONE pull request.

## 11. `make doctor` output (1 Dec 2026; re-run 2 Dec 2026 after the sync: same lock hash, ALL PINNED PACKAGES MATCH)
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
- **Nikhil:** decisions on the open needs N1-N4 (CCR-003 15.1); the v1.0 freeze; development fixtures and labels (seeds 1-20) and scenarios A, B, C; the generator's narration vocabulary and name variants; the orchestrator harness (W1-09).
- **Hansika:** which optional fields parsers fill (`value_date`, `channel`, `instrument_ref`, `reversal_of`, `counterparty_raw`); whether a parser will fill `narration_norm` (N3); the `party_key` normalisation she applies.
- **Saket:** the HARD DSCR rule wording on `DSCR_PROFORMA` (decisions A18); Structuring calls `registry.proforma_dscr_request` + `FormulaPort.calc`, or `registry.dscr_proforma`; the corrected inverse guarantee (`EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E`); `DSCR_EMI_CAPACITY` returns 0 when there is no room and the shortfall is computed by the caller (`FormulaResult` has no params).

## 13. Post-freeze sync (after Sun 6 Dec 12:00)
**PLANNED, NOT DONE YET** (the freeze has not happened; this report is dated Wed 2 Dec 2026, additions 3 Dec). Planned: `git fetch origin && git merge origin/integration`, `make doctor`, `make check`, the finance/benchmark/stub tests with coverage; result and commit id recorded here.
