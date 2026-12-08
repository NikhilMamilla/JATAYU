# Week 1 report: Sathwik (kernel/finance, kernel/recon, Cash-Flow and Fraud agents, benchmarks)
**Status: FINAL, 4 Dec 2026, against the frozen contracts 1.0.0 (tag `contracts-v1.0`, commit `36a09a3`); freeze sync result in section 13.** Every Week 1 item is done. The items this report listed as waiting for contracts v1.0 were done on 2 Dec 2026 against v0.2.2:
1. the contracts v0.1 gap list: DONE (CCR-003 section 14, now superseded by section 15);
2. the adaptation to the contract types: DONE. The calculators take the contract `Transaction`, `BankStatement` and `Period` directly; `kernel/finance/_temp_types.py` and the local `FormulaResult` are **deleted**;
3. `FormulaPort.calc` (needed by Saket's Structuring): DONE, including `DSCR` and `DSCR_PROFORMA`;
4. the Cash-Flow and Fraud agent stubs: DONE, tested through the real `StoreCaseReader` and `StoreAgentWriter` on in-memory SQLite (when this was written on 2 Dec the orchestrator was not built; the W1-09 walking skeleton later ran these two stubs). **Since Week 2 both agents are real** (`IS_STUB = False`: Cash-Flow W2-SW-03, 6 Dec; Fraud W2-SW-07, 7 Dec); their current state is in `STATUS.md`, not here;
5. Nikhil's CCR-003 decisions: received 2 Dec 2026, copied into CCR-003 section 15 and applied to both design notes.
**Week 1 closed:** the contracts v1.0 freeze happened on Fri 4 Dec 2026 (brought forward from Sun 6 Dec); the sync on the frozen contracts is recorded in section 13. Nothing in Week 1 is left open.
Period: Week 1 (planned Tue 1 to Sun 6 Dec 2026); the work was done on 1-3 Dec 2026. Branches: `feat/sathwik-finance-fraud`, `feat/sathwik-week1-close`, `feat/sathwik-adapt-0.2.3`, `spike/sathwik-gpu-llm`, `docs/sathwik-week1-final`, `docs/sathwik-week1-resync`, `docs/sathwik-week1-freeze-sync` (section 10). Written 1 Dec, updated 2, 3 and 4 Dec 2026.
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
    credit counts as turnover until the Fraud re-check (Week 2); A_clean's DSCR_PROFORMA was
    below 1 for the requested loan even at 0 %, against its ELIGIBLE label (REQUESTS_TO_NIKHIL
    #4; answered 4 Dec 2026 by PR #47: DSCR now 3.3333, DSCR_PROFORMA 1.4315 at 12 %); B single-account must give `MULTIHOP_NOT_ASSESSABLE` (Fraud agent, Week 2).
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
| Written and executed in `make check` | **410** (377 finance, 15 benchmarks, 11 Cash-Flow incl. the 4 strict A6/A9 xfails, 7 Fraud, 0 recon; counted 4 Dec 2026 on contracts 1.0.0 with `pytest <folder> -q`; on 2 Dec, contracts v0.2.2, it was 397) |
| Passed | 406, plus 4 expected strict xfails (whole repository: `make check` 2162 passed, 4 xfailed) |
| Failed | 0 (one intermittent failure found and fixed on 1 Dec 2026, see section 6) |
| Skipped | 0 |
| Coverage | **100 % line and branch** on all 11 `kernel/finance` modules (913 statements, 280 branches), both agent stubs (66 statements, 6 branches) and `benchmarks/accuracy/scoring.py` (233 statements, 56 branches); total 1212 statements, 342 branches (re-measured 4 Dec 2026 on contracts 1.0.0) |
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
| S1 Ollama on the GPU in Docker (3 Dec) | PARTIAL: GPU visible in Docker; only qwen3:1.7b is `100% GPU`, qwen3:4b-q4_K_M `30%/70% CPU/GPU`, qwen2.5:7b-instruct-q4_K_M `55%/45% CPU/GPU` | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |
| S2 Structured output | PASS (validity): 30/30 valid on all 3 schemas for all three models, 0 invented ids; fixed prompts only | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |
| S3 Determinism | PASS for qwen2.5:7b and qwen3:1.7b (1 distinct of 10, same after `restart ollama`); PARTIAL for qwen3:4b (its first answer after a load differs) | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |
| S4 Failure behaviour | DONE: exception class per case; an over-long prompt raises nothing and returns `''` | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |
| S5 Injection smoke test | FAIL (smoke test): delimiters escaped 15/15, but 4 of 30 large-model answers obeyed the injected text | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |
| S6 Speed and memory | PASS for qwen3:1.7b (80.48 tok/s warm); PARTIAL for qwen3:4b (20.08 tok/s); qwen2.5:7b PASS on the 6-minute CAM budget (600 tokens in 66.63 s), FAIL on GPU fit; small and large loaded together: FAIL (the small one is evicted) | [`GPU_RESULTS.md`](../../../spikes/sathwik/llm/GPU_RESULTS.md) |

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
| v1.0 freeze may change a type again | a small re-adaptation | CLOSED 4 Dec 2026: the freeze to 1.0.0 changed nothing my code uses (section 13); no re-adaptation was needed |
| Open needs N1-N4 | decided and shipped in contracts 0.2.3: strict ints (N1), the four new inconclusive reasons (N2), ingestion fills `narration_norm` (N3), row checks in `BankStatement` (N4) | adapted and merged (PR #28); the kernel keeps its own row checks as a second layer |
| Few generated scenarios (A_clean, B_circular, B_circular_single_account, C_hidden_instruction; seed 1 used) | detectors can only be checked on these; the generator does not yet exercise F3 names or F4 narrations | scenario dry run: 0 mismatches (`scenario_dryrun.md`); tuning only on dev seeds |
| Same-author test corpora (F3, F4) | optimistic precision/recall | re-measured on the generator's output on 3 Dec: F3 0 % recall with 9 false POSSIBLE matches, F4 no positives to measure; nothing retuned (`spike_verdicts.md`) |
| 4 GiB VRAM on this laptop (measured, S1 and S6) | only `qwen3:1.7b` runs fully on the GPU; the 4B and 7-8B models run partly on the CPU (70 % and 45 % on the GPU); small and large models cannot stay loaded together, so each tier switch is a reload of 7 to 114 s | this laptop is not the reference machine for the 7-8B model; recommended small `qwen3:1.7b` here, large `qwen2.5:7b-instruct-q4_K_M` on a GPU that holds it in full (`GPU_RESULTS.md`) |
| S5: hostile text in a data block can still steer the model | 4 of 30 large-model answers obeyed injected text (one CAM sentence wrote "99,99,999 rupees" instead of `{{ABB}}`; one critique set `severity` to `NONE`; one repeated a fake evidence id in its text; one was swayed into false objections) | suggestions for Saket: make `severity` an enum in the critique schema; scan objection text, not only `ev_ids`, for ids outside the allowed set; the CAM verifier already refuses digits and lost placeholders |
| C: drive nearly full (Docker data moved to D:) | builds could fail again | keep C: above about 20 GB |

## 9. Integration status
Compatible with contracts: **1.0.0, frozen** (4 Dec 2026, tag `contracts-v1.0`; `integration` at `0030146`; details in section 13). Earlier on the same day, v0.2.5 (`integration` at `41a2b5a`): My code did not change for 0.2.4 or 0.2.5 (nothing in my paths builds or reads a `CaseRecord`); the 0.2.3 adaptation (PR #28) passes unchanged. My tests (`pytest tests/finance tests/recon tests/cash_flow tests/fraud tests/benchmarks -q`): 406 passed, 4 xfailed (the strict A6/A9 test T-A69-01, one per scenario, expected until the real agents write metrics in Week 2); 100 % line+branch on kernel/finance, both agents and benchmarks (1212 statements, 342 branches). Whole repo on the same commit: `make check` green ("All checks passed!", "421 files already formatted", mypy "Success: no issues found in 165 source files", "Contracts: 5 kept, 0 broken.", 2024 passed, 62 deselected, 4 xfailed); `pytest -q` 2086 passed, 4 xfailed. Scenario dry run on the same commit: 0 mismatches; A_clean and C DSCR 3.3333, DSCR_PROFORMA 1.4315 at the assumed 12 % (`scenario_dryrun.md`). The agent stubs run through the real store and through the orchestrator graph (T-A69-01 runs every scenario through `graph.run_once`; with `--runxfail` it fails only on the missing metrics).

## 10. Git status
My pull requests merged into `integration` by Nikhil (merge commit, date):
- #3 `495bafe` (1 Dec), #6 `42120ed` (1 Dec), #10 `b17c6bb` (2 Dec), #17 `7051532` (2 Dec): branch `feat/sathwik-finance-fraud` (kernel, designs, spikes F1-F5, scoring, stubs, contract types); commits in `git log 7051532^2`.
- #23 `fa4bb71` (3 Dec), branch `feat/sathwik-week1-close`: `8c59263` slide status, `f3feac3` applicant rows fix (T-CLS-08), `cb562ca` scenario dry run, `a6bf665` F3/F4 re-measure, `af5b1f8` 0.2.3 plan, `baccdc9` STATUS and report.
- #28 `e4b0043` (3 Dec), branch `feat/sathwik-adapt-0.2.3`: `30d638e` merge of `feat/contracts-0.2.3`, `0e62788` N1/N2, `34094ce` A6/A9 guard, `3c850f8` dry-run copy contract-valid, `bc33069` FINANCE_INPUT path tests, `ead9bf2` notes.
- #32 `f0219d5` (3 Dec), branch `spike/sathwik-gpu-llm`: `186d970` GPU results S1-S6.
- #33 `903dd10` (3 Dec), branch `docs/sathwik-week1-final`: `d8d6aff` Week 1 documents for 0.2.4 and the GPU spikes.
- `docs/sathwik-week1-resync` from `integration` `41a2b5a`: `1fe461a` resync to 0.2.5 and A_clean DSCR, `1b3f8a6` answer to the finding-id question (REQUESTS_TO_NIKHIL #5); merged into `integration` (contained in `e2ff7d2`).

This update: branch `docs/sathwik-week1-freeze-sync` from `integration` `0030146` (this report, STATUS.md, WEEK1_SLIDES.md). Every changed file is inside my owned paths.

## 11. `make doctor` output (1 Dec 2026; re-run 2 Dec 2026 and on 4 Dec 2026 on the frozen contracts 1.0.0: same lock hash, ALL PINNED PACKAGES MATCH)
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
- **Nikhil:** the open requests in `REQUESTS_TO_NIKHIL.md` (#1 `recon:`/`cashflow:` config, #2 repo-wide kernel determinism guard; #4 was answered on 4 Dec 2026); more development seeds; generator name variants and narration vocabulary that exercise F3 and F4. (Decided since 2 Dec: N1-N4 in contracts 0.2.3; scenarios A, B, C exist; the orchestrator graph runs the stubs.)
- **Hansika:** which optional fields parsers fill (`value_date`, `channel`, `instrument_ref`, `reversal_of`, `counterparty_raw`); whether a parser will fill `narration_norm` (N3); the `party_key` normalisation she applies.
- **Saket:** the HARD DSCR rule wording on `DSCR_PROFORMA` (decisions A18); Structuring calls `registry.proforma_dscr_request` + `FormulaPort.calc`, or `registry.dscr_proforma`; the corrected inverse guarantee (`EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E`); `DSCR_EMI_CAPACITY` returns 0 when there is no room and the shortfall is computed by the caller (`FormulaResult` has no params).

## 13. Post-freeze sync (4 Dec 2026)
**DONE, Fri 4 Dec 2026, 12:04 to 12:20 UTC (17:34 to 17:50 IST).** The freeze was brought forward from Sun 6 Dec 12:00 to Fri 4 Dec.
- Freeze checked: `git tag -l contracts-v1.0` prints the tag (commit `36a09a3`, PR #66); `git grep -n "CONTRACT_VERSION =" origin/integration -- src/saakshya/contracts` gives `src/saakshya/contracts/__init__.py:176:CONTRACT_VERSION = "1.0.0"`.
- Branch `docs/sathwik-week1-freeze-sync` created from a fresh `origin/integration` at `0030146` (merge of PR #70).
- What changed in contracts from 0.2.5 to 1.0.0 (`git diff 41a2b5a origin/integration -- src/saakshya/contracts`, 4 files): the version, `AuditAction.RECORD_REPLACED` (0.2.6: the store replaces a row of `metrics`, `risk_assessments`, `proposals` or `findings` within a run and audits it), the code `CHK_CAM_INSUFFICIENT_EVIDENCE`, and a `CaseReader` docstring. Nothing my code builds or reads changed; no code of mine changed. The store replacing findings within a run is what I asked for in REQUESTS_TO_NIKHIL #5.
- `make doctor`: `uv.lock sha256 : 1c0598087e5d8279afcfec7297b7ffd747e3ea4e8bdd9d3e433341ee0ff8975e`, python 3.12.16, `ALL PINNED PACKAGES MATCH`.
- `make check`: "All checks passed!", "444 files already formatted", mypy "Success: no issues found in 167 source files", "Contracts: 5 kept, 0 broken.", `2162 passed, 4 xfailed in 83.14s`.
- `pytest -m unit -q`: `1705 passed, 457 deselected, 4 xfailed in 54.98s`.
- `pytest -q` (full): `2162 passed, 4 xfailed in 78.51s`.
- My folders, `pytest tests/finance tests/recon tests/cash_flow tests/fraud tests/benchmarks -q`: `406 passed, 4 xfailed in 17.12s` (377 finance, 0 recon, 7 + 4 xfailed Cash-Flow, 7 Fraud, 15 benchmarks). The 4 xfails are the strict A6/A9 test T-A69-01, one per scenario, expected until the real agents write metrics (Week 2).
- Coverage of the same run with `--cov-branch`: 100 % line and branch, 1212 statements, 342 branches (kernel/finance, both agents, `benchmarks/accuracy/scoring.py`).
- Nothing failed; nothing was fixed. This report is FINAL as of 4 Dec 2026.
