# Spike verdicts (Sathwik)
Each entry: question, method, results, verdict, what is still unverified. Results are pasted from real runs.

## F1 Decimal and paise (parts 1 and 2 run 1 Dec 2026): DONE
**Question.** Is float acceptable for money maths? Do ints + Decimal give exact, repeatable results? What do they cost? Which rounding rules follow?

**Method.** `spikes/sathwik/f1_decimal/f1_part1_float_vs_exact.py` (seed 20261201), run in the dev container:
`docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f1_decimal/f1_part1_float_vs_exact.py`
EMI formula in all variants: `EMI = P r (1+r)^n / ((1+r)^n - 1)`, `r = rate_bps / 10000 / 12`, rounded UP to the paise.

**Results (python 3.12.16, decimal 1.70).**
| Exp. | What | Result |
|---|---|---|
| E1 | 1,000,000 credits of Rs 0.10 summed | float rupees: `100000.00000133288`; int paise: exactly 10,000,000 paise |
| E1 | 100k random credits, float sum in two orders | equal on this data (difference 0.0); float order-independence is NOT guaranteed in general, int sums are |
| E2 | 100,000 random loans (Rs 10k-10cr, 0-36 %, 3-360 m): float EMI vs 50-digit Decimal EMI | **0 differences**: random loans almost never land on an exact paise boundary |
| E2b | 180,000 loans whose true EMI is a whole number of paise (n = 1, P multiple of 1200) | float wrong on **88,858 (49.37 %)**; 50-digit Decimal wrong on **60,000 (33.33 %)**; exact `Fraction` wrong on **0** |
| E2b | example | P = 120000 paise, 1 bp, n = 1: exact EMI 120001; Decimal-50 gave 120002 (rounding of r = 1/120000 left a tiny excess, ceiling added a paise) |
| E3 | Decimal EMI list for 100k loans computed twice, second run in shuffled order | identical SHA-256 (`ddfda941...3be359`) |
| E4 | cost of Decimal `(1+r)**n`, 50 digits | 5.1 us (n=12) to 6.3 us (n=360); full EMI 9.5 us |
| E5 | exact `Fraction` EMI vs Decimal-50 on 20,000 random loans | 0 differences |
| E5 | cost of `Fraction` EMI | 16.8 us (n=12), 26.4 us (n=120), 57.9 us (n=360); worst case (3599 bp, n=360, Rs 10 cr) 182.9 us |

**Verdict (part 1).**
1. No float anywhere in money maths: confirmed (E1, E2b).
2. **Change from the brief:** a 50-digit Decimal is NOT exact enough for "round up to the paise" at exact boundaries (E2b: 33 % wrong by 1 paise). The amortisation formulas (`EMI_AMORT`, `MAX_PRINCIPAL_FOR_EMI`) will compute in **exact rational arithmetic** (`fractions.Fraction`, standard library, no float) and round **once**, at the end: EMI rounds UP (ceiling), principal capacity rounds DOWN (floor). Cost is at most about 0.2 ms per call, negligible for Structuring.
3. Decimal (50-digit local context) stays the representation for ratios and for `safe_div`; ratios are quantised once to 4 dp with ROUND_HALF_EVEN (as implemented in `numeric.py`).

### Part 2 (run 1 Dec 2026): inverse accuracy of the kernel functions
**Correction to the brief.** The brief states the inverse check as `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P`. That inequality is reversed: because the EMI is rounded UP, it can always carry **at least** P. The property Structuring needs is the other composition, "the loan offered for an EMI capacity never needs more than that capacity". The checks used (derivations in `finance_design.md` section 2.3):
- G1 `EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) <= E`
- G2 `EMI_AMORT(MAX_PRINCIPAL_FOR_EMI(E)) >= E - 1`
- G3 `P <= MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) < P + n`
- G4 `EMI_AMORT(P) * n >= P`

**Method.** `spikes/sathwik/f1_decimal/f1_part2_inverse_grid.py` calls the kernel `emi_amort` / `max_principal_for_emi`. Grid: 24 principals (Rs 10,000 to Rs 10 crore, about 1.5x steps) x 75 rates (0 to 3600 bp in 50 bp steps, plus 1 and 3599) x 15 tenures (3 to 360 months).

