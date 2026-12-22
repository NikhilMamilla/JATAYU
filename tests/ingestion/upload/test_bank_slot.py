"""T-UPL-100..: the optional bank slot of an upload (R-HK-13 PR-B). The service keeps it with the session and
hands it to the slot recorder when the document is registered. Fakes only; the real store is in
`store_adapters/test_ingestion_wiring.py`."""

from __future__ import annotations

import hashlib

import pytest
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
    RecordingSlots,
    in_process_runner,
)

from saakshya.contracts.enums import DocType
from saakshya.ingestion.slots import BankSlot
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
PDF = make_pdf(pages=2, text="slot")
SLOT = BankSlot.parse(
    role="PROMOTER", account_type="CURRENT", holder="Ravi  Kumar", bank_ifsc="HDFC0001234"
)
OTHER = BankSlot.parse(
    role="APPLICANT", account_type="SAVINGS", holder="Someone Else", bank_ifsc="ICIC0000001"
)
RIGHT = synthetic_key("slot-right")
ENCRYPTED = make_pdf(pages=2, encrypt_password=RIGHT)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Rig:
    def __init__(self, *, with_recorder: bool = True) -> None:
        self.sessions, self.directory = MemorySessions(), MemoryDirectory()
        self.slots = RecordingSlots()
        self.service = UploadService(
            sessions=self.sessions,
            directory=self.directory,
            originals=MemoryOriginals(),
            audit=RecordingAudit(),
            clock=MutableClock(),
            chunk_bytes=1024,
            runner=in_process_runner,
            slots=self.slots if with_recorder else None,
        )

    def open(
        self, data: bytes, slot: BankSlot | None, doc_type: DocType = DocType.BANK_STATEMENT
    ) -> str:
        session = self.service.create_session(
            case_id=CASE,
            slot=doc_type,
            expected_size_bytes=len(data),
            expected_sha256=sha(data),
            actor_user_id="u1",
            bank_slot=slot,
        )
        for i in range(0, len(data), 1024):
            piece = data[i : i + 1024]
            self.service.accept_chunk(session.session_id, i // 1024, piece, sha(piece))
        return session.session_id

    def finalise(self, session_id: str):  # type: ignore[no-untyped-def]
        return self.service.finalise(session_id, actor_user_id="u1", request_id="req-1")


def test_upl_100_the_slot_is_recorded_for_the_registered_document() -> None:
    rig = Rig()
    done = rig.finalise(rig.open(PDF, SLOT))
    assert rig.slots.calls == [(done.document.doc_id, SLOT)]


def test_upl_101_no_slot_means_the_recorder_is_never_called() -> None:
    rig = Rig()
    rig.finalise(rig.open(PDF, None))
    assert rig.slots.calls == []


def test_upl_102_a_slot_with_no_recorder_changes_nothing_else() -> None:
    rig = Rig(with_recorder=False)
    done = rig.finalise(rig.open(PDF, SLOT))
    assert done.session.state == "VERIFIED"


def test_upl_103_a_slot_for_any_other_document_type_is_refused_before_anything_is_stored() -> None:
    rig = Rig()
    with pytest.raises(ValueError):
        rig.open(PDF, SLOT, DocType.GST_RETURN_1)
    assert rig.sessions.sessions == {}


def test_upl_104_the_slot_is_kept_with_the_session() -> None:
    rig = Rig()
    session_id = rig.open(PDF, SLOT)
    assert rig.sessions.sessions[session_id].bank_slot == SLOT


def test_upl_105_a_replayed_finalise_does_not_record_again() -> None:
    rig = Rig()
    session_id = rig.open(PDF, SLOT)
    rig.finalise(session_id)
    rig.finalise(session_id)
    assert len(rig.slots.calls) == 1


def test_upl_106_the_same_file_uploaded_again_keeps_the_first_slot() -> None:
    rig = Rig()
    first = rig.finalise(rig.open(PDF, SLOT))
    second = rig.finalise(rig.open(PDF, OTHER))
    assert second.duplicate is True and second.document.doc_id == first.document.doc_id
    assert rig.slots.slots[first.document.doc_id] == SLOT  # first write wins


def test_upl_107_an_encrypted_file_records_its_slot_only_once_the_password_is_right() -> None:
    rig = Rig()
    session_id = rig.open(ENCRYPTED, SLOT)
    with pytest.raises(UploadError) as caught:
        rig.finalise(session_id)
    assert caught.value.code == "E-UPL-003" and rig.slots.calls == []
    assert rig.sessions.sessions[session_id].bank_slot == SLOT  # still kept while it waits
    done = rig.service.submit_password(session_id, RIGHT, actor_user_id="u1", request_id="req-2")
    assert rig.slots.calls == [(done.document.doc_id, SLOT)]


def test_upl_108_a_wrong_password_keeps_the_slot_on_the_session() -> None:
    rig = Rig()
    session_id = rig.open(ENCRYPTED, SLOT)
    with pytest.raises(UploadError):
        rig.finalise(session_id)
    with pytest.raises(UploadError):
        rig.service.submit_password(
            session_id, synthetic_key("slot-wrong"), actor_user_id="u1", request_id="req-3"
        )
    assert rig.sessions.sessions[session_id].bank_slot == SLOT
