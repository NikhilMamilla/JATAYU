"""T-SCN-01..: the scan thresholds equal config, and the integer contrast agrees with the float formula."""

from __future__ import annotations

import itertools
from pathlib import Path

import pytest
import yaml

from saakshya.ingestion.scan.colour import LINEAR_MICRO, contrast_x100, luminance_micro
from saakshya.ingestion.scan.config import ScanConfig

pytestmark = pytest.mark.unit

CONFIG = Path(__file__).resolve().parents[3] / "config" / "app.yaml"


def test_scn_01_the_defaults_equal_config_app_yaml_for_every_key() -> None:
    scan = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["ingestion"]["scan"]
    assert scan == {
        "min_text_height_cpt": 250,
        "min_char_width_cpt": 141,
        "min_contrast_x100": 117,
        "covered_min_pct": 28,
        "offpage_margin_cpt": 0,
    }  # written out by hand, so a change in config shows up here too
    config = ScanConfig()
    assert {name: getattr(config, name) for name in scan} == scan


@pytest.mark.parametrize(
    "bad",
    [
        {"min_text_height_cpt": 0},
        {"min_text_height_cpt": -1},
        {"min_char_width_cpt": 0},
        {"min_contrast_x100": 0},
        {"covered_min_pct": 0},
        {"covered_min_pct": 101},
        {"offpage_margin_cpt": -1},
        {"min_text_height_cpt": "250"},
        {"min_text_height_cpt": 250.0},
        {"min_text_height_cpt": True},
    ],
)
def test_scn_02_a_bad_threshold_is_a_configuration_error(bad: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        ScanConfig(**bad)  # type: ignore[arg-type]


def test_scn_03_a_zero_margin_is_allowed() -> None:
    assert ScanConfig(offpage_margin_cpt=0).offpage_margin_cpt == 0


def test_scn_04_the_linearisation_table_is_whole_monotonic_and_pinned_at_the_ends() -> None:
    assert len(LINEAR_MICRO) == 256
    assert LINEAR_MICRO[0] == 0 and LINEAR_MICRO[255] == 1_000_000
    assert all(a < b for a, b in itertools.pairwise(LINEAR_MICRO))
    assert all(isinstance(v, int) for v in LINEAR_MICRO)


def test_scn_05_known_contrast_values() -> None:
    assert contrast_x100((0, 0, 0), (255, 255, 255)) == 2100  # the WCAG maximum, 21:1
    assert contrast_x100((255, 255, 255), (0, 0, 0)) == 2100  # symmetric
    for colour in [(255, 255, 255), (12, 34, 56), (250, 250, 20)]:
        assert contrast_x100(colour, colour) == 100  # the same colour, however bright
    assert luminance_micro((255, 255, 255)) == 1_000_000 and luminance_micro((0, 0, 0)) == 0


def _float_contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    """The spike's formula (S3 run.py), kept here only to cross-check the integer version."""

    def channel(v: int) -> float:
        s = v / 255
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    def lum(rgb: tuple[int, int, int]) -> float:
        r, g, bl = (channel(v) for v in rgb)
        return 0.2126 * r + 0.7152 * g + 0.0722 * bl

    lighter, darker = sorted((lum(a), lum(b)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def test_scn_06_the_integer_contrast_agrees_with_the_float_formula_on_a_colour_grid() -> None:
    levels = (0, 32, 64, 128, 192, 224, 240, 250, 255)
    colours = [(r, g, b) for r in levels for g in (0, 128, 255) for b in (0, 64, 255)]
    checked = 0
    for a, b in itertools.product(colours, repeat=2):
        reference = _float_contrast(a, b)
        got = contrast_x100(a, b)
        assert got == int(reference * 100) or abs(reference * 100 - got) < 1.01, (
            a,
            b,
            got,
            reference,
        )
        # the decision that matters: below 1.17 or not. It may only differ within rounding of the threshold
        if (got < 117) != (reference < 1.17):
            assert abs(reference - 1.17) < 0.0105, (a, b, got, reference)
        checked += 1
    assert checked == len(colours) ** 2 == 81 * 81  # 6,561 colour pairs


def test_scn_07_the_greys_the_spike_measured_land_on_the_same_side_of_the_threshold() -> None:
    # S3: 0.95 grey on white is flagged (below 1.17), 0.93 grey is not; 0.97 grey on 0.97 grey is exactly 1.00
    def grey(f: int) -> tuple[int, int, int]:
        return (f, f, f)

    white = (255, 255, 255)
    assert contrast_x100(grey(242), white) < 117  # 0.95 * 255 = 242.25
    assert contrast_x100(grey(237), white) >= 117  # 0.93 * 255 = 237.15
    assert contrast_x100(grey(247), grey(247)) == 100
