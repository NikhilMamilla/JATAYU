"""Counterparty matching v2 (recon_design.md 8.5, spike F3): T-PTY-01..07, P-PTY-01.

The F3 corpus (`party_pairs.py`) is synthetic and same-author, so its numbers are optimistic.
"""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.recon.party_pairs import DIFFERENT, SAME

from saakshya.contracts.transactions import Transaction
from saakshya.kernel.finance.numeric import FinanceInputError
from saakshya.kernel.recon.parties import (
    MatchLevel,
    canonical_party_name,
    match_level,
    resolve_parties,
    score_bp,
)

pytestmark = pytest.mark.unit
ACCT = "a" * 64


def _full_width(text: str) -> str:
    """Full-width forms of ASCII letters (U+FF21..), built at run time (ruff RUF001)."""
    return "".join(chr(ord(c) + 0xFEE0) if c.isalpha() else c for c in text)


def row(k: int, name: str | None, party_key: str | None = None, **extra: Any) -> Transaction:
    fields: dict[str, Any] = {
        "ev_id": f"ev:AAAAAA:T:p001:r{k:03d}",
        "statement_id": "STMT-AAAAAA-01",
        "account_holder_key": "HOLDER-1",
        "account_no_hash": ACCT,
        "seq": k,
        "txn_date": date(2025, 4, 1 + k % 28),
        "direction": "DR",
        "amount_paise": 100_000,
        "narration": "NEFT",
        "counterparty_raw": name,
        "party_key": party_key,
    }
    return Transaction.model_validate(fields | extra)


def test_t_pty_01_variants_of_one_name_are_exact() -> None:
    for left, right in [
        ("SHAKTI TEXTILES PVT LTD", "Shakti Textiles Private Limited"),
        ("M/S SHAKTI TEXTILES", "SHAKTI TEXTILES PVT. LTD."),
        ("UPI/9876543210/SHAKTI TEXTILES", "SHAKTI TEXTILES"),
        ("NEFT-UTIB0001234-SHAKTI TEXTILES", "SHAKTI TEXTILES LTD"),
        ("MR RAVI KUMAR", "RAVI KUMAR"),
        ("RAVI KUMAR", "KUMAR RAVI"),
        ("SRI LAKSHMI ENTERPRISES", "SHRI LAKSHMI ENTERPRISES"),
        ("GANESH STEEL INDS", "GANESH STEEL INDUSTRIES"),
        (_full_width("SHAKTI TEXTILES"), "SHAKTI TEXTILES"),  # full-width letters (NFKC)
    ]:
        assert match_level(left, right) is MatchLevel.EXACT, (left, right)
    assert canonical_party_name("M/S Shakti Textiles Pvt. Ltd.") == "SHAKTI TEXTILE"
    assert score_bp("SHAKTI TEXTILES PVT LTD", "m/s shakti textiles") == 10_000


def test_t_pty_02_typos_and_joined_names_are_possible_never_exact() -> None:
    for left, right in [
        ("SHAKTI TEXTILES", "SHAKTHI TEXTILES"),
        ("RAVI KUMAR", "RAVI KUMAAR"),
        ("ravikumar@okhdfcbank", "RAVI KUMAR"),  # F3 verdict item 5: de-spaced comparison
        ("LAKSHMI NARAYANA TRADERS", "LAKSHMINARAYANA TRADERS"),
    ]:
        assert match_level(left, right) is MatchLevel.POSSIBLE, (left, right)


def test_t_pty_03_different_firms_are_never_exact() -> None:
    # F3: dropping firm-type words merged these three pairs; v2 keeps the words
    for left, right in [
        ("SRI LAKSHMI ENTERPRISES", "SRI LAKSHMI TRADERS"),
        ("SHREE GANESH TRADERS", "SHREE GANESH ENTERPRISES"),
        ("GUPTA TRADERS", "GUPTA TRADING CO"),
        ("ARUNA TEXTILES", "KARUNA TEXTILES"),  # a high score alone never merges
    ]:
        assert match_level(left, right) is not MatchLevel.EXACT, (left, right)
    assert match_level("HDFC BANK", "ICICI BANK") is MatchLevel.DIFFERENT


def test_t_pty_04_f3_corpus_measured() -> None:
    same = [match_level(a, b) for a, b in SAME]
    different = [match_level(a, b) for a, b in DIFFERENT]
    assert (len(SAME), len(DIFFERENT)) == (56, 53)
    assert same.count(MatchLevel.EXACT) == 31
    assert same.count(MatchLevel.DIFFERENT) == 4  # recall at POSSIBLE or better: 52 / 56
    assert different.count(MatchLevel.EXACT) == 0  # no wrong merge
    assert different.count(MatchLevel.POSSIBLE) == 17  # report-only, LOW


