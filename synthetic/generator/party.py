"""Synthetic party identities: fictional trader/related-party names and PAN/GSTIN-shaped
strings that are visibly non-production (the `SYN` prefix) and whose GSTIN always fails the real
checksum (R-SW-08).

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


GSTIN_STATE_CODE = "36"
"""A real GST state code (R-SW-06 (b)); the Udyam number uses the matching state letters."""

_BASE36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def _never_valid_check_char(body: str, drawn: str) -> str:
    """The GSTIN check character, kept invalid on purpose (R-SW-08 (a)): the drawn character
    unless it happens to be the valid one, in which case the next base-36 character. No extra
    random draw, so no other generated value moves. The checksum is computed here only to be
    avoided; tests/synthetic/test_identifiers.py checks the result with its own copy."""
    total = 0
    for index, char in enumerate(body):
        product = _BASE36.index(char) * (1 if index % 2 == 0 else 2)
        total += product // 36 + product % 36
    valid = _BASE36[(36 - total % 36) % 36]
    return drawn if drawn != valid else _BASE36[(_BASE36.index(valid) + 1) % 36]


def make_party(rng: Random, scenario_id: str, label: str) -> Party:
    """Build a deterministic synthetic party. `label` is a short role tag such as "A", "B",
    "APPLICANT" and must be unique within one case.

    PAN `SYNCS9999X`: holder type `C` (company) in position 4 and `S` (the entity's initial)
    in position 5 (R-SW-08 (c)). GSTIN: state code 36 + the PAN + `1Z` + a check character
    that never passes the real checksum (R-SW-08 (a))."""
    suffix = rng.randint(1000, 9999)
    key = f"SYN-PARTY-{scenario_id}-{label}"
    display_name = f"SYN {label} SYNTHETIC TRADERS PVT LTD"
    pan = f"SYNCS{suffix}X"
    body = f"{GSTIN_STATE_CODE}{pan}1Z"
    gstin = body + _never_valid_check_char(body, str(rng.randint(0, 9)))
    return Party(key=key, display_name=display_name, pan=pan, gstin=gstin)
