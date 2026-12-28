"""T-CARRY-01..: one account's statements must start where the one before ended (H1).

The check reports; it never corrects or guesses. A balance that is not known gives no finding."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from saakshya.contracts.ids import make_ev_id
from saakshya.contracts.parsed import BankStatement
from saakshya.contracts.transactions import Transaction
from saakshya.ingestion.normalize.carry_forward import carry_forward_issues

pytestmark = pytest.mark.unit

ACCOUNT = "a" * 64
OTHER = "b" * 64
Q1 = (date(2025, 4, 1), date(2025, 6, 30))
Q2 = (date(2025, 7, 1), date(2025, 9, 30))
Q3 = (date(2025, 10, 1), date(2025, 12, 31))


def _sha(tag: str) -> str:
    return (tag.encode().hex() * 64)[:64]


def statement(
    tag: str,
    period: tuple[date, date],
    *,
    opening: int | None,
    moves: tuple[tuple[str, int], ...] = (("CR", 500_00), ("DR", 200_00)),
    closing: int | None = None,
    account: str = ACCOUNT,
    print_balances: bool = True,
) -> BankStatement:
    """Rows follow the opening balance exactly, so a statement is fine on its own."""
    sha = _sha(tag)
    balance = opening if opening is not None else 10_000_00
    rows: list[Transaction] = []
    for i, (direction, amount) in enumerate(moves):
        balance += amount if direction == "CR" else -amount
        rows.append(
            Transaction(
                ev_id=make_ev_id(sha, "T", 1, i + 1),
                statement_id=f"STMT-{sha[:6].upper()}-01",
                account_holder_key="APPLICANT",
                account_no_hash=account,
                seq=i,
                txn_date=period[0] + timedelta(days=i + 1),
                direction=direction,  # type: ignore[arg-type]
                amount_paise=amount,
                balance_after_paise=balance if print_balances else None,
                narration=f"NEFT {i}",
            )
        )
    return BankStatement(
        statement_id=f"STMT-{sha[:6].upper()}-01",
        doc_ev_id=make_ev_id(sha, "P", 1, 0),
        account_holder_key="APPLICANT",
        account_no_hash=account,
        account_no_masked="XXXXXX4321",
        holder_role="APPLICANT",
        account_type="CURRENT",
        period_start=period[0],
        period_end=period[1],
        opening_balance_paise=opening,
        closing_balance_paise=closing,
        transactions=tuple(rows),
    )


def run(*items: tuple[str, BankStatement]) -> dict[str, tuple[tuple[str, dict[str, object]], ...]]:
    found = carry_forward_issues(list(items))
    return {d: tuple((i.code, dict(i.params)) for i in issues) for d, issues in found.items()}


def test_two_statements_that_match_give_nothing() -> None:
    first = statement("one", Q1, opening=10_000_00)  # ends at 10,300.00
    second = statement("two", Q2, opening=10_300_00)
    assert run(("DOC-D1", first), ("DOC-D2", second)) == {}


def test_a_balance_that_does_not_carry_over_is_one_break_with_the_numbers_and_the_row() -> None:
    first = statement("one", Q1, opening=10_000_00)
    second = statement("two", Q2, opening=12_000_00)
    found = carry_forward_issues([("DOC-D1", first), ("DOC-D2", second)])
    assert list(found) == ["DOC-D2"]  # reported on the later statement
    (issue,) = found["DOC-D2"]
    assert issue.code == "BALANCE_BREAK"
    assert issue.params == {
        "break_kind": "CARRY_FORWARD",
        "stated_paise": 12_000_00,
        "computed_paise": 10_300_00,
        "diff_paise": 1_700_00,
    }
    assert issue.ev_ids == (second.transactions[0].ev_id,)  # the first row of the later statement


def test_the_opening_balance_comes_from_the_first_row_when_none_is_printed() -> None:
    first = statement("one", Q1, opening=10_000_00)
    second = statement(
        "two", Q2, opening=None, moves=(("CR", 100_00),)
    )  # starts at 10,000 + ... see below
    # `statement` builds rows from 10,000.00 when no opening is given: first row 10,100.00 after a credit of 100.00,
    # so the opening it implies is 10,000.00, and the first statement ended at 10,300.00
    found = carry_forward_issues([("DOC-D1", first), ("DOC-D2", second)])
    (issue,) = found["DOC-D2"]
    assert issue.params["stated_paise"] == 10_000_00 and issue.params["computed_paise"] == 10_300_00


def test_a_debit_as_first_row_gives_the_opening_back() -> None:
    first = statement("one", Q1, opening=10_000_00)
    second = statement("two", Q2, opening=None, moves=(("DR", 250_00),))
    # row balance 9,750.00 after a debit of 250.00 means the account opened at 10,000.00
    (issue,) = carry_forward_issues([("DOC-D1", first), ("DOC-D2", second)])["DOC-D2"]
    assert issue.params["stated_paise"] == 10_000_00


def test_the_last_row_stands_in_when_no_closing_balance_is_printed() -> None:
    first = statement("one", Q1, opening=10_000_00, closing=None)
    second = statement("two", Q2, opening=10_300_00)
    assert run(("DOC-D1", first), ("DOC-D2", second)) == {}


def test_a_printed_closing_balance_is_the_one_that_counts() -> None:
    first = statement("one", Q1, opening=10_000_00, closing=10_300_00)
    second = statement("two", Q2, opening=10_300_00)
    assert run(("DOC-D1", first), ("DOC-D2", second)) == {}
    wrong = statement("one", Q1, opening=10_000_00, closing=9_000_00)
    (issue,) = carry_forward_issues([("DOC-D1", wrong), ("DOC-D2", second)])["DOC-D2"]
    assert issue.params["computed_paise"] == 9_000_00


def test_days_missing_between_two_statements_are_a_period_gap_and_no_balance_is_compared() -> None:
    first = statement("one", Q1, opening=10_000_00)
    later = statement("two", (date(2025, 8, 1), date(2025, 9, 30)), opening=99_999_00)
    found = carry_forward_issues([("DOC-D1", first), ("DOC-D2", later)])
    assert list(found) == ["DOC-D2"]
    (issue,) = found["DOC-D2"]
    assert issue.code == "PERIOD_GAP"
    assert issue.params == {
        "doc_type": "BANK_STATEMENT",
        "from_label": "2025-07-01",
        "to_label": "2025-07-31",
        "no_txn_reason": "STATEMENT_NOT_UPLOADED",
    }
    assert issue.ev_ids == (later.doc_ev_id,)


def test_one_missing_day_is_a_gap() -> None:
    first = statement("one", Q1, opening=10_000_00)
    later = statement("two", (date(2025, 7, 2), date(2025, 9, 30)), opening=10_300_00)
    (issue,) = carry_forward_issues([("DOC-D1", first), ("DOC-D2", later)])["DOC-D2"]
    assert issue.params["from_label"] == issue.params["to_label"] == "2025-07-01"


def test_three_statements_uploaded_out_of_order_give_the_same_result_as_in_order() -> None:
    a = statement("one", Q1, opening=10_000_00)  # ends 10,300.00
    b = statement("two", Q2, opening=10_300_00)  # ends 10,600.00
    c = statement("three", Q3, opening=11_000_00)  # does not follow b
    in_order = carry_forward_issues([("DOC-D1", a), ("DOC-D2", b), ("DOC-D3", c)])
    shuffled = carry_forward_issues([("DOC-D3", c), ("DOC-D1", a), ("DOC-D2", b)])
    assert in_order == shuffled
    assert list(in_order) == ["DOC-D3"]
    (issue,) = in_order["DOC-D3"]
    assert (issue.params["stated_paise"], issue.params["computed_paise"]) == (11_000_00, 10_600_00)


def test_two_different_accounts_are_never_compared() -> None:
    mine = statement("one", Q1, opening=10_000_00)
    theirs = statement("two", Q2, opening=77_000_00, account=OTHER)
    assert run(("DOC-D1", mine), ("DOC-D2", theirs)) == {}


def test_a_related_company_account_is_compared_only_with_itself() -> None:
    a1 = statement("one", Q1, opening=10_000_00)
    a2 = statement("two", Q2, opening=10_300_00)
    r1 = statement("three", Q1, opening=50_000_00, account=OTHER)
    r2 = statement(
        "four", Q2, opening=50_700_00, account=OTHER
    )  # 50,000 + 500 - 200 = 50,300, so a break
    found = carry_forward_issues([("DOC-A1", a1), ("DOC-R1", r1), ("DOC-A2", a2), ("DOC-R2", r2)])
    assert list(found) == ["DOC-R2"]


def test_an_unknown_balance_gives_no_finding_and_no_guess() -> None:
    first = statement("one", Q1, opening=10_000_00)
    unknown = statement("two", Q2, opening=None, print_balances=False)
    assert run(("DOC-D1", first), ("DOC-D2", unknown)) == {}
    blind = statement("one", Q1, opening=None, print_balances=False)
    assert run(("DOC-D1", blind), ("DOC-D2", statement("two", Q2, opening=5_00))) == {}


def test_a_later_statement_with_no_rows_cannot_cite_a_row_so_it_gives_nothing() -> None:
    first = statement("one", Q1, opening=10_000_00)
    empty = statement("two", Q2, opening=1_00, moves=())
    assert run(("DOC-D1", first), ("DOC-D2", empty)) == {}


def test_overlapping_periods_are_left_to_the_overlap_rule() -> None:
    first = statement("one", Q1, opening=10_000_00)
    overlapping = statement("two", (date(2025, 6, 15), date(2025, 9, 30)), opening=1_00)
    assert run(("DOC-D1", first), ("DOC-D2", overlapping)) == {}


def test_one_statement_alone_gives_nothing() -> None:
    assert run(("DOC-D1", statement("one", Q1, opening=10_000_00))) == {}
    assert run() == {}
