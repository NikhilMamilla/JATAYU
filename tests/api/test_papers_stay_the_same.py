"""The papers of a case stay the ones that were analysed: none is added during a run, none is changed before approval."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.test_lifecycle_services import (
    CASES,
    StoreHarness,
    _decision_body,
    _err,
    _ready_case,
    h,  # noqa: F401
)
from tests.api.test_uploads_router import PDF, Rig

from saakshya.api.document_files import DocumentFiles
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import CaseStatus, DocType
from saakshya.store import lifecycle
from saakshya.store.original_files import FileOriginalStore
from saakshya.store.repos import documents

pytestmark = pytest.mark.unit
DATA = b"%PDF-1.7 SYNTHETIC statement"


def _paper(case_id: str, sha: str) -> Document:
    return Document(
        doc_id=f"DOC-{case_id}-P",
        case_id=case_id,
        sha256=sha,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=len(DATA),
    )


def _with_paper(h: StoreHarness, tmp_path: Path, *, uploaded: bool) -> tuple[str, dict, Path]:  # type: ignore[type-arg]  # noqa: F811
    """A case waiting for a decision whose one paper is stored, and the path of the stored file."""
    originals = FileOriginalStore(tmp_path / "originals")
    h.services._files = DocumentFiles(originals, None)
    case_id, packet = _ready_case(h)
    sha = originals.put_original(case_id, DATA)
    paper = _paper(case_id, sha)
    documents.insert_document(h.conn, paper, at=h.clock.now())
    if uploaded:
        h.conn.execute(
            "INSERT INTO upload_sessions (session_id, case_id, actor_user_id, state, expires_at, doc_id, "
            "payload_json, created_at) VALUES ('S-1', ?, 'u', 'VERIFIED', 'x', ?, '{}', 'x')",
            (case_id, paper.doc_id),
        )
    return case_id, packet, tmp_path / "originals" / case_id / sha[:2] / sha


def _decide(h: StoreHarness, case_id: str, packet: dict, kind: str = "APPROVE"):  # type: ignore[no-untyped-def,type-arg]  # noqa: F811
    body = _decision_body(packet, kind, "SYNTHETIC reason")
    url = f"{CASES}/{case_id}/decision"
    return h.client.post(url, json=body, headers=h.headers("officer2"))


@pytest.mark.parametrize("change", ["other bytes", "deleted"])
def test_a_case_with_a_changed_paper_is_not_approved(
    h: StoreHarness,  # noqa: F811
    tmp_path: Path,
    change: str,
) -> None:
    case_id, packet, file = _with_paper(h, tmp_path, uploaded=True)
    if change == "deleted":
        file.unlink()
    else:
        file.write_bytes(DATA + b" ")
    refused = _decide(h, case_id, packet)
    assert (refused.status_code, _err(refused)) == (409, "E-UPL-006")
    assert h.count("decisions", case_id) == h.count("ledger_drafts", case_id) == 0
    last = lifecycle.list_audit(h.conn, case_id)[0]  # newest first
    assert (last.action.value, last.error_code) == ("DECISION_REFUSED", "E-UPL-006")
    assert last.subject_ref == f"DOC-{case_id}-P"
    assert lifecycle.verify_audit_chain(h.conn) is None
    assert _decide(h, case_id, packet, "REJECT").status_code == 200  # still possible


def test_a_case_with_the_same_paper_is_approved(h: StoreHarness, tmp_path: Path) -> None:  # noqa: F811
    case_id, packet, _ = _with_paper(h, tmp_path, uploaded=True)
    assert _decide(h, case_id, packet).status_code == 200


def test_a_demo_case_without_files_is_approved(h: StoreHarness, tmp_path: Path) -> None:  # noqa: F811
    case_id, packet, file = _with_paper(h, tmp_path, uploaded=False)
    file.unlink()
    assert _decide(h, case_id, packet).status_code == 200


def test_the_store_takes_no_paper_once_a_run_has_started(h: StoreHarness) -> None:  # noqa: F811
    case_id = h.create_case()

    def add(sha: str) -> None:
        paper = _paper(case_id, sha).model_copy(update={"doc_id": f"DOC-{sha[:4]}"})
        lifecycle.register_document(
            h.conn, h.clock, paper, actor_user_id="officer-1", request_id="req-1"
        )

    add("a" * 64)
    h.start_run(case_id)
    lines = len(lifecycle.list_audit(h.conn, case_id))
    with pytest.raises(lifecycle.PapersClosedError):
        add("b" * 64)
    add("a" * 64)  # the same paper again changes nothing, so it is no error
    assert [d.sha256 for d in documents.list_documents(h.conn, case_id)] == ["a" * 64]
    assert len(lifecycle.list_audit(h.conn, case_id)) == lines


def test_a_run_that_starts_while_the_file_is_checked_refuses_the_paper(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rig = Rig()
    sid = rig.upload(PDF)

    def too_late(*_: object) -> None:
        raise lifecycle.PapersClosedError(CaseStatus.QUEUED)

    service = rig.h.app.state.upload_service
    monkeypatch.setattr(service._directory, "register", too_late)
    late = rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    assert (late.status_code, _err(late)) == (409, "E-API-008")
    assert late.json()["error"]["details"] == {"status": "QUEUED"}
