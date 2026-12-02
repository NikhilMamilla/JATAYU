"""The error code catalogue: every code the system may raise, with its HTTP status and whether
a client may safely retry.

Owner: Nikhil. Allowed imports: pydantic and the standard library only.

Only the four `E-DEC-*` codes the master prompt actually names (NIKHIL_WEEK01_MASTER.md 7.2 #19)
are populated below. The other prefixes it lists (`E-UPL-*` upload, `E-PRS-*` parse, `E-ORC-*`
orchestration, `E-STO-*` store, `E-LLM-*` LLM, `E-POL-*` policy) are reserved namespaces with no
concrete first member specified anywhere — this module does not invent one. Add codes under those
prefixes, with their owning task, through the normal review process as each area is built.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ErrorCode(StrEnum):
    """Known error codes. See module docstring for why only `E-DEC-*` is populated in v0.1."""

    E_DEC_001 = "E-DEC-001"
    """Stale approval: the decision references a case/proposal/CAM version that is no longer current."""
    E_DEC_002 = "E-DEC-002"
    """An open CRITICAL (HARD blocker-class) objection blocks this decision."""
    E_DEC_003 = "E-DEC-003"
    """The caller's role is not permitted to make this decision."""
    E_DEC_004 = "E-DEC-004"
    """The idempotency key was already used with a different payload."""


class ErrorMeta(BaseModel):
    """HTTP/retry metadata for one `ErrorCode`. Producer: this module (static). Consumer: API
    error responses (Rishith's routers)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str = "0.1.0"
    code: ErrorCode
    message: str
    http_status: int
    retryable: bool


ERROR_CATALOGUE: dict[ErrorCode, ErrorMeta] = {
    ErrorCode.E_DEC_001: ErrorMeta(
        code=ErrorCode.E_DEC_001,
        message="This decision references a case/proposal/CAM version that is no longer current.",
        http_status=409,
        retryable=False,
    ),
    ErrorCode.E_DEC_002: ErrorMeta(
        code=ErrorCode.E_DEC_002,
        message="An open critical objection blocks this decision.",
        http_status=409,
        retryable=False,
    ),
    ErrorCode.E_DEC_003: ErrorMeta(
        code=ErrorCode.E_DEC_003,
        message="This role is not permitted to make this decision.",
        http_status=403,
        retryable=False,
    ),
    ErrorCode.E_DEC_004: ErrorMeta(
        code=ErrorCode.E_DEC_004,
        message="This idempotency key was already used with a different payload.",
        http_status=409,
        retryable=False,
    ),
}
