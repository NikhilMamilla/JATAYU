"""What the child may send back, as strict models the parent re-validates (R-ING-01).

The child processes hostile input, so its answer is untrusted: the parent parses the JSON and
validates it against these models (or a contract model) before using any field. No `FileCheckOutcome`
import here: that module imports pypdf, and the parent must not.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from saakshya.contracts import ERROR_CATALOGUE

Outcome = Literal[
    "OK",
    "EMPTY",
    "TOO_LARGE",
    "NOT_PDF",
    "TRUNCATED_OR_CORRUPT",
    "ENCRYPTED",
    "TOO_MANY_PAGES",
    "PATHOLOGICAL_STRUCTURE",
]
"""The `FileCheckOutcome` values plus the structure check's failure (a test keeps them in step)."""

Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class FileCheckReport(BaseModel):
    """Result of the `validate_pdf` task. `detail` is one of the fixed generic strings."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ok: bool
    outcome: Outcome
    error_code: str | None
    sha256: Sha256
    size_bytes: Annotated[int, Field(ge=0)]
    page_count: Annotated[int, Field(ge=1)] | None
    encrypted: bool
    detail: Annotated[str, Field(max_length=120)]

    @field_validator("error_code")
    @classmethod
    def _code_is_in_the_catalogue(cls, value: str | None) -> str | None:
        if value is not None and value not in ERROR_CATALOGUE:
            raise ValueError("error_code is not in ERROR_CATALOGUE")
        return value
