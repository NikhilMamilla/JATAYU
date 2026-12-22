"""T-UPL-05..: finalise (W3-HK-02 part 3). Codes are literals. PDFs are generated; nothing is committed."""

from __future__ import annotations

import hashlib
import sys

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.hostile_pdfs import bomb_pdf
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
    doc_id_of,
    failing_runner,
    in_process_runner,
)

from saakshya.contracts.audit import AuditAction
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
ACTOR = "user-1"
REQ = "req-0001"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Rig:
    def __init__(
        self,
        *,
        chunk: int = 1024,
        limits: IngestLimits | None = None,
        runner=in_process_runner,  # type: ignore[no-untyped-def]
        existing: tuple[Document, ...] = (),
    ) -> None:
        self.sessions, self.originals = MemorySessions(), MemoryOriginals()
        self.directory, self.audit, self.clock = (
            MemoryDirectory(existing),
            RecordingAudit(),
            MutableClock(),
        )
        self.chunk = chunk
        self.service = UploadService(
            sessions=self.sessions,
            directory=self.directory,
            originals=self.originals,
            audit=self.audit,
            clock=self.clock,
            limits=limits,
            chunk_bytes=chunk,
            runner=runner,
        )

    def open(
        self,
        data: bytes,
        *,
        declared: str | None = None,
        case: str = CASE,
        slot: DocType = DocType.BANK_STATEMENT,
    ) -> str:
        return self.service.create_session(
            case_id=case,
            slot=slot,
            expected_size_bytes=len(data),
            expected_sha256=declared or sha(data),
            actor_user_id=ACTOR,
        ).session_id

    def send(self, session_id: str, data: bytes, only: set[int] | None = None) -> None:
        for index in range(0, (len(data) + self.chunk - 1) // self.chunk):
            if only is None or index in only:
                piece = data[index * self.chunk : (index + 1) * self.chunk]
                self.service.accept_chunk(session_id, index, piece, sha(piece))

    def finalise(self, session_id: str):  # type: ignore[no-untyped-def]
        return self.service.finalise(session_id, actor_user_id=ACTOR, request_id=REQ)

    def upload(self, data: bytes, **kw):  # type: ignore[no-untyped-def]
        session_id = self.open(data, **kw)
        self.send(session_id, data)
        return session_id, self.finalise(session_id)


PDF = make_pdf(pages=3)


def test_upl_40_a_good_pdf_is_assembled_checked_stored_and_registered() -> None:
    rig = Rig()
    assert len(PDF) > 1024  # several chunks
    session_id, done = rig.upload(PDF)
    document = done.document
    assert (document.sha256, document.doc_type, document.page_count, document.size_bytes) == (
        sha(PDF),
        DocType.BANK_STATEMENT,
        3,
        len(PDF),
    )
    assert document.doc_id == doc_id_of(CASE, sha(PDF)) and done.duplicate is False
    assert (
        done.session.state == "VERIFIED"
        and rig.sessions.sessions[session_id].doc_id == document.doc_id
    )
    assert rig.originals.files == {
        (CASE, sha(PDF)): PDF
    }  # stored as uploaded, by hash, never by a name
    assert rig.directory.registered == [(document.doc_id, REQ)]
    assert not any(k[0] == session_id for k in rig.sessions.chunks)  # the chunk bytes are gone
    assert (
        rig.audit.records == []
    )  # a registration is audited by the store, a rejection by this service


def test_upl_41_a_repeated_finalise_returns_the_same_document_and_does_nothing_more() -> None:
    rig = Rig()
    session_id, first = rig.upload(PDF)
    puts, registered = rig.originals.puts, list(rig.directory.registered)
    again = rig.finalise(session_id)
    assert again.document == first.document
    assert (rig.originals.puts, rig.directory.registered) == (puts, registered)


def test_upl_42_missing_chunks_are_named_and_the_upload_can_be_completed() -> None:
    rig = Rig()
    session_id = rig.open(PDF)
    rig.send(session_id, PDF, only={0, 2})
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-006" and caught.value.details == {"missing": "1"}
    assert (
        rig.sessions.sessions[session_id].session.state == "OPEN" and rig.directory.registered == []
    )
    rig.send(session_id, PDF, only={1})
    assert rig.finalise(session_id).document.sha256 == sha(PDF)


def test_upl_43_a_whole_file_hash_that_differs_from_the_declared_one_ends_the_upload() -> None:
    rig = Rig()
    session_id = rig.open(PDF, declared=sha(b"another file"))
    rig.send(session_id, PDF)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-006"
    assert rig.sessions.sessions[session_id].session.state == "REJECTED"
    assert rig.originals.files == {} and rig.directory.registered == []
    assert [(r.action, r.error_code, r.subject_ref) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_REJECTED, "E-UPL-006", session_id)
    ]
    with pytest.raises(UploadError) as after:
        rig.service.accept_chunk(session_id, 0, PDF[:1024], sha(PDF[:1024]))
    assert after.value.code == "E-UPL-001"  # a dead session takes nothing more


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (b"this is not a pdf at all, just text" * 40, "E-UPL-002"),
        (b"\x89PNG\r\n\x1a\n" + bytes(2000), "E-UPL-002"),
        (PDF[: len(PDF) // 2], "E-UPL-004"),  # truncated: no %%EOF
        (b"%PDF-1.4\n" + bytes(2000) + b"%%EOF", "E-UPL-004"),  # looks like a PDF, is not one
    ],
)
def test_upl_44_a_file_that_is_not_a_readable_pdf_is_rejected_and_nothing_is_stored(
    data: bytes, code: str
) -> None:
    rig = Rig()
    session_id = rig.open(data)
    rig.send(session_id, data)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == code
    assert (
        rig.originals.files == {}
        and rig.directory.registered == []
        and rig.directory.documents == []
    )
    assert rig.sessions.sessions[session_id].session.state == "REJECTED"
    assert [(r.action, r.error_code) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_REJECTED, code)
    ]
    assert rig.audit.records[0].actor_user_id == ACTOR and rig.audit.records[0].request_id == REQ


