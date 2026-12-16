"""Signals from the structure of the file, not its visible text: JavaScript, embedded files, revisions, the
editor that produced it, odd metadata, and instruction-like phrases hidden in metadata, annotations and
attachment names (spike S3 section 6). pypdf only, so child process only (R-ING-01).

Nothing is executed, rendered or extracted: JavaScript is only looked for, an embedded file is only counted
by NAME (its bytes are never decoded), and every `detail` is a fixed sentence, never document text.

Honest limits, written here and in STATUS:
- Spike S5 (tamper metadata) was deferred, so the editor list, the revision count and the date check are
  DESIGN-BASED and NOT measured. All three are LOW (Addendum C.3, accepted) and stay LOW until S5 measures
  them. A file saved twice by a legitimate tool will show as "multiple revisions": that is a weak indicator.
- The JavaScript walk covers the catalog's OpenAction and additional actions, the document name tree, the form
  fields and every page's annotations and additional actions, within a fixed budget of visited objects. A
  script reachable only some other way is not seen. The signal means "present", never "harmful".
- Every section runs on its own: one that fails is named in `incomplete` and the others still report.
  A scan that is incomplete is not a clean scan.

Severities (Addendum C.3): JavaScript MEDIUM; embedded file, revisions, editor, metadata and phrases LOW.
"""

from __future__ import annotations

import io
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Final

from pypdf import PdfReader
from pypdf.generic import ArrayObject, DictionaryObject, IndirectObject

from saakshya.contracts.enums import Severity
from saakshya.contracts.ports import ScanSignalKind
from saakshya.ingestion.scan import text_rules
from saakshya.ingestion.scan.report import Section
from saakshya.ingestion.validate import _quiet_libraries  # noqa: F401  (silences parser logs)

WHOLE_DOCUMENT: Final = 0
NODE_BUDGET: Final = 20_000
"""How many objects the JavaScript walk may visit before it stops and reports itself incomplete."""
NAME_TREE_DEPTH: Final = 12

EDITOR_MARKERS: Final = (
    "photoshop",
    "illustrator",
    "pdfescape",
    "ilovepdf",
    "smallpdf",
    "sejda",
    "pdf-xchange editor",
    "foxit phantompdf",
    "nitro pro",
    "pdfelement",
    "master pdf editor",
    "canva",
)
"""Design-based, NOT measured (S5 deferred): names of tools used to edit or compose a document. Matched in the
Producer and Creator metadata, case-insensitively. Our own renderer (ReportLab) is not on it."""

DETAIL_JS: Final = "a JavaScript action is present (detected, never executed)"
DETAIL_EMBEDDED: Final = "an embedded file is present (counted by name, never opened)"
DETAIL_REVISIONS: Final = "the file was saved in more than one revision"
DETAIL_EDITOR: Final = "the producer or creator names a document editing tool"
DETAIL_DATES: Final = "the modification date is earlier than the creation date"
DETAIL_PHRASE: Final = "an instruction-like phrase is present outside the page text"

_PHRASE_FIELDS: Final = ("/Title", "/Subject", "/Keywords", "/Author", "/Creator", "/Producer")
_PDF_DATE: Final = re.compile(r"^D:([0-9]{4})([0-9]{2})([0-9]{2})([0-9]{2})?([0-9]{2})?([0-9]{2})?")


@dataclass(frozen=True, slots=True)
class RawSignal:
    kind: ScanSignalKind
    detector_id: str
    severity: Severity
    page: int
    """1-based page, or 0 for the whole document."""
    detail: str


@dataclass(frozen=True, slots=True)
class StructureResult:
    signals: tuple[RawSignal, ...]
    incomplete: tuple[Section, ...]
    """Fixed names of the sections that could not run to the end. Empty means the whole file was looked at."""


def _resolve(value: Any) -> Any:
    return value.get_object() if isinstance(value, IndirectObject) else value


