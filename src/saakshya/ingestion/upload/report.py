"""What the unlock child sends back. A yes or a no and a page count: never the password, never the decrypted
bytes (they stay in the child's memory and die with it). Parent side: no PDF library."""

from __future__ import annotations

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class UnlockReport(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    ok: bool
    error_code: Literal["E-UPL-003", "E-UPL-004", "E-UPL-005"] | None
    """E-UPL-003: wrong or unusable password. E-UPL-004: the decrypted file is not a readable PDF.
    E-UPL-005: the decrypted file has more pages than the limit."""
    page_count: Annotated[int, Field(ge=1)] | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.ok != (self.error_code is None) or self.ok != (self.page_count is not None):
            raise ValueError(
                "ok means a page count and no error code; not ok means an error code and no page count"
            )
        return self
