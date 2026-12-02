"""Spike F1, part 1: is float good enough for money? What do ints + Decimal cost?

Throwaway experiment (spikes are never imported by src). Uses `random` with a fixed seed and
floats ON PURPOSE, to show what goes wrong; the kernel itself uses neither.

Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f1_decimal/f1_part1_float_vs_exact.py

Experiments
  E1 summing many small paise amounts: float rupees vs int paise
  E2 EMI with float vs EMI with 50-digit Decimal, both rounded UP to the paise, 100,000 random loans
  E3 repeatability: the Decimal EMI list computed twice, once in shuffled order -> same SHA-256?
  E4 cost of Decimal (1 + r) ** n for n up to 360 at 50 digits
Part 2 (f1_part2_inverse_grid.py, run 1 Dec 2026; uses kernel emi_amort / max_principal_for_emi): inverse-formula grid.
"""

from __future__ import annotations

import decimal
import hashlib
import math
import random
import sys
import timeit
from decimal import Decimal
from fractions import Fraction

SEED = 20261201
N_LOANS = 100_000


def ctx() -> decimal.Context:
    return decimal.Context(prec=50, rounding=decimal.ROUND_HALF_EVEN)


def emi_decimal(principal_paise: int, rate_bps: int, n: int) -> int:
    with decimal.localcontext(ctx()):
        if rate_bps == 0:
            return -(-principal_paise // n)
        r = Decimal(rate_bps) / Decimal(10000) / Decimal(12)
        growth = (1 + r) ** n
        emi = Decimal(principal_paise) * r * growth / (growth - 1)
        return int(emi.to_integral_value(rounding=decimal.ROUND_CEILING))


def emi_fraction(principal_paise: int, rate_bps: int, n: int) -> int:
    """Exact rational EMI: r = rate_bps / 120000 exactly, no rounding until the final ceiling."""
    if rate_bps == 0:
        return -(-principal_paise // n)
    r = Fraction(rate_bps, 120_000)
    growth = (1 + r) ** n
    emi = principal_paise * r * growth / (growth - 1)
    return math.ceil(emi)


def emi_float(principal_paise: int, rate_bps: int, n: int) -> int:
    if rate_bps == 0:
        return math.ceil(principal_paise / n)
    r = rate_bps / 10000 / 12
    growth = (1 + r) ** n
    return math.ceil(principal_paise * r * growth / (growth - 1))


def e1_summing() -> None:
    print("== E1 summing 1,000,000 credits of Rs 0.10 (10 paise) ==")
    float_total = 0.0
    for _ in range(1_000_000):
        float_total += 0.10
    int_total = sum(10 for _ in range(1_000_000))
    print(f"  float rupees total : {float_total!r}   (exact answer is 100000.0)")
    print(f"  int paise total    : {int_total} paise = Rs {int_total // 100}.{int_total % 100:02d}")
    print(f"  float error        : {float_total - 100000:.10f} rupees")
    rng = random.Random(SEED)
    amounts = [rng.randint(1, 10**9) for _ in range(100_000)]
    fsum_order1 = sum(a / 100 for a in amounts)
    rng.shuffle(amounts)
    fsum_order2 = sum(a / 100 for a in amounts)
    print(
        f"  100k random credits, float sum in two orders equal? {fsum_order1 == fsum_order2}"
        f"  (difference {fsum_order1 - fsum_order2!r} rupees)"
    )
    print("  int paise sums are exact and order-independent by construction.")


def random_loans() -> list[tuple[int, int, int]]:
    rng = random.Random(SEED)
    loans = []
    for _ in range(N_LOANS):
        principal = rng.randint(10_000_00, 10_00_00_000_00)  # Rs 10,000 .. Rs 10 crore, in paise
        rate = rng.randint(0, 3600)  # 0 .. 36 % in bps
        tenure = rng.randint(3, 360)
        loans.append((principal, rate, tenure))
    return loans


def e2_emi_float_vs_decimal(loans: list[tuple[int, int, int]]) -> list[int]:
    print(
        f"== E2 EMI float vs Decimal over {N_LOANS:,} random loans (Rs 10k-10cr, 0-36 %, 3-360 m) =="
    )
    exact = []
    differ = 0
    worst = 0
    example = None
    for p, rate, n in loans:
        d = emi_decimal(p, rate, n)
        f = emi_float(p, rate, n)
        exact.append(d)
        if d != f:
            differ += 1
            if abs(d - f) > worst:
                worst = abs(d - f)
                example = (p, rate, n, d, f)
    print(
        f"  loans where float EMI != Decimal EMI (after rounding up to paise): {differ:,}"
        f" ({differ * 100 / N_LOANS:.3f} %)"
    )
    print(f"  largest difference: {worst} paise")
    if example:
        p, rate, n, d, f = example
        print(f"  example: P={p} paise, rate={rate} bps, n={n}: Decimal EMI={d}, float EMI={f}")
    return exact


def e2b_exact_boundaries() -> None:
    """Loans whose true EMI is an exact whole number of paise.

    With n = 1 the EMI is P * (1 + r) exactly. Pick P a multiple of 1200 and r = rate_bps / 120000
    so that P * r is an integer: then the true EMI is an integer, ceil must not add a paise.
    """
    print("== E2b boundary loans whose exact EMI is a whole number of paise (n = 1) ==")
    checked = 0
    wrong = {"float": 0, "decimal50": 0, "fraction": 0}
    examples: dict[str, tuple[int, int, int, int]] = {}
    for rate in range(1, 3601):
        for principal in (120_000 * k for k in range(1, 51)):  # Rs 1,200 .. Rs 60,000
            exact = principal + principal * rate // 120_000  # P*(1+r), an integer here
            checked += 1
            for name, fn in (
                ("float", emi_float),
                ("decimal50", emi_decimal),
                ("fraction", emi_fraction),
            ):
                got = fn(principal, rate, 1)
                if got != exact:
                    wrong[name] += 1
                    examples.setdefault(name, (principal, rate, exact, got))
    print(f"  boundary loans checked: {checked:,}")
    for name, count in wrong.items():
        print(f"  {name:9s} wrong on {count:,} ({count * 100 / checked:.2f} %)")
    for name, (p, rate, exact, got) in examples.items():
        print(
            f"  {name} example: P={p} paise, rate={rate} bps, n=1: exact EMI={exact}, computed={got}"
        )


def e3_repeatability(loans: list[tuple[int, int, int]], first: list[int]) -> None:
    print("== E3 repeatability of Decimal EMI ==")
    h1 = hashlib.sha256(",".join(map(str, first)).encode()).hexdigest()
    order = list(range(len(loans)))
    random.Random(SEED + 1).shuffle(order)
    second = [0] * len(loans)
    for i in order:
        second[i] = emi_decimal(*loans[i])
    h2 = hashlib.sha256(",".join(map(str, second)).encode()).hexdigest()
    print(f"  run 1 sha256: {h1}")
    print(f"  run 2 sha256 (shuffled evaluation order): {h2}")
    print(f"  identical: {h1 == h2}")


def e4_power_cost() -> None:
    print("== E4 cost of Decimal (1 + r) ** n at 50 digits ==")
    for n in (12, 60, 120, 240, 360):

        def op(n: int = n) -> Decimal:
            with decimal.localcontext(ctx()):
                r = Decimal(1250) / Decimal(10000) / Decimal(12)
                return (1 + r) ** n

        reps = 20_000
        t = timeit.timeit(op, number=reps)
        print(f"  n={n:3d}: {t / reps * 1e6:7.2f} microseconds per power")
    full = timeit.timeit(lambda: emi_decimal(50_00_000_00, 1250, 360), number=20_000)
    print(f"  full EMI (n=360): {full / 20_000 * 1e6:.2f} microseconds per call")


def e5_fraction(loans: list[tuple[int, int, int]], decimal_emis: list[int]) -> None:
    print("== E5 exact rational (fractions.Fraction) EMI ==")
    sample = loans[:20_000]
    mismatches = [
        (loan, decimal_emis[i], emi_fraction(*loan))
        for i, loan in enumerate(sample)
        if emi_fraction(*loan) != decimal_emis[i]
    ]
    print(f"  random loans compared with Decimal-50: {len(sample):,}; different: {len(mismatches)}")
    for (p, rate, n), d, fr in mismatches[:3]:
        print(f"    P={p}, rate={rate}, n={n}: decimal50={d}, fraction={fr}")
    for n in (12, 120, 360):
        t = timeit.timeit(lambda n=n: emi_fraction(50_00_000_00, 1250, n), number=2_000)
        print(f"  Fraction EMI n={n:3d}: {t / 2_000 * 1e6:8.1f} microseconds per call")
    worst = timeit.timeit(lambda: emi_fraction(10_00_00_000_00, 3599, 360), number=500)
    print(f"  Fraction EMI worst case (rate 3599 bps, n=360): {worst / 500 * 1e6:.1f} microseconds")


def main() -> None:
    print(f"python {sys.version.split()[0]}, decimal module {decimal.__version__}, seed {SEED}")
    e1_summing()
    loans = random_loans()
    exact = e2_emi_float_vs_decimal(loans)
    e2b_exact_boundaries()
    e3_repeatability(loans, exact)
    e4_power_cost()
    e5_fraction(loans, exact)


if __name__ == "__main__":
    main()
