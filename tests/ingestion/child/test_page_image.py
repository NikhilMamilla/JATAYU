"""The picture of a page behind the View button: only the right row is ever marked. Synthetic data only."""

from __future__ import annotations

import base64
import io

import pytest
from PIL import Image
from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.scenarios import build_scenario_b

from saakshya.ingestion.page_image import SCALE, draw_page

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def statement() -> bytes:
    bundle = demo_bundle(build_scenario_b(1)[0], "Talari Weaves")
    pdfs = sample_pdfs(bundle)
    return next(pdf for doc_id, pdf in pdfs.items() if "BANK" in doc_id)


def _rows_painted(png: str | None) -> list[int]:
    """The heights on the picture where the left edge is not white: that is where a mark is."""
    assert png is not None
    picture = Image.open(io.BytesIO(base64.b64decode(png))).convert("RGB")
    return [y for y in range(picture.height) if picture.getpixel((6, y)) != (255, 255, 255)]


def test_the_cited_row_is_marked_and_nothing_else(statement: bytes) -> None:
    drawn = draw_page(statement, 1, 3, "RTGS DR KAVYA AGENCIES")
    assert drawn.marked
    painted = _rows_painted(drawn.png_base64)
    assert painted == list(range(painted[0], painted[-1] + 1))  # one band
    assert len(painted) < 20 * SCALE  # one row high


def test_a_row_that_says_something_else_is_not_marked(statement: bytes) -> None:
    for row, words in (
        (3, "NEFT DR SOMEBODY"),
        (4, "RTGS DR KAVYA AGENCIES"),
        (99, "RTGS"),
        (3, ""),
    ):
        drawn = draw_page(statement, 1, row, words)
        assert not drawn.marked
        assert _rows_painted(drawn.png_base64) == []


def test_a_page_that_does_not_exist_has_no_picture(statement: bytes) -> None:
    drawn = draw_page(statement, 2, 0, "")
    assert (drawn.pages, drawn.png_base64, drawn.marked) == (1, None, False)
