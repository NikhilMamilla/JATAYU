"""Scan thresholds: the five integers of `config/app.yaml` `ingestion.scan` (CCR-001 Addendum C.2).

The caller (the orchestrator or the upload service) builds `ScanConfig` from config and passes it in:
ingestion may not import a config loader (CCR-001 decision item 13). The defaults are the accepted values,
and a test compares them with `config/app.yaml`, so a drift in either place fails the build. All values are
integers (centipoints, a ratio times 100, a percentage), so ingestion stays float-free.

Rule DEFINITIONS (which render modes are invisible, the injection phrase list, the allowed soft hyphen) are
code constants, not config (Addendum C.4): they define what a rule is, they are not tuning values.
"""

from __future__ import annotations

from dataclasses import dataclass, fields


@dataclass(frozen=True, slots=True)
class ScanConfig:
    min_text_height_cpt: int = 250
    """Glyph height below 2.50 pt is `HIDDEN_TEXT_TINY`."""
    min_char_width_cpt: int = 141
    """Average character width below 1.41 pt (a horizontal squeeze) is `HIDDEN_TEXT_TINY`."""
    min_contrast_x100: int = 117
    """Contrast ratio below 1.17 against the background, same-colour text included: `HIDDEN_TEXT_WHITE`."""
    covered_min_pct: int = 28
    """At least 28 % of the text box under a later opaque shape is `HIDDEN_TEXT_COVERED`."""
    offpage_margin_cpt: int = 0
    """The text box misses the CropBox grown by this margin: `HIDDEN_TEXT_OFFPAGE`."""

    def __post_init__(self) -> None:
        for f in fields(self):
            value = getattr(self, f.name)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"ScanConfig.{f.name} must be an int")
            if value < 0 or (f.name != "offpage_margin_cpt" and value < 1):
                raise ValueError(f"ScanConfig.{f.name} is out of range")
        if self.covered_min_pct > 100:
            raise ValueError("ScanConfig.covered_min_pct must be in 1..100")
