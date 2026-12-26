"""The technical pages are for the admin: the code, and the log behind the screen. Hidden on the screen, refused here."""

from __future__ import annotations

import pytest
from tests.api.test_lifecycle_services import CASES, StoreHarness, h  # noqa: F401

pytestmark = pytest.mark.unit


@pytest.mark.parametrize(
    ("user", "status"), [("admin1", 200), ("officer1", 403), ("analyst1", 403)]
)
def test_only_the_admin_reads_the_code_and_the_log(h: StoreHarness, user: str, status: int) -> None:  # noqa: F811
    case_id = h.create_case()
    headers = h.headers(user)
    for path in ("/api/v1/engine/code", f"{CASES}/{case_id}/activity"):
        resp = h.client.get(path, headers=headers)
        assert resp.status_code == status, (path, resp.text)
        if status == 403:  # nothing technical comes along with the refusal
            assert "saakshya" not in resp.text and "lines" not in resp.json()


@pytest.mark.parametrize("user", ["admin1", "officer1", "analyst1"])
def test_everybody_still_reads_how_it_works_and_the_steps(h: StoreHarness, user: str) -> None:  # noqa: F811
    case_id = h.create_case()
    headers = h.headers(user)
    for path in ("/api/v1/engine", f"{CASES}/{case_id}/workflow"):
        assert h.client.get(path, headers=headers).status_code == 200, path
