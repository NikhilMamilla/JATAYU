"""T-VAL-16: parser libraries emit no log records at all, so no document fragment can reach a log."""

from __future__ import annotations

import logging
from collections.abc import Iterator

import pytest
from tests.ingestion.conftest import make_pdf

from saakshya.ingestion.validate import IngestLimits, check_pdf_bytes, decrypt_in_memory
from saakshya.ingestion.validate._quiet_libraries import SILENCED_LOGGERS

pytestmark = pytest.mark.unit


class RecordingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@pytest.fixture
def root_recorder() -> Iterator[RecordingHandler]:
    root = logging.getLogger()
    handler = RecordingHandler()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        yield handler
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)


def corrupted_near_mediabox() -> bytes:
    """A valid uncompressed PDF with one byte just before `/MediaBox` replaced by 0x9A. pypdf
    recovers (strict=False) but, unsilenced, logs the surrounding bytes of the file."""
    data = make_pdf(pages=1, compress=False)
    i = data.index(b"/MediaBox")
    return data[: i - 4] + b"\x9a" + data[i - 3 :]


def test_val_16_guard_the_fixture_really_makes_pypdf_log(root_recorder: RecordingHandler) -> None:
    # Without this guard the main test could pass because pypdf simply had nothing to say.
    pypdf_logger = logging.getLogger("pypdf")
    saved = (pypdf_logger.propagate, pypdf_logger.level)
    pypdf_logger.propagate, pypdf_logger.level = True, logging.DEBUG
    try:
        check_pdf_bytes(corrupted_near_mediabox(), IngestLimits())
    finally:
        pypdf_logger.propagate, pypdf_logger.level = saved
    assert any(r.name.startswith("pypdf") for r in root_recorder.records)


def test_val_16_no_records_from_any_logger(root_recorder: RecordingHandler) -> None:
    data = corrupted_near_mediabox()
    check_pdf_bytes(data, IngestLimits())
    decrypt_in_memory(data, "synthetic-pw")
    check_pdf_bytes(data[: len(data) // 2] + b"\n%%EOF\n", IngestLimits())
    assert root_recorder.records == []


def test_val_16_silenced_loggers_are_configured() -> None:
    assert "pypdf" in SILENCED_LOGGERS
    for name in SILENCED_LOGGERS:
        logger = logging.getLogger(name)
        assert logger.propagate is False
        assert logger.level == logging.CRITICAL
        assert any(type(h) is logging.NullHandler for h in logger.handlers)


def test_val_16_silencing_twice_does_not_stack_handlers() -> None:
    from saakshya.ingestion.validate._quiet_libraries import _silence

    logger = logging.getLogger("pypdf")
    # Exact type: pytest attaches its own NullHandler subclass to non-propagating loggers.
    before = sum(type(h) is logging.NullHandler for h in logger.handlers)
    _silence("pypdf")
    _silence("pypdf")
    after = sum(type(h) is logging.NullHandler for h in logger.handlers)
    assert before == after == 1
    assert logger.propagate is False
