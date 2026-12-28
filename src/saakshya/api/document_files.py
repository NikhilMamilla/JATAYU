"""The stored files behind a case's documents, and a picture of one page. Reads only.

Two places, never mixed up:
- UPLOADED: the bytes that were uploaded, from the originals store, checked against their hash on every read.
- SAMPLE: demo cases whose data was loaded, not uploaded, may have one PDF per document drawn from that data
  (`spikes/rishith/seed_live_demo.py`, `SAAKSHYA_SAMPLES_DIR`). The screen calls it a sample, never an upload.

The file itself is never sent to a browser: a page is drawn in the locked child process and leaves as a PNG.
"""

from __future__ import annotations

import base64
import re
from collections import OrderedDict
from collections.abc import Mapping
from pathlib import Path
from typing import Final, Literal

from saakshya.contracts.documents import Document
from saakshya.ingestion.child.parent import run_in_child
from saakshya.ingestion.child.results import PageImageReport
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.store.original_files import (
    FileOriginalStore,
    OriginalFileCorrupt,
    from_environment,
)

ENV_SAMPLES: Final = "SAAKSHYA_SAMPLES_DIR"
TASK: Final = "saakshya.ingestion.child.tasks:page_image"
_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,199}$")
_KEEP = 40
_LIMITS = IngestLimits(parse_timeout_s=90)
"""Drawing takes under a second, but the first page on a slow laptop also waits for the child to load its libraries."""

FileKind = Literal["UPLOADED", "SAMPLE"]


class DocumentFiles:
    def __init__(self, originals: FileOriginalStore | None, samples: Path | None) -> None:
        self._originals = originals
        self._samples = samples
        self._kinds: dict[tuple[str, str], FileKind] = {}
        self._drawn: OrderedDict[tuple[str, int, int, str], PageImageReport] = OrderedDict()

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> DocumentFiles:
        try:
            originals: FileOriginalStore | None = from_environment(env)
        except ValueError:
            originals = None
        value = env.get(ENV_SAMPLES, "").strip()
        samples = Path(value) if value and Path(value).is_absolute() else None
        return cls(originals, samples)

    def read(self, document: Document) -> tuple[FileKind, bytes] | None:
        if self._originals is not None:
            try:
                return "UPLOADED", self._originals.get_original(document.case_id, document.sha256)
            except (KeyError, ValueError, OriginalFileCorrupt):
                pass  # not an uploaded file, or not the file that was uploaded: never show it as one
        path = self._sample(document)
        return None if path is None else ("SAMPLE", path.read_bytes())

    def changed(self, document: Document, *, uploaded: bool) -> bool:
        """Is the stored file no longer the one that was registered? A paper that was `uploaded` must also be there;
        a demo case was loaded without files, so for it a missing file is normal."""
        if self._originals is None:
            return uploaded
        try:
            self._originals.get_original(document.case_id, document.sha256)
        except KeyError:
            return uploaded
        except (ValueError, OSError, OriginalFileCorrupt):
            return True
        return False

    def kind(self, document: Document) -> FileKind | None:
        """Which file there is. A stored file never changes, so an answer is kept (this is read on every poll)."""
        key = (document.case_id, document.doc_id)
        if key not in self._kinds:
            found = self.read(document)
            if found is None:
                return None
            self._kinds[key] = found[0]
        return self._kinds[key]

    def _sample(self, document: Document) -> Path | None:
        if self._samples is None or not (
            _SAFE.match(document.case_id) and _SAFE.match(document.doc_id)
        ):
            return None
        path = self._samples / document.case_id / f"{document.doc_id}.pdf"
        return path if path.is_file() and not path.is_symlink() else None

    def page(
        self, document: Document, page: int, row: int = 0, words: str = ""
    ) -> tuple[bytes, bool] | None:
        """The page as PNG bytes and whether the row was marked, or None when there is no file, no such page, or it cannot be drawn."""
        found = self.read(document)
        if found is None:
            return None
        key = (f"{document.case_id}/{document.doc_id}", page, row, words)
        report = self._drawn.get(key)
        if report is None:
            outcome = run_in_child(
                TASK,
                found[1],
                limits=_LIMITS,
                result_model=PageImageReport,
                params={"page": page, "row": row, "words": words},
            )
            if outcome.result is None:
                return None
            report = self._drawn[key] = outcome.result
            while len(self._drawn) > _KEEP:
                self._drawn.popitem(last=False)
        if report.png_base64 is None:
            return None
        return base64.b64decode(report.png_base64), report.marked
