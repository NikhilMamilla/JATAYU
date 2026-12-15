"""T-PKY-01..: `PARTY_KEY_V1`, a printed counterparty name to its key (CCR-001 item 5a)."""

from __future__ import annotations

import inspect
import time

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saakshya.ingestion.normalize import party_key
from saakshya.ingestion.normalize.party_key import MAX_INPUT_CHARS, PARTY_KEY_VERSION, party_key_v1

pytestmark = pytest.mark.unit


def test_version_is_party_key_v1() -> None:  # T-PKY-01
    assert PARTY_KEY_VERSION == "PARTY_KEY_V1"


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("Aruna Traders", "ARUNA TRADERS"),
        ("  m/s  Aruna   Traders Pvt. Ltd.  ", "M/S ARUNA TRADERS PVT. LTD."),
        ("ARUNA TRADERS", "ARUNA TRADERS"),
        ("Shakti Textiles", "SHAKTI TEXTILES"),
    ],
)
def test_upper_case_and_white_space(text: str, key: str) -> None:  # T-PKY-02
    assert party_key_v1(text) == key


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("\uff21\uff32\uff35\uff2e\uff21", "ARUNA"),  # full-width letters
        ("\ufb01nance", "FINANCE"),  # the fi ligature
        ("ARUNA\u00a0TRADERS", "ARUNA TRADERS"),  # no-break space
        ("ARUNA\u2003TRADERS", "ARUNA TRADERS"),  # em space
    ],
)
def test_nfkc(text: str, key: str) -> None:  # T-PKY-03
    assert party_key_v1(text) == key


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("AR\u200bUNA", "ARUNA"),  # zero-width space
        ("AR\u200cU\u200dNA", "ARUNA"),  # zero-width non-joiner and joiner
        ("\ufeffARUNA", "ARUNA"),  # byte order mark
        ("AR\x00UNA\x07", "ARUNA"),  # control characters
        ("ARUNA\tTRADERS\r\nPVT", "ARUNA TRADERS PVT"),  # tab and new lines are spaces
        ("A\u200b R", "A R"),
    ],
)
def test_control_and_zero_width_characters(text: str, key: str) -> None:  # T-PKY-04
    assert party_key_v1(text) == key


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("UPI/ARUNA TRADERS", "ARUNA TRADERS"),
        ("upi/aruna traders", "ARUNA TRADERS"),
        ("NEFT-ARUNA TRADERS", "ARUNA TRADERS"),
        ("IMPS/ARUNA TRADERS", "ARUNA TRADERS"),
        ("RTGS-ARUNA TRADERS", "ARUNA TRADERS"),
        ("ACH-ARUNA TRADERS", "ARUNA TRADERS"),
        ("NACH/ARUNA TRADERS", "ARUNA TRADERS"),
        ("ECS-ARUNA TRADERS", "ARUNA TRADERS"),
        ("UPI/ ARUNA TRADERS", "ARUNA TRADERS"),
        ("UPI/NEFT-ARUNA TRADERS", "ARUNA TRADERS"),  # one after another
    ],
)
def test_channel_prefixes_are_stripped(text: str, key: str) -> None:  # T-PKY-05
    assert party_key_v1(text) == key


@pytest.mark.parametrize(
    "text",
    [
        "UPIARUNA TRADERS",  # no separator: part of the name
        "UPI ARUNA TRADERS",  # a space is not the separator
        "ARUNA UPI/TRADERS",  # not at the start
        "UNIPAY/ARUNA",  # not on the list
        "NEFTARUNA-TRADERS",
    ],
)
def test_other_text_is_not_a_prefix(text: str) -> None:  # T-PKY-06
    assert party_key_v1(text) == " ".join(text.upper().split())


