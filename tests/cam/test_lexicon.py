"""T-CAM-50..: the word lists themselves."""

from __future__ import annotations

import pytest

from saakshya.agents.cam_writer import lexicon

pytestmark = pytest.mark.unit


def test_t_cam_50_number_words_cover_the_documented_range() -> None:
    required = [
        "one",
        "two",
        "three",
        "ten",
        "eleven",
        "nineteen",
        "twenty",
        "thirty",
        "ninety",
        "hundred",
        "thousand",
        "lakh",
        "crore",
        "million",
        "billion",
        "first",
        "second",
        "third",
        "twentieth",
        "hundredth",
    ]
    for word in required:
        assert word in lexicon.NUMBER_WORDS, word


def test_t_cam_51_all_lists_are_lowercase_ascii_words() -> None:
    for words in (
        lexicon.NUMBER_WORDS,
        lexicon.CURRENCY_WORDS,
        lexicon.PERCENT_WORDS,
        lexicon.MONTH_NAMES,
        lexicon.WEEKDAY_NAMES,
        lexicon.DATE_WORDS,
    ):
        for word in words:
            assert word == word.lower()
            assert word.isascii()
            assert " " not in word


def test_t_cam_52_may_is_not_a_banned_month() -> None:
    assert "may" not in lexicon.MONTH_NAMES
    assert "march" in lexicon.MONTH_NAMES


def test_t_cam_53_currency_and_percent_symbols_present() -> None:
    assert "₹" in lexicon.CURRENCY_SYMBOLS
    assert "$" in lexicon.CURRENCY_SYMBOLS
    assert "%" in lexicon.PERCENT_SYMBOLS
    assert "rs" in lexicon.CURRENCY_WORDS
    assert "inr" in lexicon.CURRENCY_WORDS


def test_t_cam_54_decision_stems_and_allow_list() -> None:
    assert lexicon.DECISION_STEMS == ("approv", "sanction", "disburs")
    assert frozenset({"CLAIM_PROPOSAL"}) == lexicon.DECISION_ALLOWED_CLAIM_CODES
    assert lexicon.RECOMMEND_STEM == "recommend"


def test_t_cam_55_allowed_punctuation_is_plain_ascii() -> None:
    assert all(ch.isascii() for ch in lexicon.ALLOWED_PUNCTUATION)
    assert "{" not in lexicon.ALLOWED_PUNCTUATION
    assert "<" not in lexicon.ALLOWED_PUNCTUATION
    assert lexicon.MAX_SENTENCE_CHARS == 600
