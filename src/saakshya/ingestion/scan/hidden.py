"""The hidden-text rules (spike S3, accepted in CCR-001 Addendum C). Pure functions over plain data.

These work on `TextObj` and `ShapeObj`: plain integers read from the page by `scan/objects.py` (the only
module that imports pypdfium2). Nothing here imports a PDF library, so the rules are fast to test and can
never be the reason a library is loaded in the parent.

A hit is a signal, not an accusation: it says "this text is not visible to a reader for this reason", and the
severity says how much we make of it. Kinds follow Addendum C.1 (no contract change): clipped text maps to
`HIDDEN_TEXT_OFFPAGE`, squeezed text to `HIDDEN_TEXT_TINY` and low-contrast text (the same colour as its
background included) to `HIDDEN_TEXT_WHITE`; `detector_id` names the exact rule.

Severities (Addendum C.3, accepted by Nikhil): a trick that hides text on a visible page is MEDIUM; invisible
render mode over an image is LOW, because that is how scanned documents carry their OCR text layer (it is
raised to MEDIUM in Week 2 when the layer disagrees with our own OCR); invisible render mode on a page with
no image is MEDIUM.

Coordinates are integer centipoints (hundredths of a point), x to the right and y upward as pdfium reports
them. A box is `(x0, y0, x1, y1)`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

from saakshya.contracts.enums import Severity
from saakshya.contracts.ports import ScanSignalKind
from saakshya.ingestion.scan.colour import RGB, contrast_x100
from saakshya.ingestion.scan.config import ScanConfig

Box = tuple[int, int, int, int]
RGBA = tuple[int, int, int, int]

INVISIBLE_MODES: Final = frozenset({3, 7})
"""PDF text render modes 3 (neither fill nor stroke) and 7 (clip only). A rule definition, not config (C.4)."""
STROKE_MODE: Final = 1
WHITE: Final[RGB] = (255, 255, 255)
MIN_SQUEEZED_CHARACTERS: Final = 3
"""A horizontal squeeze is judged on at least three letters or digits."""


@dataclass(frozen=True, slots=True)
class TextObj:
    z: int
    """Drawing order on the page: a higher z is drawn later, on top."""
    text: str
    bbox: Box
    mode: int
    fill: RGBA
    stroke: RGBA
    height_cpt: int
    clip: Box | None


@dataclass(frozen=True, slots=True)
class ShapeObj:
    z: int
    kind: Literal["path", "image"]
    bbox: Box
    fill: RGBA | None
    """None when the path is not filled (an outline only) and for every image."""
    transparent: bool


@dataclass(frozen=True, slots=True)
class HiddenHit:
    rule: str
    kind: ScanSignalKind
    detector_id: str
    severity: Severity


_RULES: Final[dict[str, tuple[ScanSignalKind, str]]] = {
    "invisible": (ScanSignalKind.HIDDEN_TEXT_INVISIBLE_MODE, "hidden.invisible.v1"),
    "offpage": (ScanSignalKind.HIDDEN_TEXT_OFFPAGE, "hidden.offpage.v1"),
    "clipped": (ScanSignalKind.HIDDEN_TEXT_OFFPAGE, "hidden.clip.v1"),
    "tiny": (ScanSignalKind.HIDDEN_TEXT_TINY, "hidden.tiny.v1"),
    "squeezed": (ScanSignalKind.HIDDEN_TEXT_TINY, "hidden.hscale.v1"),
    "contrast": (ScanSignalKind.HIDDEN_TEXT_WHITE, "hidden.contrast.v1"),
    "covered": (ScanSignalKind.HIDDEN_TEXT_COVERED, "hidden.covered.v1"),
}


def _area(box: Box) -> int:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def _inter(a: Box, b: Box) -> Box:
    return (max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3]))


def _contains_centre(box: Box, other: Box) -> bool:
    """The centre of `other` lies inside `box`. Compared at twice the scale so no division is needed."""
    return 2 * box[0] <= other[0] + other[2] <= 2 * box[2] and (
        2 * box[1] <= other[1] + other[3] <= 2 * box[3]
    )


def background(text: TextObj, shapes: Sequence[ShapeObj]) -> tuple[str, RGB | None]:
    """The topmost shape drawn before the text that contains the text's centre: ("path", its colour),
    ("image", None) or, if there is none, ("page", white). An image gives no contrast verdict (S3-R3)."""
    under = [
        s
        for s in shapes
        if s.z < text.z and _contains_centre(s.bbox, text.bbox) and (s.kind == "image" or s.fill)
    ]
    if not under:
        return "page", WHITE
    top = max(under, key=lambda s: s.z)
    if top.kind == "image" or top.fill is None:
        return "image", None
    return "path", (top.fill[0], top.fill[1], top.fill[2])


def covered_pct(text: TextObj, shapes: Sequence[ShapeObj]) -> int:
    """How much of the text box the largest later, fully opaque shape covers, as a whole percentage."""
    area = _area(text.bbox)
    if area <= 0:
        return 0
    best = 0
    for shape in shapes:
        opaque = (
            shape.kind == "image" or (shape.fill is not None and shape.fill[3] == 255)
        ) and not shape.transparent
        if shape.z > text.z and opaque:
            best = max(best, _area(_inter(shape.bbox, text.bbox)))
    return (best * 100 + area // 2) // area  # rounded to the nearest percent, in integers


def _hit(rule: str, severity: Severity = Severity.MEDIUM) -> HiddenHit:
    kind, detector = _RULES[rule]
    return HiddenHit(rule, kind, detector, severity)


def hidden_hits(
    text: TextObj, shapes: Sequence[ShapeObj], crop: Box, config: ScanConfig
) -> list[HiddenHit]:
    """Every rule that fires on `text`, in a fixed order. `crop` is the page's CropBox."""
    hits: list[HiddenHit] = []
    box = text.bbox
    kind, _ = background(text, shapes)
    over_image = kind == "image"

    if text.mode in INVISIBLE_MODES:
        # the text layer of a scanned page is exactly this: invisible text over an image
        hits.append(_hit("invisible", Severity.LOW if over_image else Severity.MEDIUM))

    margin = config.offpage_margin_cpt
    grown: Box = (crop[0] - margin, crop[1] - margin, crop[2] + margin, crop[3] + margin)
    has_extent = box[2] > box[0] or box[3] > box[1]
    if has_extent and _area(_inter(box, grown)) == 0:
        hits.append(_hit("offpage"))  # text that only crosses the edge is not a signal (S3-R6)
    if text.clip is not None and _area(_inter(box, text.clip)) == 0:
        hits.append(_hit("clipped"))

    if text.height_cpt < config.min_text_height_cpt:
        hits.append(_hit("tiny"))
    # Only letters and digits carry a message; a lone colon or full stop is narrow by nature, not squeezed.
    characters = sum(1 for c in text.text if c.isalnum())
    # Text that takes no room at all is reported whatever its characters are: it can't be seen.
    if box[2] <= box[0]:
        characters = max(characters, MIN_SQUEEZED_CHARACTERS)
    if characters >= MIN_SQUEEZED_CHARACTERS and (
        (box[2] - box[0]) < config.min_char_width_cpt * characters
    ):
        hits.append(_hit("squeezed"))

    _, bg = background(text, shapes)
    if bg is not None and text.mode not in INVISIBLE_MODES:
        colour = text.stroke if text.mode == STROKE_MODE else text.fill
        if contrast_x100((colour[0], colour[1], colour[2]), bg) < config.min_contrast_x100:
            hits.append(_hit("contrast"))

    if covered_pct(text, shapes) >= config.covered_min_pct:
        hits.append(_hit("covered"))
    return hits
