"""T-EVB-01..: deterministic evidence ids (W2-HK-06 part 1). The expected strings are written out by
hand, so a builder that formats the wrong kind, page or row fails the test."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from saakshya.contracts.ids import parse_ev_id
from saakshya.ingestion import evidence_builder as eb

pytestmark = pytest.mark.unit

SHA = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # SHA-256 of b"abc"
SHORT = "BA7816"


def test_evb_01_the_ids_are_the_documented_strings() -> None:
    assert eb.page_ev_id(SHA, 1) == f"ev:{SHORT}:P:p001:r000"
    assert eb.page_ev_id(SHA, 12) == f"ev:{SHORT}:P:p012:r000"
    assert eb.transaction_ev_id(SHA, 1, 1) == f"ev:{SHORT}:T:p001:r001"  # the first row is 1, not 0
    assert eb.transaction_ev_id(SHA, 3, 27) == f"ev:{SHORT}:T:p003:r027"
    assert eb.table_row_ev_id(SHA, 2, 1) == f"ev:{SHORT}:R:p002:r001"
    assert eb.field_ev_id(SHA, 1, 4) == f"ev:{SHORT}:F:p001:r004"
    assert eb.field_ev_id(SHA, 0, 1) == f"ev:{SHORT}:F:p000:r001"  # a whole-document field
    assert eb.scan_signal_ev_id(SHA, 0, 2) == f"ev:{SHORT}:S:p000:r002"  # a whole-document signal
    assert eb.scan_signal_ev_id(SHA, 5, 1) == f"ev:{SHORT}:S:p005:r001"


def test_evb_02_the_document_short_is_uppercase_whatever_the_input_case() -> None:
    assert eb.page_ev_id(SHA.upper(), 1) == eb.page_ev_id(SHA, 1)


@pytest.mark.parametrize(
    "call",
    [
        lambda: eb.page_ev_id(SHA, 0),  # a page id is for a real page
        lambda: eb.transaction_ev_id(SHA, 0, 1),  # no transaction on page 0
        lambda: eb.transaction_ev_id(SHA, 1, 0),  # ordinals are 1-based
        lambda: eb.table_row_ev_id(SHA, 0, 1),
        lambda: eb.table_row_ev_id(SHA, 1, 0),
        lambda: eb.field_ev_id(SHA, -1, 1),
        lambda: eb.field_ev_id(SHA, 1, 0),
        lambda: eb.scan_signal_ev_id(SHA, 1, 0),
        lambda: eb.transaction_ev_id(SHA, 1, 1000),  # out of the contract's 0..999 range
        lambda: eb.page_ev_id(SHA, 1000),
        lambda: eb.transaction_ev_id(SHA, True, 1),  # bool is not a page number
        lambda: eb.transaction_ev_id(SHA, 1, True),
        lambda: eb.page_ev_id("not a hash", 1),
        lambda: eb.page_ev_id(SHA[:63], 1),
    ],
)
def test_evb_03_ids_the_rules_forbid_are_refused_never_made_up(call: object) -> None:
    with pytest.raises(ValueError):
        call()  # type: ignore[operator]


@given(
    st.text(alphabet="0123456789abcdef", min_size=64, max_size=64),
    st.integers(min_value=1, max_value=999),
    st.integers(min_value=1, max_value=999),
)
def test_evb_04_every_id_parses_back_to_what_was_asked_and_is_deterministic(
    sha: str, page: int, ordinal: int
) -> None:
    cases = [
        (eb.transaction_ev_id, "T", ordinal),
        (eb.table_row_ev_id, "R", ordinal),
        (eb.field_ev_id, "F", ordinal),
        (eb.scan_signal_ev_id, "S", ordinal),
    ]
    for build, kind, row in cases:
        ev_id = build(sha, page, ordinal)
        assert ev_id == build(sha, page, ordinal)
        assert tuple(parse_ev_id(ev_id)) == (sha[:6].upper(), kind, page, row)
    assert tuple(parse_ev_id(eb.page_ev_id(sha, page))) == (sha[:6].upper(), "P", page, 0)


def test_evb_05_different_inputs_give_different_ids() -> None:
    ids = {eb.transaction_ev_id(SHA, p, o) for p in range(1, 6) for o in range(1, 6)} | {
        eb.table_row_ev_id(SHA, p, o) for p in range(1, 6) for o in range(1, 6)
    }
    assert len(ids) == 50  # kind, page and ordinal each matter
