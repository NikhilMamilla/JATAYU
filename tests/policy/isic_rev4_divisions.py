"""The real ISIC Rev. 4 division list (NIC 2008 follows it to 4 digits). Not a test module.

Some numbers do not exist (04, 34, 40, 44, 48, 54, 57, 67, 76, 83, 89), so a test must not loop
over 01 to 99. Source: UN Statistics Division, ISIC Rev. 4, https://unstats.un.org/unsd/classifications/Econ/Structure/Detail/EN/27/
Checked against the MoSPI NIC-2008 publication (nic_2008_17apr09.pdf, Section/Division table):
the 88 divisions are identical.
"""

from __future__ import annotations

from typing import Final

REAL_DIVISIONS: Final = frozenset(
    f"{d:02d}"
    for d in (
        *range(1, 4),
        *range(5, 34),
        *range(35, 40),
        *range(41, 44),
        *range(45, 48),
        *range(49, 54),
        55,
        56,
        *range(58, 67),
        68,
        *range(69, 76),
        *range(77, 83),
        84,
        85,
        86,
        87,
        88,
        *range(90, 97),
        97,
        98,
        99,
    )
)

# Real divisions the sector map leaves out on purpose, so a case there blocks (UNKNOWN):
# public administration, households as employers, extraterritorial bodies.
LEFT_OUT: Final = frozenset({"84", "97", "98", "99"})
