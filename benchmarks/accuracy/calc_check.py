"""Compare the independent loan calculations (`recalc_loan`) with the kernel on seeded random inputs.

    python -m benchmarks.accuracy.calc_check [CASES]        default 5000 cases for each comparison

Prints, for each calculation, how many inputs were compared and how many differ, with the first
differing input. Then the largest loan: how far Structuring's route (capacity, then the largest
principal for it) is below the definition (the largest principal whose pro-forma DSCR is at least
1.25), and whether it is ever above it. This runner imports the kernel; `recalc_loan` does not.
"""

from __future__ import annotations

import random
import statistics
import sys
from collections.abc import Callable
from decimal import Decimal

from benchmarks.accuracy import recalc_loan as rl
from saakshya.contracts.formulas import DscrEmiCapacityReq, DscrReq, EmiAmortReq
from saakshya.kernel.finance import registry
from saakshya.kernel.finance.amortisation import emi_amort, max_principal_for_emi

SEED = 20261227
LAKH = 100_000 * 100


def _dscr_req(pat: int, dep: int, fin: int, rep: int) -> DscrReq:
    return DscrReq(
        profit_after_tax_paise=pat,
        depreciation_paise=dep,
        finance_cost_paise=fin,
        principal_repayment_paise=rep,
    )


def _kernel_dscr(pat: int, dep: int, fin: int, rep: int) -> Decimal | None:
    value = registry.dscr_value(_dscr_req(pat, dep, fin, rep))
    return value if isinstance(value, Decimal) else None


def _kernel_proforma(args: tuple[int, ...]) -> str | None:
    pat, dep, fin, rep, p, rate, n = args
    result = registry.dscr_proforma(
        _dscr_req(pat, dep, fin, rep),
        EmiAmortReq(principal_paise=p, rate_bps=rate, tenure_months=n),
    )
    return result.value_text if result.status == "OK" else None


def _kernel_capacity(cfads: int, existing: int, min_dscr: str) -> int:
    result = registry.calc(
        DscrEmiCapacityReq(
            cfads_annual_paise=cfads,
            existing_debt_service_annual_paise=existing,
            min_dscr=Decimal(min_dscr),
        )
    )
    assert result.value_text is not None
    return int(result.value_text)


def _loan(rng: random.Random) -> tuple[int, int, int]:
    return rng.randrange(1, 50 * LAKH * 100), rng.randrange(0, 6_001), rng.randrange(1, 361)


def _compare(
    name: str,
    cases: int,
    rng: random.Random,
    make: Callable[[random.Random], tuple[int, ...]],
    mine: Callable[..., object],
    theirs: Callable[..., object],
) -> tuple[str, int, int, str]:
    differ, first = 0, ""
    for _ in range(cases):
        args = make(rng)
        a, b = mine(*args), theirs(*args)
        if a != b:
            differ += 1
            first = first or f"{args}: ours {a}, kernel {b}"
    return name, cases, differ, first


def _say(line: str) -> None:
    sys.stdout.write(line + "\n")


def _money(r: random.Random) -> int:
    return r.randrange(-(10**12), 10**12)


def _plus(r: random.Random) -> int:
    return r.randrange(0, 10**12)


def _capacity_input(r: random.Random) -> tuple[int, ...]:
    return (_money(r), _plus(r))


def _min_dscr(r: random.Random) -> str:
    return r.choice(["1.00", "1.10", "1.25", "1.3333", "1.50", "2.00"])


def _emi_capacity_rows(cases: int, rng: random.Random) -> tuple[str, int, int, str]:
    differ, first = 0, ""
    for _ in range(cases):
        cfads, existing = _capacity_input(rng)
        minimum = _min_dscr(rng)
        a, b = rl.emi_capacity(cfads, existing, minimum), _kernel_capacity(cfads, existing, minimum)
        if a != b:
            differ += 1
            first = first or f"{(cfads, existing, minimum)}: ours {a}, kernel {b}"
    return "EMI capacity at the minimum cover", cases, differ, first


def _proforma_mine(*args: int) -> str | None:
    value = rl.proforma_dscr(*args)
    return None if value is None else str(value)


def _proforma_theirs(*args: int) -> str | None:
    return _kernel_proforma(args)


def main(cases: int) -> None:
    rng = random.Random(SEED)  # noqa: S311 — seeded, deterministic test inputs, never crypto
    rows = [
        _compare("EMI", cases, rng, _loan, rl.emi, emi_amort),
        _compare(
            "Largest principal for an EMI",
            cases,
            rng,
            lambda r: (r.randrange(0, 10**10), r.randrange(0, 6_001), r.randrange(1, 361)),
            rl.max_principal,
            max_principal_for_emi,
        ),
        _compare(
            "DSCR from the accounts",
            cases,
            rng,
            lambda r: (_money(r), _plus(r), _plus(r), _plus(r)),
            rl.dscr_from_statements,
            _kernel_dscr,
        ),
        _compare(
            "Pro-forma DSCR with the new loan",
            cases,
            rng,
            lambda r: (_money(r), _plus(r), _plus(r), _plus(r), *_loan(r)),
            _proforma_mine,
            _proforma_theirs,
        ),
        _emi_capacity_rows(cases, rng),
    ]
    _say(f"seed {SEED}")
    for name, count, differ, first in rows:
        _say(f"{name}: {count} compared, {differ} differ" + (f" (first: {first})" if first else ""))

    gaps: list[int] = []
    above = equal = none = 0
    loans = max(cases // 10, 1)
    for _ in range(loans):
        cfads = rng.randrange(1 * LAKH, 500 * LAKH)
        existing = rng.randrange(0, 200 * LAKH)
        rate = rng.choice([1_100, 1_300, 1_500, 1_800, 2_200])
        months = rng.choice([12, 24, 36, 48, 60])
        capacity = _kernel_capacity(cfads, existing, "1.25")
        largest = rl.largest_loan(cfads, existing, "1.25", rate, months)
        if capacity == 0:
            none += 1
            continue
        offered = max_principal_for_emi(capacity, rate, months)
        assert isinstance(offered, int)
        if offered > largest:
            above += 1
        elif offered == largest:
            equal += 1
        gaps.append(largest - offered)
    _say(
        f"Largest loan, {loans} cases: {none} with no capacity; of the rest {above} above the "
        f"definition, {equal} equal, the others below it"
    )
    if gaps:
        _say(
            f"  below by (paise): median {statistics.median(gaps):.0f}, largest {max(gaps)}, "
            f"smallest {min(gaps)}"
        )


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 5_000)
