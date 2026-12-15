"""T-API-131..: `GET /api/v1/cases/{case_id}/evidence/{ev_id}` (W3-RS-02), as ruled by Nikhil on Tue 15 Dec:
the same authorisation as the case read, an evidence id never readable through another case, an unknown id
404, and no store or contract change (the store's existing case-scoped read)."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.api.helpers import Harness
from tests.api.test_lifecycle_services import StoreHarness

from saakshya.api.dev_services import DEV_EVIDENCE_EXCERPT
from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.store import db
from saakshya.store.repos import documents, evidence

pytestmark = pytest.mark.unit

CASES = "/api/v1/cases"
A_BANK = "ev:A1B2C3:T:p002:r014"  # cited by demo case A
B_TXN = "ev:B7C8D9:T:p003:r021"  # cited by demo case B only


def _code(resp: object) -> str:
    return str(resp.json()["error"]["code"])  # type: ignore[attr-defined]


@pytest.fixture
def dev() -> Harness:
    return Harness()


@pytest.mark.parametrize("username", ["officer1", "analyst1", "admin1"])
def test_t_api_131_every_role_that_reads_a_case_reads_its_evidence(
    dev: Harness, username: str
) -> None:
    resp = dev.client.get(
        f"{CASES}/CASE-A001/evidence/{A_BANK}", headers=dev.bearer(dev.login(username))
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert (body["ev_id"], body["case_id"], body["kind"], body["page"], body["row"]) == (
        A_BANK,
        "CASE-A001",
        "T",
        2,
        14,
    )
    assert body["text_excerpt"] == DEV_EVIDENCE_EXCERPT and body["synthetic"] is True


def test_t_api_132_no_token_is_401_before_anything_is_read(dev: Harness) -> None:
    resp = dev.client.get(f"{CASES}/CASE-A001/evidence/{A_BANK}")
    assert resp.status_code == 401 and _code(resp) == "E-AUTH-004"


@pytest.mark.parametrize(
    ("case_id", "ev_id"),
    [
        ("CASE-A001", B_TXN),  # a real id of another case: never readable here
        ("CASE-B001", A_BANK),
        ("CASE-A001", "ev:FFFFFF:F:p001:r001"),  # well formed, unknown
        ("CASE-NOPE", A_BANK),  # unknown case
    ],
)
def test_t_api_133_another_case_s_id_an_unknown_id_and_an_unknown_case_are_the_same_404(
    dev: Harness, case_id: str, ev_id: str
) -> None:
    resp = dev.client.get(
        f"{CASES}/{case_id}/evidence/{ev_id}", headers=dev.bearer(dev.login("officer1"))
    )
    assert resp.status_code == 404 and _code(resp) == "E-API-005"
    assert ev_id not in resp.text  # the 404 says nothing about the id or where it lives


@pytest.mark.parametrize(
    "ev_id",
    [
        "ev:a1b2c3:T:p002:r014",  # lower-case doc_short
        "ev:A1B2C3:X:p002:r014",  # unknown kind
        "ev:A1B2C3:T:p02:r014",
        "ev:A1B2C3:T:p002:r01" + chr(0x0664),  # Arabic-Indic digit: `\d` would accept it
        "ev:A1B2C3:T:p002:r014x",
    ],
)
def test_t_api_134_a_malformed_id_is_a_validation_error_not_a_lookup(
    dev: Harness, ev_id: str
) -> None:
    resp = dev.client.get(
        f"{CASES}/CASE-A001/evidence/{ev_id}", headers=dev.bearer(dev.login("officer1"))
    )
    assert resp.status_code == 422 and _code(resp) == "E-API-002"


@pytest.fixture
def store(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _seed_evidence(h: StoreHarness, case_id: str, sha: str, excerpt: str) -> str:
    doc_id = f"{case_id}-DOC-1"
    ev_id = make_ev_id(sha, "F", 1, 4)
    with db.transaction(h.conn):
        documents.insert_document(
            h.conn,
            Document(
                doc_id=doc_id,
                case_id=case_id,
                sha256=sha,
                doc_type=DocType.UDYAM,
                page_count=1,
                size_bytes=1024,
            ),
            at=h.clock.now(),
        )
        evidence.insert_evidence(
            h.conn,
            Evidence(
                ev_id=ev_id,
                case_id=case_id,
                doc_id=doc_id,
                page=1,
                row=4,
                kind="F",
                extraction_source=ExtractionSource.PDF_TEXT,
                text_excerpt=excerpt,
                created_run_no=1,
            ),
        )
    return ev_id


def test_t_api_135_on_the_store_a_case_reads_its_own_evidence_and_never_another_s(
    store: StoreHarness,
) -> None:
    first, second = store.create_case(), store.create_case()
    hostile = "<img src=x onerror=alert(1)> SYNCS1234X"
    ev_first = _seed_evidence(store, first, "e" * 64, hostile)
    headers = store.headers("officer1")

    ok = store.client.get(f"{CASES}/{first}/evidence/{ev_first}", headers=headers)
    assert ok.status_code == 200, ok.text
    body = ok.json()
    assert (body["case_id"], body["doc_id"], body["kind"], body["page"], body["row"]) == (
        first,
        f"{first}-DOC-1",
        "F",
        1,
        4,
    )
    assert body["extraction_source"] == "pdf_text"
    assert body["text_excerpt"] == hostile  # returned as data; the UI renders it as plain text

    cross = store.client.get(f"{CASES}/{second}/evidence/{ev_first}", headers=headers)
    assert cross.status_code == 404 and _code(cross) == "E-API-005"
    unknown = store.client.get(
        f"{CASES}/{first}/evidence/{make_ev_id('e' * 64, 'F', 1, 5)}", headers=headers
    )
    assert unknown.status_code == 404 and _code(unknown) == "E-API-005"


def test_t_api_136_the_read_writes_nothing(store: StoreHarness) -> None:
    case_id = store.create_case()
    ev_id = _seed_evidence(store, case_id, "f" * 64, "SYNTHETIC FIELD")
    headers = store.headers("analyst1")  # the login itself is audited; count after it
    before = store.conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    for _ in range(3):
        assert (
            store.client.get(f"{CASES}/{case_id}/evidence/{ev_id}", headers=headers).status_code
            == 200
        )
    after = store.conn.execute("SELECT COUNT(*) AS n FROM audit_log").fetchone()["n"]
    assert after == before
    assert store.count("evidence", case_id) == 1
