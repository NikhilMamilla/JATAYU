"""Every package in the scaffold imports cleanly (catches typos and missing __init__ files)."""

import importlib
import pkgutil

import pytest

import saakshya

pytestmark = pytest.mark.unit


def test_all_packages_import() -> None:
    names = [m.name for m in pkgutil.walk_packages(saakshya.__path__, "saakshya.")]
    assert len(names) >= 30
    for name in names:
        importlib.import_module(name)
