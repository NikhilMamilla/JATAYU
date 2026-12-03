"""Module-private upload error codes used by the file validators.

TEMP: delete when contracts.errors lands. `ERROR_CATALOGUE` in contracts 0.2.2 has no `E-UPL-*`
entries yet. These strings are the codes requested in CCR-001 item 10 and nothing else; when the
catalogue gains them, the validators switch to the catalogue and this file is removed.

PENDING CCR-001 item 10 / Q8: the meanings of E-UPL-002..005 below come from the Week-1 brief. An
empty file maps to E-UPL-002 until the requested dedicated code (E-UPL-007) is decided.
"""

from __future__ import annotations

from typing import Final

E_UPL_NOT_PDF: Final = "E-UPL-002"
"""First bytes are not `%PDF-` (the file name and extension are ignored)."""

E_UPL_ENCRYPTED: Final = "E-UPL-003"
"""The file is encrypted, or the password given for it is wrong."""

E_UPL_CORRUPT: Final = "E-UPL-004"
"""No `%%EOF` near the end, unreadable structure, or zero pages."""

E_UPL_TOO_LARGE: Final = "E-UPL-005"
"""Over `max_file_bytes` or over `max_pages`."""

E_UPL_EMPTY: Final = E_UPL_NOT_PDF
"""Zero bytes. PENDING CCR-001 item 10: becomes `E-UPL-007` if Nikhil accepts that code."""
