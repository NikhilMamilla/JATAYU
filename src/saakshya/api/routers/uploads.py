"""Chunked document upload: sessions, chunks, finalise, password. Owner: Hansika.

Thin router over `saakshya.ingestion.upload.UploadService` (found at `app.state.upload_service`; 503
E-SYS-002 when none is configured, the same fail-closed rule as the other services). Officer and admin only.

Body limits are ours: the JSON body limit of the middleware does not apply under `/api/v1/uploads`, so every
body is read here with a hard cap, counted as it streams (never trusting Content-Length alone):
- a chunk: at most the session's chunk size (anything longer is E-UPL-005 without reading on);
- the two small JSON bodies: at most `_JSON_MAX_BYTES`.

Errors: `UploadError` becomes `ApiError` with the same code and its numbers-and-ids-only details. No error,
and no log, ever carries file bytes, a hash from the client, or a password.
"""

from __future__ import annotations

from typing import Annotated, Any, Final

from anyio import to_thread
from fastapi import APIRouter, Depends, Header, Path, Request, status
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from saakshya.api.auth import DeciderDep
from saakshya.api.deps import RUN_STARTABLE, RequestIdDep, Services, ServicesDep
from saakshya.api.errors import ApiError, error_responses
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.contracts.ports import UploadChunkAck, UploadSession
from saakshya.ingestion.slots import BankSlot
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import Finalised, UploadService
from saakshya.store.lifecycle import PapersClosedError

router = APIRouter(prefix="/api/v1/uploads", tags=["uploads"])

_JSON_MAX_BYTES: Final = 4096
_ID = r"^[A-Za-z0-9-]{1,64}$"
SessionIdPath = Annotated[str, Path(pattern=_ID)]
IndexPath = Annotated[int, Path(ge=0, le=1_000_000)]
ChunkHashHeader = Annotated[str, Header(alias="X-Chunk-SHA256")]
_ERRORS = error_responses(401, 403, 404, 409, 413, 422, 429, 503)


class BankSlotBody(BaseModel):
    """What the officer states about a bank statement. The values are checked by `BankSlot.parse` (the contract's
    role and account-type values, a bank IFSC, a holder of 1 to 100 printable ASCII characters)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    role: str = Field(max_length=32)
    account_type: str = Field(max_length=32)
    holder: str = Field(max_length=100)
    bank_ifsc: str = Field(max_length=11)


class CreateUploadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    case_id: str = Field(pattern=_ID)
    slot: DocType
    expected_size_bytes: int = Field(ge=1, strict=True)
    expected_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bank_slot: BankSlotBody | None = None
    """Only for a `BANK_STATEMENT` slot: the holder's role, the account type, the holder and the bank's IFSC."""


class PasswordRequest(BaseModel):
    """The password lives in a `SecretStr`, so a repr or a log line shows stars, never the value."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    password: SecretStr = Field(max_length=256)


class FinalisedView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    document: Document
    duplicate: bool
    session: UploadSession


def get_upload_service(request: Request) -> UploadService:
    service: UploadService | None = getattr(request.app.state, "upload_service", None)
    if service is None:
        raise ApiError("E-SYS-002")
    return service


ServiceDep = Annotated[UploadService, Depends(get_upload_service)]


async def _call[R](function: Any, *args: Any, **kwargs: Any) -> R:
    """Run a blocking service call off the event loop (finalise starts a child process) and turn an
    `UploadError` into the API's error envelope."""
    try:
        result: R = await to_thread.run_sync(lambda: function(*args, **kwargs))
    except UploadError as exc:
        raise ApiError(exc.code, {key: str(value) for key, value in exc.details.items()}) from None
    except PapersClosedError as exc:  # a run started while the file was being checked
        raise ApiError("E-API-008", {"status": exc.status.value}) from None
    return result


async def _takes_papers(services: Services, case_id: str) -> None:
    """A paper may be added only while a run may still start: what the officer decided on, or is reading now, stays
    the set of papers that was analysed."""
    case = await to_thread.run_sync(services.get_case, case_id)
    if case is not None and case.status not in RUN_STARTABLE:
        raise ApiError("E-API-008", {"status": case.status.value})


