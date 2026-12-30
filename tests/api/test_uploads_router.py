"""T-UPL-90..: the upload router (W3-HK-02 part 5). Real `UploadService` over in-memory ports, real app and login."""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from tests.api.helpers import Harness
from tests.ingestion.conftest import make_pdf, synthetic_key
from tests.ingestion.upload.fakes import (
    MemoryDirectory,
    MemoryOriginals,
    MemorySessions,
    MutableClock,
    RecordingAudit,
    in_process_runner,
)

from saakshya.api.deps import RUN_STARTABLE
from saakshya.contracts.enums import CaseStatus
from saakshya.ingestion.upload.service import UploadService

pytestmark = pytest.mark.unit

CASE = "SYN-CASE-UPL-0001"
CHUNK = 1024
PASSWORD = synthetic_key("router-right")
WRONG = tuple(synthetic_key(f"router-wrong-{i}") for i in range(3))


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Rig:
    def __init__(self, *, with_service: bool = True) -> None:
        self.h = Harness()
        self.audit = RecordingAudit()
        self.sessions = MemorySessions()
        if with_service:
            self.h.app.state.upload_service = UploadService(
                sessions=self.sessions,
                directory=MemoryDirectory(),
                originals=MemoryOriginals(),
                audit=self.audit,
                clock=MutableClock(),
                chunk_bytes=CHUNK,
                runner=in_process_runner,
            )
        self.client: TestClient = self.h.client
        self.headers = self.h.bearer(self.h.login("officer1"))

    def create(self, data: bytes, **over: object) -> dict[str, object]:
        body = {
            "case_id": CASE,
            "slot": "BANK_STATEMENT",
            "expected_size_bytes": len(data),
            "expected_sha256": sha(data),
        } | over
        resp = self.client.post("/api/v1/uploads", json=body, headers=self.headers)
        assert resp.status_code == 201, resp.text
        return resp.json()  # type: ignore[no-any-return]

    def put(self, sid: str, index: int, data: bytes, digest: str | None = None, headers=None):  # type: ignore[no-untyped-def]
        return self.client.put(
            f"/api/v1/uploads/{sid}/chunks/{index}",
            content=data,
            headers=(headers or self.headers) | {"X-Chunk-SHA256": digest or sha(data)},
        )

    def upload(self, data: bytes) -> str:
        sid = str(self.create(data)["session_id"])
        for i in range(0, len(data), CHUNK):
            assert self.put(sid, i // CHUNK, data[i : i + CHUNK]).status_code == 200
        return sid


PDF = make_pdf(pages=2, text="hello")


def test_upl_90_the_whole_flow_over_http() -> None:
    rig = Rig()
    sid = rig.upload(PDF)
    state = rig.client.get(f"/api/v1/uploads/{sid}", headers=rig.headers).json()
    assert state["state"] == "OPEN"
    assert state["chunks_received"] == list(range((len(PDF) + CHUNK - 1) // CHUNK))
    done = rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["duplicate"] is False
    assert body["document"]["sha256"] == sha(PDF)
    assert body["session"]["state"] == "VERIFIED"
    again = rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    assert again.status_code == 200 and again.json()["document"] == body["document"]


@pytest.mark.parametrize("user", ["analyst1", None])
def test_upl_91_only_officers_and_admins_may_upload(user: str | None) -> None:
    rig = Rig()
    headers = rig.h.bearer(rig.h.login(user)) if user else {}
    body = {
        "case_id": CASE,
        "slot": "BANK_STATEMENT",
        "expected_size_bytes": 5,
        "expected_sha256": "0" * 64,
    }
    resp = rig.client.post("/api/v1/uploads", json=body, headers=headers)
    assert resp.status_code == (403 if user else 401)
    assert resp.json()["error"]["code"] == ("E-AUTH-003" if user else "E-AUTH-004")
    for path, method in [
        ("/x", "get"),
        ("/x/chunks/0", "put"),
        ("/x/finalise", "post"),
        ("/x/password", "post"),
    ]:
        r = getattr(rig.client, method)(f"/api/v1/uploads{path}", headers=headers)
        assert r.status_code in (401, 403)
    assert rig.sessions.sessions == {}


def test_upl_92_admin_may_upload() -> None:
    rig = Rig()
    rig.headers = rig.h.bearer(rig.h.login("admin1"))
    rig.create(PDF)


def test_upl_93_no_service_configured_is_503_not_a_crash() -> None:
    rig = Rig(with_service=False)
    resp = rig.client.get("/api/v1/uploads/abc", headers=rig.headers)
    assert resp.status_code == 503 and resp.json()["error"]["code"] == "E-SYS-002"


@pytest.mark.parametrize(
    ("over", "code", "status"),
    [
        ({"expected_size_bytes": 0}, "E-API-002", 422),
        ({"expected_sha256": "ABC"}, "E-API-002", 422),
        ({"slot": "NOT_A_SLOT"}, "E-API-002", 422),
        ({"case_id": "../etc"}, "E-API-002", 422),
        ({"extra": 1}, "E-API-002", 422),
        ({"expected_size_bytes": 10**12}, "E-UPL-005", 413),
    ],
)
def test_upl_94_bad_create_requests(over: dict[str, object], code: str, status: int) -> None:
    rig = Rig()
    body = {
        "case_id": CASE,
        "slot": "BANK_STATEMENT",
        "expected_size_bytes": 5,
        "expected_sha256": "0" * 64,
    } | over
    resp = rig.client.post("/api/v1/uploads", json=body, headers=rig.headers)
    assert resp.status_code == status and resp.json()["error"]["code"] == code


def test_upl_95_a_json_body_over_the_cap_is_refused_whether_declared_or_streamed() -> None:
    rig = Rig()
    big = b'{"password": "' + b"a" * 5000 + b'"}'
    r = rig.client.post("/api/v1/uploads/abc/password", content=big, headers=rig.headers)
    assert r.status_code == 413 and r.json()["error"]["code"] == "E-API-001"

    def stream() -> Iterator[bytes]:
        yield b'{"password": "'
        yield b"a" * 5000
        yield b'"}'

    r = rig.client.post("/api/v1/uploads/abc/password", content=stream(), headers=rig.headers)
    assert r.status_code == 413 and r.json()["error"]["code"] == "E-API-001"


def test_upl_96_a_chunk_longer_than_the_session_chunk_size_is_413_and_never_stored() -> None:
    rig = Rig()
    sid = str(rig.create(PDF)["session_id"])
    resp = rig.put(sid, 0, b"x" * (CHUNK + 1))
    assert resp.status_code == 413 and resp.json()["error"]["code"] == "E-UPL-005"
    assert rig.sessions.chunks == {}


def test_upl_97_chunk_errors_use_the_catalogue_codes() -> None:
    rig = Rig()
    sid = str(rig.create(PDF)["session_id"])
    piece = PDF[:CHUNK]
    wrong = rig.put(sid, 0, piece, digest="0" * 64)
    assert wrong.status_code == 409 and wrong.json()["error"]["code"] == "E-UPL-006"
    out = rig.put(sid, 99, piece)
    assert out.json()["error"]["code"] == "E-UPL-008"
    assert rig.put(sid, 0, piece).status_code == 200
    assert rig.put(sid, 0, piece).status_code == 200  # same bytes again: fine
    other = rig.put(sid, 0, b"y" * len(piece))
    assert other.status_code == 409 and other.json()["error"]["code"] == "E-UPL-008"
    missing_header = rig.client.put(
        f"/api/v1/uploads/{sid}/chunks/1", content=b"z", headers=rig.headers
    )
    assert (
        missing_header.status_code == 422 and missing_header.json()["error"]["code"] == "E-API-002"
    )
    short = rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    assert (
        short.json()["error"]["code"] == "E-UPL-006" and short.json()["error"]["details"]["missing"]
    )


def test_upl_98_an_unknown_session_is_a_catalogue_error() -> None:
    rig = Rig()
    resp = rig.client.get("/api/v1/uploads/nope", headers=rig.headers)
    assert resp.json()["error"]["code"] == "E-UPL-001"
    assert rig.client.get("/api/v1/uploads/bad%20id", headers=rig.headers).status_code == 422


def test_upl_99_encrypted_file_then_password_attempts(caplog: pytest.LogCaptureFixture) -> None:
    rig = Rig()
    data = make_pdf(pages=1, encrypt_password=PASSWORD)
    sid = rig.upload(data)
    needs = rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    assert needs.json()["error"]["code"] == "E-UPL-003"
    url = f"/api/v1/uploads/{sid}/password"
    with caplog.at_level(logging.DEBUG):
        for guess in WRONG[:2]:
            r = rig.client.post(url, json={"password": guess}, headers=rig.headers)
            assert r.status_code == 422 and r.json()["error"]["code"] == "E-UPL-003"
            assert guess not in r.text
        third = rig.client.post(url, json={"password": WRONG[2]}, headers=rig.headers)
        assert third.status_code == 429 and third.json()["error"]["code"] == "E-UPL-009"
        blocked = rig.client.post(url, json={"password": PASSWORD}, headers=rig.headers)
        assert blocked.json()["error"]["code"] == "E-UPL-009"
    assert all(w not in caplog.text for w in (PASSWORD, *WRONG))
    assert all(w not in repr(rig.audit.records) for w in (PASSWORD, *WRONG))


def test_upl_100_the_right_password_registers_the_document() -> None:
    rig = Rig()
    data = make_pdf(pages=2, encrypt_password=PASSWORD)
    sid = rig.upload(data)
    rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers)
    ok = rig.client.post(
        f"/api/v1/uploads/{sid}/password", json={"password": PASSWORD}, headers=rig.headers
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["document"]["page_count"] == 2
    assert PASSWORD not in ok.text


@pytest.mark.parametrize(
    "body", [{}, {"password": 5}, {"password": "a" * 257}, {"password": "x", "k": 1}]
)
def test_upl_101_a_malformed_password_body_is_422_and_never_echoed(body: dict[str, object]) -> None:
    rig = Rig()
    r = rig.client.post("/api/v1/uploads/abc/password", json=body, headers=rig.headers)
    assert r.status_code == 422 and r.json()["error"]["code"] == "E-API-002"
    assert "a" * 40 not in r.text


def test_upl_102_every_upload_error_code_is_in_the_api_table() -> None:
    from saakshya.api.errors import API_ERRORS
    from saakshya.contracts import ERROR_CATALOGUE

    for code, spec in ERROR_CATALOGUE.items():
        if code.startswith("E-UPL-"):
            assert code in API_ERRORS and API_ERRORS[code].retryable is spec.retryable


GOOD_SLOT = {
    "role": "PROMOTER",
    "account_type": "CURRENT",
    "holder": "Ravi  Kumar",
    "bank_ifsc": "HDFC0001234",
}


def test_upl_92_a_valid_bank_slot_is_kept_with_the_session() -> None:
    rig = Rig()
    sid = str(rig.create(PDF, bank_slot=GOOD_SLOT)["session_id"])
    kept = rig.sessions.sessions[sid].bank_slot
    assert kept is not None
    assert (kept.role, kept.account_type, kept.holder_key, kept.bank_ifsc) == (
        "PROMOTER",
        "CURRENT",
        "RAVI KUMAR",
        "HDFC0001234",
    )


def test_upl_93_the_slot_is_optional() -> None:
    rig = Rig()
    sid = str(rig.create(PDF)["session_id"])
    assert rig.sessions.sessions[sid].bank_slot is None


@pytest.mark.parametrize(
    "bad",
    [
        GOOD_SLOT | {"role": "OWNER"},
        GOOD_SLOT | {"account_type": "FIXED"},
        GOOD_SLOT | {"bank_ifsc": "hdfc0001234"},
        GOOD_SLOT | {"bank_ifsc": "HDFC1001234"},
        GOOD_SLOT | {"holder": ""},
        GOOD_SLOT | {"holder": "Ravi\tKumar"},
        GOOD_SLOT | {"holder": "Ra" + chr(0x0432) + "i"},  # a Cyrillic look-alike letter
        GOOD_SLOT | {"holder": "x" * 101},
        GOOD_SLOT | {"extra": "no"},
        {k: v for k, v in GOOD_SLOT.items() if k != "holder"},
    ],
)
def test_upl_94_an_invalid_bank_slot_is_a_422_and_opens_no_session(bad: dict[str, str]) -> None:
    rig = Rig()
    body = {
        "case_id": CASE,
        "slot": "BANK_STATEMENT",
        "expected_size_bytes": len(PDF),
        "expected_sha256": sha(PDF),
        "bank_slot": bad,
    }
    resp = rig.client.post("/api/v1/uploads", json=body, headers=rig.headers)
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "E-API-002"
    assert rig.sessions.sessions == {}


def test_upl_95_a_bank_slot_on_another_document_type_is_a_422_naming_the_field_only() -> None:
    rig = Rig()
    body = {
        "case_id": CASE,
        "slot": "GST_RETURN_1",
        "expected_size_bytes": len(PDF),
        "expected_sha256": sha(PDF),
        "bank_slot": GOOD_SLOT,
    }
    resp = rig.client.post("/api/v1/uploads", json=body, headers=rig.headers)
    assert resp.status_code == 422 and resp.json()["error"]["code"] == "E-API-002"
    assert resp.json()["error"]["details"] == {"fields": "body.bank_slot"}
    assert (
        "Ravi" not in resp.text and "HDFC" not in resp.text
    )  # the officer's words are never echoed
    assert rig.sessions.sessions == {}


@pytest.mark.parametrize("state", list(CaseStatus))
def test_upl_104_a_case_takes_papers_only_while_a_run_may_still_start(
    state: CaseStatus, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The screen says a decided case takes no document; the server must say so too, also for an upload that was
    opened before the decision."""
    rig = Rig()
    sid = rig.upload(PDF)
    monkeypatch.setattr(rig.h.services, "get_case", lambda _case_id: SimpleNamespace(status=state))
    body = {
        "case_id": CASE,
        "slot": "KYC",
        "expected_size_bytes": len(PDF),
        "expected_sha256": sha(PDF),
    }
    answers = [
        rig.client.post("/api/v1/uploads", json=body, headers=rig.headers),
        rig.client.post(f"/api/v1/uploads/{sid}/finalise", headers=rig.headers),
    ]
    if state in RUN_STARTABLE:
        assert [a.status_code for a in answers] == [201, 200]
    else:
        assert [a.status_code for a in answers] == [409, 409]
        assert {a.json()["error"]["code"] for a in answers} == {"E-API-008"}
