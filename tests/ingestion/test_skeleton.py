"""The ingestion skeleton is honest: every package says who owns it and where its status lives, and the
PLANNED evidence builder raises instead of returning a made-up id."""

from __future__ import annotations

import importlib
import inspect
from collections.abc import Callable

import pytest

from saakshya.ingestion import evidence_builder

pytestmark = pytest.mark.unit

PACKAGES = [
    "saakshya.ingestion",
    "saakshya.ingestion.upload",
    "saakshya.ingestion.validate",
    "saakshya.ingestion.classify",
    "saakshya.ingestion.parsers",
    "saakshya.ingestion.parsers.bank",
    "saakshya.ingestion.parsers.gst",
    "saakshya.ingestion.parsers.itr",
    "saakshya.ingestion.parsers.financials",
    "saakshya.ingestion.parsers.kyc",
    "saakshya.ingestion.parsers.bureau",
    "saakshya.ingestion.ocr",
    "saakshya.ingestion.scan",
    "saakshya.ingestion.normalize",
    "saakshya.ingestion.evidence_builder",
    "saakshya.agents.intake",
]

SHA = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"  # SHA-256 of b"abc"


@pytest.mark.parametrize("name", PACKAGES)
def test_every_package_has_an_honest_docstring(name: str) -> None:
    doc = importlib.import_module(name).__doc__ or ""
    assert "Owner: Hansika" in doc
    assert "Layer: L" in doc
    assert "Allowed imports:" in doc
    assert "STATUS: see docs/architecture/ingestion/STATUS.md." in doc


def test_intake_has_no_agent_module_yet() -> None:
    # The stub lands in a separate PR after the orchestrator registry test change (Nikhil, A4).
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("saakshya.agents.intake.agent")


BUILDERS: list[tuple[Callable[..., str], tuple[int, ...]]] = [
    (evidence_builder.page_ev_id, (1,)),
    (evidence_builder.transaction_ev_id, (1, 1)),
    (evidence_builder.table_row_ev_id, (1, 1)),
    (evidence_builder.field_ev_id, (1, 1)),
    (evidence_builder.scan_signal_ev_id, (0, 1)),
]


@pytest.mark.parametrize(("fn", "args"), BUILDERS, ids=lambda x: getattr(x, "__name__", ""))
def test_planned_evidence_builders_raise_and_never_return_an_id(
    fn: Callable[..., str], args: tuple[int, ...]
) -> None:
    with pytest.raises(NotImplementedError, match=r"^PLANNED: .+, Week 2$"):
        fn(SHA, *args)


def test_every_public_builder_is_covered_above() -> None:
    public = {
        name
        for name, obj in inspect.getmembers(evidence_builder, inspect.isfunction)
        if not name.startswith("_") and obj.__module__ == evidence_builder.__name__
    }
    assert public == {fn.__name__ for fn, _ in BUILDERS}
