"""Synthetic party identities: fictional trader/related-party names and PAN/GSTIN-shaped
strings that are visibly non-production and fail real checksum validation.

Owner: Nikhil. No real borrower, customer or employee data is used anywhere in this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from random import Random


@dataclass(frozen=True)
class Party:
    """One synthetic business or related party. Never a real entity."""

    key: str
    display_name: str
    pan: str
    gstin: str


def make_party(rng: Random, scenario_id: str, label: str) -> Party:
    """Build a deterministic synthetic party. `label` is a short role tag such as "A", "B",
    "APPLICANT" and must be unique within one case."""
    suffix = rng.randint(1000, 9999)
    key = f"SYN-PARTY-{scenario_id}-{label}"
    display_name = f"SYN {label} SYNTHETIC TRADERS PVT LTD"
    pan = f"SYNTH{suffix}X"
    gstin = f"00SYNTH{suffix}X1Z{rng.randint(0, 9)}"
    return Party(key=key, display_name=display_name, pan=pan, gstin=gstin)