**Results.**
| Check | Result |
|---|---|
| loans checked | 27,000 in 3.0 s (111 us per loan for 3 calls) |
| G1, G2, G3, G4 failures | **none** |
| `P2 - P` (paise the rounded-up EMI carries beyond P) | max 355 paise (Rs 3.55); always below n as G3 predicts |
| `E - E2` (capacity left unused by the offered loan) | 0 paise on all 27,000 loans |
The same four properties are also hypothesis-tested in `tests/finance/test_amortisation.py` (P-AMT-01..05), and EMIs are checked against an independent month-by-month repayment schedule (P-AMT-06, T-AMT-08).

**Verdict (F1 final).**
1. No float anywhere in money maths.
2. Amortisation uses exact `Fraction` arithmetic with one final rounding: EMI rounds UP, maximum principal rounds DOWN. Inverse tolerance: an offered loan uses between E-1 and E paise of an E-paise capacity (0 unused on the whole grid), and a principal's own EMI can carry fewer than n extra paise.
3. Ratios: 50-digit local Decimal context, quantised once to 4 dp, ROUND_HALF_EVEN. Shares: integer basis points, ROUND_HALF_EVEN. Averages of paise (ABB): integer paise, half-up (definition in the finance design note).
4. Performance is not a concern: worst case about 0.2 ms per EMI.

**Still unverified.** Cross-machine repeatability is argued (no float, no clock, exact integer/rational maths) but has only been run inside the pinned container on one machine.

## F2 Cycle search (run 1 Dec 2026): DONE
**Question.** Use `networkx.simple_cycles(G, length_bound=k)` or our own bounded DFS for the Fraud agent's circular-trading search? Requirements: correct, deterministic order, stoppable by a deterministic operation budget (agents are synchronous; the orchestrator cannot interrupt them), refuses oversized graphs.

**Method.** `spikes/sathwik/f2_cycles/f2_cycle_search.py` (networkx 3.7, fixed seeds), run in the dev container:
`docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f2_cycles/f2_cycle_search.py`
Own DFS: for each start node in sorted order, depth-first over sorted neighbours that sort after the start node and are not on the path, up to `k` nodes; a cycle is reported when an edge returns to the start, so every cycle is found exactly once, rooted at its smallest node. One operation = one edge examined.

**Results.**
| Graph | k | cycles | networkx s / MB | DFS s / MB | DFS ops | same set | nx order stable (re-run / other insertion order) | DFS order stable (other insertion order) |
|---|---|---|---|---|---|---|---|---|
| sparse 500 nodes / 3000 edges | 5 | 1,804 | 7.59 / 1.5 | 3.32 / 0.2 | 991,738 | yes | yes / **no** | yes |
| moderate 100 / 2000 | 4 | 41,024 | 3.42 / 3.6 | 11.21 / 3.3 | 4,127,272 | yes | yes / **no** | yes |
| complete 12 | 5 | 22,484 | 0.30 / 1.7 | 0.67 / 1.8 | 247,456 | yes | yes / **no** | yes |
| complete 16 | 5 | 116,992 | 1.47 / 9.9 | 4.46 / 9.9 | 1,755,120 | yes | yes / **no** | yes |
| complete 20 | 5 | 403,636 | 5.12 / 35.0 | 21.10 / 34.9 | 7,669,464 | yes | yes / **no** | yes |
| complete 12, deep | 6 | 133,364 | 1.64 / 12.4 | 3.64 / 12.3 | 1,467,136 | yes | yes / **no** | yes |
| planted 4-cycle in 200/600 noise | 5 | 71 | 0.39 / 0.4 | 0.05 / 0.0 | 14,608 | yes (planted `P0>P1>P2>P3` found) | yes / **no** | yes |
- Correctness: on 200 random 7-node graphs (1,728 cycles of length <= 5 in total) both methods matched a brute-force oracle exactly; 0 mismatches each.
- Budget: DFS on complete-20 with `max_ops=100,000` stopped at exactly 100,000 ops with 5,266 cycles, `truncated=True`, identical on reversed insertion order; with `max_cycles=5,000` it stopped at 5,000 cycles.
- **networkx cannot be budgeted:** on a 5-layer x 40-node graph (every cycle has length exactly 5, so none fit `length_bound=4`) a single `next()` call ran **20.1 s** and returned nothing. A synchronous agent has no way to stop it in between. The DFS on the same graph stopped at its 200,000-op budget with `truncated=True`.

