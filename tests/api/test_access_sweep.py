"""T-ACC-01..07: every door of the API, tried by everybody. Rishith.

Every operation in the app's own OpenAPI description is called with no token, a bad token, and as analyst, officer and
admin. DOORS says what each must get. An operation that is not in DOORS fails the test, so a new route cannot be added
without saying who may use it. Then: evidence, documents and page pictures of one case are never reachable through
another case, and path tricks in ids are refused. On the real store; synthetic data only.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Final, Literal
from urllib.parse import unquote

import anyio
import pytest
from fastapi.routing import APIRoute
from tests.api.test_case_page import _bank_pdf, _upload
from tests.api.test_lifecycle_services import CASES, StoreHarness

from saakshya.contracts.documents import Document
from saakshya.contracts.enums import DocType, ExtractionSource
from saakshya.contracts.evidence import Evidence
from saakshya.contracts.ids import make_ev_id
from saakshya.store import db
from saakshya.store.repos import documents, evidence

pytestmark = pytest.mark.unit

Door = Literal["public", "any", "decider", "admin"]
"""public: no sign-in. any: analyst, officer, admin. decider: officer and admin (an analyst only looks). admin: admin."""

DOORS: Final[dict[tuple[str, str], Door]] = {
    ("GET", "/api/v1/health"): "public",
    ("GET", "/api/v1/ready"): "public",
    ("POST", "/api/v1/auth/login"): "public",
    ("GET", "/api/v1/auth/me"): "any",
    ("POST", "/api/v1/auth/logout"): "any",
    # cases: everybody reads, only an officer or admin changes
    ("GET", "/api/v1/cases"): "any",
    ("POST", "/api/v1/cases"): "decider",
    ("GET", "/api/v1/cases/{case_id}"): "any",
    ("DELETE", "/api/v1/cases/{case_id}"): "decider",
    ("GET", "/api/v1/cases/{case_id}/review"): "any",
    ("GET", "/api/v1/cases/{case_id}/workflow"): "any",
    ("GET", "/api/v1/cases/{case_id}/evidence"): "any",
    ("GET", "/api/v1/cases/{case_id}/evidence/{ev_id}"): "any",
    # a page picture shows the full PAN and cannot be masked, so it is for deciders only
    ("GET", "/api/v1/cases/{case_id}/documents/{doc_id}/pages/{page}"): "decider",
    ("GET", "/api/v1/cases/{case_id}/activity"): "admin",
    ("GET", "/api/v1/cases/{case_id}/report"): "decider",
    ("GET", "/api/v1/cases/{case_id}/certificate"): "decider",
    ("POST", "/api/v1/cases/{case_id}/runs"): "decider",
    ("POST", "/api/v1/cases/{case_id}/decision"): "decider",
    ("POST", "/api/v1/cases/{case_id}/objections/{objection_id}/answer"): "decider",
    ("POST", "/api/v1/cases/{case_id}/questions"): "any",
    ("GET", "/api/v1/cases/{case_id}/message"): "any",
    ("POST", "/api/v1/cases/{case_id}/message"): "decider",
    ("GET", "/api/v1/cases/{case_id}/consent"): "any",
    ("POST", "/api/v1/cases/{case_id}/consent"): "decider",
    ("PUT", "/api/v1/cases/{case_id}/contact"): "decider",
    # uploads: only an officer or admin brings papers
    ("POST", "/api/v1/uploads"): "decider",
    ("POST", "/api/v1/uploads/identify"): "decider",
    ("GET", "/api/v1/uploads/{session_id}"): "decider",
    ("PUT", "/api/v1/uploads/{session_id}/chunks/{index}"): "decider",
    ("POST", "/api/v1/uploads/{session_id}/password"): "decider",
    ("POST", "/api/v1/uploads/{session_id}/finalise"): "decider",
    # the audit trail: officers and admins read it, only the admin checks the chain
    ("GET", "/api/v1/audit"): "decider",
    ("GET", "/api/v1/audit/checkpoint"): "decider",
    ("GET", "/api/v1/audit/verify"): "admin",
    # how it works, the desk, the results and the register: everybody reads; the code is the admin's
    ("GET", "/api/v1/engine"): "any",
    ("GET", "/api/v1/engine/code"): "admin",
    ("GET", "/api/v1/engine/desk"): "any",
    ("GET", "/api/v1/engine/results"): "any",
    ("GET", "/api/v1/sanctions"): "any",
    # the helpers
    ("GET", "/api/v1/insight/guide"): "any",
    ("PUT", "/api/v1/insight/guide"): "admin",
    ("POST", "/api/v1/insight/questions"): "any",
    ("POST", "/api/v1/insight/audit-trial"): "decider",
    ("GET", "/api/v1/insight/cases/{case_id}/brief"): "any",
    ("GET", "/api/v1/insight/cases/{case_id}/changes"): "any",
    ("GET", "/api/v1/insight/cases/{case_id}/plan"): "any",
    ("GET", "/api/v1/insight/cases/{case_id}/way"): "decider",
    ("GET", "/api/v1/insight/cases/{case_id}/trade-context"): "any",
    ("GET", "/api/v1/insight/cases/{case_id}/stress"): "any",
    # settings are the admin's
    ("GET", "/api/v1/settings/limits"): "admin",
    ("GET", "/api/v1/settings/mail"): "admin",
    # the "Try to fool us" lab (dev servers only)
    ("POST", "/api/v1/lab/documents"): "decider",
}

ALLOWED: Final[dict[Door, frozenset[str]]] = {
    "public": frozenset({"analyst1", "officer1", "admin1"}),
    "any": frozenset({"analyst1", "officer1", "admin1"}),
    "decider": frozenset({"officer1", "admin1"}),
    "admin": frozenset({"admin1"}),
}
SAMPLE: Final[dict[str, str]] = {  # well-formed ids that point at nothing
    "case_id": "CASE-NOPE",
    "doc_id": "DOC-NOPE",
    "ev_id": make_ev_id("e" * 64, "T", 1, 1),
    "page": "1",
    "objection_id": "OBJ-NOPE",
    "session_id": "SES-NOPE",
    "index": "0",
}


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _operations(h: StoreHarness) -> set[tuple[str, str]]:
    paths: dict[str, Any] = h.client.get("/openapi.json").json()["paths"]
    return {(method.upper(), path) for path, by in paths.items() for method in by}


def _url(path: str) -> str:
    return re.sub(r"\{([a-z_]+)\}", lambda m: SAMPLE[m.group(1)], path)


def _call(h: StoreHarness, method: str, path: str, headers: dict[str, str]) -> Any:
    send: dict[str, Any] = {} if method in ("GET", "DELETE") else {"json": {}}
    return h.client.request(method, _url(path), headers=headers, **send)


def _walk(routes: list[Any]) -> list[APIRoute]:
    """Every APIRoute, also inside included routers (FastAPI 0.165 keeps them as wrappers)."""
    found: list[APIRoute] = []
    for route in routes:
        if isinstance(route, APIRoute):
            found.append(route)
        inner = getattr(route, "original_router", None)
        if inner is not None:
            found.extend(_walk(list(inner.routes)))
    return found


# ---------------------------------------------------------------- the table is complete
def test_t_acc_01_every_operation_is_in_the_table_and_the_table_has_no_extra(
    h: StoreHarness,
) -> None:
    operations = _operations(h)
    assert len(operations) >= 40
    assert operations - DOORS.keys() == set(), "a route nobody said who may use"
    assert DOORS.keys() - operations == set(), "the table names a route the app does not have"


def test_t_acc_02_no_route_hides_from_the_openapi_description(h: StoreHarness) -> None:
    hidden = [r.path for r in _walk(list(h.client.app.routes)) if not r.include_in_schema]
    walked = {(m, r.path) for r in _walk(list(h.client.app.routes)) for m in r.methods}
    assert hidden == []
    assert _operations(h) <= walked  # the walk really sees the routes the description lists


# ---------------------------------------------------------------- everybody at every door
@pytest.mark.parametrize(("method", "path"), sorted(DOORS))
def test_t_acc_03_no_token_and_a_bad_token_are_refused_except_at_public_doors(
    h: StoreHarness, method: str, path: str
) -> None:
    for headers in ({}, {"Authorization": "Bearer not-a-token"}, {"Authorization": "Basic x"}):
        resp = _call(h, method, path, headers)
        if DOORS[(method, path)] == "public":
            assert resp.status_code not in (401, 403), (method, path, headers)
        else:
            assert resp.status_code == 401, (method, path, headers, resp.status_code)
            assert resp.json()["error"]["code"] == "E-AUTH-004"


@pytest.mark.parametrize(("method", "path"), sorted(DOORS))
def test_t_acc_04_each_role_gets_in_only_where_the_table_says(
    h: StoreHarness, method: str, path: str
) -> None:
    door = DOORS[(method, path)]
    for user in ("analyst1", "officer1", "admin1"):
        resp = _call(
            h, method, path, h.headers(user)
        )  # a fresh token each time: logout revokes one
        assert resp.status_code != 500, (method, path, user)
        if user in ALLOWED[door]:
            assert resp.status_code not in (401, 403), (
                method,
                path,
                user,
                resp.status_code,
                resp.text,
            )
        else:
            assert resp.status_code == 403, (method, path, user, resp.status_code)
            assert resp.json()["error"]["code"] == "E-AUTH-003", (method, path, user)


# ---------------------------------------------------------------- one case never opens another
def _seed(h: StoreHarness, case_id: str, sha: str) -> tuple[str, str]:
    """One document and one evidence row of `case_id`; returns (doc_id, ev_id)."""
    doc_id, ev_id = f"DOC-{sha[:8]}", make_ev_id(sha, "F", 1, 1)
    with db.transaction(h.conn):
        documents.insert_document(
            h.conn,
            Document(doc_id=doc_id, case_id=case_id, sha256=sha, doc_type=DocType.KYC, page_count=1, size_bytes=1024),
            at=h.clock.now(),
        )  # fmt: skip
        evidence.insert_evidence(
            h.conn,
            Evidence(
                ev_id=ev_id, case_id=case_id, doc_id=doc_id, page=1, row=1, kind="F",
                extraction_source=ExtractionSource.PDF_TEXT, text_excerpt="SYNTHETIC ROW", created_run_no=1,
            ),
        )  # fmt: skip
    return doc_id, ev_id


@pytest.mark.parametrize("user", ["analyst1", "officer1", "admin1"])
def test_t_acc_05_evidence_of_case_b_through_case_a_is_not_found(
    h: StoreHarness, user: str
) -> None:
    case_a, case_b = h.create_case("SYNTHETIC A"), h.create_case("SYNTHETIC B")
    _seed(h, case_a, "1" * 64)
    _, ev_b = _seed(h, case_b, "2" * 64)
    headers = h.headers(user)
    assert h.client.get(f"{CASES}/{case_b}/evidence/{ev_b}", headers=headers).status_code == 200
    one = h.client.get(f"{CASES}/{case_a}/evidence/{ev_b}", headers=headers)
    assert one.status_code == 404
    assert "SYNTHETIC ROW" not in one.text
    batch = h.client.get(f"{CASES}/{case_a}/evidence", params={"ids": ev_b}, headers=headers)
    assert batch.status_code == 200
    assert batch.json()["items"] == [] and batch.json()["missing"] == [ev_b]


def test_t_acc_06_documents_and_page_pictures_of_case_b_through_case_a_are_not_found(
    h: StoreHarness, tmp_path: Path
) -> None:
    case_a, case_b = h.create_case("SYNTHETIC A"), h.create_case("SYNTHETIC B")
    doc_b = _upload(h, case_b, _bank_pdf(), tmp_path)
    for user in ("officer1", "admin1"):
        headers = h.headers(user)
        own = h.client.get(f"{CASES}/{case_b}/documents/{doc_b}/pages/1", headers=headers)
        assert own.status_code == 200, user
        other = h.client.get(f"{CASES}/{case_a}/documents/{doc_b}/pages/1", headers=headers)
        assert other.status_code == 404, user
        assert not other.content.startswith(b"\x89PNG")
    # an analyst gets no page picture at all (it shows the full PAN): test_analyst_masking.py
    analyst = h.headers("analyst1")
    for case_id in (case_a, case_b):
        refused = h.client.get(f"{CASES}/{case_id}/documents/{doc_b}/pages/1", headers=analyst)
        assert refused.status_code == 403 and not refused.content.startswith(b"\x89PNG")
    review = h.client.get(f"{CASES}/{case_a}", headers=h.headers("officer1"))
    assert doc_b not in review.text


def _raw_get(
    h: StoreHarness, raw_path: str, headers: dict[str, str]
) -> tuple[int, dict[str, str], bytes]:
    """GET `raw_path` exactly as a server such as uvicorn hands it to the app: percent-decoded once, dot segments NOT
    folded. The test client would fold "/.." and decode "%25" before sending, and so hide what an attacker can send."""
    got: dict[str, Any] = {"status": 0, "headers": {}}
    body = bytearray()

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            got["status"] = message["status"]
            got["headers"] = {k.decode().lower(): v.decode() for k, v in message["headers"]}
        elif message["type"] == "http.response.body":
            body.extend(message.get("body", b""))

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http",
        "path": unquote(raw_path), "raw_path": raw_path.encode(), "root_path": "", "query_string": b"",
        "headers": [(b"host", b"testserver"), *((k.lower().encode(), v.encode()) for k, v in headers.items())],
        "client": ("127.0.0.1", 50000), "server": ("testserver", 80),
    }  # fmt: skip
    anyio.run(h.client.app, scope, receive, send)
    return int(got["status"]), dict(got["headers"]), bytes(body)


TRICKS: Final = (
    "..",
    "%2E%2E",
    "..%2F..%2Fetc%2Fpasswd",
    "%2e%2e%2f%2e%2e%2fetc%2fpasswd",
    "DOC-1%00.png",
    "DOC-1%0d%0aX-Injected:%201",
    "C:%5Cwindows",
    "%252e%252e%252f",
    "DOC-" + "A" * 300,
)


@pytest.mark.parametrize("trick", TRICKS)
def test_t_acc_07_path_tricks_in_ids_are_refused(
    h: StoreHarness, tmp_path: Path, trick: str
) -> None:
    case_id = h.create_case()
    doc_id = _upload(h, case_id, _bank_pdf(), tmp_path)
    headers = h.headers("admin1")
    control = _raw_get(h, f"{CASES}/{case_id}/documents/{doc_id}/pages/1", headers)
    assert control[0] == 200 and control[2].startswith(
        b"\x89PNG"
    )  # the helper reaches the real page
    for url in (
        f"{CASES}/{case_id}/documents/{trick}/pages/1",
        f"{CASES}/{trick}/documents/{doc_id}/pages/1",
        f"{CASES}/{case_id}/evidence/{trick}",
        f"{CASES}/{trick}",
        f"{CASES}/{case_id}/documents/{doc_id}/pages/{trick}",
    ):
        status, out_headers, body = _raw_get(h, url, headers)
        assert status in (404, 422), (url, status)
        assert not body.startswith(b"\x89PNG"), url
        assert b"root:" not in body and "x-injected" not in out_headers, url