def test_upl_45_more_pages_than_the_limit_is_too_large() -> None:
    rig = Rig(limits=IngestLimits(max_pages=2))
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-005" and rig.originals.files == {}


def test_upl_46_an_encrypted_pdf_is_stored_as_uploaded_and_asks_for_a_password() -> None:
    encrypted = make_pdf(
        pages=2, encrypt_password=synthetic_key("finalise")
    )  # ggignore: a made-up value for a generated test PDF
    rig = Rig()
    session_id = rig.open(encrypted)
    rig.send(session_id, encrypted)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-003"
    assert rig.originals.files == {
        (CASE, sha(encrypted)): encrypted
    }  # the original, still encrypted
    assert rig.sessions.sessions[session_id].session.state == "ASSEMBLED"
    assert rig.directory.registered == [] and rig.audit.records == []
    with pytest.raises(UploadError) as again:
        rig.finalise(session_id)  # still waiting, idempotent
    assert again.value.code == "E-UPL-003"


def test_upl_47_the_same_bytes_again_is_an_idempotent_success_with_the_existing_document() -> None:
    rig = Rig()
    _first_id, first = rig.upload(PDF)
    second_id, second = rig.upload(PDF)
    assert second.duplicate is True and second.document == first.document
    assert len(rig.directory.registered) == 1 and len(rig.directory.documents) == 1
    assert rig.sessions.sessions[second_id].doc_id == first.document.doc_id
    assert rig.audit.records == []  # a duplicate is not a rejection


def test_upl_48_the_same_bytes_in_another_case_is_a_separate_document() -> None:
    rig = Rig()
    _s, first = rig.upload(PDF)
    _s2, other = rig.upload(PDF, case="SYN-CASE-UPL-0002")
    assert other.duplicate is False and other.document.case_id == "SYN-CASE-UPL-0002"
    assert (
        first.document.doc_id != other.document.doc_id
    )  # the id covers the case too (hardening 46): one global primary key, one row per case
    assert other.document.doc_id == doc_id_of("SYN-CASE-UPL-0002", sha(PDF))
    assert len(rig.directory.registered) == 2


def test_upl_49_a_different_file_with_the_same_first_6_hex_characters_is_e_upl_010() -> None:
    twin = Document(
        doc_id="DOC-TWIN00000001",
        case_id=CASE,
        sha256=sha(PDF)[:6] + "0" * 58,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=10,
    )
    rig = Rig(existing=(twin,))
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-010"
    assert rig.originals.files == {} and rig.directory.registered == []
    assert [(r.action, r.error_code) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_REJECTED, "E-UPL-010")
    ]


def test_upl_50_a_decompression_bomb_is_stored_and_registered_and_ingestion_names_it() -> None:
    bomb = bomb_pdf(
        200 * 1024 * 1024
    )  # tiny on disk, 200 MiB when decoded; the stream cap is 128 MiB
    assert len(bomb) < 1024 * 1024
    rig = Rig(chunk=64 * 1024)
    _s, done = rig.upload(bomb)
    assert done.document.sha256 == sha(bomb) and done.document.page_count >= 1
    assert rig.originals.files == {
        (CASE, sha(bomb)): bomb
    }  # E-ING-005 is reported at ingest, never over HTTP


def test_upl_51_a_child_that_cannot_answer_fails_closed_as_a_damaged_file() -> None:
    rig = Rig(runner=failing_runner)
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-004" and rig.originals.files == {}


