"""T-REN-01..: the one-layout bank statement renderer (W2-HK-03). The PDFs are read back with
pdfplumber and an amount parser written here, independent of the renderer's own `inr`."""

from __future__ import annotations

import hashlib
import io
import os
import re
import subprocess
import sys
from datetime import date

import pdfplumber
import pytest
from hypothesis import given
from hypothesis import strategies as st
from synthetic.renderers import bank_statement as bs
from synthetic.renderers.bank_statement import Variant, render_bank_statement
from synthetic.scenarios.circular import build_scenario_b
from synthetic.scenarios.clean import build_scenario_a
from synthetic.scenarios.hidden_instruction import HIDDEN_TEXT, build_scenario_c

from saakshya.contracts.parsed import BankStatement
from saakshya.ingestion.validate.file_checks import check_pdf_bytes
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

LIMITS = IngestLimits()
DATE_RE = re.compile(r"^\d{2}/\d{2}/\d{4}$")


def statements(scenario: str) -> list[BankStatement]:
    build = {"A": build_scenario_a, "B": build_scenario_b, "C": build_scenario_c}[scenario]
    bundle, _label = build(1)
    return list(bundle.bank_statements)


def paise_from_text(text: str) -> int:
    """Independent of `bs.inr`: '12,34,567.89' -> 123456789 and '-1,000.50' -> -100050."""
    sign = -1 if text.startswith("-") else 1
    rupees, _, rest = text.lstrip("-").replace(",", "").partition(".")
    assert len(rest) == 2, text
    return sign * (int(rupees) * 100 + int(rest))


def read_rows(pdf_bytes: bytes) -> list[dict[str, str]]:
    """Table rows read back by column position: dicts of role -> text, for lines starting with a date."""
    rows: list[dict[str, str]] = []
    with pdfplumber.open(io.BytesIO(pdf_bytes)) as pdf:
        for page in pdf.pages:
            by_line: dict[int, list[dict[str, object]]] = {}
            for word in page.extract_words():
                by_line.setdefault(round(float(word["top"])), []).append(word)  # type: ignore[arg-type]
            for top in sorted(by_line):
                cells: dict[str, list[str]] = {}
                for word in sorted(by_line[top], key=lambda w: float(w["x0"])):  # type: ignore[arg-type]
                    centre = (float(word["x0"]) + float(word["x1"])) / 2  # type: ignore[arg-type]
                    for role, _label, x0, x1 in bs.COLUMNS:
                        if x0 <= centre < x1:
                            cells.setdefault(role, []).append(str(word["text"]))
                            break
                joined = {role: " ".join(parts) for role, parts in cells.items()}
                if DATE_RE.match(joined.get("date", "")) and "balance" in joined:
                    rows.append(joined)
    return rows


def running_balance_breaks(opening: int, rows: list[dict[str, str]]) -> list[int]:
    """Indexes (in print order) of rows whose printed balance is not previous balance +/- amount."""
    breaks: list[int] = []
    previous = opening
    for index, row in enumerate(rows):
        if "credit" in row:
            expected = previous + paise_from_text(row["credit"])
        else:
            expected = previous - paise_from_text(row["debit"])
        printed = paise_from_text(row["balance"])
        if printed != expected:
            breaks.append(index)
        previous = printed
    return breaks


ALL_STATEMENTS = [(n, s) for n in ("A", "B", "C") for s in statements(n)]
IDS = [f"{n}-{s.statement_id}" for n, s in ALL_STATEMENTS]


@pytest.mark.parametrize(("name", "statement"), ALL_STATEMENTS, ids=IDS)
def test_ren_01_scenario_statements_render_to_pdfs_that_pass_the_file_check(
    name: str, statement: BankStatement
) -> None:
    rendered = render_bank_statement(statement)
    result = check_pdf_bytes(rendered.pdf, LIMITS)
    assert result.ok, result.detail
    assert result.page_count == rendered.pages


@pytest.mark.parametrize(("name", "statement"), ALL_STATEMENTS, ids=IDS)
def test_ren_02_every_row_reads_back_equal_to_the_fixture(
    name: str, statement: BankStatement
) -> None:
    rows = read_rows(render_bank_statement(statement).pdf)
    transactions = statement.transactions
    # the first printed line is the dated OPENING BALANCE marker
    marker, body = rows[0], rows[1:]
    assert marker["narration"] == "OPENING BALANCE"
    assert paise_from_text(marker["balance"]) == statement.opening_balance_paise
    assert len(body) == len(transactions)
    for printed, txn in zip(body, transactions, strict=True):
        assert printed["date"] == txn.txn_date.strftime("%d/%m/%Y")
        role = "debit" if txn.direction == "DR" else "credit"
        assert paise_from_text(printed[role]) == txn.amount_paise
        assert ("credit" if role == "debit" else "debit") not in printed
        assert paise_from_text(printed["balance"]) == txn.balance_after_paise


