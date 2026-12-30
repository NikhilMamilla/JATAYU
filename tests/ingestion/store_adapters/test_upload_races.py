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
from saakshya.store.repos import upload_sessions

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
