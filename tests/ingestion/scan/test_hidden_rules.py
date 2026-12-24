"""T-SCN-10..: each hidden-text rule fires exactly at its threshold and never one step below it."""

from __future__ import annotations

import pytest

from saakshya.contracts.enums import Severity
from saakshya.contracts.ports import ScanSignalKind
from saakshya.ingestion.scan.config import ScanConfig
from saakshya.ingestion.scan.hidden import (
    Box,
    ShapeObj,
    TextObj,
    background,
    covered_pct,
    hidden_hits,
)

pytestmark = pytest.mark.unit

CFG = ScanConfig()
PAGE: Box = (0, 0, 59_500, 84_200)  # an A4 CropBox in centipoints
BLACK = (0, 0, 0, 255)
WHITE = (255, 255, 255, 255)
BODY: Box = (10_000, 50_000, 30_000, 51_200)  # a 200 pt by 12 pt line, well inside the page


def text(
    *,
    z: int = 10,
    body: str = "SYNTHETIC ROW 1,000.00",
    bbox: Box = BODY,
    mode: int = 0,
    fill: tuple[int, int, int, int] = BLACK,
    stroke: tuple[int, int, int, int] = BLACK,
    height: int = 800,
    clip: Box | None = None,
) -> TextObj:
    return TextObj(z, body, bbox, mode, fill, stroke, height, clip)


def rules(
    t: TextObj, shapes: list[ShapeObj] | None = None, crop: Box = PAGE, cfg: ScanConfig = CFG
) -> set[str]:
    return {h.rule for h in hidden_hits(t, shapes or [], crop, cfg)}


def box_shape(
    bbox: Box,
    *,
    z: int,
    fill: tuple[int, int, int, int] | None = WHITE,
    transparent: bool = False,
    kind: str = "path",
) -> ShapeObj:
    return ShapeObj(z, kind, bbox, fill, transparent)  # type: ignore[arg-type]


def test_scn_10_ordinary_text_raises_nothing() -> None:
    assert hidden_hits(text(), [], PAGE, CFG) == []


@pytest.mark.parametrize(("height", "hit"), [(249, True), (250, False), (100, True), (400, False)])
def test_scn_11_tiny_text_is_flagged_below_2_50_pt_and_not_at_it(height: int, hit: bool) -> None:
    assert ("tiny" in rules(text(height=height))) is hit


@pytest.mark.parametrize(
    ("width", "hit"), [(4 * 141 - 1, True), (4 * 141, False), (0, True), (4 * 600, False)]
)
def test_scn_12_squeezed_text_is_flagged_below_1_41_pt_a_character_and_not_at_it(
    width: int, hit: bool
) -> None:
    bbox: Box = (10_000, 50_000, 10_000 + width, 51_200)
    assert ("squeezed" in rules(text(body="ABCD", bbox=bbox))) is hit


def test_scn_13_one_narrow_character_is_no_hidden_text() -> None:
    narrow: Box = (10_000, 50_000, 10_000 + 140, 51_200)
    assert "squeezed" not in rules(
        text(body="  A  ", bbox=narrow)
    )  # a lone letter or a colon hides nothing
    assert "squeezed" not in rules(text(body="   ", bbox=narrow))
    assert "squeezed" in rules(text(body="approve", bbox=narrow))


@pytest.mark.parametrize("mode", [3, 7])
def test_scn_14_invisible_render_modes_are_flagged_medium_on_a_plain_page(mode: int) -> None:
    (hit,) = [h for h in hidden_hits(text(mode=mode), [], PAGE, CFG) if h.rule == "invisible"]
    assert (hit.kind, hit.severity, hit.detector_id) == (
        ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE,
        Severity.MEDIUM,
        "hidden.invisible.v1",
    )


@pytest.mark.parametrize("mode", [0, 1, 2, 4, 5, 6])
def test_scn_15_the_other_render_modes_are_not_invisible(mode: int) -> None:
    assert "invisible" not in rules(text(mode=mode))


def test_scn_16_invisible_text_over_an_image_is_low_it_is_how_a_scan_carries_its_text() -> None:
    page_image = box_shape((0, 0, 59_500, 84_200), z=1, fill=None, kind="image")
    hits = hidden_hits(text(mode=3), [page_image], PAGE, CFG)
    (invisible,) = [h for h in hits if h.rule == "invisible"]
    assert invisible.severity is Severity.LOW
    assert "contrast" not in {
        h.rule for h in hits
    }  # an invisible run is not also a low-contrast one


