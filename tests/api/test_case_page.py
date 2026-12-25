"""What the case page needs besides the review packet: the last decision, a document's page, and taking a case off the
list. On the real store. Synthetic data only."""

from __future__ import annotations

from pathlib import Path

import pytest
from synthetic.demo import demo_bundle, sample_pdfs
from synthetic.scenarios import build_scenario_a, build_scenario_b
from tests.api.test_lifecycle_services import CASES, StoreHarness
from tests.api.test_real_worker import _complete_with_the_real_worker

from saakshya.api.document_files import DocumentFiles
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType
from saakshya.store import lifecycle
from saakshya.store.original_files import FileOriginalStore
from saakshya.store.repos import documents, metrics

pytestmark = pytest.mark.unit
PNG = b"\x89PNG\r\n"


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _bank_pdf() -> bytes:
    bundle = demo_bundle(build_scenario_b(1)[0], "X")
    return next(pdf for doc_id, pdf in sample_pdfs(bundle).items() if "BANK" in doc_id)


def _upload(h: StoreHarness, case_id: str, data: bytes, tmp_path: Path) -> str:
    originals = FileOriginalStore(tmp_path / "originals")
    h.services._files = DocumentFiles(originals, tmp_path / "samples")
    sha = originals.put_original(case_id, data)
    lifecycle.register_document(
        h.conn,
        h.clock,
        Document(
            doc_id=f"DOC-{sha[:8]}",
            case_id=case_id,
            sha256=sha,
            doc_type=DocType.BANK_STATEMENT,
            page_count=1,
            size_bytes=len(data),
            original_name_hash_only="0" * 64,
        ),
        actor_user_id=h.user_ids["officer1"],
        request_id="req-doc",
    )
    return f"DOC-{sha[:8]}"


def _page(h: StoreHarness, case_id: str, doc_id: str, user: str = "analyst1", page: int = 1) -> int:
    url = f"{CASES}/{case_id}/documents/{doc_id}/pages/{page}"
    resp = h.client.get(url, headers=h.headers(user))
    if resp.status_code == 200:
        assert resp.headers["content-type"] == "image/png"
        assert resp.headers["cache-control"] == "no-store"
        assert resp.content.startswith(PNG)
    return resp.status_code


# ---------------------------------------------------------------- the View button
def test_an_uploaded_document_is_shown_as_a_picture_of_its_page(
    h: StoreHarness, tmp_path: Path
) -> None:
    case_id = h.create_case()
    doc_id = _upload(h, case_id, _bank_pdf(), tmp_path)
    view = h.client.get(f"{CASES}/{case_id}/workflow", headers=h.headers("analyst1")).json()
    assert [d["file"] for d in view["documents"]] == ["UPLOADED"]
    assert _page(h, case_id, doc_id) == 200
    assert _page(h, case_id, doc_id, page=2) == 404  # it has one page


def test_a_page_needs_a_signed_in_user_and_its_own_case(h: StoreHarness, tmp_path: Path) -> None:
    case_id, other = h.create_case(), h.create_case("SOMEBODY ELSE")
    doc_id = _upload(h, case_id, _bank_pdf(), tmp_path)
    assert h.client.get(f"{CASES}/{case_id}/documents/{doc_id}/pages/1").status_code == 401
    assert _page(h, other, doc_id) == 404
    assert _page(h, case_id, "DOC-NOPE") == 404


def test_a_changed_file_is_never_shown(h: StoreHarness, tmp_path: Path) -> None:
    case_id = h.create_case()
    doc_id = _upload(h, case_id, _bank_pdf(), tmp_path)
    stored = next(p for p in (tmp_path / "originals").rglob("*") if p.is_file())
    stored.chmod(0o600)
    stored.write_bytes(stored.read_bytes() + b" ")
    assert _page(h, case_id, doc_id) == 404


