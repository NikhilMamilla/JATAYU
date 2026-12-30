"""An analyst can only look: every address that changes something refuses one, and nothing is stored (decision 113)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from tests.api.test_lifecycle_services import CASES, StoreHarness

pytestmark = pytest.mark.unit
CHANGES = {"post", "put", "patch", "delete"}
ONLY_ASKS = {  # these store nothing in a case: sign in, sign out, and a question to one of the two helpers
    "/api/v1/auth/login",
    "/api/v1/auth/logout",
    "/api/v1/insight/questions",
    "/api/v1/cases/{case_id}/questions",
}


@pytest.fixture
def h(tmp_path: Path) -> StoreHarness:
    return StoreHarness(tmp_path / "saakshya.db")


def _changing(h: StoreHarness) -> list[tuple[str, str]]:
    paths: dict[str, Any] = h.client.get("/openapi.json").json()["paths"]
    return [(m, p) for p, by in paths.items() for m in by if m in CHANGES and p not in ONLY_ASKS]


def test_every_action_that_changes_something_refuses_the_analyst(h: StoreHarness) -> None:
    case_id = h.create_case()
    actions = _changing(h)
    assert {("post", CASES), ("post", f"{CASES}/{{case_id}}/runs")} <= set(actions)
    assert len(actions) >= 12 and any("upload" in p for _, p in actions)
    headers = h.headers("analyst1")
    for method, path in actions:
        url = re.sub(r"\{[a-z_]+\}", "1", path.replace("{case_id}", case_id))
        body = {"applicant_label": "SYNTHETIC B"} if path == CASES else {}
        send = {} if method == "delete" else {"json": body}
        resp = h.client.request(method, url, headers=headers, **send)
        assert resp.status_code == 403, (method, path, resp.status_code)
        assert resp.json()["error"]["code"] == "E-AUTH-003", (method, path)


def test_a_refused_analyst_leaves_no_case_and_no_run(h: StoreHarness) -> None:
    case_id = h.create_case()
    headers = h.headers("analyst1")
    assert h.client.post(CASES, json={"applicant_label": "SYNTHETIC B"}, headers=headers).status_code == 403  # fmt: skip
    assert h.client.post(f"{CASES}/{case_id}/runs", headers=headers).status_code == 403
    assert h.client.get(CASES, headers=headers).json()["total"] == 1
    assert h.count("runs", case_id) == 0
    detail = h.client.get(f"{CASES}/{case_id}", headers=headers)
    assert detail.status_code == 200 and detail.json()["status"] == "DRAFT"


@pytest.mark.parametrize("user", ["officer1", "admin1"])
def test_an_officer_and_an_admin_still_can(h: StoreHarness, user: str) -> None:
    made = h.client.post(CASES, json={"applicant_label": "SYNTHETIC B"}, headers=h.headers(user))
    assert made.status_code == 201
    run = h.client.post(f"{CASES}/{made.json()['case_id']}/runs", headers=h.headers(user))
    assert run.status_code == 202
