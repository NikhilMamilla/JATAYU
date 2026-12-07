"""T-UPL-01..: upload sessions (W3-HK-02 part 1). Codes are written out as literals, not read from the catalogue."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
import yaml
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
)

from saakshya.contracts.enums import DocType
from saakshya.ingestion.upload import service as service_module
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
SHA = hashlib.sha256(b"synthetic").hexdigest()
CONFIG = Path(__file__).resolve().parents[3] / "config" / "app.yaml"


def build(**kw: object) -> tuple[UploadService, MemorySessions, MutableClock]:
    sessions, clock = MemorySessions(), MutableClock()
    service = UploadService(
        sessions=sessions,
        directory=MemoryDirectory(),
        originals=MemoryOriginals(),
        audit=RecordingAudit(),
        clock=clock,
        **kw,  # type: ignore[arg-type]
    )
    return service, sessions, clock


def open_session(service: UploadService, size: int = 12_000_000, sha: str = SHA) -> str:
    return service.create_session(
        case_id=CASE,
        slot=DocType.BANK_STATEMENT,
        expected_size_bytes=size,
        expected_sha256=sha,
        actor_user_id="user-1",
    ).session_id


def test_upl_01_a_session_is_created_open_with_the_right_chunk_count_and_a_24_hour_life() -> None:
    service, sessions, clock = build()
    session = service.create_session(
        case_id=CASE,
        slot=DocType.BANK_STATEMENT,
        expected_size_bytes=12_000_000,
        expected_sha256=SHA,
        actor_user_id="user-1",
    )
    assert (session.state, session.chunks_received) == ("OPEN", ())
    assert (
        session.chunk_size_bytes == 5_242_880 and session.chunk_count == 3
    )  # ceil(12,000,000 / 5,242,880)
    assert session.expires_at - session.created_at == __import__("datetime").timedelta(hours=24)
    assert session.created_at == clock.now() and (session.case_id, session.slot) == (
        CASE,
        DocType.BANK_STATEMENT,
    )
    stored = sessions.get(session.session_id)
    assert stored is not None and stored.actor_user_id == "user-1" and stored.wrong_passwords == 0
    assert re.fullmatch(r"UPL-[0-9a-f]{24}", session.session_id)


def test_upl_02_session_ids_are_unique_and_can_be_injected_for_tests() -> None:
    service, _, _ = build()
    assert len({open_session(service) for _ in range(50)}) == 50
    service, _, _ = build(new_session_id=lambda: "UPL-fixed")
    assert open_session(service) == "UPL-fixed"


@pytest.mark.parametrize(
    ("size", "chunks"), [(1, 1), (5_242_880, 1), (5_242_881, 2), (26_214_400, 5)]
)
def test_upl_03_the_chunk_count_is_the_ceiling_of_size_over_chunk_size(
    size: int, chunks: int
) -> None:
    service, _, _ = build()
    assert service.get_session(open_session(service, size)).chunk_count == chunks


@pytest.mark.parametrize(
    ("size", "code"), [(0, "E-UPL-007"), (-5, "E-UPL-007"), (26_214_401, "E-UPL-005")]
)
def test_upl_04_a_declared_size_that_is_empty_or_too_large_is_refused_before_anything_is_stored(
    size: int, code: str
) -> None:
    service, sessions, _ = build()
    with pytest.raises(UploadError) as caught:
        open_session(service, size)
    assert caught.value.code == code and sessions.sessions == {}


def test_upl_05_the_largest_allowed_size_is_accepted() -> None:
    service, _, _ = build()
    assert open_session(service, IngestLimits().max_file_bytes)  # exactly 25 MiB


@pytest.mark.parametrize("bad", ["", "abc", SHA.upper(), SHA[:63], SHA + "0", "g" * 64])
def test_upl_06_a_malformed_declared_hash_is_a_programming_error_the_router_validates_first(
    bad: str,
) -> None:
    service, _, _ = build()
    with pytest.raises(ValueError, match="sha256"):
        open_session(service, 100, bad)


def test_upl_07_an_unknown_session_is_e_upl_001() -> None:
    service, _, _ = build()
    for session_id in ("UPL-nope", "", "x" * 300):
        with pytest.raises(UploadError) as caught:
            service.get_session(session_id)
        assert caught.value.code == "E-UPL-001" and not caught.value.retryable


def test_upl_08_a_session_expires_exactly_at_its_ttl_and_stays_expired() -> None:
    service, sessions, clock = build()
    session_id = open_session(service)
    clock.advance(hours=23, minutes=59, seconds=59)
    assert service.get_session(session_id).state == "OPEN"
    sessions.put_chunk(session_id, 0, b"bytes")
    clock.advance(seconds=1)  # now == expires_at
    with pytest.raises(UploadError) as caught:
        service.get_session(session_id)
    assert caught.value.code == "E-UPL-001"
    assert sessions.sessions[session_id].session.state == "EXPIRED"
    assert sessions.get_chunk(session_id, 0) is None  # an expired upload leaves no bytes behind
    clock.advance(hours=1)
    with pytest.raises(UploadError):
        service.get_session(session_id)  # and it stays expired


def test_upl_09_the_defaults_equal_config_app_yaml() -> None:
    ingestion = yaml.safe_load(CONFIG.read_text(encoding="utf-8"))["ingestion"]
    assert (ingestion["upload_chunk_bytes"], ingestion["upload_session_ttl_h"]) == (5_242_880, 24)
    assert ingestion["upload_chunk_bytes"] == service_module.DEFAULT_CHUNK_BYTES
    assert ingestion["upload_session_ttl_h"] == service_module.DEFAULT_SESSION_TTL_H


@pytest.mark.parametrize("bad", [{"chunk_bytes": 0}, {"session_ttl_h": 0}, {"chunk_bytes": -1}])
def test_upl_10_a_bad_setting_is_a_configuration_error(bad: dict[str, int]) -> None:
    with pytest.raises(ValueError):
        build(**bad)


def test_upl_11_upload_error_carries_only_upl_codes_and_never_a_message() -> None:
    error = UploadError("E-UPL-006", {"index": 2})
    # no E-UPL code is retryable in the frozen catalogue (CCR-001 A.5), E-UPL-006 included
    assert (str(error), error.code, error.retryable) == ("E-UPL-006", "E-UPL-006", False)
    assert error.details == {"index": 2}
    assert not any(UploadError(f"E-UPL-{n:03d}").retryable for n in range(1, 11))
    with pytest.raises(ValueError):
        UploadError("E-ING-001")
    with pytest.raises(KeyError):
        UploadError("E-UPL-999")
