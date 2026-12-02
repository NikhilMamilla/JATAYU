"""Deterministic synthetic-data generator for Saakshya. See synthetic/README.md.

Owner: Nikhil. No real borrower data; no wall-clock time; no network; seeded `random.Random`
only; integer paise for money.
"""

from __future__ import annotations

from synthetic.generator.bundle import CaseBundle
from synthetic.generator.version import GENERATOR_VERSION

__all__ = ["GENERATOR_VERSION", "CaseBundle"]