def test_t_pty_05_untrusted_text_never_merges_by_accident() -> None:
    cyrillic_a = chr(0x0410)
    assert match_level(f"SH{cyrillic_a}KTI TEXTILES", "SHAKTI TEXTILES") is not MatchLevel.EXACT
    assert match_level("", "") is MatchLevel.DIFFERENT
    assert match_level("PVT LTD", "LIMITED") is MatchLevel.DIFFERENT  # no matching token left
    assert score_bp("UPI 12345678", "NEFT") == 0
    with pytest.raises(FinanceInputError):
        match_level("A", "B", possible_score_bp=0)
    with pytest.raises(FinanceInputError):
        resolve_parties([], possible_score_bp=True)


def test_t_pty_06_nodes_merge_exact_only_and_list_possible_links() -> None:
    rows = [
        row(1, "SHAKTI TEXTILES PVT LTD"),
        row(2, "M/S Shakti Textiles"),
        row(3, "SHAKTHI TEXTILES"),
        row(4, None, party_key="SYN-PARTY-X"),
        row(5, "X TRADING HOUSE", party_key="SYN-PARTY-X"),
        row(6, None),  # names no counterparty: belongs to no node
    ]
    index = resolve_parties(rows)
    keys = {n.key: n for n in index.nodes}
    assert sorted(keys) == ["NAME:SHAKTHI TEXTILE", "NAME:SHAKTI TEXTILE", "SYN-PARTY-X"]
    assert keys["NAME:SHAKTI TEXTILE"].ev_ids == (rows[0].ev_id, rows[1].ev_id)
    assert keys["SYN-PARTY-X"].canonical_names == ("HOUSE TRADING X",)
    assert keys["SYN-PARTY-X"].ev_ids == (rows[3].ev_id, rows[4].ev_id)
    assert rows[5].ev_id not in index.node_of
    (link,) = index.possible
    assert (link.left, link.right, link.method) == (
        "NAME:SHAKTHI TEXTILE",
        "NAME:SHAKTI TEXTILE",
        "names_v2",
    )
    assert link.score_bp >= 8500 and {link.left_ev_id, link.right_ev_id} <= {r.ev_id for r in rows}
    assert index.possible_searched


def test_t_pty_07_possible_search_is_bounded_and_says_so() -> None:
    rows = [row(1, "SHAKTI TEXTILES"), row(2, "SHAKTHI TEXTILES")]
    capped = resolve_parties(rows, max_nodes_for_possible=1)
    assert (capped.possible, capped.possible_searched) == ((), False)
    assert len(capped.nodes) == 2


def test_t_pty_08_a_party_with_two_names_links_by_its_best_name() -> None:
    rows = [
        row(1, "ZOYA ZUBAIR", party_key="SYN-PARTY-Y"),
        row(2, "SHAKTI TEXTILES", party_key="SYN-PARTY-Y"),  # Intake says: the same party
        row(3, "SHAKTHI TEXTILES"),
    ]
    (link,) = resolve_parties(rows).possible
    assert (link.left, link.right) == ("NAME:SHAKTHI TEXTILE", "SYN-PARTY-Y")
    assert link.right_ev_id == rows[1].ev_id  # the name that matched, not a later weaker one


def test_t_pty_09_two_known_account_holders_are_never_a_possible_link() -> None:
    # W2-SW-07: scenario B's related entities B and C each have their own statement, so they are
    # different parties however alike their names; a holder and an unknown name can still link.
    rows = [
        row(1, "SYN-PARTY-B_circular-B", party_key="SYN-PARTY-B_circular-B"),
        row(2, "SYN-PARTY-B_circular-C", party_key="SYN-PARTY-B_circular-C"),
        row(3, "SYN PARTY B CIRCULAR D"),
    ]
    assert len(resolve_parties(rows).possible) == 3  # names alone: all alike
    known = frozenset({"SYN-PARTY-B_circular-B", "SYN-PARTY-B_circular-C"})
    links = resolve_parties(rows, known_distinct=known).possible
    assert {(link.left, link.right) for link in links} == {
        ("NAME:B CIRCULAR D PARTY SYN", "SYN-PARTY-B_circular-B"),
        ("NAME:B CIRCULAR D PARTY SYN", "SYN-PARTY-B_circular-C"),
    }


@settings(max_examples=40, deadline=None)
@given(st.permutations(list(range(6))))
def test_p_pty_01_input_order_never_changes_the_index(order: list[int]) -> None:
    names = ["SHAKTI TEXTILES", "SHAKTHI TEXTILES", "M/S SHAKTI TEXTILES", None, "RAVI", "RAVI K"]
    rows = [row(k + 1, names[k]) for k in range(6)]
    assert resolve_parties([rows[i] for i in order]) == resolve_parties(rows)