async def _read_capped(request: Request, limit: int) -> bytes | None:
    """The request body, or None as soon as it is longer than `limit`."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > limit:
        return None
    body = bytearray()
    async for part in request.stream():
        body += part
        if len(body) > limit:
            return None
    return bytes(body)


async def _json_body[T: BaseModel](request: Request, model: type[T]) -> T:
    body = await _read_capped(request, _JSON_MAX_BYTES)
    if body is None:
        raise ApiError("E-API-001")
    try:
        return model.model_validate_json(body)
    except ValidationError as exc:
        fields = ",".join(sorted({str(error["loc"][0]) for error in exc.errors() if error["loc"]}))
        raise ApiError("E-API-002", {"fields": f"body.{fields}" if fields else "body"}) from None


@router.post(
    "", response_model=UploadSession, status_code=status.HTTP_201_CREATED, responses=_ERRORS
)
async def create_upload(
    request: Request, user: DeciderDep, service: ServiceDep, services: ServicesDep
) -> UploadSession:
    body = await _json_body(request, CreateUploadRequest)
    await _takes_papers(services, body.case_id)
    bank_slot: BankSlot | None = None
    if body.bank_slot is not None:
        try:
            if body.slot is not DocType.BANK_STATEMENT:
                raise ValueError("a bank slot belongs to a bank statement")
            bank_slot = BankSlot.parse(
                role=body.bank_slot.role,
                account_type=body.bank_slot.account_type,
                holder=body.bank_slot.holder,
                bank_ifsc=body.bank_slot.bank_ifsc,
            )
        except ValueError:
            raise ApiError("E-API-002", {"fields": "body.bank_slot"}) from None
    session: UploadSession = await _call(
        service.create_session,
        case_id=body.case_id,
        slot=body.slot,
        expected_size_bytes=body.expected_size_bytes,
        expected_sha256=body.expected_sha256,
        actor_user_id=user.user_id,
        bank_slot=bank_slot,
    )
    return session


@router.get("/{session_id}", response_model=UploadSession, responses=_ERRORS)
async def get_upload(
    session_id: SessionIdPath, user: DeciderDep, service: ServiceDep
) -> UploadSession:
    session: UploadSession = await _call(service.get_session, session_id)
    return session


@router.put("/{session_id}/chunks/{index}", response_model=UploadChunkAck, responses=_ERRORS)
async def put_chunk(
    session_id: SessionIdPath,
    index: IndexPath,
    request: Request,
    chunk_sha256: ChunkHashHeader,
    user: DeciderDep,
    service: ServiceDep,
) -> UploadChunkAck:
    """The raw bytes of one chunk as the body, its SHA-256 (64 lowercase hex) in `X-Chunk-SHA256`."""
    session: UploadSession = await _call(service.get_session, session_id)
    data = await _read_capped(request, session.chunk_size_bytes)
    if data is None:
        raise ApiError("E-UPL-005")
    ack: UploadChunkAck = await _call(service.accept_chunk, session_id, index, data, chunk_sha256)
    return ack


@router.post("/{session_id}/finalise", response_model=FinalisedView, responses=_ERRORS)
async def finalise_upload(
    session_id: SessionIdPath,
    user: DeciderDep,
    service: ServiceDep,
    services: ServicesDep,
    request_id: RequestIdDep,
) -> FinalisedView:
    session: UploadSession = await _call(service.get_session, session_id)
    await _takes_papers(services, session.case_id)
    done: Finalised = await _call(
        service.finalise, session_id, actor_user_id=user.user_id, request_id=request_id
    )
    return FinalisedView(document=done.document, duplicate=done.duplicate, session=done.session)


@router.post("/{session_id}/password", response_model=FinalisedView, responses=_ERRORS)
async def submit_password(
    session_id: SessionIdPath,
    request: Request,
    user: DeciderDep,
    service: ServiceDep,
    services: ServicesDep,
    request_id: RequestIdDep,
) -> FinalisedView:
    body = await _json_body(request, PasswordRequest)
    session: UploadSession = await _call(service.get_session, session_id)
    await _takes_papers(services, session.case_id)
    done: Finalised = await _call(
        service.submit_password,
        session_id,
        body.password.get_secret_value(),
        actor_user_id=user.user_id,
        request_id=request_id,
    )
    return FinalisedView(document=done.document, duplicate=done.duplicate, session=done.session)
