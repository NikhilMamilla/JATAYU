# Week 1 presentation input: Sathwik (finance, recon, Cash-Flow and Fraud agents, benchmarks)
Written 2 Dec 2026 for the Week-1 presentation (6/7 Dec). For Nikhil and Rishith to place into
`docs/weekly/slides/week1_slides.md` (owned by Rishith), next to Rishith's slides 5-7, in the same
WORKING / STUB / PLANNED style. Every number comes from a real run in the pinned dev container on
2 Dec 2026 (`make doctor`: ALL PINNED PACKAGES MATCH). All data is synthetic.

Corrected 3 Dec 2026 to the state after contracts v0.2.2: test counts from `make check` on
branch `feat/sathwik-week1-close` (1154 passed in the repo; 397 in tests/finance,
tests/cash_flow, tests/fraud and tests/benchmarks; 100 % line and branch on those modules).

## Slide line for slide 4 (already added there)
- Sathwik: on contracts v0.2.2, money maths, 6 cash-flow calculators and FormulaPort.calc (EMI, DSCR, DSCR_PROFORMA) WORKING (`make check`: 1154 tests pass, 397 of them finance/agents/benchmarks, 100 % line+branch); Cash-Flow and Fraud agents STUB; recon/fraud detectors PLANNED (Week 2, design final)

## Proposed slide A. Finance kernel (Sathwik): WORKING
- Money is integer paise; ratios are Decimal (4 places, half-even); no float anywhere (static guard)
- EMI and "largest loan for this EMI" are exact (`Fraction`): float was wrong on 49 % and 50-digit Decimal on 33 % of exact-paise boundaries; 27,000-loan inverse grid clean
- Cash-flow calculators WORKING: credit classification (6 rules, every exclusion has a reason code), monthly and period flows, cash-deposit share, cheque/mandate bounces, average daily balance, overlapping-statement de-duplication
- Missing or zero data gives INCONCLUSIVE with a reason, never 0 and never a guess
- `FormulaPort.calc` WORKING on the contract requests: EMI, max principal, DSCR, DSCR_PROFORMA (proposed loan's exact first-year service), DSCR EMI capacity, safe division, bp to ratio
- 397 tests (Hypothesis properties, a month-by-month repayment oracle, hostile narrations); 100 % line and branch on all 12 finance modules, both agents and the benchmark scorer

## Proposed slide B. Fraud and reconciliation (Sathwik): DESIGN FINAL, CODE WEEK 2
- Detectors designed: circular trading (bounded cycle search), round-tripping, window dressing, GST vs bank mismatch, related party, reversal pattern, unit anomaly
- Every fraud flag must cite the transaction rows (evidence ids) it rests on; a search that hits its budget says so (never "clean")
- Spikes done: own bounded cycle search (networkx was unbounded and order-dependent), party-name matching (91 % recall at the POSSIBLE threshold), narration rules (144 labelled strings, 0 misses, 2 false matches)
- Benchmark scorer WORKING: recall, precision, evidence recall; refuses hold-out seeds

## Proposed slide C. Integration status (Sathwik)
- WORKING on contracts v0.2.2: the calculators take the contract `Transaction` / `BankStatement` directly; `case_rows` checks what the contract does not check across rows and statements (fail closed)
- STUB: Cash-Flow and Fraud agents return a contract-valid `AgentOutput`, write nothing, name what is missing; bad input fails closed with an error and no partial output
- PLANNED Week 2: EMI detection, month-end spike, all recon and fraud detectors, real agents writing metrics, tuning on development seeds only
- CCR-003 decisions accepted (v0.2.2 delivered the fields, signed CC/OD balances, INCONCLUSIVE metrics and codes); open needs N1-N4 for v0.2.3 listed in CCR-003 section 15.1; A6 and A9 PENDING

## Likely questions and short answers
| Question | Answer |
|---|---|
| Why not float? | Paise must be exact; float lost a paisa on about half of the EMI boundary cases we tested (spike F1). |
| Can the LLM change a number? | No. Every metric is computed in `kernel/finance`; the LLM is not called by these agents at all. |
| What if a statement is missing a month? | The metric is PARTIAL with the gap months named; gap months are never bridged. |
| How do you avoid false fraud flags? | A flag needs cited transactions; fuzzy name matches can raise at most MEDIUM; detector thresholds are tuned on development seeds only and measured on hold-out seeds. |
| Why are the agents stubs? | The calculators are ready on contracts v0.2.2; the agents that write metrics and the detectors are Week 2 work. The stubs prove the input path and the fail-closed behaviour now. |
