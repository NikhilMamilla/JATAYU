"""T-TCX-01..09: what the applicant's own bank rows show about each other party of a money circle.

Context for the officer only (night build S3). All data is synthetic: scenario B from the generator
(dev seed 1), every other case built here. Every expected value below is worked out by hand from the
moves listed in the test, not copied from a run.
"""

from __future__ import annotations

import random
from datetime import date, timedelta

import pytest
from synthetic.scenarios import build_scenario_b
from tests.recon.test_cycles import DAY0, LEG, Move, case

from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.kernel.recon.trade_context import (
    Months,
    Payment,
    Side,
    trade_context,
)

pytestmark = pytest.mark.unit


def _day(n: int) -> date:
    return DAY0 + timedelta(days=n)


def _rows(statements: tuple[BankStatement, ...], holder: str) -> dict[date, list[Transaction]]:
    out: dict[date, list[Transaction]] = {}
    for stmt in statements:
        if stmt.account_holder_key == holder:
            for txn in stmt.transactions:
                out.setdefault(txn.txn_date, []).append(txn)
    return out


# ---------------------------------------------------------------------------- T-TCX-01


def test_t_tcx_01_scenario_b_golden_values() -> None:
    """Scenario B's docstring: A pays B Rs 50,000 on 10 Apr 2025 (leg 1) and receives Rs 50,000 from C
    on 20 May 2025 (leg 3). A's statement has no other row with B or C."""
    bundle, label = build_scenario_b(1, include_related_statements=True)
    edges = label.planted_defects[0].cycle_edges
    leg_1_debit = edges[0].debit_ev_id  # A -> B, in A's statement
    leg_3_credit = edges[-1].credit_ev_id  # C -> A, in A's statement
    assert leg_1_debit is not None and leg_3_credit is not None
    circle = ("SYN-PARTY-B_circular-A", "SYN-PARTY-B_circular-B", "SYN-PARTY-B_circular-C")

    ((b, c),) = trade_context(bundle.bank_statements, [circle])

    one_b = Payment(5_000_000, date(2025, 4, 10), leg_1_debit)
    assert b.party_key == "SYN-PARTY-B_circular-B"
    assert b.paid_out == Side(1, 5_000_000, (leg_1_debit,))
    assert b.paid_in == Side(0, 0, ())
    assert (b.first, b.last) == (one_b, one_b)
    assert b.months_any == Months(("2025-04",), (leg_1_debit,))
    assert b.months_both == Months((), ())
    assert (b.smallest, b.middle, b.largest) == (one_b, one_b, one_b)

    one_c = Payment(5_000_000, date(2025, 5, 20), leg_3_credit)
    assert c.party_key == "SYN-PARTY-B_circular-C"
    assert c.paid_out == Side(0, 0, ())
    assert c.paid_in == Side(1, 5_000_000, (leg_3_credit,))
    assert (c.first, c.last) == (one_c, one_c)
    assert c.months_any == Months(("2025-05",), (leg_3_credit,))
    assert c.months_both == Months((), ())
    assert (c.smallest, c.middle, c.largest) == (one_c, one_c, one_c)


# ---------------------------------------------------------------------------- T-TCX-02

# A and B trade both ways every month; on top of that, one A -> B -> C -> A circle.
_TWO_WAY = [
    Move("A", "B", 300_000, 5),  # 6 Apr
    Move("A", "B", LEG, 9),  # 10 Apr, the circle's first hop
    Move("B", "A", 250_000, 20),  # 21 Apr
    Move("B", "C", LEG, 29),  # 30 Apr, the circle's second hop
    Move("A", "B", 410_000, 35),  # 6 May
    Move("C", "A", LEG, 49),  # 20 May, the circle's last hop
    Move("B", "A", 700_000, 50),  # 21 May
    Move("A", "B", 120_000, 65),  # 5 Jun
    Move("B", "A", 330_000, 80),  # 20 Jun
    Move("A", "B", 500_000, 95),  # 5 Jul
]