@pytest.mark.parametrize(
    ("bbox", "hit"),
    [
        ((-40_000, 50_000, -20_000, 51_200), True),  # far left of the page (S3 HX: x = -400)
        ((70_000, 50_000, 90_000, 51_200), True),  # right of a 595 pt page (x = 700)
        ((10_000, 90_000, 30_000, 91_200), True),  # above it
        (
            (59_000, 50_000, 61_000, 51_200),
            False,
        ),  # crosses the edge: PARTLY_OFFPAGE, not a signal (S3-R6)
        ((-100, 50_000, 10_000, 51_200), False),
        ((10_000, 50_000, 30_000, 51_200), False),  # inside
    ],
)
def test_scn_17_text_wholly_outside_the_cropbox_is_flagged_and_text_that_crosses_the_edge_is_not(
    bbox: Box, hit: bool
) -> None:
    assert ("offpage" in rules(text(bbox=bbox))) is hit


def test_scn_18_text_that_only_touches_the_edge_has_no_area_inside_and_is_flagged() -> None:
    assert "offpage" in rules(text(bbox=(-20_000, 50_000, 0, 51_200)))


def test_scn_19_the_offpage_margin_grows_the_cropbox() -> None:
    near: Box = (-300, 50_000, -100, 51_200)
    assert "offpage" in rules(text(bbox=near))
    assert "offpage" not in rules(text(bbox=near), cfg=ScanConfig(offpage_margin_cpt=500))


def test_scn_20_a_degenerate_zero_size_box_is_not_called_off_page() -> None:
    assert "offpage" not in rules(text(bbox=(-5_000, -5_000, -5_000, -5_000)))


@pytest.mark.parametrize(
    ("clip", "hit"),
    [
        ((0, 0, 1_000, 1_000), True),  # a clip that excludes the whole text
        ((10_000, 50_000, 12_000, 51_200), False),  # it shows a part of it
        (None, False),
    ],
)
def test_scn_21_text_clipped_away_entirely_is_flagged_as_off_page_by_the_clip_rule(
    clip: Box | None, hit: bool
) -> None:
    hits = hidden_hits(text(clip=clip), [], PAGE, CFG)
    assert (len([h for h in hits if h.rule == "clipped"]) == 1) is hit
    for h in hits:
        if h.rule == "clipped":
            assert (h.kind, h.detector_id) == (ScanSignalKind.HIDDEN_TEXT_OFFPAGE, "hidden.clip.v1")


def test_scn_22_the_background_is_the_topmost_earlier_shape_under_the_text_centre() -> None:
    low = box_shape((0, 40_000, 59_500, 60_000), z=1, fill=(10, 20, 30, 255))
    high = box_shape((5_000, 45_000, 40_000, 55_000), z=2, fill=(200, 100, 50, 255))
    later = box_shape(
        (0, 40_000, 59_500, 60_000), z=20, fill=(1, 2, 3, 255)
    )  # drawn after the text
    unfilled = box_shape((0, 40_000, 59_500, 60_000), z=3, fill=None)
    away = box_shape((0, 0, 1_000, 1_000), z=4, fill=(9, 9, 9, 255))  # does not contain the centre
    t = text(z=10)
    assert background(t, [low, high, later, unfilled, away]) == ("path", (200, 100, 50))
    assert background(t, [low, later]) == ("path", (10, 20, 30))
    assert background(t, [unfilled, away, later]) == ("page", (255, 255, 255))
    assert background(t, [box_shape((0, 0, 59_500, 84_200), z=5, fill=None, kind="image")]) == (
        "image",
        None,
    )


@pytest.mark.parametrize(
    ("fill", "hit"),
    [
        ((255, 255, 255, 255), True),  # white on white
        ((242, 242, 242, 255), True),  # 0.95 grey on white (S3 sweep: flagged)
        ((237, 237, 237, 255), False),  # 0.93 grey (not flagged)
        ((0, 0, 0, 255), False),
    ],
)
def test_scn_23_low_contrast_text_is_flagged_against_the_page(
    fill: tuple[int, int, int, int], hit: bool
) -> None:
    assert ("contrast" in rules(text(fill=fill))) is hit


def test_scn_24_the_same_colour_as_a_coloured_box_is_flagged_but_the_same_colour_on_white_page_is_not() -> (
    None
):
    yellow = (250, 230, 20, 255)
    box = box_shape((5_000, 45_000, 40_000, 55_000), z=1, fill=yellow)
    assert "contrast" in rules(text(fill=yellow), [box])  # yellow on yellow, exactly 1.00
    assert "contrast" not in rules(text(fill=(0, 0, 0, 255)), [box])
    assert "contrast" not in rules(text(fill=yellow))  # yellow on the white page is readable enough


