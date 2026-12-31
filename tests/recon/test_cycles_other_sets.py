"""Does another set of payments also fit a found circle (recon_design.md 8.4, "Other payments that also fit")?

The answer may change nothing else. When the steps run out, no number is given, and "only one" is never said."""

from __future__ import annotations

import itertools
import random
from dataclasses import replace

import pytest
from tests.recon.test_cycles import Move, case
from tests.recon.test_cycles_first_trip import _busy

from saakshya.contracts.parsed import BankStatement
from saakshya.kernel.recon import cycles
from saakshya.kernel.recon.cycles import (
    CircularCycle,
    CycleLimits,
    other_sets_params,
    search_cycles,
)

pytestmark = pytest.mark.unit
RS = 100
ONE = (
    Move("A", "B", 1_00_000 * RS, 10),
    Move("B", "C", 1_00_000 * RS, 13),
    Move("C", "A", 1_00_000 * RS, 18),
)
ALSO_FITS = Move("C", "A", 99_000 * RS, 20)


def _found(statements: tuple[BankStatement, ...]) -> CircularCycle:
    (cycle,) = search_cycles(statements).cycles
    return cycle


def test_one_fitting_set_is_counted_as_no_other() -> None:
    cycle = _found(case(ONE))
    assert other_sets_params(cycle) == {"other_sets_fit": False, "other_sets_count": 0}


def test_a_second_payment_that_also_closes_the_circle_is_one_other_set() -> None:
    cycle = _found(case([*ONE, ALSO_FITS]))
    assert cycle.repeats == 1  # it shares two payments with the trip shown, so it is no second trip
    assert other_sets_params(cycle) == {"other_sets_fit": True, "other_sets_count": 1}


@pytest.mark.parametrize(
    "extra",
    [
        Move("C", "A", 96_000 * RS, 20),  # 4 % away
        Move(
            "C", "A", 1_00_000 * RS, 11
        ),  # after A paid and before C was paid: in no order from any start
        Move("C", "A", 1_00_000 * RS, 101),  # 91 days after it left
    ],
)
def test_a_payment_that_does_not_fit_is_not_counted(extra: Move) -> None:
    cycle = _found(case([*ONE, extra]))
    assert other_sets_params(cycle) == {"other_sets_fit": False, "other_sets_count": 0}


def test_a_second_trip_of_the_same_circle_is_another_set() -> None:
    later = [replace(m, day=m.day + 200) for m in ONE]
    cycle = _found(case([*ONE, *later]))
    assert cycle.repeats == 2
    assert other_sets_params(cycle) == {"other_sets_fit": True, "other_sets_count": 1}


def test_a_circle_where_each_party_keeps_a_part_uses_its_own_rule() -> None:
    parts = [
        Move("A", "B", 1_00_000 * RS, 10),
        Move("B", "C", 90_000 * RS, 13),
        Move("C", "A", 80_000 * RS, 18),
    ]
    alone = _found(case(parts, roles={"A": "APPLICANT"}))
    assert alone.shrinks
    assert other_sets_params(alone) == {"other_sets_fit": False, "other_sets_count": 0}
    more = _found(case([*parts, Move("C", "A", 75_000 * RS, 20)], roles={"A": "APPLICANT"}))
    assert more.shrinks
    assert other_sets_params(more) == {"other_sets_fit": True, "other_sets_count": 1}


# ---------------------------------------------------------------------------- the step limit


def test_cut_short_it_gives_no_number_and_never_says_that_there_is_only_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every possible limit: nothing is said until another set was found, and from then on that one exists."""
    statements = case([*ONE, ALSO_FITS])
    answers = []
    for limit in range(1, 100):
        monkeypatch.setattr(cycles, "OTHERS_MAX_OPS", limit)
        result = search_cycles(statements)
        assert not result.truncated  # the circle itself was searched to the end
        answers.append(other_sets_params(result.cycles[0]))
        if "other_sets_count" in answers[-1]:
            break
    assert answers[-1] == {"other_sets_fit": True, "other_sets_count": 1}
    assert answers[0] == {}
    assert {"other_sets_fit": True} in answers
    said = [bool(a) for a in answers]
    assert said == sorted(said)
    assert all(a in ({}, {"other_sets_fit": True}) for a in answers[:-1])


def test_cut_short_before_another_set_nothing_is_said(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cycles, "OTHERS_MAX_OPS", 1)
    assert other_sets_params(_found(case(ONE))) == {}


def test_two_trips_are_known_without_any_count(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cycles, "OTHERS_MAX_OPS", 1)
    later = [replace(m, day=m.day + 200) for m in ONE]
    assert other_sets_params(_found(case([*ONE, *later]))) == {"other_sets_fit": True}


# ---------------------------------------------------------------------------- the count itself


def _by_hand(cycle: CircularCycle) -> int:
    """Every combination of one payment (or run of pieces) per hop, from every start, tried one by one."""
    k, limits = len(cycle.party_keys), CycleLimits()
    options = [cycles._options(hop) for hop in cycle.edge_transfers]
    fits = {frozenset(e for t in chain for e in t.ev_ids) for chain in cycle.chains}
    for combination in itertools.product(*options):
        amounts = [t.amount_paise for t in combination]
        if (max(amounts) - min(amounts)) * 10_000 > cycles.CLOSE_TOLERANCE_BP * max(amounts):
            continue
        for start in range(k):
            trip = combination[start:] + combination[:start]
            in_order = all(cycles._first_day(b) >= a.txn_date for a, b in itertools.pairwise(trip))
            if in_order and (trip[-1].txn_date - trip[0].txn_date).days <= limits.window_days:
                fits.add(frozenset(e for t in trip for e in t.ev_ids))
    return len(fits) - 1


def test_the_number_equals_a_count_by_hand() -> None:
    counted = []
    for seed in range(30):
        for payments in (4, 9):
            for cycle in search_cycles(_busy(seed, 3, payments)).cycles:
                if cycle.shrinks:
                    continue
                by_hand = _by_hand(cycle)
                assert cycle.other_sets == by_hand
                counted.append(by_hand)
    assert 0 in counted and max(counted) > 1


def test_the_answer_is_the_same_in_any_order_of_rows_and_statements(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for limit in (cycles.OTHERS_MAX_OPS, 150):
        monkeypatch.setattr(cycles, "OTHERS_MAX_OPS", limit)
        for seed in range(15):
            statements = _busy(seed, 3, 24)
            expected = search_cycles(statements)
            r = random.Random(seed)
            mixed = [
                s.model_copy(
                    update={"transactions": tuple(r.sample(s.transactions, len(s.transactions)))}
                )
                for s in statements
            ]
            r.shuffle(mixed)
            assert search_cycles(mixed) == expected


@pytest.mark.parametrize(("firms", "payments"), [(3, 4), (3, 24), (5, 30)])
def test_nothing_but_the_answer_itself_is_new(
    firms: int, payments: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    told = 0
    for seed in range(15):
        statements = _busy(seed, firms, payments)
        after = search_cycles(statements)
        with monkeypatch.context() as patch:
            patch.setattr(cycles, "_other_sets", lambda cycle, graph, limits, meter: cycle)
            before = search_cycles(statements)
        told += sum(c.others_fit is not None for c in after.cycles)
        assert all(c.others_fit is None and c.other_sets is None for c in before.cycles)
        plain = tuple(replace(c, others_fit=None, other_sets=None) for c in after.cycles)
        assert replace(after, cycles=plain) == before
    assert told > 0