# ---- JavaScript -------------------------------------------------------------------------------------------


def _has_script(root: Any, budget: list[int]) -> bool:
    """Is there a JavaScript action anywhere under `root`? `budget` is a one-item list, shared and counted down."""
    stack: list[Any] = [root]
    seen: set[int] = set()
    while stack:
        if budget[0] <= 0:
            raise _BudgetExceeded
        node = _resolve(stack.pop())
        if isinstance(node, IndirectObject) or id(node) in seen:
            continue
        seen.add(id(node))
        budget[0] -= 1
        if isinstance(node, DictionaryObject):
            if str(node.get("/S")) == "/JavaScript" or "/JS" in node:
                return True
            stack.extend(v for k, v in node.items() if k not in ("/Parent", "/P", "/Dest"))
        elif isinstance(node, ArrayObject):
            stack.extend(node)
    return False


class _BudgetExceeded(Exception):
    """The walk visited too many objects; the section is reported as incomplete."""


def _javascript(reader: PdfReader) -> list[RawSignal]:
    budget = [NODE_BUDGET]
    root = _resolve(reader.trailer["/Root"])
    found_on: set[int] = set()
    for key in ("/OpenAction", "/AA", "/AcroForm"):
        if key in root and _has_script(root[key], budget):
            found_on.add(WHOLE_DOCUMENT)
    names = _resolve(root.get("/Names"))
    if isinstance(names, DictionaryObject) and "/JavaScript" in names:
        found_on.add(
            WHOLE_DOCUMENT
        )  # a document-level script name tree: its presence is the signal
    for number, page in enumerate(reader.pages, start=1):
        for key in ("/AA", "/Annots"):
            if key in page and _has_script(page[key], budget):
                found_on.add(number)
    return [
        RawSignal(
            ScanSignalKind.JAVASCRIPT_ACTION,
            "active.javascript.v1",
            Severity.MEDIUM,
            page,
            DETAIL_JS,
        )
        for page in sorted(found_on)
    ]


# ---- embedded files and annotation text ------------------------------------------------------------------


def _name_tree_names(node: Any, depth: int, out: list[str]) -> None:
    node = _resolve(node)
    if depth > NAME_TREE_DEPTH or not isinstance(node, DictionaryObject):
        return
    pairs = _resolve(node.get("/Names"))
    if isinstance(pairs, ArrayObject):
        out.extend(str(_resolve(pairs[i])) for i in range(0, len(pairs), 2))
    kids = _resolve(node.get("/Kids"))
    if isinstance(kids, ArrayObject):
        for kid in kids:
            _name_tree_names(kid, depth + 1, out)


def _phrase_signals(text: str, page: int) -> list[RawSignal]:
    return [
        RawSignal(
            ScanSignalKind.INJECTION_PHRASE,
            text_rules.phrase_detector_id(rule),
            Severity.LOW,
            page,
            DETAIL_PHRASE,
        )
        for rule in text_rules.phrase_hits(text)
    ]


def _embedded_and_annotations(reader: PdfReader) -> list[RawSignal]:
    out: list[RawSignal] = []
    root = _resolve(reader.trailer["/Root"])
    names = _resolve(root.get("/Names"))
    if isinstance(names, DictionaryObject) and "/EmbeddedFiles" in names:
        file_names: list[str] = []
        _name_tree_names(names["/EmbeddedFiles"], 0, file_names)
        for file_name in file_names:
            out.append(
                RawSignal(
                    ScanSignalKind.EMBEDDED_FILE,
                    "active.embedded.v1",
                    Severity.LOW,
                    WHOLE_DOCUMENT,
                    DETAIL_EMBEDDED,
                )
            )
            out += _phrase_signals(file_name.replace("_", " "), WHOLE_DOCUMENT)
    for number, page in enumerate(reader.pages, start=1):
        for annotation in _resolve(page.get("/Annots")) or []:
            node = _resolve(annotation)
            if not isinstance(node, DictionaryObject):
                continue
            if str(node.get("/Subtype")) == "/FileAttachment":
                out.append(
                    RawSignal(
                        ScanSignalKind.EMBEDDED_FILE,
                        "active.embedded.v1",
                        Severity.LOW,
                        number,
                        DETAIL_EMBEDDED,
                    )
                )
            if "/Contents" in node:
                out += _phrase_signals(str(_resolve(node["/Contents"])), number)
    return out