def test_t_tcx_02_honest_two_way_group() -> None:
    statements = case(_TWO_WAY)
    a_rows = _rows(statements, "A")

    def ev(day: int) -> str:
        (row,) = a_rows[_day(day)]
        return row.ev_id

    ((b, c),) = trade_context(statements, [("A", "B", "C")])

    # B: out on days 5, 9, 35, 65, 95; in on days 20, 50, 80.
    assert b.paid_out == Side(
        5, 300_000 + LEG + 410_000 + 120_000 + 500_000, tuple(ev(d) for d in (5, 9, 35, 65, 95))
    )
    assert b.paid_in == Side(3, 250_000 + 700_000 + 330_000, tuple(ev(d) for d in (20, 50, 80)))
    assert b.first == Payment(300_000, _day(5), ev(5))
    assert b.last == Payment(500_000, _day(95), ev(95))
    every_b_day = (5, 9, 20, 35, 50, 65, 80, 95)
    assert b.months_any == Months(
        ("2025-04", "2025-05", "2025-06", "2025-07"), tuple(ev(d) for d in every_b_day)
    )
    # July has a payment out only, so it is not a month with both directions.
    assert b.months_both == Months(
        ("2025-04", "2025-05", "2025-06"), tuple(ev(d) for d in every_b_day[:-1])
    )
    # In amount order: 1.2L, 2.5L, 3L, 3.3L, 4.1L, 5L, 7L, 50L. The lower middle of eight is the fourth.
    assert b.smallest == Payment(120_000, _day(65), ev(65))
    assert b.middle == Payment(330_000, _day(80), ev(80))
    assert b.largest == Payment(LEG, _day(9), ev(9))

    # C is seen once in A's statement: the circle's last hop.
    once = Payment(LEG, _day(49), ev(49))
    assert c.paid_out == Side(0, 0, ())
    assert c.paid_in == Side(1, LEG, (ev(49),))
    assert (c.first, c.last, c.smallest, c.middle, c.largest) == (once,) * 5
    assert c.months_any == Months(("2025-05",), (ev(49),))
    assert c.months_both == Months((), ())


# ---------------------------------------------------------------------------- T-TCX-03


def test_t_tcx_03_a_party_never_seen_in_the_applicant_rows_has_zero_and_no_dates() -> None:
    statements = case(_TWO_WAY)
    ((x,),) = trade_context(statements, [("A", "X")])
    assert x.party_key == "X"
    assert x.paid_out == Side(0, 0, ()) and x.paid_in == Side(0, 0, ())
    assert (x.first, x.last, x.smallest, x.middle, x.largest) == (None,) * 5
    assert x.months_any == Months((), ()) and x.months_both == Months((), ())


# ---------------------------------------------------------------------------- T-TCX-04


def test_t_tcx_04_no_circle_gives_an_empty_result() -> None:
    assert trade_context(case(_TWO_WAY), []) == ()
    bundle, _ = build_scenario_b(1, include_related_statements=False)
    assert trade_context(bundle.bank_statements, []) == ()


def test_t_tcx_04b_a_circle_of_applicant_accounts_only_lists_no_party() -> None:
    assert trade_context(case(_TWO_WAY), [("A",)]) == ((),)


# ---------------------------------------------------------------------------- T-TCX-05


def _statement(
    holder: str, rows: list[tuple[int, str, int, str | None, str | None]]
) -> BankStatement:
    """``rows``: (day, direction, amount, party_key, counterparty name)."""
    txns = tuple(
        Transaction(
            ev_id=f"ev:ABCDEF:T:p001:r{seq + 1:03d}",
            statement_id="STMT-ABCDEF-01",
            account_holder_key=holder,
            account_no_hash="a" * 64,
            seq=seq,
            txn_date=_day(day),
            direction=direction,  # type: ignore[arg-type]
            amount_paise=amount,
            narration=f"NEFT {name or ''}".strip(),
            counterparty_raw=name,
            party_key=key,
        )
        for seq, (day, direction, amount, key, name) in enumerate(rows)
    )
    return BankStatement(
        statement_id="STMT-ABCDEF-01",
        doc_ev_id="ev:ABCDEF:P:p001:r000",
        account_holder_key=holder,
        account_no_hash="a" * 64,
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=DAY0,
        period_end=_day(120),
        transactions=txns,
    )


def test_t_tcx_05_parties_are_matched_the_way_the_fraud_checks_match_them() -> None:
    """``resolve_parties``, EXACT only: one Intake key, or the same canonical name (legal-form words
    such as PVT LTD are dropped). A name that is only alike (TRADING against TRADERS) is not merged."""
    stmt = _statement(
        "A",
        [
            (3, "DR", 100_000, "KAVERI", "KAVERI TRADERS"),
            (10, "CR", 200_000, None, "Kaveri Traders Pvt Ltd"),  # no key, same canonical name
            (40, "DR", 300_000, None, "KAVERI TRADING"),  # alike, but a different party
            (41, "CR", 400_000, "OTHER", "SOMEONE ELSE"),
        ],
    )
    ((k,),) = trade_context([stmt], [("A", "KAVERI")])
    assert k.paid_out == Side(1, 100_000, ("ev:ABCDEF:T:p001:r001",))
    assert k.paid_in == Side(1, 200_000, ("ev:ABCDEF:T:p001:r002",))
    assert k.months_both == Months(("2025-04",), ("ev:ABCDEF:T:p001:r001", "ev:ABCDEF:T:p001:r002"))