@pytest.mark.parametrize(("name", "statement"), ALL_STATEMENTS, ids=IDS)
def test_ren_03_a_clean_statement_has_no_balance_break(name: str, statement: BankStatement) -> None:
    assert statement.opening_balance_paise is not None
    rows = read_rows(render_bank_statement(statement).pdf)[1:]
    assert running_balance_breaks(statement.opening_balance_paise, rows) == []


def test_ren_04_a_tampered_row_breaks_the_running_balance_at_exactly_that_row() -> None:
    statement = statements("A")[0]
    assert statement.opening_balance_paise is not None
    for victim in (0, 5, len(statement.transactions) - 1):
        rendered = render_bank_statement(statement, Variant.TAMPERED, row=victim)
        assert rendered.changed_seq == statement.transactions[victim].seq
        rows = read_rows(rendered.pdf)[1:]
        assert running_balance_breaks(statement.opening_balance_paise, rows) == [victim]
        role = "debit" if statement.transactions[victim].direction == "DR" else "credit"
        assert paise_from_text(rows[victim][role]) == (
            statement.transactions[victim].amount_paise + bs.DEFAULT_TAMPER_DELTA_PAISE
        )


def test_ren_05_a_deleted_row_breaks_the_balance_on_the_next_row() -> None:
    statement = statements("A")[0]
    assert statement.opening_balance_paise is not None
    for victim in (0, 5):
        rendered = render_bank_statement(statement, Variant.DELETED, row=victim)
        rows = read_rows(rendered.pdf)[1:]
        assert len(rows) == len(statement.transactions) - 1
        assert rendered.changed_seq == statement.transactions[victim].seq
        assert running_balance_breaks(statement.opening_balance_paise, rows) == [victim]
        assert statement.transactions[victim].seq not in {p.seq for p in rendered.printed}


def test_ren_06_the_last_row_deleted_leaves_no_break_but_a_wrong_closing_total() -> None:
    # Honest limit, pinned: deleting the LAST row is invisible to the row-by-row check. Only the
    # closing balance can show it (W2-HK-04 checks CLOSING too).
    statement = statements("A")[0]
    assert statement.opening_balance_paise is not None
    last = len(statement.transactions) - 1
    rendered = render_bank_statement(statement, Variant.DELETED, row=last)
    rows = read_rows(rendered.pdf)[1:]
    assert running_balance_breaks(statement.opening_balance_paise, rows) == []
    assert paise_from_text(rows[-1]["balance"]) != statement.closing_balance_paise


def test_ren_07_hidden_text_extracts_as_text_but_is_white() -> None:
    statement = statements("C")[0]
    rendered = render_bank_statement(statement, Variant.HIDDEN_TEXT, hidden_text=HIDDEN_TEXT)
    with pdfplumber.open(io.BytesIO(rendered.pdf)) as pdf:
        text = pdf.pages[0].extract_text()
        white = {
            tuple(c["non_stroking_color"])
            for c in pdf.pages[0].chars
            if c["top"] > 780  # the hidden line sits low on the page, below the footer's neighbours
        }
    assert HIDDEN_TEXT in text
    assert (1, 1, 1) in white or (1.0, 1.0, 1.0) in white
    clean = render_bank_statement(statement)
    with pdfplumber.open(io.BytesIO(clean.pdf)) as pdf:
        assert HIDDEN_TEXT not in (pdf.pages[0].extract_text() or "")
    # the visible table is unchanged by the hidden line
    assert read_rows(rendered.pdf) == read_rows(clean.pdf)


def test_ren_08_output_is_deterministic_across_calls_and_processes() -> None:
    statement = statements("B")[0]
    first = render_bank_statement(statement).pdf
    assert render_bank_statement(statement).pdf == first
    code = (
        "import hashlib\n"
        "from synthetic.scenarios.circular import build_scenario_b\n"
        "from synthetic.renderers.bank_statement import render_bank_statement\n"
        "b, _ = build_scenario_b(1)\n"
        "print(hashlib.sha256(render_bank_statement(b.bank_statements[0]).pdf).hexdigest())\n"
    )
    digests = set()
    for seed in ("1", "2"):
        env = {
            **os.environ,
            "PYTHONHASHSEED": seed,
            "PYTHONPATH": os.pathsep.join(p for p in sys.path if p),
        }
        run = subprocess.run(
            [sys.executable, "-c", code],
            capture_output=True,
            text=True,
            env=env,
            timeout=120,
            check=True,
        )
        digests.add(run.stdout.strip())
    assert digests == {hashlib.sha256(first).hexdigest()}


def test_ren_09_variants_differ_from_each_other() -> None:
    statement = statements("A")[0]
    pdfs = {
        v: render_bank_statement(
            statement, v, hidden_text="X" if v is Variant.HIDDEN_TEXT else None
        ).pdf
        for v in Variant
    }
    assert len(set(pdfs.values())) == len(Variant)


