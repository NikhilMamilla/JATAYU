"""T-SCR-10..35: loading, validation rules and hash stability of the scorecard."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest
from tests.scoring.helpers import dump, real, real_data, real_text

from saakshya.kernel.scoring import (
    ScorecardInvalid,
    load_scorecard_from_bytes,
    load_scorecard_from_text,
)
from saakshya.kernel.scoring.loader import MAX_SCORECARD_BYTES


def _invalid(data: dict[str, Any]) -> str:
    with pytest.raises(ScorecardInvalid) as info:
        load_scorecard_from_text(dump(data))
    return str(info.value)


def _factor(data: dict[str, Any], card: str, index: int) -> dict[str, Any]:
    factor: dict[str, Any] = data[card]["factors"][index]
    return factor


def _move_edge(data: dict[str, Any], card: str, factor: int, band: int, edge: object) -> None:
    """Move the edge between band `band` and `band + 1`, keeping the bands contiguous."""
    bands = _factor(data, card, factor)["bands"]
    bands[band]["to"] = edge
    bands[band + 1]["from"] = edge


# ---------------------------------------------------------------- the real file
def test_t_scr_10_real_scorecard_is_valid_synthetic_and_totals_100() -> None:
    loaded = real()
    card = loaded.scorecard
    assert card.synthetic is True
    assert sum(f.max_points for f in card.standard.factors) == 100
    assert sum(f.max_points for f in card.thin_file.factors) == 100
    assert card.thin_file.best_grade == "B"
    assert len(loaded.hash) == 64
    assert "Not a real institution's model" in real_text()


def test_t_scr_11_hash_ignores_comments_whitespace_and_key_order() -> None:
    original = real().hash
    noisy = "# extra comment\n\n" + real_text().replace("version:", "#\nversion:") + "\n# end\n"
    assert load_scorecard_from_text(noisy).hash == original
    reordered = real_data()
    reordered = {k: reordered[k] for k in reversed(list(reordered))}
    assert load_scorecard_from_text(dump(reordered)).hash == original


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["grades"][1].update(min_points=66),
        lambda d: d.update(min_scored_weight_pct=71),
        lambda d: _factor(d, "standard", 0)["bands"][1].update(points=6),
        lambda d: _move_edge(d, "standard", 9, 1, "1.26"),  # DSCR 1.25 edge -> 1.26 (both sides)
        lambda d: _move_edge(d, "thin_file", 0, 0, 13),  # thin-file vintage 12 -> 13 months
        lambda d: d["knockouts"][2].update(cap="E"),
    ],
)
def test_t_scr_12_any_threshold_change_changes_the_hash(
    change: Callable[[dict[str, Any]], None],
) -> None:
    data = real_data()
    change(data)
    assert load_scorecard_from_text(dump(data)).hash != real().hash


def test_t_scr_13_equal_decimals_written_differently_hash_differently_on_purpose() -> None:
    # "1.25" vs "1.250" are equal numbers but different text: the canonical form keeps what was written, so a
    # cosmetic edit is visible as a new version rather than silently "the same" scorecard.
    data = real_data()
    _factor(data, "standard", 9)["bands"][1]["to"] = "1.250"
    _factor(data, "standard", 9)["bands"][2]["from"] = "1.250"
    assert load_scorecard_from_text(dump(data)).hash != real().hash


# ---------------------------------------------------------------- text-level refusals
def test_t_scr_14_empty_and_oversized_text() -> None:
    for text in ("", "   \n# only a comment\n"):
        with pytest.raises(ScorecardInvalid):
            load_scorecard_from_text(text)
    with pytest.raises(ScorecardInvalid, match="larger than"):
        load_scorecard_from_text("#" * (MAX_SCORECARD_BYTES + 1))


def test_t_scr_15_non_utf8_bytes() -> None:
    with pytest.raises(ScorecardInvalid, match="UTF-8"):
        load_scorecard_from_bytes(b"scorecard_id: \xff\xfe\n")
    assert load_scorecard_from_bytes(real_text().encode()).hash == real().hash


@pytest.mark.parametrize("text", ["- a\n- b\n", "just a string\n", "42\n"])
def test_t_scr_16_top_level_must_be_a_mapping(text: str) -> None:
    with pytest.raises(ScorecardInvalid, match="mapping"):
        load_scorecard_from_text(text)


def test_t_scr_17_yaml_float_and_duplicate_key_in_real_shape() -> None:
    with pytest.raises(ScorecardInvalid, match="floating-point"):
        load_scorecard_from_text(real_text().replace('to: "1.25"', "to: 1.25", 1))
    with pytest.raises(ScorecardInvalid, match="duplicate key"):
        load_scorecard_from_text(
            real_text().replace("synthetic: true", "synthetic: true\nsynthetic: true")
        )


# ---------------------------------------------------------------- data-level refusals
REJECTIONS: list[tuple[str, Callable[[dict[str, Any]], None], str]] = [
    ("unknown top-level key", lambda d: d.update(bonus=1), "Extra inputs"),
    ("unknown factor key", lambda d: _factor(d, "standard", 0).update(weight=3), "Extra inputs"),
    ("not synthetic", lambda d: d.update(synthetic=False), "synthetic"),
    ("unknown fact", lambda d: _factor(d, "standard", 0).update(fact="SHOE_SIZE"), "unknown fact"),
    (
        "gap between bands",
        lambda d: _factor(d, "standard", 0)["bands"][1].update({"from": 601}),
        "contiguous",
    ),
    (
        "overlap between bands",
        lambda d: _factor(d, "standard", 0)["bands"][1].update({"from": 590}),
        "contiguous",
    ),
    (
        "first band closed",
        lambda d: _factor(d, "standard", 0)["bands"][0].update({"from": 300}),
        "start open",
    ),
    (
        "last band closed",
        lambda d: _factor(d, "standard", 0)["bands"][-1].update(to=900),
        "end open",
    ),
    (
        "band with from >= to",
        lambda d: (
            _factor(d, "standard", 0)["bands"][1].update(to=600)
            or _factor(d, "standard", 0)["bands"][2].update({"from": 600})
        ),
        "from < to",
    ),
    (
        "points above max",
        lambda d: _factor(d, "standard", 0)["bands"][-1].update(points=25),
        "exceeds max_points",
    ),
    (
        "max never reached",
        lambda d: _factor(d, "standard", 0)["bands"][-1].update(points=15),
        "reaches max_points",
    ),
    (
        "not monotonic",
        lambda d: _factor(d, "standard", 1)["bands"][2].update(points=12),
        "non-increasing",
    ),
    (
        "card total not 100",
        lambda d: (
            _factor(d, "standard", 0).update(max_points=21)
            or _factor(d, "standard", 0)["bands"][-1].update(points=21)
        ),
        "total 100",
    ),
    (
        "exponent in a decimal string",
        lambda d: _move_edge(d, "standard", 9, 1, "1.25e0"),
        "plain digits only",
    ),
    (
        "duplicate factor id",
        lambda d: _factor(d, "standard", 1).update(id="BUREAU_SCORE_F"),
        "ids must be unique",
    ),
    (
        "same fact twice",
        lambda d: d["standard"]["factors"].append(
            dict(_factor(d, "standard", 0), id="BUREAU_SCORE_2")
        ),
        "only one factor",
    ),
    ("grades unordered", lambda d: d["grades"].reverse(), "exactly once"),
    (
        "grades not descending",
        lambda d: d["grades"][2].update(min_points=65),
        "strictly descending",
    ),
    ("grades not ending at 0", lambda d: d["grades"][4].update(min_points=10), "start at 0"),
    ("grade missing", lambda d: d["grades"].pop(), "at least 5"),
    (
        "too many decimals",
        lambda d: _factor(d, "standard", 9)["bands"][1].update(to="1.25001"),
        "decimal places",
    ),
    (
        "not a number",
        lambda d: _factor(d, "standard", 9)["bands"][1].update(to="one"),
        "not a decimal",
    ),
    (
        "boolean as number",
        lambda d: _factor(d, "standard", 0)["bands"][1].update(to=True),
        "booleans",
    ),
    ("bad version", lambda d: d.update(version="v1"), "pattern"),
    (
        "thin card can reach A? standard cannot",
        lambda d: d["standard"].update(best_grade="B"),
        "reach grade A",
    ),
    (
        "duplicate knockout code",
        lambda d: d["knockouts"].append(dict(d["knockouts"][0])),
        "knockout codes",
    ),
    (
        "knockout on unknown fact",
        lambda d: d["knockouts"][0].update(fact="MOON_PHASE"),
        "unknown fact",
    ),
    (
        "too many bands",
        lambda d: _factor(d, "standard", 0).update(
            bands=[
                {
                    "label": f"B{i}",
                    "from": None if i == 0 else i,
                    "to": None if i == 12 else i + 1,
                    "points": 20,
                }
                for i in range(13)
            ],
            direction="banded",
        ),
        "at most 12",
    ),
]


@pytest.mark.parametrize(("name", "change", "expected"), REJECTIONS, ids=[r[0] for r in REJECTIONS])
def test_t_scr_18_validation_rejections(
    name: str, change: Callable[[dict[str, Any]], None], expected: str
) -> None:
    data = real_data()
    change(data)
    assert expected in _invalid(data)


def test_t_scr_19_errors_name_the_location() -> None:
    data = real_data()
    _factor(data, "standard", 0)["bands"][1]["points"] = "five"
    message = _invalid(data)
    assert "standard.factors.0.bands.1.points" in message
