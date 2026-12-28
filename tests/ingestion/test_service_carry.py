"""H1 through the ingestion service: real rendered PDFs, the real bank reader, fake ports.

A statement of one account must start where the one before it ended. The order of upload must not matter, two
accounts are never compared, and a statement alone gives exactly what it gave before."""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from synthetic.scenarios.circular import build_scenario_b
from tests.ingestion.test_service import A, Rig, bank, context_of, statement_pdf

from saakshya.contracts.parsed import BankStatement

pytestmark = pytest.mark.unit

NEXT_YEAR = (date(2026, 4, 1), date(2027, 3, 31))


def following(
    earlier: BankStatement, period: tuple[date, date], *, opening_shift: int = 0
) -> BankStatement:
    """The same rows a year later, starting where `earlier` ended (plus `opening_shift` paise). Every row still adds up
    inside the statement, so only the carry-over can be wrong."""
    assert earlier.closing_balance_paise is not None and earlier.opening_balance_paise is not None
    opening = earlier.closing_balance_paise + opening_shift
    move = opening - earlier.opening_balance_paise
    days = (period[0] - earlier.period_start).days
    rows = tuple(
        t.model_copy(
            update={
                "txn_date": t.txn_date + timedelta(days=days),
                "value_date": t.value_date + timedelta(days=days) if t.value_date else None,
                "balance_after_paise": (t.balance_after_paise or 0) + move,
            }
        )
        for t in earlier.transactions
    )
    closing = earlier.closing_balance_paise + move
    return earlier.model_copy(
        update={
            "period_start": period[0],
            "period_end": period[1],
            "opening_balance_paise": opening,
            "closing_balance_paise": closing,
            "transactions": rows,
        }
    )


def _carry(report: object) -> list[tuple[str, str, dict[str, object], tuple[str, ...]]]:
    return [
        (i.doc_id, i.code, dict(i.params), i.ev_ids)
        for i in report.quality  # type: ignore[attr-defined]
        if i.code == "PERIOD_GAP" or i.params.get("break_kind") == "CARRY_FORWARD"
    ]


def test_two_statements_that_follow_each_other_give_no_finding() -> None:
    later = following(A, NEXT_YEAR)
    rig = Rig([bank("DOC-C1", statement_pdf(A)), bank("DOC-C2", statement_pdf(later))])
    report = rig.run()
    assert [p.parse_status for p in report.documents] == ["PARSED", "PARSED"]
    assert _carry(report) == []


def test_a_later_statement_that_opens_with_another_balance_is_one_break_on_its_first_row() -> None:
    later = following(A, NEXT_YEAR, opening_shift=2_50_000_00)
    rig = Rig([bank("DOC-C1", statement_pdf(A)), bank("DOC-C2", statement_pdf(later))])
    report = rig.run()
    assert [p.parse_status for p in report.documents] == ["PARSED", "PARSED"]
    ((doc_id, code, params, ev_ids),) = _carry(report)
    assert (doc_id, code) == ("DOC-C2", "BALANCE_BREAK")
    assert params == {
        "break_kind": "CARRY_FORWARD",
        "stated_paise": A.closing_balance_paise + 2_50_000_00,  # type: ignore[operator]
        "computed_paise": A.closing_balance_paise,
        "diff_paise": 2_50_000_00,
    }
    written = next(s for s in rig.store.statements.values() if s.period_start == NEXT_YEAR[0])
    assert ev_ids == (written.transactions[0].ev_id,)


@pytest.mark.parametrize("order", [("DOC-C1", "DOC-C2", "DOC-C3"), ("DOC-C3", "DOC-C1", "DOC-C2")])
def test_three_statements_in_any_order_of_upload_give_the_same_one_break(
    order: tuple[str, str, str],
) -> None:
    second = following(A, NEXT_YEAR)
    third = following(second, (date(2027, 4, 1), date(2028, 3, 31)), opening_shift=-1_00)
    pdfs = {
        "DOC-C1": statement_pdf(A),
        "DOC-C2": statement_pdf(second),
        "DOC-C3": statement_pdf(third),
    }
    report = Rig([bank(d, pdfs[d]) for d in order]).run()
    ((doc_id, code, params, _),) = _carry(report)
    assert (doc_id, code, params["diff_paise"]) == ("DOC-C3", "BALANCE_BREAK", -1_00)


def test_days_missing_between_two_statements_are_a_gap_on_the_later_one() -> None:
    later = following(A, (date(2026, 5, 1), date(2027, 4, 30)))
    report = Rig([bank("DOC-C1", statement_pdf(A)), bank("DOC-C2", statement_pdf(later))]).run()
    ((doc_id, code, params, _),) = _carry(report)
    assert (doc_id, code) == ("DOC-C2", "PERIOD_GAP")
    assert (params["from_label"], params["to_label"]) == ("2026-04-01", "2026-04-30")


def test_two_different_accounts_are_never_compared() -> None:
    other = build_scenario_b(1)[0].bank_statements[1]
    later = following(A, NEXT_YEAR, opening_shift=9_99_00)
    rig = Rig(
        [bank("DOC-C1", statement_pdf(A)), bank("DOC-C2", statement_pdf(later))],
        contexts={"DOC-C1": context_of(A), "DOC-C2": context_of(other)},
    )
    assert _carry(rig.run()) == []


def test_one_statement_alone_gives_exactly_what_it_gave_before() -> None:
    report = Rig([bank("DOC-C1", statement_pdf(A))]).run()
    assert report.quality == ()
