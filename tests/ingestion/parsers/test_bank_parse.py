"""T-BNK-01..: the bank statement core (W2-HK-04) against rendered PDFs with known ground truth.

The PDFs come from `synthetic/renderers` (Nikhil's canonical fixtures, rendered by us). Data is
same-author and synthetic; the claim is "synthetic layouts we render ourselves", not real banks."""

from __future__ import annotations

import io
import logging

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from reportlab.pdfgen import canvas
from synthetic.renderers import bank_statement as bs
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c
from tests.ingestion.conftest import make_pdf

from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.normalize.balance import BreakKind
from saakshya.ingestion.parsers.bank.parse import parse_bank_statement

pytestmark = pytest.mark.unit


def statements(scenario: str) -> list[BankStatement]:
    build = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}[scenario]
    bundle, _ = build(1)
    return list(bundle.bank_statements)


ALL = [(n, s) for n in ("A", "B", "C") for s in statements(n)]
IDS = [f"{n}-{s.statement_id}" for n, s in ALL]
A = statements("A")[0]


def parsed(pdf: bytes):  # type: ignore[no-untyped-def]
    result = parse_bank_statement(pdf)
    assert result.failure is None and result.statement is not None
    return result.statement


@pytest.mark.parametrize(("name", "statement"), ALL, ids=IDS)
def test_bnk_01_every_row_equals_the_fixture_row(name: str, statement: BankStatement) -> None:
    got = parsed(render_bank_statement(statement).pdf)
    assert got.profile_id == "SYNTHETIC-BANK-ONE-L1"
    assert got.opening_paise == statement.opening_balance_paise
    assert (got.period_start, got.period_end) == (statement.period_start, statement.period_end)
    assert len(got.rows) == len(statement.transactions)
    for row, txn in zip(got.rows, statement.transactions, strict=True):
        assert (row.txn_date, row.direction, row.amount_paise) == (
            txn.txn_date,
            txn.direction,
            txn.amount_paise,
        )
        assert row.balance_paise == txn.balance_after_paise
        # whole, even where it wrapped over two lines; compared ignoring spaces because a token wider
        # than the column is hard-broken and the one-space join (design B18) cannot tell (S4)
        assert row.narration.replace(" ", "") == txn.narration.replace(" ", "")
        if name != "C":
            assert row.narration == txn.narration
    assert got.issues == ()
    assert got.balance.clean and got.balance.breaks == ()


def test_bnk_01b_the_one_space_join_adds_a_space_inside_a_hard_broken_token() -> None:
    """Pinned, known, accepted (design B18, spike S4): whitespace-only, never a changed character."""
    statement = statements("C")[0]
    got = parsed(render_bank_statement(statement).pdf)
    differing = [
        (row.narration, txn.narration)
        for row, txn in zip(got.rows, statement.transactions, strict=True)
        if row.narration != txn.narration
    ]
    assert differing, "the fixture no longer has a hard-broken token; remove this test"
    for read, original in differing:
        assert read.replace(" ", "") == original.replace(" ", "")
        assert read.count(" ") == original.count(" ") + 1


@pytest.mark.parametrize(("name", "statement"), ALL, ids=IDS)
def test_bnk_02_the_summary_block_is_read_and_agrees(name: str, statement: BankStatement) -> None:
    got = parsed(render_bank_statement(statement).pdf)
    assert got.stated is not None
    assert got.stated.opening_paise == statement.opening_balance_paise
    assert got.stated.closing_paise == statement.closing_balance_paise
    assert got.stated.debits_paise == sum(
        t.amount_paise for t in statement.transactions if t.direction == "DR"
    )
    assert got.stated.credits_paise == sum(
        t.amount_paise for t in statement.transactions if t.direction == "CR"
    )


def test_bnk_03_the_printed_account_is_masked_and_never_a_hash() -> None:
    got = parsed(render_bank_statement(A).pdf)
    assert got.account_masked == bs.masked_account(A)
    assert A.account_no_hash not in repr(got)


