"""Sector lookup: a NIC activity code to a sector code, by longest matching prefix.

Owner: Saket. Allowed imports: standard library only. Status: IMPLEMENTED (Week 3).

The table is the policy bundle's `sector_map` (quoted NIC prefixes of 2 to 5 digits), so the policy
hash covers it. A code that is missing, malformed or matches no prefix gives `None`: the caller
then sets no `SECTOR_CODE` fact and the HARD rule POL-SEC-001 is UNKNOWN, which blocks (fail closed).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Final

NIC_CODE_PATTERN: Final = re.compile(r"^[0-9]{2,6}$")
MIN_PREFIX_LEN: Final = 2
MAX_PREFIX_LEN: Final = 5


def sector_for_nic(sector_map: Mapping[str, str], nic_code: str | None) -> str | None:
    """The sector for `nic_code`, or None. Only ASCII digits count (not full-width digits)."""
    if nic_code is None:
        return None
    code = nic_code.strip()
    if not NIC_CODE_PATTERN.fullmatch(code):
        return None
    for length in range(min(len(code), MAX_PREFIX_LEN), MIN_PREFIX_LEN - 1, -1):
        sector = sector_map.get(code[:length])
        if sector is not None:
            return sector
    return None
