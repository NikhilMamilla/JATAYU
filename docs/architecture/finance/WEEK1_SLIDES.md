# Week 1 presentation input: Sathwik (finance, recon, Cash-Flow and Fraud agents, benchmarks)
Written 2 Dec 2026 for the Week-1 presentation (6/7 Dec). For Nikhil and Rishith to place into
`docs/weekly/slides/week1_slides.md` (owned by Rishith), next to Rishith's slides 5-7, in the same
WORKING / STUB / PLANNED style. Every number comes from a real run in the pinned dev container on
2 Dec 2026 (`make doctor`: ALL PINNED PACKAGES MATCH). All data is synthetic.

## Slide line for slide 4 (already added there)
- Sathwik: money maths and 6 cash-flow calculators WORKING (361 tests, 100 % line+branch); Cash-Flow and Fraud agents STUB on contracts v0.1; recon/fraud detectors PLANNED (Week 2, design final)

## Proposed slide A. Finance kernel (Sathwik): WORKING
- Money is integer paise; ratios are Decimal (4 places, half-even); no float anywhere (static guard)
- EMI and "largest loan for this EMI" are exact (`Fraction`): float was wrong on 49 % and 50-digit Decimal on 33 % of exact-paise boundaries; 27,000-loan inverse grid clean
- Cash-flow calculators WORKING: credit classification (6 rules, every exclusion has a reason code), monthly and period flows, cash-deposit share, cheque/mandate bounces, average daily balance, overlapping-statement de-duplication
- Missing or zero data gives INCONCLUSIVE with a reason, never 0 and never a guess
- 361 tests (Hypothesis properties, a month-by-month repayment oracle, hostile narrations); 100 % line and branch on all 12 finance modules, both agents and the benchmark scorer

## Proposed slide B. Fraud and reconciliation (Sathwik): DESIGN FINAL, CODE WEEK 2
- Detectors designed: circular trading (bounded cycle search), round-tripping, window dressing, GST vs bank mismatch, related party, reversal pattern, unit anomaly
- Every fraud flag must cite the transaction rows (evidence ids) it rests on; a search that hits its budget says so (never "clean")
- Spikes done: own bounded cycle search (networkx was unbounded and order-dependent), party-name matching (91 % recall at the POSSIBLE threshold), narration rules (144 labelled strings, 0 misses, 2 false matches)
- Benchmark scorer WORKING: recall, precision, evidence recall; refuses hold-out seeds

## Proposed slide C. Integration status (Sathwik)
- WORKING on contracts v0.1: adapter from the contract `Transaction` / `BankStatement` to the kernel types; ABB runs end to end on contract rows
- STUB: Cash-Flow and Fraud agents return a contract-valid `AgentOutput`, write nothing, name what is missing; bad input fails closed with an error and no partial output
- PLANNED Week 2: EMI detection, DSCR, month-end spike, all fraud detectors, real agents, tuning on development seeds only
- BLOCKED / needed (CCR-003 section 14.3): ITR, financial-statement (DSCR) and KYC related-person fields; signed balances for overdraft accounts; INCONCLUSIVE metrics without a value; 7 metric and 6 finding codes; decisions on ISSUE-1 (several statements per case) and ISSUE-2 (one tolerance)

## Likely questions and short answers
| Question | Answer |
|---|---|
| Why not float? | Paise must be exact; float lost a paisa on about half of the EMI boundary cases we tested (spike F1). |
| Can the LLM change a number? | No. Every metric is computed in `kernel/finance`; the LLM is not called by these agents at all. |
| What if a statement is missing a month? | The metric is PARTIAL with the gap months named; gap months are never bridged. |
| How do you avoid false fraud flags? | A flag needs cited transactions; fuzzy name matches can raise at most MEDIUM; detector thresholds are tuned on development seeds only and measured on hold-out seeds. |
| Why are the agents stubs? | Contracts v0.1 lack fields the real metrics need (list in CCR-003 section 14); the stubs prove the input path and the fail-closed behaviour now. |
