"""Spike F1, part 2: inverse accuracy of the kernel's EMI_AMORT and MAX_PRINCIPAL_FOR_EMI.

Grid from the brief: principals Rs 10,000 to Rs 10 crore, rates 0 to 36 %, tenures 3 to 360 months.

Run from the repo root:
    docker compose -f docker/docker-compose.yml run --rm dev python spikes/sathwik/f1_decimal/f1_part2_inverse_grid.py

Checks per loan (P, rate, n):
  E   = emi_amort(P)                 P2 = max_principal_for_emi(E)        E2 = emi_amort(P2)
  G3  P <= P2 < P + n                (the brief's "MAX_PRINCIPAL(EMI(P)) <= P" is reversed: since
                                       the EMI is rounded UP, it can always carry at least P)
  G1  E2 <= E                        (an offered loan never needs more than the capacity)
  G2  E2 >= E - 1                    (and wastes at most one paise of capacity)
  G4  E * n >= P
"""

from __future__ import annotations

import sys
import time
from collections import Counter

sys.path.insert(0, "src")

from saakshya.kernel.finance.amortisation import emi_amort, max_principal_for_emi  # noqa: E402

RUPEE = 100
principals = [10_000 * RUPEE]
while principals[-1] < 10_00_00_000 * RUPEE:  # geometric steps of about 1.5x up to Rs 10 crore
    principals.append(min(principals[-1] * 3 // 2 + 7, 10_00_00_000 * RUPEE))
rates = list(range(0, 3601, 50)) + [1, 3599]
tenures = [3, 6, 9, 12, 18, 24, 36, 48, 60, 84, 120, 180, 240, 300, 360]


def main() -> None:
    start = time.perf_counter()
    failures: Counter[str] = Counter()
    max_gap = 0
    gap_hist: Counter[int] = Counter()
    wasted: Counter[int] = Counter()
    checked = 0
    for p in principals:
        for rate in rates:
            for n in tenures:
                e = emi_amort(p, rate, n)
                assert isinstance(e, int), (p, rate, n, e)
                p2 = max_principal_for_emi(e, rate, n)
                assert isinstance(p2, int), (p, rate, n, p2)
                e2 = emi_amort(p2, rate, n)
                assert isinstance(e2, int), (p2, rate, n, e2)
                checked += 1
                gap = p2 - p
                max_gap = max(max_gap, gap)
                gap_hist[min(gap, 10)] += 1
                wasted[e - e2] += 1
                if not p <= p2 < p + n:
                    failures["G3"] += 1
                if e2 > e:
                    failures["G1"] += 1
                if e2 < e - 1:
                    failures["G2"] += 1
                if e * n < p:
                    failures["G4"] += 1
    elapsed = time.perf_counter() - start
    print(f"grid: {len(principals)} principals x {len(rates)} rates x {len(tenures)} tenures")
    print(
        f"loans checked: {checked:,} in {elapsed:.1f} s ({elapsed / checked * 1e6:.0f} us per loan, 3 calls)"
    )
    print(f"failures: {dict(failures) or 'none'}")
    print(
        f"P2 - P (paise the rounded-up EMI can carry beyond P): max {max_gap}; histogram (10 = 10+): "
        f"{dict(sorted(gap_hist.items()))}"
    )
    print(
        f"E - E2 (capacity paise left unused by the offered loan): {dict(sorted(wasted.items()))}"
    )


if __name__ == "__main__":
    main()