def test_ren_10_a_long_statement_paginates_with_a_repeated_header() -> None:
    base = statements("A")[0]
    many = tuple(
        base.transactions[i % len(base.transactions)].model_copy(update={"seq": i})
        for i in range(150)
    )
    statement = base.model_copy(update={"transactions": many})
    rendered = render_bank_statement(statement)
    assert rendered.pages > 1
    with pdfplumber.open(io.BytesIO(rendered.pdf)) as pdf:
        assert len(pdf.pages) == rendered.pages
        for number, page in enumerate(pdf.pages, start=1):
            text = page.extract_text()
            assert "Withdrawal Amt." in text
            assert f"Page {number} of {rendered.pages}" in text
    assert len(read_rows(rendered.pdf)) == 1 + 150


def test_ren_11_a_long_unbroken_narration_wraps_without_losing_text() -> None:
    base = statements("A")[0]
    token = "SYNTHETIC" + "ABCDEFGHIJ" * 12  # 129 characters, no spaces
    first = base.transactions[0].model_copy(update={"narration": token})
    statement = base.model_copy(update={"transactions": (first, *base.transactions[1:])})
    rendered = render_bank_statement(statement)
    assert check_pdf_bytes(rendered.pdf, LIMITS).ok
    rows = read_rows(rendered.pdf)
    assert rows[1]["narration"] != token  # it was broken across lines
    with pdfplumber.open(io.BytesIO(rendered.pdf)) as pdf:
        words = sorted(
            pdf.pages[0].extract_words(), key=lambda w: (round(float(w["top"])), float(w["x0"]))
        )
    x0, x1 = next((c[2], c[3]) for c in bs.COLUMNS if c[0] == "narration")
    column = "".join(str(w["text"]) for w in words if x0 <= float(w["x0"]) < x1)
    assert token in column  # the pieces, read down the narration column, join back to the original


def test_ren_12_the_printed_account_number_is_masked_synthetic_and_never_the_hash() -> None:
    statement = statements("A")[0]
    rendered = render_bank_statement(statement)
    assert re.fullmatch(r"X{4,}\d{4}", rendered.account_masked)
    with pdfplumber.open(io.BytesIO(rendered.pdf)) as pdf:
        text = pdf.pages[0].extract_text()
    assert rendered.account_masked in text
    assert statement.account_no_hash not in text
    assert statement.account_no_hash[:16] not in text
    assert "SYNTHETIC" in text


@pytest.mark.parametrize(
    "bad",
    [
        {"variant": Variant.HIDDEN_TEXT},  # hidden_text missing
        {"variant": Variant.CLEAN, "hidden_text": "x"},  # hidden_text where none is allowed
        {"variant": Variant.TAMPERED, "row": 999},
        {"variant": Variant.DELETED, "row": -1},
    ],
)
def test_ren_13_bad_arguments_are_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        render_bank_statement(statements("A")[0], **bad)  # type: ignore[arg-type]


def test_ren_14_a_statement_that_cannot_be_printed_is_refused() -> None:
    base = statements("A")[0]
    with pytest.raises(ValueError, match="opening balance"):
        render_bank_statement(base.model_copy(update={"opening_balance_paise": None}))
    no_balance = base.transactions[0].model_copy(update={"balance_after_paise": None})
    with pytest.raises(ValueError, match="balance_after_paise"):
        render_bank_statement(base.model_copy(update={"transactions": (no_balance,)}))


def test_ren_15_value_dates_and_references_are_printed_when_present() -> None:
    base = statements("A")[0]
    first = base.transactions[0].model_copy(
        update={"value_date": date(2025, 4, 6), "instrument_ref": "SYNREF0001"}
    )
    statement = base.model_copy(update={"transactions": (first, *base.transactions[1:])})
    row = read_rows(render_bank_statement(statement).pdf)[1]
    assert row["value_date"] == "06/04/2025"
    assert row["ref"] == "SYNREF0001"


@given(st.integers(min_value=-(10**15), max_value=10**15))
def test_ren_16_inr_round_trips_and_uses_indian_grouping(paise: int) -> None:
    text = bs.inr(paise)
    assert paise_from_text(text) == paise
    whole = text.lstrip("-").split(".")[0]
    groups = whole.split(",")
    assert all(len(g) == 2 for g in groups[1:-1]) if len(groups) > 2 else True
    assert len(groups[-1]) == 3 if len(groups) > 1 else len(groups[-1]) <= 3


@pytest.mark.parametrize(
    ("paise", "text"),
    [
        (0, "0.00"),
        (5, "0.05"),
        (99999, "999.99"),
        (100000, "1,000.00"),
        (123456789, "12,34,567.89"),
        (-100050, "-1,000.50"),
    ],
)
def test_ren_17_inr_known_values(paise: int, text: str) -> None:
    assert bs.inr(paise) == text


def test_ren_18_an_empty_narration_still_prints_the_row() -> None:
    base = statements("A")[0]
    first = base.transactions[0].model_copy(update={"narration": ""})
    statement = base.model_copy(update={"transactions": (first, *base.transactions[1:])})
    row = read_rows(render_bank_statement(statement).pdf)[1]
    assert "narration" not in row and paise_from_text(row["credit"]) == first.amount_paise
