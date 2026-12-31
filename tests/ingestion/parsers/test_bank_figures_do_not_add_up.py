"""H3: a statement whose figures stop adding up in one place says so, with the page and the row, and stays refused.

The independent benchmark's case C2 (run 3) deletes one debit row and leaves the printed balances and totals as they
were. Read with the generic layout, every other row adds up, so the columns were read right; what does not add up is
one row and the printed total of debits. That used to be refused as an unsupported layout (E-ING-004), which tells
the officer nothing. It is now refused as figures that contradict each other (E-ING-009), naming where. Nothing is
repaired and nothing is guessed: the statement is still not used. A layout we cannot read is still E-ING-004."""

from __future__ import annotations

import pytest
from benchmarks.independent import documents as benchmark
from tests.ingestion.parsers.bank_styles import STYLES, render, transactions

from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

pytestmark = pytest.mark.unit


def _bank_pdf(case: benchmark.Case) -> bytes:
    return next(p.pdf for p in case.papers if p.slot == "BANK_STATEMENT")


def test_h3_01_c2_a_deleted_row_is_refused_as_figures_that_do_not_add_up_naming_page_and_row() -> (
    None
):
    result = parse_bank_statement(_bank_pdf(benchmark.case_c2()))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.page, result.failure.row) == ("E-ING-009", 3, 2)
    assert result.failure.detail == "the figures of the statement do not add up in one place"


def test_h3_02_c1_one_changed_balance_is_still_read_with_its_breaks() -> None:
    result = parse_bank_statement(_bank_pdf(benchmark.case_c1()))
    assert result.statement is not None and result.failure is None
    assert [b.kind.value for b in result.statement.balance.breaks] == ["ROW", "ROW"]


def test_h3_03_a_layout_we_do_not_support_still_says_so_and_names_no_row() -> None:
    result = parse_bank_statement(_bank_pdf(benchmark.case_s1()))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.page, result.failure.row) == (
        "E-ING-004",
        None,
        None,
    )


def _long_statement(**change: object) -> bytes:
    """The C2 business and its 162 rows, with the change asked for (`deleted_row` or `changed_balance`)."""
    business = benchmark.case_c2().business
    rows = benchmark._steady("C2", 5_00_000_00)
    return benchmark.bank_statement(benchmark.Statement(business.name, rows, 6_00_000_00, **change))  # type: ignore[arg-type]


ROWS = len(benchmark._steady("C2", 5_00_000_00))


@pytest.mark.parametrize("deleted", [0, 1, 40, 81, 120, ROWS - 2, ROWS - 1])
def test_h3_04_one_deleted_row_anywhere_names_where_the_figures_stop_adding_up(
    deleted: int,
) -> None:
    """The first row, rows in the middle and the last row. With the last row gone no row breaks: only the closing
    balance and the totals disagree, so the last row printed is the one named."""
    result = parse_bank_statement(_long_statement(deleted_row=deleted))
    assert result.statement is None and result.failure is not None
    assert result.failure.code == "E-ING-009"
    assert result.failure.page is not None and result.failure.page >= 1
    assert result.failure.row is not None and result.failure.row >= 1
    if deleted == ROWS - 1:
        clean = parse_bank_statement(_long_statement()).statement
        assert clean is not None
        last = clean.rows[-2]  # the last row that is still printed
        assert (result.failure.page, result.failure.row) == (last.page, last.ordinal)


def test_h3_04b_the_clean_long_statement_is_read_as_it_is() -> None:
    result = parse_bank_statement(_long_statement())
    assert result.statement is not None and result.statement.balance.clean


def test_h3_05_changes_in_two_places_are_still_a_layout_we_cannot_be_sure_of() -> None:
    style = STYLES[0]

    def change(number: int, cells: dict[str, str]) -> None:
        if number in (12, 25):
            for role in ("debit", "credit", "amount"):
                if cells.get(role) not in (None, "", "0.00"):
                    cells[role] = "77,777.00"

    result = parse_bank_statement(render(style, transactions(), change=change))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.page, result.failure.row) == (
        "E-ING-004",
        None,
        None,
    )