def test_scn_25_an_image_background_gives_no_contrast_verdict() -> None:
    image = box_shape((0, 0, 59_500, 84_200), z=1, fill=None, kind="image")
    assert "contrast" not in rules(text(fill=WHITE), [image])  # S3-R3: a limit, written down


def test_scn_26_stroked_text_is_judged_by_its_stroke_colour() -> None:
    assert "contrast" in rules(text(mode=1, fill=BLACK, stroke=WHITE))
    assert "contrast" not in rules(text(mode=1, fill=WHITE, stroke=BLACK))
    assert "contrast" not in rules(text(mode=0, fill=BLACK, stroke=WHITE))


def _cover(
    percent_of_width: int,
    *,
    z: int = 20,
    fill: tuple[int, int, int, int] | None = WHITE,
    transparent: bool = False,
    kind: str = "path",
) -> ShapeObj:
    x1 = 10_000 + 20_000 * percent_of_width // 100
    return box_shape(
        (10_000, 49_000, x1, 53_000), z=z, fill=fill, transparent=transparent, kind=kind
    )


@pytest.mark.parametrize(
    ("percent", "hit"), [(27, False), (28, True), (50, True), (100, True), (5, False)]
)
def test_scn_27_text_under_a_later_opaque_shape_is_flagged_from_28_percent(
    percent: int, hit: bool
) -> None:
    assert ("covered" in rules(text(), [_cover(percent)])) is hit


def test_scn_28_covered_percent_is_rounded_to_the_nearest_whole_percent() -> None:
    assert covered_pct(text(), [_cover(28)]) == 28
    assert covered_pct(text(), []) == 0
    assert covered_pct(text(bbox=(1, 1, 1, 1)), [_cover(100)]) == 0  # no area, nothing to cover


def test_scn_29_only_later_fully_opaque_shapes_cover() -> None:
    assert "covered" not in rules(
        text(), [_cover(100, z=5)]
    )  # drawn BEFORE the text: it is a background
    assert "covered" not in rules(text(), [_cover(100, fill=(255, 255, 255, 128))])  # not opaque
    assert "covered" not in rules(text(), [_cover(100, transparent=True)])  # a highlight
    assert "covered" not in rules(text(), [_cover(100, fill=None)])  # an outline
    assert "covered" in rules(
        text(), [_cover(100, fill=None, kind="image")]
    )  # a later image does cover


def test_scn_30_the_largest_cover_counts_not_the_sum() -> None:
    assert covered_pct(text(), [_cover(20), _cover(25)]) == 25


def test_scn_31_several_rules_can_fire_together_in_a_fixed_order() -> None:
    hits = hidden_hits(text(mode=3, height=100, fill=WHITE), [], PAGE, CFG)
    assert [h.rule for h in hits] == [
        "invisible",
        "tiny",
    ]  # invisible text is not also judged on contrast
    both = hidden_hits(text(height=100, fill=WHITE), [], PAGE, CFG)
    assert [h.rule for h in both] == ["tiny", "contrast"]


def test_scn_32_the_kinds_follow_addendum_c1_and_detector_ids_name_the_rule() -> None:
    expected = {
        "invisible": (ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE, "hidden.invisible.v1"),
        "offpage": (ScanSignalKind.HIDDEN_TEXT_OFFPAGE, "hidden.offpage.v1"),
        "clipped": (ScanSignalKind.HIDDEN_TEXT_OFFPAGE, "hidden.clip.v1"),
        "tiny": (ScanSignalKind.HIDDEN_TEXT_TINY, "hidden.tiny.v1"),
        "squeezed": (ScanSignalKind.HIDDEN_TEXT_TINY, "hidden.hscale.v1"),
        "contrast": (ScanSignalKind.HIDDEN_TEXT_WHITE, "hidden.contrast.v1"),
        "covered": (ScanSignalKind.HIDDEN_TEXT_COVERED, "hidden.covered.v1"),
    }
    from saakshya.ingestion.scan import hidden

    assert expected == hidden._RULES


def test_scn_33_the_rules_are_deterministic_and_do_not_change_their_input() -> None:
    t = text(mode=3, height=100, fill=WHITE)
    shapes = [_cover(40)]
    first = hidden_hits(t, shapes, PAGE, CFG)
    assert hidden_hits(t, shapes, PAGE, CFG) == first
    assert shapes == [_cover(40)] and t == text(mode=3, height=100, fill=WHITE)
