"""The generic bank reader on the column styles Indian banks commonly print (decision 93). Synthetic data only.

Three promises: a statement in one of these styles is read row for row as printed; one with a single changed number
is read with that row named; and any other wrong one is refused, never half read. No real bank's file was used, so this says nothing about any one bank's own PDF.
"""

from __future__ import annotations

import dataclasses

import pytest
from tests.ingestion.parsers.bank_styles import (
    ACCOUNT,
    OPENING,
    STYLES,
    Style,
    Txn,
    render,
    transactions,
)

from saakshya.ingestion.normalize.amounts import balance_paise, parse_amount
from saakshya.ingestion.normalize.dates import parse_date
from saakshya.ingestion.parsers.bank.parse import ParsedBankStatement, parse_bank_statement

pytestmark = pytest.mark.unit
BY_NAME = {s.name: s for s in STYLES}
each_style = pytest.mark.parametrize("style", STYLES, ids=list(BY_NAME))


def _read(style: Style, rows: list[Txn]) -> ParsedBankStatement:
    result = parse_bank_statement(render(style, rows))
    assert result.statement is not None, result.failure
    return result.statement


@each_style
@pytest.mark.parametrize("count", [6, 40, 90])
def test_every_row_is_read_as_printed(style: Style, count: int) -> None:
    rows = transactions(count)
    got = _read(style, rows)
    assert [
        (r.txn_date, r.amount_paise if r.direction == "CR" else -r.amount_paise) for r in got.rows
    ] == [(t.day, t.paise) for t in rows]
    assert ["".join(r.narration.split()) for r in got.rows] == [
        "".join(t.text.split()) for t in rows
    ]
    assert [r.ref for r in got.rows] == [t.ref for t in rows]
    assert got.rows[-1].balance_paise == OPENING + sum(t.paise for t in rows)


@each_style
def test_one_changed_amount_names_the_row(style: Style) -> None:
    def change(number: int, cells: dict[str, str]) -> None:
        if number == 20:
            for role in ("debit", "credit", "amount"):
                if cells[role] not in ("", "0.00"):
                    cells[role] = "77,777.00"

    got = parse_bank_statement(render(style, transactions(), change=change)).statement
    assert got is not None and [b.kind for b in got.balance.breaks] == ["ROW"]
    changed = got.rows[got.balance.breaks[0].index or 0]
    assert changed.amount_paise == 77_777_00

    few = parse_bank_statement(render(style, transactions(24), change=change))
    assert (
        few.statement is None and few.failure is not None
    )  # too few rows to be sure it was read right


@each_style
def test_one_changed_balance_names_its_place(style: Style) -> None:
    def change(number: int, cells: dict[str, str]) -> None:
        if number == 20:
            cells["balance"] = "9,99,999.00" + style.balance_suffix

    got = parse_bank_statement(render(style, transactions(), change=change)).statement
    assert got is not None and len(got.balance.breaks) in (1, 2)


@each_style
def test_changes_in_two_places_refuse_the_whole_statement(style: Style) -> None:
    def change(number: int, cells: dict[str, str]) -> None:
        if number in (12, 25):
            for role in ("debit", "credit", "amount"):
                if cells[role] not in ("", "0.00"):
                    cells[role] = "77,777.00"

    assert parse_bank_statement(render(style, transactions(), change=change)).statement is None


@pytest.mark.parametrize(
    "label", ["Account Name", "Name of the Account Holder", "A/C Name", "CUSTOMER NAME"]
)
def test_the_printed_holder_is_read(label: str) -> None:
    style = BY_NAME["short-years"]
    named = dataclasses.replace(style, before=(f"{label} : KAVYA  AGENCIES", *style.before))
    assert _read(named, transactions()).holder_name == "KAVYA AGENCIES"
    assert _read(style, transactions()).holder_name is None


