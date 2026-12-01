"""Tests for kernel.finance.narration rules v1 (T-NAR-xx), including false-friend traps.

Strings are written independently of any generator vocabulary, in common Indian bank styles.
"""

from __future__ import annotations

import re

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from saakshya.kernel.finance import narration as n

pytestmark = pytest.mark.unit

CASES: list[tuple[re.Pattern[str], str, bool]] = [
    # ---- cash deposit: positives
    (n.CASH_DEPOSIT, "CASH DEP BRANCH 0042", True),
    (n.CASH_DEPOSIT, "cash deposit self", True),  # lower case is normalised
    (n.CASH_DEPOSIT, "CASHDEP/HYD/0012", True),
    (n.CASH_DEPOSIT, "BY CASH", True),
    (n.CASH_DEPOSIT, "CDM DEPOSIT 778812", True),
    (n.CASH_DEPOSIT, "CSH DEP KPHB", True),
    (n.CASH_DEPOSIT, "CASH CR 4521", True),
    (n.CASH_DEPOSIT, "BY\nCASH", True),  # newline trick still matches
    (n.CASH_DEPOSIT, "CA\u200bSH DEP", True),  # zero-width space inside the word is removed
    # ---- cash deposit: negatives and false friends
    (n.CASH_DEPOSIT, "NEFT CASHEW TRADERS", False),
    (n.CASH_DEPOSIT, "UPI/PAY BY CASHFREE", False),
    (n.CASH_DEPOSIT, "CASHBACK PROMO CREDIT", False),
    (n.CASH_DEPOSIT, "CDMA TELECOM SERVICES", False),
    (n.CASH_DEPOSIT, "\u0421ASH DEP", False),  # Cyrillic capital ES look-alike is not C
    (n.CASH_DEPOSIT, "\uff23\uff21\uff33\uff28 \uff24\uff25\uff30", False),  # full-width letters
    (n.CASH_DEPOSIT, "", False),
    # ---- reversal / refund
    (n.REVERSAL, "REV NEFT 991827", True),
    (n.REVERSAL, "REVERSAL OF CHGS", True),
    (n.REVERSAL, "REFUND FROM MERCHANT", True),
    (n.REVERSAL, "UPI TXN REVERSED", True),
    (n.REVERSAL, "REVENUE COLLECTION A/C", False),
    (n.REVERSAL, "REVATHI STORES", False),
    (n.REVERSAL, "PREVIOUS BALANCE ADJ", False),
    # ---- loan disbursal
    (n.LOAN_DISBURSAL, "LOAN DISB TL 778812", True),
    (n.LOAN_DISBURSAL, "LOAN DISBURSEMENT CR", True),
    (n.LOAN_DISBURSAL, "DISBURSAL OD LIMIT", True),
    (n.LOAN_DISBURSAL, "LOAN EMI 5 OF 36", False),
    (n.LOAN_DISBURSAL, "DISBURSING AGENT FEES", False),
    # ---- interest credit
    (n.INTEREST_CREDIT, "INT.PD 31-03-2026", True),
    (n.INTEREST_CREDIT, "INT PD", True),
    (n.INTEREST_CREDIT, "SB INT CREDITED", True),
    (n.INTEREST_CREDIT, "INTEREST CREDIT Q4", True),
    (n.INTEREST_CREDIT, "CR INT", True),
    (n.INTEREST_CREDIT, "INTL TRANSFER RECEIVED", False),
    (n.INTEREST_CREDIT, "INTERESTING TRADERS", False),
    (n.INTEREST_CREDIT, "PRINT PD SERVICES", False),
]


@pytest.mark.parametrize(("rule", "text", "expected"), CASES)
def test_t_nar_01_rules_positive_negative_and_false_friends(
    rule: re.Pattern[str], text: str, expected: bool
) -> None:
    assert n.matches(rule, text) is expected


def test_t_nar_02_normalise() -> None:
    assert n.normalise_narration("  neft\t\tto  x\x00y ") == "NEFT TO X Y"
    assert n.normalise_narration("a\u200bb") == "AB"  # format character deleted
    assert len(n.normalise_narration("A" * 100_000)) == n.MAX_NARRATION_CHARS


def test_t_nar_03_hostile_inputs_never_crash() -> None:
    hostile = ["\x00" * 5000, "\ud800", "CASH" * 10_000, "\u202eTISOPED HSAC", "\n" * 1000]
    for text in hostile:
        for rule in (n.CASH_DEPOSIT, n.REVERSAL, n.LOAN_DISBURSAL, n.INTEREST_CREDIT):
            assert isinstance(n.matches(rule, text), bool)


@settings(max_examples=300, deadline=None, database=None)
@given(st.text(max_size=700))
def test_p_nar_01_normalise_is_idempotent_and_bounded(text: str) -> None:
    once = n.normalise_narration(text)
    assert n.normalise_narration(once) == once
    assert len(once) <= n.MAX_NARRATION_CHARS
