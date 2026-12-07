"""The only error this package raises: an `E-UPL-*` code from the catalogue.

`UploadError` carries the code, whether re-sending is the remedy (`retryable`, read from the catalogue) and a
few small `details` (a chunk index, a list of missing indexes: numbers only, never document content, a file name
or a password). `str(error)` is the code, so no message can ever carry document text. The HTTP status and the
officer-facing sentence belong to the API layer, which maps the code through its own error table.
"""

from __future__ import annotations

from collections.abc import Mapping

from saakshya.contracts import ERROR_CATALOGUE


class UploadError(Exception):
    def __init__(self, code: str, details: Mapping[str, int | str] | None = None) -> None:
        spec = ERROR_CATALOGUE[
            code
        ]  # an unknown code fails loudly, at the call site that invented it
        if not code.startswith("E-UPL-"):
            raise ValueError("UploadError carries E-UPL codes only")
        super().__init__(code)
        self.code: str = spec.code
        self.retryable: bool = spec.retryable
        self.details: dict[str, int | str] = dict(details or {})