@each_style
def test_an_unreadable_date_refuses_the_whole_statement(style: Style) -> None:
    def change(number: int, cells: dict[str, str]) -> None:
        if number == 20:
            cells["date"] = "??/04/2025"

    assert parse_bank_statement(render(style, transactions(), change=change)).statement is None


@each_style
def test_with_no_opening_balance_the_statement_says_so(style: Style) -> None:
    got = _read(style, transactions())
    said = [(i.code, i.kind) for i in got.issues]
    assert said == ([] if got.opening_paise is not None else [("E-ING-010", "OPENING")])
    assert (got.opening_paise is not None) == (style.name in ("dates-in-words", "branch-column"))


@each_style
def test_the_account_number_is_masked_at_once(style: Style) -> None:
    got = _read(style, transactions())
    assert got.account_masked == "XXXXXXXX4321"
    assert ACCOUNT not in repr(got)


@pytest.mark.parametrize(
    "extra", ["Account No : 000000009999", "Account No : 1234", "Customer No : 000000009999", ""]
)
def test_two_account_numbers_leave_it_empty(extra: str) -> None:
    style = BY_NAME["balance-with-marker"]
    got = _read(dataclasses.replace(style, before=(*style.before, extra)), transactions())
    assert got.account_masked == (None if extra == "Account No : 000000009999" else "XXXXXXXX4321")


def test_another_currency_is_refused() -> None:
    style = BY_NAME["short-years"]
    other = dataclasses.replace(style, before=(*style.before, "Currency : USD"))
    result = parse_bank_statement(render(other, transactions()))
    assert result.failure is not None and result.failure.code == "E-ING-007"


def test_with_no_opening_balance_a_few_rows_prove_nothing() -> None:
    style = BY_NAME["serial-and-units"]
    assert parse_bank_statement(render(style, transactions(5))).statement is None
    assert parse_bank_statement(render(style, transactions(6))).statement is not None


def test_the_printed_period_is_used_and_without_one_only_what_was_seen() -> None:
    rows = transactions()
    printed = _read(BY_NAME["short-years"], rows)
    assert (str(printed.period_start), str(printed.period_end)) == ("2025-04-01", "2025-10-31")
    seen = _read(BY_NAME["newest-first"], rows)
    assert (seen.period_start, seen.period_end) == (rows[0].day, rows[-1].day)


def test_rows_are_turned_round_only_when_that_makes_them_add_up() -> None:
    style = dataclasses.replace(BY_NAME["branch-column"], newest_first=True)
    got = _read(style, transactions())
    assert [r.txn_date for r in got.rows] == [t.day for t in transactions()]
    assert got.rows[0].page == 2  # the page is where the row is printed, whatever its order


def test_a_date_order_the_document_cannot_settle_is_still_refused() -> None:
    style = BY_NAME["branch-column"]
    early = [dataclasses.replace(t, day=t.day.replace(day=5)) for t in transactions(12)]
    result = parse_bank_statement(render(dataclasses.replace(style, before=()), early))
    assert result.failure is not None and result.failure.code == "E-ING-008"


@pytest.mark.parametrize(
    ("text", "paise"),
    [("1,000.00(Cr)", 100000), ("1,000.00 (Dr)", -100000), ("1,000.00Cr", 100000)],
)
def test_a_marker_in_brackets_is_read(text: str, paise: int) -> None:
    amount = parse_amount(text)
    assert amount.value is not None and balance_paise(amount.value) == paise


@pytest.mark.parametrize("text", ["(1,000.00)(Dr)", "-1,000.00(Dr)", "1,000.00(Xx)", "1,000.00(Dr"])
def test_a_doubtful_marker_is_refused(text: str) -> None:
    assert parse_amount(text).value is None


@pytest.mark.parametrize("text", ["32 Apr 2025", "1 Foo 2025", "1  Apr 2025", "001 Apr 2025"])
def test_a_date_in_words_must_be_a_real_day(text: str) -> None:
    assert parse_date(text, "%d %b %Y").value is None
