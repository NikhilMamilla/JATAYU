"""Which trip of a found circle is shown first (recon_design.md 8.4, "The trip shown first").

The choice may change nothing else: not the circles, their severity, their trips or any amount of money."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest
from tests.recon.test_cycles import Move, case

from saakshya.contracts.parsed import BankStatement
from saakshya.kernel.recon import cycles
from saakshya.kernel.recon.cycles import CircularCycle, CycleSearchResult, search_cycles

pytestmark = pytest.mark.unit
RS = 100
Rows = list[tuple[str, str, int]]


def _first(statements: tuple[BankStatement, ...], cycle: CircularCycle) -> Rows:
    """The payments whose rows stand first in the evidence of a three-party circle."""
    rows = {t.ev_id: t for s in statements for t in s.transactions}
    debits = [rows[e] for e in cycle.ev_ids()[:6] if rows[e].direction == "DR"]
    return [(t.account_holder_key, str(t.party_key), t.amount_paise) for t in debits]


def test_the_real_circle_is_shown_before_an_earlier_chance_match() -> None:
    chance = [
        Move("A", "B", 1_00_000 * RS, 10),
        Move("B", "C", 93_000 * RS, 40),
        Move("C", "A", 96_000 * RS, 80),
    ]
    real = [
        Move("A", "B", 3_00_000 * RS, 200),
        Move("B", "C", 3_00_000 * RS, 204),
        Move("C", "A", 3_00_000 * RS, 209),
    ]
    statements = case([*chance, *real])
    (found,) = search_cycles(statements).cycles
    assert _first(statements, found) == [(m.payer, m.payee, m.amount) for m in real]
    assert (found.elapsed_days, found.amount_spread_bp) == (9, 0)
    assert found.repeats == 2 and found.total_paise == 4_00_000 * RS  # the money is as before


def test_a_real_payment_that_a_chance_match_used_up_is_put_back_with_its_own() -> None:
    real = [
        Move("A", "B", 1_00_000 * RS, 12),
        Move("B", "C", 1_00_000 * RS, 15),
        Move("C", "A", 1_00_000 * RS, 21),
    ]
    trade = [
        Move("A", "B", 95_000 * RS, 10),
        Move("B", "C", 97_000 * RS, 18),
        Move("C", "A", 96_000 * RS, 24),
    ]
    statements = case([*real, *trade])
    (found,) = search_cycles(statements).cycles
    assert found.repeats == 2
    assert _first(statements, found) == [(m.payer, m.payee, m.amount) for m in real]
    assert (found.elapsed_days, found.amount_spread_bp) == (9, 0)


# ---------------------------------------------------------------------------- nothing else moves


def _busy(seed: int, firms: int, payments: int) -> tuple[BankStatement, ...]:
    """Firms in a ring that trade all year, with one real circle among the payments."""
    r = random.Random(f"first-trip-{seed}-{firms}")
    names = "ABCDE"[:firms]
    ring = [(names[i], names[(i + 1) % firms]) for i in range(firms)]
    moves = [
        Move(payer, payee, r.randint(40_000, 1_60_000) * RS, r.randrange(360))
        for payer, payee in ring
        for _ in range(payments)
    ]
    day, amount = r.randrange(300), r.randint(80, 120) * 1000 * RS
    for payer, payee in ring:
        moves.append(Move(payer, payee, amount, day))
        day += r.randint(3, 12)
    return case(moves)


def _without_the_choice(
    statements: tuple[BankStatement, ...], monkeypatch: pytest.MonkeyPatch
) -> CycleSearchResult:
    with monkeypatch.context() as patch:
        patch.setattr(cycles, "_show_closest", lambda cycle, limits, meter: cycle)
        return search_cycles(statements)


@pytest.mark.parametrize(("firms", "payments"), [(3, 4), (3, 24), (4, 24), (5, 30)])
def test_only_the_shown_trip_may_differ(
    firms: int, payments: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Every field but the three about the shown trip is equal: the circles, trips, total and counts."""
    moved = 0
    for seed in range(25):
        statements = _busy(seed, firms, payments)
        before = _without_the_choice(statements, monkeypatch)
        after = search_cycles(statements)
        put_back = tuple(
            replace(
                a, shown=b.shown, amount_spread_bp=b.amount_spread_bp, elapsed_days=b.elapsed_days
            )
            for a, b in zip(after.cycles, before.cycles, strict=True)
        )
        assert replace(after, cycles=put_back) == before
        for a, b in zip(after.cycles, before.cycles, strict=True):
            assert a.total_paise == b.total_paise and a.repeats == b.repeats
            assert cycles.cycle_severity(a) == cycles.cycle_severity(b)
            used = {e for chain in b.chains for t in chain for e in t.ev_ids}
            assert {e for t in a.shown for e in t.ev_ids} <= used  # only payments already in a trip
            dates = [t.txn_date for t in a.shown]
            assert dates == sorted(dates) and a.elapsed_days <= 90
            assert a.amount_spread_bp <= 1000 or (a.shrinks and a.shown == b.shown)
            moved += a.shown != b.shown
    assert moved > 0 or (firms, payments) == (3, 4)  # the comparison is not empty


def test_the_same_input_gives_the_same_trip_in_any_order_of_rows_and_statements() -> None:
    for seed in range(25):
        statements = _busy(seed, 3, 24)
        expected = search_cycles(statements)
        assert search_cycles(statements) == expected
        r = random.Random(seed)
        mixed = [
            s.model_copy(
                update={"transactions": tuple(r.sample(s.transactions, len(s.transactions)))}
            )
            for s in statements
        ]
        r.shuffle(mixed)
        assert search_cycles(mixed) == expected


def test_at_the_step_limit_todays_trip_stays_and_the_search_is_not_called_cut_short(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    statements = _busy(1, 3, 24)
    before = _without_the_choice(statements, monkeypatch)
    monkeypatch.setattr(cycles, "SHOWN_MAX_OPS", 1)
    after = search_cycles(statements)
    assert after == before and not after.truncated