def test_a_sample_is_called_a_sample(tmp_path: Path) -> None:
    files = DocumentFiles(FileOriginalStore(tmp_path / "originals"), tmp_path / "samples")
    document = Document(
        doc_id="DOC-1",
        case_id="CASE-1",
        sha256="a" * 64,
        doc_type=DocType.BANK_STATEMENT,
        page_count=1,
        size_bytes=10,
        original_name_hash_only="0" * 64,
    )
    assert files.kind(document) is None
    (tmp_path / "samples" / "CASE-1").mkdir(parents=True)
    (tmp_path / "samples" / "CASE-1" / "DOC-1.pdf").write_bytes(_bank_pdf())
    assert files.kind(document) == "SAMPLE"


# ---------------------------------------------------------------- the decision on the case page
def test_the_case_shows_who_decided_and_why(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_b, "B")
    url = f"{CASES}/{case_id}"
    assert h.client.get(url, headers=h.headers("analyst1")).json()["last_decision"] is None
    packet = h.client.get(f"{url}/review", headers=h.headers("officer1")).json()
    body = {
        "kind": "REJECT",
        "case_version": packet["case_version"],
        "run_no": packet["run_no"],
        "proposal_hash": packet["proposal"]["proposal_hash"],
        "cam_hash": packet["cam"]["cam_hash"],
        "reason_text": "Money goes round in a circle",
    }
    done = h.client.post(f"{url}/decision", json=body, headers=h.headers("officer1"))
    assert done.status_code in (200, 201), done.text
    last = h.client.get(url, headers=h.headers("analyst1")).json()["last_decision"]
    assert (last["kind"], last["decided_by_name"], last["decided_by_role"]) == (
        "REJECT",
        "officer1",
        "officer",
    )
    assert last["reason_text"] == "Money goes round in a circle"

    events = h.client.get("/api/v1/audit", headers=h.headers("officer1")).json()["items"]
    decided = next(e for e in events if e["action"] == "DECISION_ACCEPTED")
    assert (decided["decision"], decided["actor_name"]) == ("REJECT", "officer1")
    assert all(e["decision"] is None for e in events if e["action"] != "DECISION_ACCEPTED")

    # A decision is a record: the case can no longer be taken off the list.
    refused = h.client.delete(url, headers=h.headers("officer1"))
    assert refused.status_code == 409
    assert h.client.get(url, headers=h.headers("officer1")).status_code == 200


# ---------------------------------------------------------------- taking a case off the list
def test_a_case_without_a_decision_can_be_removed_and_leaves_a_record(h: StoreHarness) -> None:
    case_id = _complete_with_the_real_worker(h, build_scenario_a, "A")
    url = f"{CASES}/{case_id}"
    assert h.client.delete(url, headers=h.headers("analyst1")).status_code == 403
    assert h.client.delete(url).status_code == 401
    before = (
        len(metrics.list_metrics(h.conn, case_id, 1)),
        len(documents.list_documents(h.conn, case_id)),
    )
    assert h.client.delete(url, headers=h.headers("officer1")).status_code == 204

    assert h.client.delete(url, headers=h.headers("officer1")).status_code == 404
    for path in ("", "/review", "/workflow"):
        assert h.client.get(url + path, headers=h.headers("officer1")).status_code == 404
    listed = h.client.get(CASES, headers=h.headers("officer1")).json()
    assert case_id not in [c["case_id"] for c in listed["items"]]
    assert h.client.post(f"{url}/runs", headers=h.headers("officer1")).status_code == 404

    # Nothing is deleted: the rows stay, the audit trail says who removed it, and its chain is whole.
    after = (
        len(metrics.list_metrics(h.conn, case_id, 1)),
        len(documents.list_documents(h.conn, case_id)),
    )
    assert after == before
    audit = h.client.get(f"/api/v1/audit?case_id={case_id}", headers=h.headers("officer1")).json()
    newest = audit["items"][0]
    assert (newest["action"], newest["subject_ref"], newest["actor_name"]) == (
        "CASE_STATUS_CHANGED",
        "REMOVED",
        "officer1",
    )
    assert h.client.get("/api/v1/audit/verify", headers=h.headers("admin1")).json()["ok"] is True


def test_a_case_that_is_being_analysed_can_not_be_removed(h: StoreHarness) -> None:
    case_id = h.create_case()
    h.start_run(case_id)
    assert h.client.delete(f"{CASES}/{case_id}", headers=h.headers("officer1")).status_code == 409
