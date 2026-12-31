"""Errors raised by the store's write path when a second write for an existing key disagrees
with what is stored. Owner: Nikhil. Allowed imports: contracts, stdlib only.

`ConflictingWriteError` is the fail-closed sibling of `lifecycle.StaleRunError`: a plain
`ValueError` subclass carrying the context a caller needs to log it. It is raised before any
write, so nothing changed and no audit event was appended. No API error code is mapped to it
(none of the existing `E-` codes fits "an agent, or the reading of a paper, rewrote a record the
store refuses to overwrite"); an uncaught one surfaces as the generic run failure path.
"""

from __future__ import annotations

from saakshya.contracts.ids import CaseId


class ConflictingWriteError(ValueError):
    """A write for an existing key carries different content where the store's rule for that
    table is "never overwrite" (`cam_versions`, `objections` and `evidence` only; `findings` replace)."""

    def __init__(self, message: str, *, case_id: CaseId, run_no: int, table: str, key: str) -> None:
        super().__init__(message)
        self.case_id = case_id
        self.run_no = run_no
        self.table = table
        self.key = key
