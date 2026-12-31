"""A study, not a rule: honest firms that trade in a triangle against real circles, and four ideas to tell them apart.

    python -m synthetic.lab.triangles [GROUPS] [FIRST_SEED]

It calls the real circle search (`kernel.recon.cycles`) and then asks each idea which of the circles found it would
keep. Nothing in the agents reads this file. The money is made up; the same seed always gives the same groups.

"First trip" counts only the one trip the officer reads first: the earliest one, and the one the search now shows."""

from __future__ import annotations

import itertools
import random
import statistics
import sys
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from functools import partial

from tests.recon.test_cycles import Move, case

from saakshya.kernel.recon.cycles import CircularCycle, Transfer, search_cycles

PAYMENTS = (2, 4, 8, 12, 24)
RING = (("A", "B"), ("B", "C"), ("C", "A"))
QUICK_DAYS = 7
UNUSUAL = 2
SAME_BP = 100
SIZES = 10
WHICH = ("earliest trip", "shown trip")


@dataclass(frozen=True, slots=True)
class Kind:
    """How a real circle looks. `size` compares it with the usual payment between the firms."""

    name: str
    size: int
    times: int = 1
    round_sum: bool = True


KINDS = (
    Kind("big, once", 4),
    Kind("trade size, once", 1),
    Kind("trade size, once, amounts like bills", 1, round_sum=False),
    Kind("trade size, four times a year", 1, times=4),
)


def _bill(r: random.Random, rupees: int) -> int:
    """A payment for a bill: whole rupees plus GST, so it almost never ends in 000."""
    return rupees * (100 + r.choice((5, 12, 18, 28)))