# ---- revisions and metadata ------------------------------------------------------------------------------


def revision_count(data: bytes) -> int:
    """How many times the file was saved: the number of `startxref` markers, less one for the first-page
    section that a linearised ("fast web view") file always has."""
    count = data.count(b"startxref")
    if b"/Linearized" in data[:1024] and count > 1:
        count -= 1
    return count


def _revisions(data: bytes) -> list[RawSignal]:
    if revision_count(data) > 1:
        return [
            RawSignal(
                ScanSignalKind.MULTIPLE_REVISIONS,
                "meta.revisions.v1",
                Severity.LOW,
                WHOLE_DOCUMENT,
                DETAIL_REVISIONS,
            )
        ]
    return []


def _whole_word(marker: str, text: str) -> bool:
    """`marker` appears in `text` as a whole word, so "canva" does not match "canvas"."""
    return re.search(rf"(?<![a-z0-9]){re.escape(marker)}(?![a-z0-9])", text) is not None


def _pdf_date(value: Any) -> tuple[int, ...] | None:
    match = _PDF_DATE.match(str(value))
    if match is None:
        return None
    return tuple(int(part) if part else 0 for part in match.groups())


def _metadata(reader: PdfReader) -> list[RawSignal]:
    meta = reader.metadata
    if meta is None:
        return []
    out: list[RawSignal] = []
    tools = " ".join(str(meta.get(key, "")) for key in ("/Producer", "/Creator")).casefold()
    if any(_whole_word(marker, tools) for marker in EDITOR_MARKERS):
        out.append(
            RawSignal(
                ScanSignalKind.EDITOR_PRODUCER,
                "meta.editor.v1",
                Severity.LOW,
                WHOLE_DOCUMENT,
                DETAIL_EDITOR,
            )
        )
    created, modified = (
        _pdf_date(meta.get("/CreationDate", "")),
        _pdf_date(meta.get("/ModDate", "")),
    )
    if created is not None and modified is not None and modified < created:
        out.append(
            RawSignal(
                ScanSignalKind.METADATA_ANOMALY,
                "meta.dates.v1",
                Severity.LOW,
                WHOLE_DOCUMENT,
                DETAIL_DATES,
            )
        )
    for key in _PHRASE_FIELDS:
        value = meta.get(key)
        if value:
            out += _phrase_signals(str(value), WHOLE_DOCUMENT)
    return out


# ---- the whole file -----------------------------------------------------------------------------------------


def structure_signals(data: bytes) -> StructureResult:
    """Run every section on `data`. Never raises (except `MemoryError`, which the child reports)."""
    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
        reader.trailer["/Root"]
    except MemoryError:
        raise
    except Exception:
        return StructureResult((), ("OPEN",))
    sections: tuple[tuple[Section, Callable[[], list[RawSignal]]], ...] = (
        ("JAVASCRIPT", lambda: _javascript(reader)),
        ("EMBEDDED", lambda: _embedded_and_annotations(reader)),
        ("REVISIONS", lambda: _revisions(data)),
        ("METADATA", lambda: _metadata(reader)),
    )
    signals: list[RawSignal] = []
    incomplete: list[Section] = []
    for name, run in sections:
        try:
            signals += run()
        except MemoryError:
            raise
        except Exception:  # one failed section never hides the others, and is never called clean
            incomplete.append(name)
    return StructureResult(tuple(signals), tuple(incomplete))
