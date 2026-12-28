"""The error envelope and the exception handlers that make EVERY error use it.

Owner: Rishith.
Shape: {"error": {"code", "message", "retryable", "request_id", "details"}}.
The code table below MIRRORS `saakshya.contracts.errors.ERROR_CATALOGUE` (contracts 0.2.5): same codes,
HTTP statuses and retryable flags (test T-API-29 fails on any drift); only the user-facing sentences are local.
No raw exception text, stack trace, secret or document content ever reaches a response.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Final, cast

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from saakshya.api.schemas import ErrorBody, ErrorCode, ErrorEnvelope


@dataclass(frozen=True)
class ErrorSpec:
    http_status: int
    retryable: bool
    message: str


API_ERRORS: Final[Mapping[str, ErrorSpec]] = MappingProxyType(
    {
        "E-AUTH-001": ErrorSpec(401, False, "Invalid username or password."),
        "E-AUTH-002": ErrorSpec(401, False, "Your session has expired. Please sign in again."),
        "E-AUTH-003": ErrorSpec(403, False, "Your role is not allowed to do this."),
        "E-AUTH-004": ErrorSpec(401, False, "You are not signed in."),
        "E-AUTH-005": ErrorSpec(429, True, "Too many failed sign-in attempts. Try again later."),
        "E-AUTH-006": ErrorSpec(403, False, "This account is disabled."),
        "E-API-001": ErrorSpec(413, False, "The request is too large."),
        "E-API-002": ErrorSpec(422, False, "The request is not valid."),
        "E-API-003": ErrorSpec(
            409, False, "This request key was already used for a different request."
        ),
        "E-API-004": ErrorSpec(429, True, "Too many requests. Try again later."),
        "E-API-005": ErrorSpec(404, False, "Not found."),
        "E-API-006": ErrorSpec(405, False, "This method is not allowed here."),
        "E-API-007": ErrorSpec(428, False, "An Idempotency-Key header is required."),
        "E-API-008": ErrorSpec(
            409, False, "This action is not allowed in the case's current state."
        ),
        "E-API-009": ErrorSpec(409, False, "This username is already taken."),
        "E-DEC-001": ErrorSpec(
            409, False, "The case changed since you opened it. Reload and review again."
        ),
        "E-DEC-002": ErrorSpec(409, False, "An open objection blocks approval."),
        "E-DEC-003": ErrorSpec(403, False, "Only an officer or admin can decide."),
        "E-DEC-004": ErrorSpec(
            409, False, "This decision key was already used for a different decision."
        ),
        "E-DEC-005": ErrorSpec(409, False, "This objection cannot be answered."),
        "E-DEC-006": ErrorSpec(
            409, False, "A failing or unknown hard policy rule blocks approval."
        ),
        "E-DEC-007": ErrorSpec(
            409, False, "Approving after an answered objection requires a written reason."
        ),
        "E-DEC-008": ErrorSpec(
            403,
            False,
            "The officer who opened this case cannot approve it. Another officer must approve it.",
        ),
        "E-SYS-001": ErrorSpec(500, True, "Something went wrong on the server."),
        "E-SYS-002": ErrorSpec(503, True, "The service is not ready yet."),
        "E-SYS-003": ErrorSpec(
            500, False, "Stored data could not be read under the current schema."
        ),
        # E-UPL-*/E-ING-* (contracts 0.2.3, CCR-001 items 10/13). Codes, statuses and
        # retryable flags mirror ERROR_CATALOGUE; the wording below was reviewed on 4 Dec
        # against the meanings in CCR-001 and docs/architecture/ingestion/ingestion.md.
        # E-ING-* never come back as an HTTP error: they are shown on a document's status.
        "E-UPL-001": ErrorSpec(
            404, False, "This upload was not found or has expired. Start the upload again."
        ),
        "E-UPL-002": ErrorSpec(415, False, "This file is not a PDF. Upload the document as a PDF."),
        "E-UPL-003": ErrorSpec(
            422, False, "This PDF is password-protected and the password is missing or wrong."
        ),
        "E-UPL-004": ErrorSpec(
            422, False, "This file is damaged or incomplete and could not be read."
        ),
        "E-UPL-005": ErrorSpec(413, False, "This file is larger than the upload limit."),
        "E-UPL-006": ErrorSpec(
            409, False, "The file that arrived does not match the file that was sent."
        ),
        "E-UPL-007": ErrorSpec(422, False, "This file is empty."),
        "E-UPL-008": ErrorSpec(
            409, False, "Part of this upload was already sent with different content."
        ),
        "E-UPL-009": ErrorSpec(429, False, "Too many wrong passwords for this file."),
        "E-UPL-010": ErrorSpec(
            409,
            False,
            "This file's short id matches another file in this case. Re-save the file and "
            "upload it again.",
        ),
        "E-ING-001": ErrorSpec(422, False, "Reading this document took too long and was stopped."),
        "E-ING-002": ErrorSpec(
            422, False, "Reading this document needed too much memory and was stopped."
        ),
        "E-ING-003": ErrorSpec(422, False, "The document reader stopped unexpectedly."),
        "E-ING-004": ErrorSpec(422, False, "The layout of this document is not supported."),
        "E-ING-005": ErrorSpec(
            422, False, "This file's internal structure could not be read safely."
        ),
        "E-ING-006": ErrorSpec(
            422, False, "This document has more rows or statements than can be read."
        ),
        "E-ING-007": ErrorSpec(
            422, False, "This document is not in Indian rupees (INR), which is not supported."
        ),
        "E-ING-008": ErrorSpec(
            422, False, "Some values in this document are ambiguous and were not used."
        ),
        "E-ING-009": ErrorSpec(422, False, "Some figures in this document contradict each other."),
        "E-ING-010": ErrorSpec(422, False, "Some fields in this document have invalid values."),
        "E-ING-011": ErrorSpec(422, False, "Some text in this document could not be read."),
        "E-ING-012": ErrorSpec(
            422, False, "This document's account does not match one already recorded."
        ),
        # E-LLM-*/E-POL-* (contracts 0.2.4, CCR-002 item 9). Codes, statuses and retryable
        # flags mirror ERROR_CATALOGUE; wording reviewed on 4 Dec. Never raised over HTTP
        # today: a failed run or a bad policy file carries them.
        "E-LLM-001": ErrorSpec(503, True, "The language model service could not be reached."),
        "E-LLM-002": ErrorSpec(504, True, "The language model service did not answer in time."),
        "E-LLM-003": ErrorSpec(500, False, "The configured language model is not installed."),
        "E-LLM-004": ErrorSpec(
            500, False, "The language model's answer was not in the expected format."
        ),
        "E-LLM-005": ErrorSpec(500, False, "This step went over its language model token budget."),
        "E-LLM-006": ErrorSpec(500, False, "The language model returned an empty answer."),
        "E-LLM-007": ErrorSpec(500, False, "The input is too long for the language model."),
        "E-LLM-008": ErrorSpec(500, False, "The prompt for the language model is not valid."),
        "E-POL-001": ErrorSpec(500, False, "The lending policy file is not valid."),
        "E-POL-002": ErrorSpec(500, False, "The lending policy file uses a rule id twice."),
        "E-POL-003": ErrorSpec(
            500, False, "A lending policy rule refers to a fact the system does not know."
        ),
        "E-POL-004": ErrorSpec(
            500, False, "A lending policy rule has a threshold range that no value can meet."
        ),
        "E-POL-005": ErrorSpec(
            500, False, "A lending policy rule uses an operator that does not fit its value type."
        ),
        "E-POL-006": ErrorSpec(
            500, False, "A hard lending policy rule must fail when its fact is unknown."
        ),
        "E-POL-007": ErrorSpec(
            500, False, "The lending policy file is over a size or rule-count limit."
        ),
        "E-POL-008": ErrorSpec(500, False, "A lending policy rule names an unknown section."),
    }
)

_STATUS_TO_CODE: Final[Mapping[int, str]] = MappingProxyType(
    {
        401: "E-AUTH-004",
        403: "E-AUTH-003",
        404: "E-API-005",
        405: "E-API-006",
        413: "E-API-001",
        429: "E-API-004",
    }
)
_MAX_DETAIL_FIELDS: Final = 20
_MAX_LOC_PART_CHARS: Final = 40


def error_responses(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses=` entries: each listed status documents the error envelope."""
    return {status: {"model": ErrorEnvelope} for status in statuses}