def _round(rupees: int) -> int:
    return max(1, (rupees + 500) // 1000) * 1000 * 100


def honest(r: random.Random, n: int) -> tuple[list[Move], int]:
    """Every firm pays the next one `n` times. Each pair has its own usual size, up to `SIZES` times apart. One payment
    in ten is an advance in round thousands. Also returns the usual payment of the first firm."""
    sizes = [int(50_000 * SIZES ** r.random()) for _ in RING]
    moves = []
    for (payer, payee), usual in zip(RING, sizes, strict=True):
        for _ in range(n):
            rupees = usual * r.randint(40, 160) // 100
            amount = _round(rupees) if r.randrange(10) == 0 else _bill(r, rupees)
            moves.append(Move(payer, payee, amount, r.randrange(360)))
    return moves, sizes[0]


def circle(r: random.Random, kind: Kind, usual: int) -> list[Move]:
    """Real circles as the lab plants them: 3 to 12 days a hop; half are equal, in the others each firm keeps a part."""
    moves = []
    rupees = usual * kind.size * r.randint(80, 120) // 100
    first = _round(rupees) if kind.round_sum else _bill(r, rupees)
    keep = r.choice((0, r.randint(1, 20)))
    for _ in range(kind.times):
        day, amount = r.randrange(320), first
        for payer, payee in RING:
            moves.append(Move(payer, payee, amount, day))
            day, amount = day + r.randint(3, 12), amount * (100 - keep) // 100
    return moves


Idea = Callable[[CircularCycle], list[tuple[Transfer, ...]]]


def as_today(c: CircularCycle) -> list[tuple[Transfer, ...]]:
    return list(c.chains)


def unusual(c: CircularCycle) -> list[tuple[Transfer, ...]]:
    """Two of the three payments or more are at least twice the middle payment of that pair."""
    middle = {
        (hop[0].payer, hop[0].payee): statistics.median(t.amount_paise for t in hop)
        for hop in c.edge_transfers
    }
    return [
        chain
        for chain in c.chains
        if sum(t.amount_paise >= UNUSUAL * middle[(t.payer, t.payee)] for t in chain) >= 2
    ]


def repeats(c: CircularCycle) -> list[tuple[Transfer, ...]]:
    """The money went round twice or more with nearly the same first amount (1%)."""

    def same(a: Transfer, b: Transfer) -> bool:
        big = max(a.amount_paise, b.amount_paise)
        return abs(a.amount_paise - b.amount_paise) * 10_000 <= SAME_BP * big

    return [x for x in c.chains if any(x is not y and same(x[0], y[0]) for y in c.chains)]


def no_bill(c: CircularCycle) -> list[tuple[Transfer, ...]]:
    """The first payment is a round sum in thousands, not a bill with GST."""
    return [x for x in c.chains if x[0].amount_paise % 1_000_00 == 0]


def quick(c: CircularCycle) -> list[tuple[Transfer, ...]]:
    """Each firm paid the money on within a week."""
    return [
        x
        for x in c.chains
        if all((b.txn_date - a.txn_date).days <= QUICK_DAYS for a, b in itertools.pairwise(x))
    ]


IDEAS: dict[str, Idea] = {
    "As today": as_today,
    "1. Unusual amount for that pair": unusual,
    "2. The same amounts repeat": repeats,
    "3. No bill behind it": no_bill,
    "4. Paid on within a week": quick,
}


def _flags(moves: Sequence[Move]) -> dict[str, tuple[bool, set[tuple[str, str, int]]]]:
    found = search_cycles(case(moves)).cycles
    out = {}
    for name, idea in IDEAS.items():
        kept = [chain for c in found for chain in idea(c)]
        out[name] = (
            bool(kept),
            {(t.payer, t.payee, t.amount_paise) for chain in kept for t in chain},
        )
    return out


def first_trip(planted: Sequence[Move], cycles: Sequence[CircularCycle], need: int) -> list[bool]:
    """Does the first trip name `need` payments of one planted trip? For the earliest trip, then for the shown one."""
    out = []
    for trips in ([c.chains[0] for c in cycles], [c.shown for c in cycles]):
        named = [
            {(p.payer, p.payee, p.amount_paise) for t in trip for p in t.parts or (t,)}
            for trip in trips
        ]
        real = [(m.payer, m.payee, m.amount) for m in planted]
        out.append(
            any(
                sum(x in names for x in real[i : i + 3]) >= need
                for names in named
                for i in range(0, len(real), 3)
            )
        )
    return out


def group(n: int, seed: int) -> dict[tuple[str, str], int]:
    """One honest group, and the same group with each kind of circle planted in it. A circle counts as caught only
    when at least two of its own payments are in what the idea keeps, not when the group is flagged by chance."""
    r = random.Random(f"triangle-{n}-{seed}")  # noqa: S311 (made-up payments, not a secret)
    moves, usual = honest(r, n)
    out: dict[tuple[str, str], int] = {
        (idea, "honest"): flagged for idea, (flagged, _) in _flags(moves).items()
    }
    equal = any(not c.shrinks for c in search_cycles(case(moves)).cycles)
    out[("As today", "honest, equal circle")] = equal
    shapes = ("equal", "a part is kept")
    for shape in shapes:
        counts = [f"{need}, {which}" for need in ("2 of 3", "all 3") for which in (*WHICH, "lost")]
        for what in ("planted", *counts):
            out[(f"First trip, {shape}", what)] = 0
    for kind in KINDS:
        planted = circle(r, kind, usual)
        shape = f"First trip, {shapes[planted[0].amount != planted[1].amount]}"
        out[(shape, "planted")] += 1
        found = search_cycles(case([*moves, *planted])).cycles
        for need, words in ((2, "2 of 3"), (3, "all 3")):
            before, now = first_trip(planted, found, need)
            for which, hit in zip((*WHICH, "lost"), (before, now, before and not now), strict=True):
                out[(shape, f"{words}, {which}")] += hit
        mine = [(m.payer, m.payee, m.amount) for m in planted]
        for idea, (_, kept) in _flags([*moves, *planted]).items():
            out[(idea, kind.name)] = any(
                sum(x in kept for x in mine[i : i + 3]) >= 2 for i in range(0, len(mine), 3)
            )
    return out


def main(groups: int, first: int = 0) -> None:
    say = sys.stdout.write
    say(f"{groups} groups for each number, from seed {first}\n")
    with ProcessPoolExecutor(4) as pool:
        for n in PAYMENTS:
            results = list(pool.map(partial(group, n), range(first, first + groups), chunksize=10))
            say(f"\n{n} payments a year\n")
            for key in results[0]:
                say(f"  {key[0]:<34}{key[1]:<40}{sum(x[key] for x in results)}\n")


if __name__ == "__main__":
    main(*(int(a) for a in sys.argv[1:3] or ["300"]))
