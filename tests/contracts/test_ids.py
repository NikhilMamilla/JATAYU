"""ID tests: entity-id pattern, make_ev_id determinism, parse/make inverse, and rejection of
invalid EvidenceIds."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import TypeAdapter

from saakshya.contracts.ids import CaseId, ParsedEvId, make_claim_id, make_ev_id, parse_ev_id

pytestmark = pytest.mark.unit

_SHA = "a" * 64

_case_id_adapter: TypeAdapter[str] = TypeAdapter(CaseId)


@pytest.mark.parametrize(
    "value",
    [
        "CASE-A001",
        "f47ac10b-58cc-4372-a567-0e02b2c3d479",  # UUID still matches
        "run_2026.01-x",
    ],
)
def test_entity_id_accepts_readable_and_uuid_forms(value: str) -> None:
    assert _case_id_adapter.validate_python(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "ab",
        " x1",
        "x y",
        "../etc",
        "a/b",
        "-abc",
        "x" * 65,
        "café-1",  # non-ASCII
    ],
)
def test_entity_id_rejects_invalid_forms(value: str) -> None:
    with pytest.raises(ValueError):
        _case_id_adapter.validate_python(value)


def test_make_ev_id_is_deterministic() -> None:
    first = make_ev_id(_SHA, "T", 4, 17)
    second = make_ev_id(_SHA, "T", 4, 17)
    assert first == second == "ev:AAAAAA:T:p004:r017"


def test_parse_make_round_trip() -> None:
    ev_id = make_ev_id(_SHA, "R", 12, 345)
    parsed = parse_ev_id(ev_id)
    assert parsed == ParsedEvId(doc_short="AAAAAA", kind="R", page=12, row=345)
    assert make_ev_id(_SHA, parsed.kind, parsed.page, parsed.row) == ev_id


@pytest.mark.parametrize(
    ("doc_sha256", "kind", "page", "row"),
    [
        ("a" * 63, "T", 0, 0),  # too short
        ("g" * 64, "T", 0, 0),  # non-hex
        (_SHA, "X", 0, 0),  # unknown kind
        (_SHA, "T", 1000, 0),  # page out of range
        (_SHA, "T", 0, 1000),  # row out of range
    ],
)
def test_make_ev_id_rejects_invalid_input(doc_sha256: str, kind: str, page: int, row: int) -> None:
    with pytest.raises(ValueError):
        make_ev_id(doc_sha256, kind, page, row)


@pytest.mark.parametrize(
    "bad",
    [
        "ev:aaaaaa:T:p004:r017",  # lowercase doc_short
        "ev:AAAAAA:X:p004:r017",  # unknown kind
        "ev:AAAAAA:T:p1000:r017",  # page too wide
        "ev:AAAAAA:T:p004:r1000",  # row too wide
        "not-an-ev-id",
    ],
)
def test_parse_ev_id_rejects_invalid_strings(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_ev_id(bad)


@given(
    doc_hash=st.text(alphabet="0123456789abcdef", min_size=64, max_size=64),
    kind=st.sampled_from("TRFPS"),
    page=st.integers(min_value=0, max_value=999),
    row=st.integers(min_value=0, max_value=999),
)
def test_make_parse_inverse_property(doc_hash: str, kind: str, page: int, row: int) -> None:
    ev_id = make_ev_id(doc_hash, kind, page, row)
    parsed = parse_ev_id(ev_id)
    assert parsed.doc_short == doc_hash[:6].upper()
    assert parsed.kind == kind
    assert parsed.page == page
    assert parsed.row == row


def test_make_claim_id_same_inputs_give_same_id() -> None:
    a = make_claim_id("CASE-A001", 1, "CLAIM_DSCR", {"x": 1}, ("ev:AAAAAA:T:p001:r001",))
    b = make_claim_id("CASE-A001", 1, "CLAIM_DSCR", {"x": 1}, ("ev:AAAAAA:T:p001:r001",))
    assert a == b


def test_make_claim_id_ignores_params_and_ev_ids_order() -> None:
    a = make_claim_id(
        "CASE-A001",
        1,
        "CLAIM_DSCR",
        {"x": 1, "y": 2},
        ("ev:AAAAAA:T:p001:r001", "ev:BBBBBB:T:p001:r001"),
    )
    b = make_claim_id(
        "CASE-A001",
        1,
        "CLAIM_DSCR",
        {"y": 2, "x": 1},
        ("ev:BBBBBB:T:p001:r001", "ev:AAAAAA:T:p001:r001"),
    )
    assert a == b


def test_make_claim_id_changes_when_any_input_changes() -> None:
    base = make_claim_id("CASE-A001", 1, "CLAIM_DSCR", {"x": 1}, ())
    assert base != make_claim_id("CASE-A002", 1, "CLAIM_DSCR", {"x": 1}, ())
    assert base != make_claim_id("CASE-A001", 2, "CLAIM_DSCR", {"x": 1}, ())
    assert base != make_claim_id("CASE-A001", 1, "CLAIM_ABB", {"x": 1}, ())
    assert base != make_claim_id("CASE-A001", 1, "CLAIM_DSCR", {"x": 2}, ())


def test_make_claim_id_matches_id_pattern() -> None:
    claim_id = make_claim_id("CASE-A001", 1, "CLAIM_DSCR", {}, ())
    TypeAdapter(CaseId).validate_python(claim_id)
