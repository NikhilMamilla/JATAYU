"""T-UPL-03..05: chunks (W3-HK-02 part 2). Codes are literals; a chunk is judged by its exact length and hash."""

from __future__ import annotations

import hashlib
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
)

from saakshya.contracts.enums import DocType
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
CHUNK = 10  # a tiny chunk size, so the tests are small and exact


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def rig(data: bytes, chunk: int = CHUNK):  # type: ignore[no-untyped-def]
    sessions, clock = MemorySessions(), MutableClock()
    service = UploadService(
        sessions=sessions,
        directory=MemoryDirectory(),
        originals=MemoryOriginals(),
        audit=RecordingAudit(),
        clock=clock,
        chunk_bytes=chunk,
    )
    session = service.create_session(
        case_id=CASE,
        slot=DocType.BANK_STATEMENT,
        expected_size_bytes=len(data),
        expected_sha256=sha(data),
        actor_user_id="user-1",
    )
    pieces = [data[i : i + chunk] for i in range(0, len(data), chunk)]
    return service, sessions, clock, session, pieces


DATA = bytes(range(25))  # 25 bytes: chunks of 10, 10 and 5


def test_upl_20_chunks_in_any_order_are_stored_and_listed_sorted() -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    assert session.chunk_count == 3 and [len(p) for p in pieces] == [10, 10, 5]
    for index in (2, 0, 1):
        ack = service.accept_chunk(session.session_id, index, pieces[index], sha(pieces[index]))
        assert (ack.accepted, ack.index, ack.chunk_sha256, ack.error_code) == (
            True,
            index,
            sha(pieces[index]),
            None,
        )
    assert service.get_session(session.session_id).chunks_received == (0, 1, 2)
    assert [sessions.get_chunk(session.session_id, i) for i in range(3)] == pieces


def test_upl_21_the_same_chunk_again_is_an_idempotent_success_that_changes_nothing() -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    first = service.accept_chunk(session.session_id, 1, pieces[1], sha(pieces[1]))
    snapshot = (dict(sessions.chunks), sessions.sessions[session.session_id])
    again = service.accept_chunk(session.session_id, 1, pieces[1], sha(pieces[1]))
    assert again == first
    assert (dict(sessions.chunks), sessions.sessions[session.session_id]) == snapshot


def test_upl_22_different_bytes_for_a_stored_index_are_e_upl_008_and_the_first_bytes_are_kept() -> (
    None
):
    service, sessions, _clock, session, pieces = rig(DATA)
    service.accept_chunk(session.session_id, 0, pieces[0], sha(pieces[0]))
    other = bytes(reversed(pieces[0]))
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(
            session.session_id, 0, other, sha(other)
        )  # a valid chunk with a valid hash, but not the first
    assert caught.value.code == "E-UPL-008" and caught.value.details == {"index": 0}
    assert sessions.get_chunk(session.session_id, 0) == pieces[0]


def test_upl_23_a_declared_hash_that_does_not_match_is_e_upl_006_and_nothing_is_stored() -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, 0, pieces[0], sha(b"something else"))
    assert caught.value.code == "E-UPL-006" and sessions.chunks == {}
    assert service.get_session(session.session_id).chunks_received == ()


@pytest.mark.parametrize(("index", "cut"), [(0, 1), (0, 9), (1, 5), (2, 4)])
def test_upl_24_a_short_chunk_is_e_upl_006_even_with_a_matching_hash(index: int, cut: int) -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    short = pieces[index][:cut]
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, index, short, sha(short))
    assert caught.value.code == "E-UPL-006" and sessions.chunks == {}


def test_upl_25_an_empty_chunk_is_e_upl_006() -> None:
    service, _sessions, _clock, session, _pieces = rig(DATA)
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, 0, b"", sha(b""))
    assert caught.value.code == "E-UPL-006"


@pytest.mark.parametrize(("index", "extra"), [(0, 1), (1, 7), (2, 1), (2, 100)])
def test_upl_26_a_chunk_longer_than_its_slot_is_too_large_and_the_total_can_never_pass_the_declared_size(
    index: int, extra: int
) -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    big = pieces[index] + bytes(extra)
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, index, big, sha(big))
    assert caught.value.code == "E-UPL-005" and sessions.chunks == {}


@pytest.mark.parametrize("index", [-1, 3, 4, 10**9])
def test_upl_27_an_index_outside_the_session_is_refused(index: int) -> None:
    service, sessions, _clock, session, pieces = rig(DATA)
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, index, pieces[0], sha(pieces[0]))
    assert caught.value.code == "E-UPL-008" and sessions.chunks == {}


def test_upl_28_a_chunk_for_an_unknown_or_expired_session_is_e_upl_001() -> None:
    service, sessions, clock, session, pieces = rig(DATA)
    with pytest.raises(UploadError) as unknown:
        service.accept_chunk("UPL-nope", 0, pieces[0], sha(pieces[0]))
    assert unknown.value.code == "E-UPL-001"
    clock.advance(hours=24)
    with pytest.raises(UploadError) as expired:
        service.accept_chunk(session.session_id, 0, pieces[0], sha(pieces[0]))
    assert expired.value.code == "E-UPL-001" and sessions.chunks == {}


@pytest.mark.parametrize("state", ["ASSEMBLED", "VERIFIED", "REJECTED"])
def test_upl_29_a_session_that_is_no_longer_open_takes_no_chunk(state: str) -> None:
    from dataclasses import replace

    service, sessions, _clock, session, pieces = rig(DATA)
    stored = sessions.sessions[session.session_id]
    sessions.save(replace(stored, session=stored.session.model_copy(update={"state": state})))
    with pytest.raises(UploadError) as caught:
        service.accept_chunk(session.session_id, 0, pieces[0], sha(pieces[0]))
    assert caught.value.code == "E-UPL-001"


@pytest.mark.parametrize("bad", ["", "abc", "A" * 64, "g" * 64])
def test_upl_30_a_malformed_declared_hash_is_a_programming_error_the_router_validates_first(
    bad: str,
) -> None:
    service, _sessions, _clock, session, pieces = rig(DATA)
    with pytest.raises(ValueError, match="sha256"):
        service.accept_chunk(session.session_id, 0, pieces[0], bad)


@settings(max_examples=60, deadline=None)
@given(
    st.binary(min_size=1, max_size=400),
    st.integers(min_value=1, max_value=64),
    st.randoms(use_true_random=False),
)
def test_upl_31_any_split_in_any_order_stores_the_same_bytes(
    data: bytes, chunk: int, rnd: random.Random
) -> None:
    service, sessions, _clock, session, pieces = rig(data, chunk)
    order = list(range(len(pieces)))
    rnd.shuffle(order)
    for index in order:
        service.accept_chunk(session.session_id, index, pieces[index], sha(pieces[index]))
    assert service.get_session(session.session_id).chunks_received == tuple(range(len(pieces)))
    stored = b"".join(sessions.get_chunk(session.session_id, i) or b"" for i in range(len(pieces)))
    assert stored == data and sha(stored) == sha(data)
