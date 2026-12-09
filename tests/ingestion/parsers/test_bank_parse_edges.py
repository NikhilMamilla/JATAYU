"""T-BNK-30..: error paths of the bank core, each with a tiny hand-drawn PDF (same column layout as the
renderer, so every line goes through the real extraction)."""

from __future__ import annotations

import io

import pytest
from reportlab.pdfgen import canvas
from synthetic.renderers import bank_statement as bs

from saakshya.ingestion.parsers.bank import extract, parse
from saakshya.ingestion.parsers.bank.extract import Word
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

pytestmark = pytest.mark.unit

TOP = bs.PAGE_H - 76
OPENING = {"date": "01/04/2025", "narration": "OPENING BALANCE", "balance": "1,000.00"}


def pdf(
    rows: list[dict[str, str]],
    *,
    summary: list[str] | None = None,
    info: list[str] | None = None,
    skip_roles: frozenset[str] = frozenset(),
) -> bytes:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=(bs.PAGE_W, bs.PAGE_H), invariant=1)
    page.setFont(bs.FONT, bs.SIZE)
    y = bs.PAGE_H - 44
    for text in info or ["Account No : XXXXXXXX1234   Currency : INR"]:
        page.drawString(24, y, text)
        y -= 12
    for role, label, x0, x1 in bs.COLUMNS:
        if role in skip_roles:
            continue
        if role in bs.RIGHT_ALIGNED:
            page.drawRightString(x1 - 3, TOP, label)
        else:
            page.drawString(x0 + 3, TOP, label)
    y = TOP
    for row in rows:
        y -= bs.PITCH
        for role, _label, x0, x1 in bs.COLUMNS:
            text = row.get(role)
            if text is None:
                continue
            if role in bs.RIGHT_ALIGNED:
                page.drawRightString(x1 - 3, y, text)
            else:
                page.drawString(x0 + 3, y, text)
        if "stray" in row:
            page.drawString(2, y, row["stray"])
    if summary:
        y -= 2 * bs.PITCH
        for text in summary:
            y -= bs.PITCH
            page.drawString(bs.COLUMNS[1][2] + 3, y, text)
    page.save()
    return buffer.getvalue()


def txn(**cells: str) -> dict[str, str]:
    base = {
        "date": "05/04/2025",
        "narration": "NEFT CR SYNTHETIC",
        "credit": "500.00",
        "balance": "1,500.00",
    }
    return {**base, **cells}


def ok(rows: list[dict[str, str]], **kw: object):  # type: ignore[no-untyped-def]
    result = parse_bank_statement(pdf(rows, **kw))  # type: ignore[arg-type]
    assert result.statement is not None, result.failure
    return result.statement


def test_bnk_30_a_plain_row_parses() -> None:
    got = ok([OPENING, txn()])
    assert len(got.rows) == 1 and got.rows[0].amount_paise == 50000 and got.balance.clean


def test_bnk_31_a_row_with_both_amounts_or_none_is_dropped_as_e_ing_010() -> None:
    got = ok([OPENING, txn(debit="1.00")])  # both a debit and a credit
    assert got.rows == () and [(i.code, i.kind) for i in got.issues] == [("E-ING-010", "AMOUNT")]
    none = ok([OPENING, {"date": "05/04/2025", "narration": "NO AMOUNT", "balance": "1,000.00"}])
    assert none.rows == () and [(i.code, i.kind) for i in none.issues] == [("E-ING-010", "AMOUNT")]


def test_bnk_32_a_zero_amount_row_that_keeps_the_balance_is_an_information_row() -> None:
    got = ok([OPENING, txn(credit="0.00", balance="1,000.00"), txn()])
    assert got.info_rows == 1 and len(got.rows) == 1 and got.issues == () and got.balance.clean
    moved = ok(
        [OPENING, txn(credit="0.00", balance="1,001.00")]
    )  # a balance that moved is not info
    assert moved.rows == () and [(i.code, i.kind) for i in moved.issues] == [
        ("E-ING-010", "AMOUNT")
    ]


def test_bnk_33_an_unreadable_balance_drops_the_row() -> None:
    got = ok([OPENING, txn(balance="1.5,00")])
    assert got.rows == () and [(i.code, i.kind) for i in got.issues] == [("E-ING-008", "BALANCE")]


def test_bnk_34_an_unreadable_opening_balance_leaves_rows_unverifiable() -> None:
    got = ok([{**OPENING, "balance": "abc"}, txn()])
    assert got.opening_paise is None and [(i.kind) for i in got.issues] == ["BALANCE"]
    assert got.balance.row_status == ("UNVERIFIABLE",) and not got.balance.clean


def test_bnk_35_an_impossible_value_date_drops_the_row() -> None:
    got = ok([OPENING, txn(value_date="31/02/2025")])
    assert got.rows == () and [(i.code, i.kind) for i in got.issues] == [("E-ING-010", "DATE")]
    good = ok([OPENING, txn(value_date="06/04/2025", ref="SYNREF1")])
    assert good.rows[0].value_date is not None and good.rows[0].ref == "SYNREF1"


def test_bnk_36_a_narration_line_with_no_row_before_it_is_ignored_not_attached() -> None:
    got = ok([{"narration": "STRAY TEXT BEFORE ANY ROW"}, OPENING, txn()])
    assert len(got.rows) == 1 and got.ignored_lines >= 1
    assert "STRAY" not in repr(got.rows)