# ---------------------------------------------------------------------------- T-TCX-06


def test_t_tcx_06_input_order_and_repeats_do_not_change_the_result() -> None:
    statements = list(case(_TWO_WAY))
    want = trade_context(statements, [("A", "B", "C"), ("C", "A", "B")])
    rng = random.Random(7)
    for _ in range(5):
        rng.shuffle(statements)
        shuffled = [
            s.model_copy(
                update={"transactions": tuple(rng.sample(s.transactions, len(s.transactions)))}
            )
            for s in statements
        ]
        assert trade_context(shuffled, [("A", "B", "C"), ("C", "A", "B")]) == want
    # Each circle keeps its own order; a party named twice in one circle is listed once.
    assert [p.party_key for p in want[0]] == ["B", "C"]
    assert [p.party_key for p in want[1]] == ["C", "B"]
    assert [p.party_key for p in trade_context(statements, [("B", "A", "B")])[0]] == ["B"]


# ---------------------------------------------------------------------------- T-TCX-07


def test_t_tcx_07_only_the_applicant_statements_count() -> None:
    """B's and C's own statements hold the other legs of every move; none of them is counted."""
    statements = case(_TWO_WAY)
    a_ev_ids = {t.ev_id for s in statements if s.holder_role == "APPLICANT" for t in s.transactions}
    for circle in trade_context(statements, [("A", "B", "C")]):
        for party in circle:
            cited = {*party.paid_out.ev_ids, *party.paid_in.ev_ids, *party.months_any.ev_ids}
            assert cited <= a_ev_ids


# ---------------------------------------------------------------------------- T-TCX-08


def test_t_tcx_08_every_figure_is_backed_by_the_rows_it_cites() -> None:
    """Random two-way trade: each figure is recomputed from the rows it cites."""
    rng = random.Random(20261228)
    for _ in range(40):
        moves = [
            Move(*rng.choice([("A", "B"), ("B", "A"), ("A", "C"), ("C", "A")]), rng.randint(1, 10**8), rng.randint(0, 360))
            for _ in range(rng.randint(1, 30))
        ]  # fmt: skip
        statements = case(moves, holders=["A"])
        by_ev = {t.ev_id: t for s in statements for t in s.transactions}
        (circle,) = trade_context(statements, [("A", "B", "C")])
        for party in circle:
            outs = [by_ev[e] for e in party.paid_out.ev_ids]
            ins = [by_ev[e] for e in party.paid_in.ev_ids]
            assert all(t.direction == "DR" for t in outs) and all(t.direction == "CR" for t in ins)
            assert party.paid_out.total_paise == sum(t.amount_paise for t in outs)
            assert party.paid_in.total_paise == sum(t.amount_paise for t in ins)
            rows = outs + ins
            assert sorted(party.months_any.ev_ids) == sorted(t.ev_id for t in rows)
            if not rows:
                assert party.smallest is None
                continue
            amounts = sorted(t.amount_paise for t in rows)
            assert party.smallest is not None and party.middle is not None
            assert party.largest is not None and party.first is not None and party.last is not None
            assert party.smallest.amount_paise == amounts[0]
            assert party.largest.amount_paise == amounts[-1]
            assert party.middle.amount_paise == amounts[(len(amounts) - 1) // 2]
            assert party.first.txn_date == min(t.txn_date for t in rows)
            assert party.last.txn_date == max(t.txn_date for t in rows)
            for pay in (party.first, party.last, party.smallest, party.middle, party.largest):
                assert by_ev[pay.ev_id].amount_paise == pay.amount_paise
                assert by_ev[pay.ev_id].txn_date == pay.txn_date
            both = {f"{t.txn_date:%Y-%m}" for t in outs} & {f"{t.txn_date:%Y-%m}" for t in ins}
            assert party.months_both.labels == tuple(sorted(both))
            assert sorted(party.months_both.ev_ids) == sorted(
                t.ev_id for t in rows if f"{t.txn_date:%Y-%m}" in both
            )


# ---------------------------------------------------------------------------- T-TCX-09


def test_t_tcx_09_the_module_reads_nothing_but_contracts_and_kernel() -> None:
    """Pure: no store, no agent, no API, no clock, no randomness."""
    import ast
    from pathlib import Path

    import saakshya.kernel.recon.trade_context as module

    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported = {
        node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module
    } | {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    allowed = ("__future__", "collections.abc", "dataclasses", "datetime", "typing")
    for name in imported:
        assert name.startswith(("saakshya.contracts", "saakshya.kernel.")) or name in allowed, name
