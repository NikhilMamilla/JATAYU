"""T-UPL-07..: passwords (W3-HK-02 part 4). A password is tried in the child and forgotten: it is in no stored
record, no audit event, no error, no return value and no log. Codes are literals."""

from __future__ import annotations

import hashlib
import logging
import sys

import pytest
from tests.ingestion.conftest import make_pdf
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
    failing_runner,
    in_process_runner,
)

from saakshya.contracts.audit import AuditAction
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.upload.service import UploadService
from saakshya.ingestion.validate.limits import IngestLimits

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
ACTOR, REQ = "user-1", "req-0001"
RIGHT = "SYNTH-RIGHT-KEY-7731"  # ggignore: a made-up value for a generated test PDF
WRONG = (
    "SYNTH-WRONG-KEY-0001",
    "SYNTH-WRONG-KEY-0002",
    "SYNTH-WRONG-KEY-0003",
    "SYNTH-WRONG-KEY-0004",
)  # ggignore
ENCRYPTED = make_pdf(pages=2, encrypt_password=RIGHT)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class CountingRunner:
    """Wraps the in-process runner and remembers the passwords it was handed: the only legitimate holder."""

    def __init__(self, inner=in_process_runner) -> None:  # type: ignore[no-untyped-def]
        self.inner, self.calls, self.seen = inner, 0, []

    def __call__(self, task, data, **kw):  # type: ignore[no-untyped-def]
        self.calls += 1
        if kw.get("params"):
            self.seen.append(kw["params"].get("password"))
        return self.inner(task, data, **kw)


class Rig:
    def __init__(self, *, limits: IngestLimits | None = None, runner=None) -> None:  # type: ignore[no-untyped-def]
        self.sessions, self.originals = MemorySessions(), MemoryOriginals()
        self.directory, self.audit, self.clock = MemoryDirectory(), RecordingAudit(), MutableClock()
        self.runner = runner or CountingRunner()
        self.service = UploadService(
            sessions=self.sessions,
            directory=self.directory,
            originals=self.originals,
            audit=self.audit,
            clock=self.clock,
            limits=limits,
            chunk_bytes=1024,
            runner=self.runner,
        )

    def waiting(self, data: bytes = ENCRYPTED) -> str:
        """An upload that finalised and now waits for a password."""
        session_id = self.service.create_session(
            case_id=CASE,
            slot=__import__(
                "saakshya.contracts.enums", fromlist=["DocType"]
            ).DocType.BANK_STATEMENT,
            expected_size_bytes=len(data),
            expected_sha256=sha(data),
            actor_user_id=ACTOR,
        ).session_id
        for i in range(0, len(data), 1024):
            piece = data[i : i + 1024]
            self.service.accept_chunk(session_id, i // 1024, piece, sha(piece))
        with pytest.raises(UploadError) as caught:
            self.service.finalise(session_id, actor_user_id=ACTOR, request_id=REQ)
        assert caught.value.code == "E-UPL-003"
        return session_id

    def try_password(self, session_id: str, password: str):  # type: ignore[no-untyped-def]
        return self.service.submit_password(
            session_id, password, actor_user_id=ACTOR, request_id=REQ
        )


def refused(rig: Rig, session_id: str, password: str) -> str:
    with pytest.raises(UploadError) as caught:
        rig.try_password(session_id, password)
    return caught.value.code


def test_upl_60_the_right_password_registers_the_encrypted_original_and_stores_nothing_decrypted() -> (
    None
):
    rig = Rig()
    session_id = rig.waiting()
    done = rig.try_password(session_id, RIGHT)
    assert (
        done.document.sha256 == sha(ENCRYPTED)
        and done.document.page_count == 2
        and done.duplicate is False
    )
    assert rig.originals.files == {
        (CASE, sha(ENCRYPTED)): ENCRYPTED
    }  # the bytes uploaded, still encrypted: one blob
    assert rig.sessions.sessions[session_id].session.state == "VERIFIED"
    assert rig.directory.registered == [(done.document.doc_id, REQ)] and rig.audit.records == []


def test_upl_61_the_counter_is_two_wrong_then_the_right_one_still_works() -> None:
    rig = Rig()
    session_id = rig.waiting()
    assert [refused(rig, session_id, WRONG[i]) for i in range(2)] == ["E-UPL-003", "E-UPL-003"]
    assert rig.sessions.sessions[session_id].wrong_passwords == 2
    assert rig.try_password(session_id, RIGHT).document.sha256 == sha(ENCRYPTED)
    assert [(r.action, r.error_code) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_UNLOCK_FAILED, "E-UPL-003")
    ] * 2


def test_upl_62_the_third_wrong_password_is_e_upl_009_and_nothing_more_is_tried() -> None:
    rig = Rig()
    session_id = rig.waiting()
    assert [refused(rig, session_id, WRONG[i]) for i in range(3)] == [
        "E-UPL-003",
        "E-UPL-003",
        "E-UPL-009",
    ]
    calls, audits = rig.runner.calls, len(rig.audit.records)
    assert refused(rig, session_id, RIGHT) == "E-UPL-009"  # even the right password is refused now
    assert refused(rig, session_id, WRONG[3]) == "E-UPL-009"
    assert rig.runner.calls == calls and len(rig.audit.records) == audits == 3  # no check, no audit
    assert [r.error_code for r in rig.audit.records] == ["E-UPL-003", "E-UPL-003", "E-UPL-009"]
    stored = rig.sessions.sessions[session_id]
    assert (
        stored.wrong_passwords == 3
        and stored.session.state == "ASSEMBLED"
        and rig.directory.registered == []
    )


