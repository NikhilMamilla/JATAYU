"""T-UPR-01..: two requests for the same upload at the same moment (a double click, a retry, chunks sent in parallel).

`Rival` lets a second request run exactly between the moment the first one reads the session and the moment it writes
it back, so each test shows the same order every time."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.store_adapters.test_upload_adapters import CASE, CHUNK, PDF, Rig, sha
from tests.ingestion.upload.fakes import in_process_runner

from saakshya.ingestion.child.results import FileCheckReport
from saakshya.ingestion.upload.errors import UploadError
from saakshya.ingestion.validate.limits import IngestLimits
from saakshya.store.repos import documents, upload_sessions

pytestmark = pytest.mark.unit


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    r = Rig(tmp_path)
    try:
        yield r
    finally:
        r.conn.close()


class Rival:
    """The session store, with one other request that runs right after the first read."""

    def __init__(self, rig: Rig, request: Callable[[], object]) -> None:
        self._inner, self._request = rig.service._sessions, request
        self._thread: threading.Thread | None = None
        self.outcome: object = None
        rig.service._sessions = self  # type: ignore[assignment]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _run(self) -> None:
        try:
            self.outcome = self._request()
        except UploadError as exc:
            self.outcome = exc

    def get(self, session_id: str) -> object:
        stored = self._inner.get(session_id)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run)
            self._thread.start()
            self._thread.join(timeout=2)  # it either finishes here or has to wait for the first
        return stored

    def finish(self) -> object:
        assert self._thread is not None
        self._thread.join(timeout=30)
        assert not self._thread.is_alive()
        return self.outcome


def test_upr_01_two_chunks_at_the_same_moment_are_both_kept(rig: Rig) -> None:
    sid = rig.upload(PDF, send=False)
    pieces = [PDF[i : i + CHUNK] for i in range(0, len(PDF), CHUNK)]
    assert len(pieces) >= 2
    rival = Rival(rig, lambda: rig.service.accept_chunk(sid, 1, pieces[1], sha(pieces[1])))
    rig.service.accept_chunk(sid, 0, pieces[0], sha(pieces[0]))
    rival.finish()
    assert rig.service.get_session(sid).chunks_received == (0, 1)


def test_upr_02_a_second_finalise_does_not_turn_a_registered_paper_into_a_refused_one(
    rig: Rig,
) -> None:
    in_process_runner(
        "saakshya.ingestion.child.tasks:validate_pdf",
        PDF,
        limits=IngestLimits(),
        result_model=FileCheckReport,
    )  # loads the PDF library now, so that the rival is quick
    sid = rig.upload(PDF)

    def finalise() -> object:
        return rig.service.finalise(sid, actor_user_id="u-officer", request_id="req-1")

    rival = Rival(rig, finalise)
    first = finalise()
    second = rival.finish()
    assert first.document == second.document  # type: ignore[attr-defined]
    assert rig.service.get_session(sid).state == "VERIFIED"
    assert rig.audit_actions() == ["DOCUMENT_REGISTERED"]
    # the check before an approval asks for the file of every paper in this set (decision 119)
    assert len(upload_sessions.uploaded_documents(rig.conn, CASE)) == 1


def test_upr_03_two_wrong_passwords_at_the_same_moment_count_twice(rig: Rig) -> None:
    sid = rig.upload(make_pdf(pages=1, encrypt_password=synthetic_key("races")))
    with pytest.raises(UploadError):
        rig.service.finalise(sid, actor_user_id="u-officer", request_id="r")  # needs its password

    def guess(word: str) -> object:
        return rig.service.submit_password(
            sid, synthetic_key(word), actor_user_id="u-officer", request_id="r"
        )

    rival = Rival(rig, lambda: guess("wrong-b"))
    with pytest.raises(UploadError):
        guess("wrong-a")
    rival.finish()
    row = rig.conn.execute("SELECT wrong_passwords FROM upload_sessions").fetchone()
    assert row["wrong_passwords"] == 2


def _twins() -> tuple[bytes, bytes]:
    """Two valid, different PDFs whose SHA-256 start with the same 6 hex characters: the same statement with a
    different comment after its end. Two such files in one case would share their evidence ids."""
    seen: dict[str, bytes] = {}
    n = 0
    while True:
        data = PDF + b"\n%" + str(n).encode()
        head = sha(data)[:6]
        if head in seen:
            return seen[head], data
        seen[head] = data
        n += 1


class ReadFirst:
    """The case's documents, with the other upload finishing completely right after this one has read them: both
    pass the upload service's own check, and only the store's transaction is left to tell them apart."""

    def __init__(self, rig: Rig, request: Callable[[], object]) -> None:
        self._inner, self._request = rig.service._directory, request
        self._thread: threading.Thread | None = None
        self.outcome: object = None
        rig.service._directory = self  # type: ignore[assignment]

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def _run(self) -> None:
        try:
            self.outcome = self._request()
        except UploadError as exc:
            self.outcome = exc

    def documents_of(self, case_id: str) -> object:
        found = self._inner.documents_of(case_id)
        if self._thread is None:
            self._thread = threading.Thread(target=self._run)
            self._thread.start()
            self._thread.join(timeout=30)
            assert not self._thread.is_alive()
        return found


def test_upr_04_two_files_with_the_same_first_6_hex_characters_finishing_at_once_keep_only_one(
    rig: Rig,
) -> None:
    first, twin = _twins()
    assert first != twin and sha(first)[:6] == sha(twin)[:6]
    one, other = rig.upload(first), rig.upload(twin)
    rival = ReadFirst(
        rig, lambda: rig.service.finalise(other, actor_user_id="u-officer", request_id="req-2")
    )
    with pytest.raises(UploadError) as caught:
        rig.service.finalise(one, actor_user_id="u-officer", request_id="req-1")
    assert caught.value.code == "E-UPL-010"
    registered = rival.outcome
    assert not isinstance(registered, UploadError)
    stored = documents.list_documents(rig.conn, CASE)
    assert [d.doc_id for d in stored] == [registered.document.doc_id]  # type: ignore[attr-defined]
    assert rig.service.get_session(one).state == "REJECTED"
    assert rig.service.get_session(other).state == "VERIFIED"
    rows = rig.conn.execute("SELECT action, error_code FROM audit_log ORDER BY seq").fetchall()
    assert [(r["action"], r["error_code"]) for r in rows] == [
        ("DOCUMENT_REGISTERED", None),
        ("DOCUMENT_REJECTED", "E-UPL-010"),
    ]