def test_upl_52_finalise_on_an_unknown_or_expired_session_is_e_upl_001() -> None:
    rig = Rig()
    with pytest.raises(UploadError) as unknown:
        rig.finalise("UPL-nope")
    assert unknown.value.code == "E-UPL-001"
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    rig.clock.advance(hours=24)
    with pytest.raises(UploadError) as expired:
        rig.finalise(session_id)
    assert expired.value.code == "E-UPL-001" and rig.directory.registered == []


@settings(max_examples=15, deadline=None)
@given(st.integers(min_value=300, max_value=4000))
def test_upl_53_any_chunk_size_gives_the_same_document(chunk: int) -> None:
    baseline = Rig(chunk=1024).upload(PDF)[1].document
    assert Rig(chunk=chunk).upload(PDF)[1].document == baseline


def test_upl_54_the_file_name_has_no_way_in() -> None:
    import inspect

    for method in (
        UploadService.create_session,
        UploadService.accept_chunk,
        UploadService.finalise,
    ):
        assert not any(
            "name" in p for p in inspect.signature(method).parameters
        )  # no parameter can carry one


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="the child runner is Linux and Docker only"
)
def test_upl_55_the_checks_run_in_a_real_limited_child_end_to_end() -> None:
    from saakshya.ingestion.child.parent import run_in_child

    rig = Rig(runner=run_in_child)
    _s, done = rig.upload(PDF)
    assert done.document.page_count == 3 and rig.originals.files == {(CASE, sha(PDF)): PDF}
    session_id = rig.open(b"not a pdf" * 200)
    rig.send(session_id, b"not a pdf" * 200)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-002"


def test_upl_56_a_rejected_session_cannot_be_finalised_again() -> None:
    rig = Rig()
    session_id = rig.open(PDF, declared=sha(b"another file"))
    rig.send(session_id, PDF)
    with pytest.raises(UploadError):
        rig.finalise(session_id)
    with pytest.raises(UploadError) as again:
        rig.finalise(session_id)
    assert again.value.code == "E-UPL-001"
    assert len(rig.audit.records) == 1  # the second attempt is not audited as a second rejection


def test_upl_57_a_verified_session_whose_document_has_gone_cannot_be_finalised_again() -> None:
    rig = Rig()
    session_id, _done = rig.upload(PDF)
    rig.directory.documents.clear()
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-001"


# -- every chunk is verified against the hash recorded when it arrived (W3, Nikhil's follow-up 2) ----------------
def _rejected_with(rig: Rig, session_id: str, code: str) -> None:
    with pytest.raises(UploadError) as raised:
        rig.finalise(session_id)
    assert raised.value.code == code
    assert rig.sessions.sessions[session_id].session.state == "REJECTED"
    assert (
        rig.originals.files == {} and rig.directory.registered == []
    )  # nothing stored, nothing registered
    assert not any(k[0] == session_id for k in rig.sessions.chunks)  # the chunk bytes are dropped
    assert [(r.action, r.error_code) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_REJECTED, code)
    ]


def test_upl_58_a_chunk_replaced_after_it_was_accepted_is_refused_and_nothing_is_stored() -> None:
    rig = Rig()
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    original = rig.sessions.chunks[(session_id, 0)]
    rig.sessions.chunks[(session_id, 0)] = bytes(len(original))  # same length, other bytes
    _rejected_with(rig, session_id, "E-UPL-006")


def test_upl_59_a_chunk_row_that_went_missing_is_refused_not_read_as_empty() -> None:
    rig = Rig()
    session_id = rig.open(PDF)
    rig.send(session_id, PDF)
    del rig.sessions.chunks[(session_id, 1)]  # the session still says chunk 1 arrived
    _rejected_with(rig, session_id, "E-UPL-006")


def test_upl_60_the_per_chunk_check_catches_what_the_whole_file_hash_would_pass() -> None:
    """The declared whole-file hash is the hash of the file AFTER the swap, so size and whole-file hash both
    match. Only the check of each chunk against the hash recorded when it arrived can refuse it."""
    rig = Rig()
    chunk = rig.chunk
    swapped_piece = bytes(len(PDF[:chunk]))
    swapped = swapped_piece + PDF[chunk:]
    session_id = rig.open(swapped)  # declares sha(swapped) and len(swapped)
    rig.send(session_id, PDF)  # but the client sent the real chunks and recorded their hashes
    rig.sessions.chunks[(session_id, 0)] = (
        swapped_piece  # storage now holds the swapped first chunk
    )
    _rejected_with(rig, session_id, "E-UPL-006")


def test_upl_61_intact_chunks_still_pass_and_register() -> None:
    rig = Rig()
    _session_id, done = rig.upload(PDF)
    assert done.session.state == "VERIFIED"