def test_h3_06_too_few_rows_to_blame_one_place_is_still_a_layout_we_cannot_be_sure_of() -> None:
    style = STYLES[0]

    def change(number: int, cells: dict[str, str]) -> None:
        if number == 10:
            cells["balance"] = "9,99,999.00" + style.balance_suffix

    result = parse_bank_statement(render(style, transactions(24), change=change))
    assert result.statement is None and result.failure is not None
    assert result.failure.code == "E-ING-004"


def _with_summary(rows: list, *, opening: int, printed: dict[str, int], style: int = 1) -> bytes:  # type: ignore[type-arg]
    """Rows of an unprofiled layout and a summary block that prints `printed`. Style 1 prints no opening balance
    above the rows; style 0 prints the true one ("Balance as on ...")."""
    from dataclasses import replace

    from tests.ingestion.parsers.bank_styles import inr

    labels = {
        "opening": "Opening Balance",
        "debits": "Total Debits",
        "credits": "Total Credits",
        "closing": "Closing Balance",
    }
    summary = ("STATEMENT SUMMARY", *(f"{labels[k]} : {inr(v)}" for k, v in printed.items()))
    return render(replace(STYLES[style], after=summary), rows, opening=opening)


def _truth() -> tuple[list, dict[str, int]]:  # type: ignore[type-arg]
    from tests.ingestion.parsers.bank_styles import OPENING

    rows = transactions(40)
    debits = -sum(r.paise for r in rows if r.paise < 0)
    credits = sum(r.paise for r in rows if r.paise > 0)
    return rows, {
        "opening": OPENING,
        "debits": debits,
        "credits": credits,
        "closing": OPENING + credits - debits,
    }


def _case(name: str) -> bytes:
    from tests.ingestion.parsers.bank_styles import OPENING

    rows, truth = _truth()
    totals = {k: truth[k] for k in ("debits", "credits")}
    if name == "only a total is wrong":
        return _with_summary(
            rows, opening=OPENING, printed={**totals, "debits": truth["debits"] + 100_00}
        )
    if name == "first row deleted, no opening printed":
        return _with_summary(rows[1:], opening=OPENING + rows[0].paise, printed=totals)
    if name == "opening and closing both wrong":
        # the opening above the rows is right and every row adds up from it: only the summary's two ends disagree
        printed = {"opening": OPENING + 100_00, "closing": truth["closing"] + 100_00}
        return _with_summary(rows, opening=OPENING, printed=printed, style=0)
    assert name == "last row deleted, closing printed"
    return _with_summary(rows[:-1], opening=OPENING, printed={"closing": truth["closing"]})


@pytest.mark.parametrize(
    "name",
    [
        "only a total is wrong",
        "first row deleted, no opening printed",
        "opening and closing both wrong",
    ],
)
def test_h3_07_when_the_figures_cannot_say_where_no_page_or_row_is_named(name: str) -> None:
    """Review of #476: with no row that breaks, only a printed opening that disagrees points at the first row and only
    a printed closing that disagrees points at the last. A total alone, or both ends at once, points nowhere: the
    missing row may be before the first row or after the last. Still refused as figures that do not add up."""
    result = parse_bank_statement(_case(name))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.page, result.failure.row) == (
        "E-ING-009",
        None,
        None,
    )


def test_h3_07b_a_printed_closing_that_disagrees_alone_still_names_the_last_row() -> None:
    rows, _ = _truth()
    clean = parse_bank_statement(_with_summary(rows, opening=0, printed={})).statement
    assert clean is not None  # the same layout and rows, read whole: where each row lands
    expected = clean.rows[-2]  # the last row printed once the last one is left out
    result = parse_bank_statement(_case("last row deleted, closing printed"))
    assert result.statement is None and result.failure is not None
    assert (result.failure.code, result.failure.page, result.failure.row) == (
        "E-ING-009",
        expected.page,
        expected.ordinal,
    )