@pytest.mark.parametrize(
    ("text", "key"),
    [
        ("ARUNA TRADERS 123456", "ARUNA TRADERS"),
        ("ARUNA TRADERS/9876543210", "ARUNA TRADERS"),
        ("ARUNA TRADERS-123456", "ARUNA TRADERS"),
        ("ARUNA TRADERS #123456", "ARUNA TRADERS"),
        ("ARUNA TRADERS 123456 987654321", "ARUNA TRADERS"),  # more than one
        ("UPI/ARUNA TRADERS/412345678901", "ARUNA TRADERS"),  # prefix and reference
        (
            "\uff21\uff32\uff35\uff2e\uff21 \uff11\uff12\uff13\uff14\uff15\uff16",
            "ARUNA",
        ),  # full-width
    ],
)
def test_trailing_reference_numbers_are_stripped(text: str, key: str) -> None:  # T-PKY-07
    assert party_key_v1(text) == key


@pytest.mark.parametrize(
    "text",
    [
        "ARUNA TRADERS 12345",  # five digits: too short
        "ARUNA123456",  # stuck to the name
        "ARUNA 123456 TRADERS",  # in the middle
        "ARUNA TRADERS 123456 PVT",  # not at the end
        "ARUNA TRADERS 12A456",
    ],
)
def test_other_numbers_stay(text: str) -> None:  # T-PKY-08
    assert party_key_v1(text) == text.upper()


def test_digits_of_other_scripts_are_not_reference_numbers() -> None:  # T-PKY-09
    bengali = "\u09e7\u09e8\u09e9\u09ea\u09eb\u09ec"  # six Bengali digits, which a digit shorthand matches
    arabic_indic = "\u0661\u0662\u0663\u0664\u0665\u0666"
    assert party_key_v1(f"ARUNA {bengali}") == f"ARUNA {bengali}"
    assert party_key_v1(f"ARUNA {arabic_indic}") == f"ARUNA {arabic_indic}"


@pytest.mark.parametrize(
    "text", ["", " ", "\t\n", "\u200b", "UPI/", "123456", "UPI/123456", "-123456"]
)
def test_nothing_left_gives_an_empty_key(text: str) -> None:  # T-PKY-10
    assert party_key_v1(text) == ""


def test_very_long_input_is_cut_and_fast() -> None:  # T-PKY-11
    started = time.perf_counter()
    assert party_key_v1("A" * 1_000_000) == "A" * MAX_INPUT_CHARS
    assert len(party_key_v1(" /" * 500_000)) <= MAX_INPUT_CHARS
    assert party_key_v1("1 " * 500_000).count("1") <= MAX_INPUT_CHARS
    assert time.perf_counter() - started < 5.0


def test_input_is_cut_before_anything_else() -> None:  # T-PKY-12
    text = "A" * (MAX_INPUT_CHARS - 3) + " 123456"  # cut after "12": five digits or fewer stay
    assert party_key_v1(text) == "A" * (MAX_INPUT_CHARS - 3) + " 12"


@given(st.text())
def test_never_raises_and_returns_text(text: str) -> None:  # T-PKY-13
    assert isinstance(party_key_v1(text), str)


@given(st.text())
def test_idempotent(text: str) -> None:  # T-PKY-14
    once = party_key_v1(text)
    assert party_key_v1(once) == once


@given(st.text())
def test_deterministic(text: str) -> None:  # T-PKY-15
    assert party_key_v1(text) == party_key_v1(text)


@given(st.text())
def test_result_has_no_control_or_double_space(text: str) -> None:  # T-PKY-16
    key = party_key_v1(text)
    assert key == key.strip()
    assert "  " not in key
    assert all(ch == " " or not ch.isspace() for ch in key)


def test_source_uses_no_digit_shorthand_and_no_logging() -> None:  # T-PKY-17
    source = inspect.getsource(party_key)
    code = "\n".join(line for line in source.splitlines() if "re.compile" in line)
    assert "\\d" not in code
    assert "[0-9]{6,}" in code
    assert "import logging" not in source