def test_bnk_37_the_continuation_of_a_dropped_row_is_dropped_with_it() -> None:
    got = ok(
        [OPENING, txn(date="31/02/2025"), {"narration": "CONTINUATION OF A DROPPED ROW"}, txn()]
    )
    assert len(got.rows) == 1 and "CONTINUATION" not in repr(got.rows)


def test_bnk_38_a_word_outside_every_column_makes_the_line_ignored() -> None:
    got = ok([OPENING, txn(stray="LEFTOFDATE")])
    assert got.rows == () and got.ignored_lines >= 1


def test_bnk_39_summary_lines_that_are_unknown_or_unreadable_are_ignored() -> None:
    got = ok(
        [OPENING, txn()],
        summary=[
            "STATEMENT SUMMARY",
            "Mystery Label : 5.00",
            "Total Debits : abc",
            "Closing Balance : 1,500.00",
            "free text",
        ],
    )
    assert (
        got.stated is not None
        and got.stated.closing_paise == 150000
        and got.stated.debits_paise is None
    )
    assert got.ignored_lines >= 3


def test_bnk_40_an_unreadable_period_leaves_the_period_empty() -> None:
    info = [
        "Account No : XXXXXXXX1234   Currency : INR",
        "Statement Period : 31/02/2025 to 01/04/2025",
    ]
    got = ok([OPENING, txn()], info=info)
    assert (got.period_start, got.period_end) == (None, None)


def test_bnk_41_a_statement_without_the_optional_columns_still_parses() -> None:
    got = ok([OPENING, txn()], skip_roles=frozenset({"ref", "value_date"}))
    assert len(got.rows) == 1 and got.rows[0].ref is None and got.rows[0].value_date is None


def test_bnk_42_a_header_missing_a_required_column_is_an_unsupported_layout() -> None:
    result = parse_bank_statement(pdf([OPENING, txn()], skip_roles=frozenset({"balance"})))
    assert result.failure is not None and result.failure.code == "E-ING-004"


def test_bnk_43_memory_error_is_never_converted(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: object, **_k: object) -> None:
        raise MemoryError

    monkeypatch.setattr(parse, "extract_pages", boom)
    with pytest.raises(MemoryError):
        parse_bank_statement(b"x")
    monkeypatch.setattr(extract.pdfplumber, "open", boom)
    with pytest.raises(MemoryError):
        extract.extract_pages(b"x", max_pages=1)


def test_bnk_44_words_far_from_every_column_belong_to_none() -> None:
    anchors = {"date": parse._Anchor(2400, 3000), "narration": parse._Anchor(7700, 9000)}
    assert parse._cells([Word("x", 100, 200, 0)], anchors) is None
    assert parse._cells([Word("x", 2500, 2600, 0)], anchors) == {"date": "x"}
    assert parse._cells([Word("x", 7800, 8000, 0)], anchors) == {"narration": "x"}


def test_bnk_45_in_a_one_column_layout_the_direction_comes_from_a_dr_cr_cell_or_the_amount_text() -> (
    None
):
    builder = parse._Builder(parse.GENERIC, "%d/%m/%Y")
    assert builder._direction_and_amount({"amount": "500.00", "drcr": "Cr"}) == ("CR", 50000)
    assert builder._direction_and_amount({"amount": "500.00", "drcr": "dr"}) == ("DR", 50000)
    assert builder._direction_and_amount({"amount": "500.00 Cr"}) == ("CR", 50000)
    assert builder._direction_and_amount({"amount": "(500.00)"}) == (None, "E-ING-010")  # no Dr/Cr
    assert builder._direction_and_amount({"amount": "500.00"}) == (None, "E-ING-010")
    assert builder._direction_and_amount({"amount": "1.5,00", "drcr": "Cr"}) == (None, "E-ING-008")


def test_bnk_46_the_generic_fallback_refuses_a_table_with_no_rows() -> None:
    result = parse_bank_statement(pdf([OPENING]), parse.GENERIC)
    assert result.statement is None and result.failure is not None
    assert result.failure.code == "E-ING-004"


def test_bnk_47_parse_bank_statement_never_raises_and_always_answers_in_a_structured_result() -> (
    None
):
    from tests.ingestion.conftest import make_pdf

    good = pdf([OPENING, txn()])
    cases = {
        "garbage": b"\x00\xffthis is not a pdf at all" * 50,
        "empty": b"",
        "truncated": good[: len(good) // 2],
        "header only": good[:20],
        "an empty page": make_pdf(pages=1, text=""),
        "text but no table": make_pdf(pages=3),
    }
    expected = {"E-ING-003", "E-ING-004"}
    for label, data in cases.items():
        result = parse_bank_statement(data)
        assert result.statement is None and result.failure is not None, label
        assert result.failure.code in expected, label
        assert parse_bank_statement(data, parse.GENERIC).failure is not None, label


def test_bnk_48_a_reference_over_64_characters_is_dropped_with_an_issue_never_cut_short() -> None:
    from datetime import date

    builder = parse._Builder(parse.GENERIC, "%d/%m/%Y")
    for ref, kept in (("R" * 64, "R" * 64), ("R" * 65, None)):
        builder.open_row = parse._OpenRow(
            page=1,
            line=1,
            ordinal=1,
            txn_date=date(2025, 4, 5),
            value_date=None,
            direction="CR",
            amount_paise=100,
            balance_paise=100,
            narration="N",
            ref=ref,
        )
        builder.flush()
        assert builder.rows[-1].ref == kept
    assert [(i.code, i.kind) for i in builder.issues] == [("E-ING-010", "REFERENCE")]
