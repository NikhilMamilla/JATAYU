"""Module-private upload error codes used by the file validators.

TEMP: delete when contracts.errors lands. `ERROR_CATALOGUE` in contracts 0.2.2 has no `E-UPL-*`
entries. CCR-001 decisions item 10 accepts `E-UPL-001..010` and `E-ING-001..007` for contracts
0.2.3 (provisional until the ingestion design note's error-code table merges, final at the v1.0
freeze). When the catalogue has them, the validators read the catalogue and this file is deleted.
The meanings are defined in docs/architecture/ingestion/ingestion.md (error-code table, Q8).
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

E_UPL_EMPTY: Final = "E-UPL-007"
"""Zero bytes. Dedicated code accepted in CCR-001 decisions item 10."""
