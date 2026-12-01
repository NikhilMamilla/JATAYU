# Spike verdicts (Sathwik)
Each entry: question, method, results, verdict, what is still unverified. Results are pasted from real runs.

## F1 Decimal and paise (part 1 run Tue 1 Dec 2026; part 2 due Wed 2 Dec)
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

**Unverified / part 2 (Wed 2 Dec).** Inverse-formula accuracy `MAX_PRINCIPAL_FOR_EMI(EMI_AMORT(P)) <= P` and the paise tolerance, over the grid Rs 10,000-10 crore x 0-36 % x 3-360 months, using the kernel functions. Cross-machine repeatability is argued (no float, no clock, exact integer/rational maths), and checked only inside the pinned container so far.

## F2-F5
Not started (see STATUS.md).