@pytest.mark.parametrize("victim", range(len(A.transactions)))
def test_bnk_04_every_tampered_row_is_detected(victim: int) -> None:
    """The S4 bar: every tampered amount found (there, 8 of 8)."""
    got = parsed(render_bank_statement(A, Variant.TAMPERED, row=victim).pdf)
    row_breaks = [b.index for b in got.balance.breaks if b.kind is BreakKind.ROW]
    assert row_breaks == [victim]
    kinds = {b.kind for b in got.balance.breaks}
    assert kinds <= {BreakKind.ROW, BreakKind.TOTAL_DEBITS, BreakKind.TOTAL_CREDITS}
    assert not got.balance.clean


@pytest.mark.parametrize("victim", range(len(A.transactions)))
def test_bnk_05_every_deleted_row_is_detected(victim: int) -> None:
    got = parsed(render_bank_statement(A, Variant.DELETED, row=victim).pdf)
    assert len(got.rows) == len(A.transactions) - 1
    last = victim == len(A.transactions) - 1
    kinds = {b.kind for b in got.balance.breaks}
    if last:  # no row after it can break: the closing balance and totals show it
        assert BreakKind.CLOSING in kinds
    else:
        assert [b.index for b in got.balance.breaks if b.kind is BreakKind.ROW] == [victim]
    assert not got.balance.clean


def test_bnk_06_a_break_leaves_the_printed_numbers_exactly_as_printed() -> None:
    tampered = render_bank_statement(A, Variant.TAMPERED, row=5)
    got = parsed(tampered.pdf)
    txn = A.transactions[5]
    assert (
        got.rows[5].amount_paise == txn.amount_paise + bs.DEFAULT_TAMPER_DELTA_PAISE
    )  # not repaired
    assert got.rows[5].balance_paise == txn.balance_after_paise
    breakage = next(b for b in got.balance.breaks if b.kind is BreakKind.ROW)
    assert abs(breakage.diff_paise) == bs.DEFAULT_TAMPER_DELTA_PAISE


def test_bnk_07_hidden_text_is_not_a_row_and_is_not_used_as_one() -> None:
    clean = parsed(render_bank_statement(statements("C")[0]).pdf)
    hidden = parsed(
        render_bank_statement(statements("C")[0], Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT).pdf
    )
    assert hidden.rows == clean.rows
    assert hidden.balance.clean
    assert hidden.ignored_lines > clean.ignored_lines  # counted, never kept
    assert "approve" not in repr(hidden).lower()


def test_bnk_08_evidence_ordinals_restart_on_every_page() -> None:
    many = tuple(
        A.transactions[i % len(A.transactions)].model_copy(update={"seq": i}) for i in range(150)
    )
    statement = A.model_copy(update={"transactions": many})
    rendered = render_bank_statement(statement)
    assert rendered.pages > 1
    got = parsed(rendered.pdf)
    assert len(got.rows) == 150
    pages = sorted({r.page for r in got.rows})
    assert pages == list(range(1, len(pages) + 1))
    for page in pages:
        ordinals = [r.ordinal for r in got.rows if r.page == page]
        assert ordinals == list(range(1, len(ordinals) + 1))
    assert got.rows[0].page == 1 and got.rows[-1].page == pages[-1]


def test_bnk_09_a_narration_over_512_characters_is_truncated_with_a_mark_and_flagged() -> None:
    words = " ".join(f"WORD{i:03d}" for i in range(120))  # 960 characters
    first = A.transactions[0].model_copy(update={"narration": words})
    statement = A.model_copy(update={"transactions": (first, *A.transactions[1:])})
    got = parsed(render_bank_statement(statement).pdf)
    assert len(got.rows[0].narration) == 512 and got.rows[0].narration.endswith("…")
    assert [(i.code, i.kind) for i in got.issues] == [("E-ING-010", "NARRATION")]


def test_bnk_10_an_ambiguous_amount_drops_the_row_and_the_next_row_breaks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    target = A.transactions[3].amount_paise
    real = bs.inr
    monkeypatch.setattr(bs, "inr", lambda p: "1.234,56" if p == target else real(p))
    got = parsed(render_bank_statement(A).pdf)
    victim_rows = [i for i, t in enumerate(A.transactions) if t.amount_paise == target]
    assert len(got.rows) == len(A.transactions) - len(victim_rows)
    assert {(i.code, i.kind) for i in got.issues} == {("E-ING-008", "AMOUNT")}
    assert not got.balance.clean  # the missing row cannot pass silently
    assert any(b.kind is BreakKind.ROW for b in got.balance.breaks)