class ApiError(Exception):
    """Raise from a router or dependency to return a catalogue error. Unknown codes fail loudly."""

    def __init__(self, code: str, details: Mapping[str, str] | None = None) -> None:
        if code not in API_ERRORS:
            raise KeyError(f"unknown API error code {code}")
        super().__init__(code)
        self.code = code
        self.details: dict[str, str] = dict(details or {})


def error_response(
    code: str,
    request_id: str,
    details: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the envelope response for a catalogue code."""
    spec = API_ERRORS[code]
    body = ErrorEnvelope(
        error=ErrorBody(
            code=cast("ErrorCode", code),  # membership in API_ERRORS checked above (T-API-28)
            message=spec.message,
            retryable=spec.retryable,
            request_id=request_id,
            details=dict(details or {}),
        )
    )
    return JSONResponse(
        status_code=spec.http_status, content=body.model_dump(), headers=dict(headers or {})
    )


def _request_id(request: Request) -> str:
    rid = getattr(request.state, "request_id", None)
    return rid if isinstance(rid, str) else "unknown"


def _code_for_status(status: int) -> str:
    if status in _STATUS_TO_CODE:
        return _STATUS_TO_CODE[status]
    return "E-SYS-001" if status >= 500 else "E-API-002"


def _validation_fields(exc: RequestValidationError) -> str:
    """Field locations only (e.g. "body.reason_text"); never the submitted values."""
    parts: list[str] = []
    for err in exc.errors()[:_MAX_DETAIL_FIELDS]:
        loc = err.get("loc", ())
        parts.append(".".join(str(p)[:_MAX_LOC_PART_CHARS] for p in loc))
    return ",".join(parts)


async def _handle_api_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, ApiError)
    return error_response(exc.code, _request_id(request), exc.details)


async def _handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)
    allow = (exc.headers or {}).get("Allow")
    return error_response(
        _code_for_status(exc.status_code),
        _request_id(request),
        headers={"Allow": allow} if allow else None,
    )


async def _handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return error_response("E-API-002", _request_id(request), {"fields": _validation_fields(exc)})


def register_exception_handlers(app: FastAPI) -> None:
    """Route every handled error type through the envelope. Unhandled exceptions are caught by the
    request-context middleware in app.py, so they also get the envelope and the request id header."""
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