**Verdict.**
1. **Own bounded DFS in `kernel/recon`** (pure Python, sorted adjacency, operation and cycle budgets, optional `should_stop()` poll for the wall-time guard). Reasons: deterministic order whatever the insertion order (networkx's order changed on every graph), a deterministic operation budget (impossible with networkx), and no untyped `networkx` import in the strict-mypy kernel.
2. networkx stays useful **in tests** as an independent oracle (same cycle SET after canonical rotation).
3. Speed: the DFS runs at about 3 us per operation on this machine (991,738 ops in 3.3 s). Provisional config (CCR-003 item 11): `cycle_max_ops: 2000000` (about 6-7 s here), `cycle_max_cycles: 10000`, `max_graph_nodes: 5000`, `max_graph_edges: 50000`.
4. Week-2 optimisations, before tuning budgets: search only inside strongly connected components of size >= 2 (most transaction-graph nodes are on no cycle); filter edges by the 90-day window and amount rules first; keep the path as a set as well as a list.

**Still unverified.** Behaviour on real-shaped transaction graphs (Nikhil's fixtures, not yet published); the SCC optimisation; the timings on other machines (the budget is in operations, so the results are identical everywhere, only the wall time differs).

## F3 Fuzzy party matching (run 1 Dec 2026): DONE
**Question.** With the standard library only, how should counterparty names be canonicalised and scored, and which thresholds give EXACT (merge in the graph) and POSSIBLE (report only)?

**Method.** `spikes/sathwik/f3_party_match/f3_party_match.py`: 109 hand-written **synthetic** name pairs (56 same party: suffixes, honorifics, word order, typos, spellings, UPI handles, references; 53 different parties with similar names, including "same name, different firm type"). Score = max(difflib matching ratio, token Jaccard) on canonical names, integer basis points (no float). Two canonicalisations compared:
- v1 (the brief's proposal): drop honorifics, legal words AND firm-type words (TRADERS, ENTERPRISES, TRADING), abbreviations expanded, references/UPI domains/IFSC removed, tokens sorted.
- v2: keep firm-type words; drop only legal-form words (PVT, LTD, LLP, CO, COMPANY, THE, AND); one spelling for SRI/SHRI/SREE/SHREE; singular == plural (simple suffix rule).

**Results.**
| Measure | v1 | v2 |
|---|---|---|
| Different firms with IDENTICAL canonical names (wrong merge) | **3** (`SRI LAKSHMI ENTERPRISES`/`SRI LAKSHMI TRADERS`, `SHREE GANESH TRADERS`/`SHREE GANESH ENTERPRISES`, `GUPTA TRADERS`/`GUPTA TRADING CO`) | **0** |
| Same party with identical canonical names | 21/56 | 31/56 |
| Score >= 9500: TP / FP | 41 / 4 | 44 / 1 |
| Score >= 9000: TP / FP | 46 / 10 | 49 / 8 |
| Score >= 8500: TP / FP (precision, recall) | 48 / 17 (73.8 %, 85.7 %) | 51 / 16 (76.1 %, 91.0 %) |
| Deterministic (second pass identical) | yes | yes |
v2 misses even as POSSIBLE (< 8500): `ravikumar@okhdfcbank` vs `RAVI KUMAR` (joined name in a UPI handle, 5263), `KAVYA MEDICALS` vs `KAVYA MEDICALS AND GENERAL STORES` (6500), `NAVEEN KUMAR REDDY` vs `NAVEEN REDDY` (8000), `ASHOK SPARES` vs `ASHOK SPARE PARTS` (8148), `VIJAYA DAIRY` vs `VIJAYA DAIRY FARM` (8275).
High-scoring different parties under v2: `ARUNA`/`KARUNA TEXTILES` 9629, `SHAKTI`/`SHANTI TEXTILES` 9285, `RAJESH`/`RAKESH SHARMA` 9230, `PATEL`/`PATIL MOTORS` 9090.

**Verdict.**
1. Use **v2** canonicalisation. **Correction to the brief:** dropping firm-type words (TRADERS, ENTERPRISES) "for matching only" merges different firms with identical canonical names; they are kept.
2. **EXACT = identical canonical names** (not "score >= 9500"): a high score alone is not safe to merge (ARUNA vs KARUNA scores 9629). Only EXACT merges graph nodes. On this set: 0 wrong merges.
3. **POSSIBLE = score >= 8500** (`recon.party_possible_score_bp: 8500` stays): 91 % recall; the 16 different-party pairs it lets through only produce LOW `POSSIBLE_SAME_PARTY` findings and capped "possible" cycles, never merges. Recall is preferred here because name variants are exactly how circular trading hides (architecture failure mode 6).
4. CCR-003 item 19 records the config change (`recon.party_exact_score_bp` is no longer needed).
5. Week 2: compare de-spaced strings too (fixes `RAVIKUMAR` vs `RAVI KUMAR`); measure on the generator's names.

**Still unverified.** Real bank counterparty strings; the generator's name variants; 109 pairs written by the same person who wrote the matcher (optimistic).

## F4 Narration rules (run 1 Dec 2026): DONE
**Question.** Precision and recall of the rule lists, including false-friend traps.

**Method.** `spikes/sathwik/f4_narration/f4_narration_rules.py` evaluates the kernel rules (`kernel/finance/narration.py`) on a hand-written synthetic corpus of **73 positive and 71 negative strings** over 7 rules. New rules added for this spike: EMI (with a veto for SIP / mutual fund / insurance / LIC mandates), SALARY, GST_PAYMENT.

**Results.**
| Rule | TP | FN | FP | TN |
|---|---|---|---|---|
| CASH | 10 | 0 | 0 | 10 |
| BOUNCE (return) | 12 | 0 | 0 | 10 |
| EMI | 11 | 0 | 0 | 11 |
| SALARY | 10 | 0 | 0 | 10 |
| REVERSAL | 10 | 0 | 1 | 9 |
| GST_PAYMENT | 10 | 0 | 0 | 10 |
| LOAN_DISBURSAL | 10 | 0 | 1 | 9 |
False matches: `REV SEMINAR` (REVERSAL: "REV" is also short for reverend/revenue) and `PRE DISBURSAL DOC FEE` (LOAN_DISBURSAL). Both are contained by how the rules are used: a REVERSAL narration excludes a credit only when a matching earlier debit exists, and LOAN_DISBURSAL is applied to credits only (a fee is a debit).

**Verdict.** Rules v1 adopted, unchanged after the run (not tuned to the two failures, to avoid overfitting a small corpus). Known ambiguities recorded: "REV" abbreviation, NACH mandates used for SIPs/insurance (handled by the veto), "I/W" vs "O/W" return wording (finance design 2.10).

**Still unverified / caveat.** The corpus and the rules were written by the same person, so these numbers are optimistic; the honest test is the generator's narration vocabulary (requested from Nikhil, CCR-003 item 12) and, later, real statements. Tested on synthetic text only.

## F5 Period maths: DONE (1 Dec 2026)
Implemented as `kernel/finance/periods.py` with tests (`tests/finance/test_periods.py`, T-PER-01..13, P-PER-01..02); edge-case table in the recon design note section 8.1.

## F3 and F4 re-measured on the generator's output (run 3 Dec 2026)
**Question.** How do the F3 matcher (v2 canonical names, `score_bp`) and the F4 rules v1 do on
the names and narrations Nikhil's generator actually emits? The set is the 4 scenarios
(`A_clean`, `B_circular`, `B_circular_single_account`, `C_hidden_instruction`), development seed
1, and only those strings. Nothing was retuned: the matcher, the thresholds and the rules are
exactly as on 1 Dec.

**Method.**
- `spikes/sathwik/f3_party_match/f3_generator_names.py`:
  - Strings: the applicant name in KYC, Udyam, bureau and loan application; the bank statement
    holder name (kind-P excerpt); each statement's `account_holder_key`; each row's
    `counterparty_raw`.
  - Ground truth: the party is taken from the generator's own `party_key` /
    `account_holder_key`.
  - Pairs: every two different strings within one case, 23 in all (6 same party, 17 different).
- `spikes/sathwik/f4_narration/f4_generator_vocab.py`:
  - All 80 transaction rows (12 distinct narrations, 4 shapes).
  - Each shape is labelled by what the generator builds it as. Sales credit, supplier payment
    and cycle leg are negatives for all 7 rules.
  - An unknown shape stops the run.

**Results next to the old numbers.**
| Measure | 1 Dec, own corpus | 3 Dec, generator output |
|---|---|---|
| F3 pairs (same / different) | 109 (56 / 53) | 23 (6 / 17) |
| F3 EXACT = identical canonical names: TP / FP / FN | 31 / 0 / 25 | 0 / 0 / 6 |
| F3 EXACT precision, recall | 100 %, 55.3 % | n/a (nothing matched), 0.0 % |
| F3 POSSIBLE >= 8500: TP / FP / FN | 51 / 16 / 5 | 0 / 9 / 6 |
| F3 POSSIBLE precision, recall | 76.1 %, 91.0 % | 0.0 %, 0.0 % |
| F4 strings (positive / negative) | 144 (73 / 71) | 80 rows (0 / 80) |
| F4 false matches | 2 (REVERSAL 1, LOAN_DISBURSAL 1) | 0 |
| F4 precision, recall | 73/75, 73/73 | not measurable (no positive in the generator vocabulary) |

The F3 POSSIBLE false positives (9) score 9545 or 9090. In each pair the names differ only in
the one letter that is the party's identity: `SYN A SYNTHETIC TRADERS PVT LTD` vs
`SYN B SYNTHETIC TRADERS PVT LTD`, and `SYN-PARTY-B_circular-A` vs `SYN-PARTY-B_circular-B`. The
6 misses are a display name against a party key, for example
`SYN A SYNTHETIC TRADERS PVT LTD` vs `SYN-PARTY-B_circular-A`, scoring 2272 to 5263.

**Verdict.**
- The generator does not exercise either component yet. That is a test-data gap, not
  evidence that they work or fail on real statements.
- F3:
  - The generator links parties by exact keys (`counterparty_raw == party_key ==`
    `account_holder_key`), so the graph needs no name matching on this data.
  - The name strings it does emit are adversarial for a similarity score: every pair of
    different parties is a one-letter difference. EXACT stayed safe (0 wrong merges).
  - POSSIBLE would raise only LOW `POSSIBLE_SAME_PARTY` findings, capped at MEDIUM by
    decisions A4.
- F4: no false match on 80 rows, but recall cannot be measured: the generator emits no cash,
  bounce, EMI, salary, reversal, GST or loan narration.
- The 1 Dec numbers stay the only measured precision and recall, with their caveat (corpus
  and rules by the same person).

**Proposals (not done, no retuning).**
1. Generator, for Nikhil: give `counterparty_raw` realistic name variants of the party's
   display name (`M/S`, `PVT LTD` dropped, a typo, a UPI handle), keeping `party_key` as the
   ground truth. F3 recall can then be measured on someone else's strings.
2. Generator: add rows each rule should catch (cash deposits, an own-cheque return and a
   received-cheque return, an EMI and a SIP mandate, salary, a refund after a debit, a GST
   challan, a loan disbursal) plus their look-alikes. This is the vocabulary asked for in
   CCR-003 item 12, and fits deferred scenarios D/E or the noise cases.
3. Matcher, Week 2 design question, not a retune: when a row carries `party_key`, use exact
   key equality and skip name scoring. Score names only when `party_key` is `None`.
4. Matcher: record "differs only in a short distinguishing token" (`SYN A` vs `SYN B`,
   `ARUNA` vs `KARUNA`) as a known POSSIBLE false-positive pattern. Measure it on proposal
   1's data before deciding anything.

**Still unverified.** Everything above is seed 1 only, and the generator is at commit
`dea96bf`; the rerun after the kind-T page move is pending
(docs/architecture/finance/scenario_dryrun.md). Nothing has been tested on real bank
statements.