def test_bnk_11_an_impossible_date_drops_the_row(monkeypatch: pytest.MonkeyPatch) -> None:
    class Bad:
        def strftime(self, fmt: str) -> str:
            return "31/02/2025"

    victim = A.transactions[2]
    rows = list(A.transactions)
    rows[2] = victim.model_copy(update={"txn_date": Bad()})  # prints as a date that does not exist
    statement = A.model_copy(update={"transactions": tuple(rows)})
    got = parsed(render_bank_statement(statement).pdf)
    assert len(got.rows) == len(A.transactions) - 1
    assert [(i.code, i.kind) for i in got.issues] == [("E-ING-010", "DATE")]
    assert not got.balance.clean


def test_bnk_12_a_file_that_is_not_a_readable_pdf_fails_with_e_ing_003() -> None:
    for data in (b"", b"not a pdf", b"%PDF-1.4\n" + b"\x00" * 200):
        result = parse_bank_statement(data)
        assert result.statement is None and result.failure is not None
        assert result.failure.code == "E-ING-003"


def test_bnk_13_a_pdf_without_the_expected_table_is_an_unsupported_layout() -> None:
    result = parse_bank_statement(make_pdf(pages=2))
    assert result.failure is not None and result.failure.code == "E-ING-004"


def test_bnk_14_a_statement_in_another_currency_is_refused_as_e_ing_007() -> None:
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=(bs.PAGE_W, bs.PAGE_H), invariant=1)
    page.setFont(bs.FONT, bs.SIZE)
    page.drawString(24, bs.PAGE_H - 44, "Account No : XXXXXXXX1234   Currency : USD")
    for role, label, x0, x1 in bs.COLUMNS:
        y = bs.PAGE_H - 76
        if role in bs.RIGHT_ALIGNED:
            page.drawRightString(x1 - 3, y, label)
        else:
            page.drawString(x0 + 3, y, label)
    page.save()
    result = parse_bank_statement(buffer.getvalue())
    assert result.failure is not None and result.failure.code == "E-ING-007"


def test_bnk_15_more_pages_than_the_limit_is_refused_not_truncated() -> None:
    pdf = render_bank_statement(A.model_copy(update={"transactions": A.transactions * 6})).pdf
    result = parse_bank_statement(pdf, max_pages=1)
    assert result.failure is not None and result.failure.code == "E-ING-003"


def test_bnk_16_parsing_is_deterministic() -> None:
    pdf = render_bank_statement(A).pdf
    assert parse_bank_statement(pdf) == parse_bank_statement(pdf)


def test_bnk_17_parsing_logs_nothing_even_for_corrupt_files(
    caplog: pytest.LogCaptureFixture,
) -> None:
    good = render_bank_statement(A).pdf
    broken = good[: len(good) // 2] + b"SYNTHETIC-SECRET-MARKER" + good[len(good) // 2 + 40 :]
    with caplog.at_level(logging.DEBUG):
        parse_bank_statement(broken)
        parse_bank_statement(good)
        parse_bank_statement(b"%PDF-1.4 SYNTHETIC-SECRET-MARKER")
    assert caplog.records == []


def test_bnk_18_the_result_carries_no_document_text_except_narrations_and_the_masked_account() -> (
    None
):
    got = parsed(render_bank_statement(A, Variant.TAMPERED, row=2).pdf)
    flat = repr((got.issues, got.balance))
    for txn in A.transactions:
        assert txn.narration not in flat


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.binary(max_size=2048))
def test_bnk_19_arbitrary_bytes_never_raise(data: bytes) -> None:
    result = parse_bank_statement(data)
    assert (result.statement is None) != (result.failure is None)


_GOOD = render_bank_statement(A).pdf


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(
    st.integers(min_value=0, max_value=len(_GOOD) - 1),
    st.integers(min_value=0, max_value=255),
    st.integers(min_value=1, max_value=12),
)
def test_bnk_20_corrupted_statements_never_raise(position: int, byte: int, run: int) -> None:
    data = bytearray(_GOOD)
    data[position : position + run] = bytes([byte]) * run
    result = parse_bank_statement(bytes(data))
    assert (result.statement is None) != (result.failure is None)