def test_upl_63_the_limit_comes_from_the_limits_not_from_a_constant() -> None:
    rig = Rig(limits=IngestLimits(max_password_attempts=1))
    session_id = rig.waiting()
    assert refused(rig, session_id, WRONG[0]) == "E-UPL-009"


def test_upl_64_an_empty_password_is_not_an_attempt() -> None:
    rig = Rig()
    session_id = rig.waiting()
    calls = rig.runner.calls
    assert refused(rig, session_id, "") == "E-UPL-003"
    assert rig.runner.calls == calls and rig.audit.records == []
    assert rig.sessions.sessions[session_id].wrong_passwords == 0


def test_upl_65_a_child_that_cannot_answer_is_a_damaged_file_not_a_wrong_password() -> None:
    rig = Rig()
    session_id = (
        rig.waiting()
    )  # a working checker first, so the upload really is waiting for a password
    rig.service._runner = failing_runner  # type: ignore[attr-defined]
    assert refused(rig, session_id, RIGHT) == "E-UPL-004"
    assert rig.sessions.sessions[session_id].wrong_passwords == 0 and rig.audit.records == []
    assert rig.directory.registered == []


def test_upl_66_the_password_is_nowhere_but_the_childs_input(
    caplog: pytest.LogCaptureFixture,
) -> None:
    rig = Rig()
    with caplog.at_level(logging.DEBUG):
        session_id = rig.waiting()
        outcomes: list[object] = []
        for guess in (WRONG[0], WRONG[1]):
            with pytest.raises(UploadError) as caught:
                rig.try_password(session_id, guess)
            outcomes += [
                caught.value,
                str(caught.value),
                repr(caught.value),
                caught.value.details,
                caught.value.args,
            ]
        done = rig.try_password(session_id, RIGHT)
        outcomes += [done, repr(done)]
    everything = repr(
        (
            outcomes,
            rig.sessions.sessions,
            rig.sessions.chunks,
            rig.originals.files,
            rig.audit.records,
            rig.directory.documents,
            rig.directory.registered,
            caplog.text,
            caplog.records,
        )
    )
    for secret in (RIGHT, *WRONG):
        assert secret not in everything, secret
    assert rig.runner.seen == [WRONG[0], WRONG[1], RIGHT]  # handed to the child, and only there


@pytest.mark.parametrize("state_before", ["unknown", "open", "rejected"])
def test_upl_67_a_password_for_an_upload_that_is_not_waiting_for_one_is_e_upl_001(
    state_before: str,
) -> None:
    from dataclasses import replace

    rig = Rig()
    session_id = rig.waiting()
    if state_before == "unknown":
        session_id = "UPL-nope"
    else:
        stored = rig.sessions.sessions[session_id]
        rig.sessions.save(
            replace(
                stored, session=stored.session.model_copy(update={"state": state_before.upper()})
            )
        )
    calls = rig.runner.calls
    assert refused(rig, session_id, RIGHT) == "E-UPL-001" and rig.runner.calls == calls


def test_upl_68_a_repeat_after_success_returns_the_document_without_checking_again() -> None:
    rig = Rig()
    session_id = rig.waiting()
    first = rig.try_password(session_id, RIGHT)
    calls = rig.runner.calls
    again = rig.try_password(
        session_id, WRONG[0]
    )  # the upload is finished; nothing is tried, nothing is counted
    assert (
        again.document == first.document and rig.runner.calls == calls and rig.audit.records == []
    )


def test_upl_69_a_file_that_unlocks_but_has_too_many_pages_is_rejected_and_audited() -> None:
    rig = Rig(limits=IngestLimits(max_pages=1))
    session_id = rig.waiting()  # the encrypted original's pages are not known until it is unlocked
    assert refused(rig, session_id, RIGHT) == "E-UPL-005"
    assert (
        rig.sessions.sessions[session_id].session.state == "REJECTED"
        and rig.directory.registered == []
    )
    assert [(r.action, r.error_code) for r in rig.audit.records] == [
        (AuditAction.DOCUMENT_REJECTED, "E-UPL-005")
    ]


def test_upl_70_the_unlocked_document_is_the_same_as_when_the_hash_and_the_split_differ() -> None:
    rig_a, rig_b = Rig(), Rig()
    doc_a = rig_a.try_password(rig_a.waiting(), RIGHT).document
    doc_b = rig_b.try_password(rig_b.waiting(), RIGHT).document
    assert doc_a == doc_b and doc_a.doc_id == f"DOC-{sha(ENCRYPTED)[:12].upper()}"


@pytest.mark.skipif(
    not sys.platform.startswith("linux"), reason="the child runner is Linux and Docker only"
)
def test_upl_71_the_password_goes_to_a_real_limited_child_and_the_answer_is_only_yes_or_no() -> (
    None
):
    from saakshya.ingestion.child.parent import run_in_child

    rig = Rig(runner=run_in_child)
    session_id = rig.waiting()
    assert refused(rig, session_id, WRONG[0]) == "E-UPL-003"
    done = rig.try_password(session_id, RIGHT)
    assert done.document.page_count == 2 and done.document.sha256 == sha(ENCRYPTED)
    assert WRONG[0] not in repr((rig.sessions.sessions, rig.audit.records, done))


def test_upl_72_a_stored_original_that_has_gone_is_e_upl_001_and_not_an_attempt() -> None:
    rig = Rig()
    session_id = rig.waiting()
    rig.originals.files.clear()
    assert refused(rig, session_id, RIGHT) == "E-UPL-001"
    assert rig.sessions.sessions[session_id].wrong_passwords == 0 and rig.audit.records == []
